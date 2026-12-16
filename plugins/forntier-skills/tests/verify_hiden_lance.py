"""T135. Real Vita branches, six GU command tables and the released combat NRO."""
from pathlib import Path
import re
import struct
import sys
import zlib

from unicorn import arm_const as arm
sys.path.insert(0, str(Path(__file__).parent))
from verify_hiden import api, start
from verify_style import quest_entries
from verify_assets import Machine, MEM
from verify_hiden_great import load_dat, particles, setup
from verify_levels import select
from lion import tick, write
import menu
import peer_fx
import verify_fortress
import verify_setsuna
import hit


def source(vita, dat):
    m = Machine(vita, True)
    data = load_dat(dat)
    p = struct.unpack_from("<I", data, 1836)[0] + 7 * 32
    assert p == 0xE73860 and struct.unpack_from("<4f4i", data, p) == (10., 10., 10., 0., 35, 36, 122, 0)
    actor, cfg, hit = MEM + 0x10000, MEM + 0x20000, MEM + 0x30000
    m.c.mem_write(cfg, data[p:p+32])
    m.put(hit + 172, actor)
    m.trap(0x817C3E88, lambda index, *_: cfg if index == 7 else 0)
    m.trap(0x8182C996, lambda a, w, *_: rank if (a, w) == (actor, 3) else 0)
    pulses = []
    m.trap(0x811E72A8, lambda a, *_: pulses.append(a))

    def run(pc, end, regs):
        for index, value in regs.items():
            m.c.reg_write(arm.UC_ARM_REG_R0 + index, value)
        m.c.emu_start(pc | 1, end, count=150)
        assert m.c.reg_read(arm.UC_ARM_REG_PC) == end

    for rank in (3, 4):
        run(0x817DBFFE, 0x817DC014, {5: actor})
        assert m.c.reg_read(arm.UC_ARM_REG_R1) == rank - 1
        run(0x81745D94, 0x81745EF4 if rank == 4 else 0x81745DA2, {7: actor})
        for row in (0, 7, 35, 36, 121, 122, 123):
            pulses.clear()
            m.put(hit + 6, row)
            m.put(hit + 108, 50)
            run(0x81DBEA94, 0x81DBEADE, {4: hit, 8: 0, 10: actor})
            bonus = rank == 4 and row in (35, 36, 122)
            assert m.c.mem_read(hit + 108, 2) == struct.pack("<H", 60 if bonus else 50)
            assert pulses == ([actor] if bonus else [])
    print("Vita rank 3/4, chip branch and row 7 attack values passed")


def steps(sdk):
    g = setup(sdk)
    _, change, _ = api(g)
    write(g, g.eq + 1236, "B", 3)
    assert g.get(0x174B4F0 + 1620) == 0x1177160
    bound = []
    # Leave 1177160 and its two displaced instructions live. Capture the
    # command table delivered to the standard SDK synchronously.
    g.stub(0x2E9B7C, lambda actor, table, *_: bound.append(table))

    def hop(n, d, special=0, actor=g.actor):
        g.run(0x1177160, actor, n, special, d)
        return bound.pop()

    for i in range(6):
        raw, = (zlib.decompress(b) for _, k, b in quest_entries(f"w03_m{i}.arc") if k == 0x4B4C2BD3)
        p = 601
        commands = {}
        for index in range(34):
            tag, _, size = struct.unpack_from("<HHI", raw, p)
            assert tag == 5
            commands[2000 + index] = set(map(int, re.findall(rb"plcmd_com_0x0001_(0[56]\d)[a-z]", raw[p:p+4+size])))
            p += 4 + size
        for value in (0, 1, 2, 3, 4):
            assert change(3, value)
            for direction, base in enumerate((2027, 2024, 2031)):
                assert hop(0, direction) == base
                assert hop(1, direction) == base + 1
                table = hop(2, direction)
                assert table == base + (1 if value == 4 else 2)
                if value == 4:
                    assert {60, 61} <= commands[table]
                    table = hop(2, direction)
                assert not commands[table] and table == base + 2
        assert hop(1, 0) == 2028 and hop(2, 2) == 2032 and hop(2, 1) == 2026
        assert hop(0, 2, 1) == 2030
        assert hop(1, 2, actor=g.remote) == 2032 and hop(2, 2, actor=g.remote) == 2033
    print("Six GU w03 command archives, three directions, long hop, remote and ranks passed")


def guard(sdk):
    g = start(sdk)
    a = verify_fortress.setup(g)
    _, change, _ = api(g)
    seen = []
    g.stub(g.trampolines[0x2F0C9C], lambda actor, hp, *_: seen.append(-hp & 0xffffffff) or 0)
    for fortress in (False, True):
        if fortress:
            select(g, "要塞", "要塞+2")
        for v in (3, 4, 0):
            assert change(3, v)
            seen.clear()
            for actor in (a, g.remote):
                write(g, actor + 5078, "h", 150)
                for pc in (0x2F4BE8, 0x2F4D48):
                    g.run(pc, actor, -90, g.alloc(4), 0, until=pc+4)
                g.run(0x2F0C9C, actor, -90, g.alloc(4), 0)
            expect = [0, 0] if v == 4 else ([13, 25] if fortress else [90, 90])
            assert seen == expect + [90] * 4, (fortress, v, seen)
            write(g, a + 5088, "ff", 900., 900.)
            g.guard_power = 50
            g.run(0x2C535C, a, until=0x2C5360)
            stamina, = struct.unpack("<f", g.cpu.mem_read(a + 5088, 4))
            if v == 3:
                cost = 900. - stamina
            assert 900. - stamina == cost > 0
    print("Guard chip callers, Fortress, normal damage, remote isolation and real debit passed")


def attacks(sdk):
    g, other = setup(sdk), setup(sdk, True)
    for client in (g, other):
        write(client, client.eq + 1236, "B", 3)
        write(client, client.lion_remote_eq + 1236, "B", 3)
    _, change, _ = api(g)
    a, c = g.actor, g.actor + 12320
    data, = (zlib.decompress(b) for _, k, b in quest_entries("w03.arc") if k == 0x4E2EF008)
    base, hdp = g.alloc(len(data)), g.alloc(112)
    g.cpu.mem_write(base, data)
    g.put(a + 12696, hdp)
    g.put(hdp + 104, base + 16)
    g.stub(g.trampolines[0x2B76CC], lambda *_: 17)
    calls = []
    g.stub(g.trampolines[0x176AD0], lambda _, ptr, *_args: calls.append(g.half(ptr+56)) or 42)
    g.put(c + 12, a)
    g.put(c + 48, 0x20)
    write(g, c + 109, "B", 1)

    def construct(slot, row):
        write(g, a + 9478, "H2xH", 16, slot)
        descriptor = base + 16 + 56 * row
        power = g.half(descriptor + 4)
        write(g, c + 52, "H2xHB", 66, power, 1)
        assert g.run(0x2B76CC, a, c, descriptor, 7) == 17
        return power

    def strike(power, add):
        assert g.run(0x176AD0, g.collision, c, g.enemy, 0, 0, 0, 0, 0) == 42
        assert calls == [power + add] and g.half(c + 56) == power, (calls, power, add)
        calls.clear()

    def visuals(client, actor):
        units = particles(client, actor)
        write(client, client.run(0xC1628, actor, 8), "16f", 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 20, 30, 40, 1)
        return units

    units, remote = visuals(g, a), visuals(other, other.remote)
    take = peer_fx.capture(g)
    assert change(3, 4)
    assert construct(6, 8) == 50
    tick(g)
    ptr = other.alloc(24)
    packet = take(1)
    for _ in range(2):
        other.cpu.mem_write(ptr, packet)
        other.run(0x203C68, 0, ptr, 1)
    for client, items in ((g, units), (other, remote)):
        assert [client.get(u+68) for u in items] == [12, 13, 14]
        for u in items:
            point = struct.unpack("<3f", client.cpu.mem_read(u + 304, 12))
            assert all(abs(x - y) < .01 for x, y in zip(point, (161.629, 61.010, 279.540))), point
    assert not api(other)[2](3)
    for setting, expected in (("关", 3), ("开", 6)):
        with menu.window(other, 0) as (press, _, panel, text):
            menu.open_root(other, press, panel, text)
            press(menu.DOWN)
            press(menu.A)
            press()
            rows = (3, 4, 5, 6, 9, 10, 11, 12)
            pos = next(i for i in range(other.half(panel+96)) if text[rows[i], 1] == "枪技·天枪")
            for _ in range(pos):
                press(menu.DOWN)
            press(menu.A)
            for _ in range(3):
                press(menu.RIGHT)
                if text[rows[pos], 2] == setting:
                    break
            assert text[rows[pos], 2] == setting
            press(menu.A)
            assert menu.leave(press) == 2
        construct(6, 8)
        tick(g, 5)
        other.cpu.mem_write(ptr, take(1))
        other.run(0x203C68, 0, ptr, 1)
        assert len(remote) == expected, (setting, len(remote))
    for charged in (False, True):
        if charged:
            menu.set_charge(g)
        for v in (0, 3, 4):
            assert change(3, v)
            for slot, row in ((6, 8), (51, 19), (102, 33), (103, 33), (5, 7), (5, 8)):
                power = construct(slot, row)
                additive = (16 if row == 19 else 8) if charged and row != 7 else 0
                strike(power, additive + (10 if slot != 5 and v == 4 else 0))
                write(g, c + 52, "H", 67)
                strike(power, 0)
    assert bytes(g.cpu.mem_read(base, len(data))) == data
    menu.set_charge(g, False)
    menu.set_kenshin(g)
    g.cpu.hook_del(g.traps.pop(g.trampolines[0x176AD0]))

    def accepted(_, ptr, target, *_args):
        calls.append(g.half(ptr + 56))
        g.put(ptr + 176, target)
        write(g, ptr + 180, "B", 1)
        return 42

    g.stub(g.trampolines[0x176AD0], accepted)
    for v, expected in [(3, [50, 10]), (4, [60, 12])]:
        assert change(3, v)
        construct(6, 8)
        assert g.run(0x176AD0, g.collision, c, g.enemy, 0, 0, 0, 0, 0) == 42
        assert calls == expected and g.half(c + 56) == 50, (v, calls)
        calls.clear()
    print("Four finishers, serial isolation, charge stacking, source restoration and peer FX passed")


def coexist(sdk):
    g = start(sdk, paired=verify_setsuna.PAIR / "paired_weapons.nro")
    actor = g.actor
    assert api(g)[1](3, 4)

    def scene(manager, check):
        g.collision, g.clock = manager, g.get(0x2126764)
        quest = g.alloc(200)
        g.put(0x188AD90, quest)
        g.put(quest + 164, g.alloc(4096))
        write(g, actor + 4, "B", 1)
        write(g, actor + 9478, "H2xH", 32, 0)
        g.stub(g.trampolines[0x17260C], lambda m, *_: m)
        recoil = []
        for off, fn in [(1420, lambda *_: 0), (1424, lambda *_: recoil.append(1)),
                        (1428, lambda *_: 0), (2164, lambda *_: 7)]:
            address = g.alloc(4)
            g.put(g.get(actor) + off, address)
            g.stub(address, fn)
        g.stub(0x2864C4, lambda *_: 1)
        g.stub(0x2EE144, lambda *_: 1)
        g.stub(0x2EDD2C, lambda *_: 0)
        # E033 uses the grade lookup. This fixture has no equipment table.
        g.stub(0x29CDFC, lambda *_: 4)
        write(g, actor + 12820, "HBBHHh", 0, 1, 0, 0, 1, 25)
        assert api(g)[2](3) == 4
        tick(g)
        assert g.run(0x2EE508, actor) == 1 and not recoil
        check([108], part=4, sharpness=120)
        for _ in range(6):
            tick(g)
        assert g.run(0x2EE508, actor) == 1 and recoil == [1]
        check([], part=4, sharpness=120)

    hit.verify(g, guard_scene=scene)
    print("Great Lance and Setsuna: one timed counter, then normal recoil passed")


if __name__ == "__main__":
    sdk, vita, dat = map(Path, sys.argv[1:])
    source(vita, dat)
    steps(sdk)
    guard(sdk)
    attacks(sdk)
    coexist(sdk)
    for failure in ("missing", "rejected"):
        g = start(sdk, **{failure: 0x1177160})
        write(g, g.eq + 1236, "B", 3)
        read, change, rank = api(g)
        assert change(3, 4) and read(3) == 4 and rank(3) == 0
        assert change(3, 3) and rank(3) == 3
    print("Signature mismatch and hook rejection isolated to full lance ranks")
