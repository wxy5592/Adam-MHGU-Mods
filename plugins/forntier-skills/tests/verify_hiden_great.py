"""Sword King charge/cost paths, family-21 particles and two-client isolation."""
from pathlib import Path
import struct
import sys
from unicorn import arm_const as arm

sys.path.insert(0, str(Path(__file__).parent))
from verify_hiden import api, start
from verify_assets import Machine, MEM
from lion import tick, write
import garou
import kenshin
import menu
import peer_fx
import reflect_fx

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
from mhfz_dat import load_dat


def source(elf, dat):
    m = Machine(elf, True)
    data = load_dat(dat)
    p = struct.unpack_from("<I", data, 1836)[0] + 32 * 6
    assert p == 0xE73840 and struct.unpack_from("<f7i", data, p) == (10., 0, 0, 0, 6, 14, 14, 10)
    a, cfg = MEM + 0x10000, MEM + 0x20000
    m.c.mem_write(cfg, data[p:p+32])
    m.trap(0x817C3E88, lambda key, *_: cfg if key == 6 else 0)
    m.trap(0x8114690C, lambda _, key, *_args: int(key == skill))
    m.trap(0x8182C996, lambda *_: rank)
    for state in range(74):
        m.c.mem_write(a + 20, bytes((state, 1)))
        kind = 0 if state in (*range(19, 29), 71) else 1 if state in (*range(47, 54), 70) else 2
        assert m.call(0x811D3834, a) == kind
    for state, advance in [(19, 3), (47, 7), (5, 0)]:
        m.c.mem_write(a + 20, bytes((state, 1)))
        for rank in (3, 4):
            early = advance if rank == 4 else 0
            for skill, interval in [(0, 20), (302, 16), (303, 18), (304, 24)]:
                assert m.call(0x811D7546, a) == 4 * interval + 10 - early
                assert m.call(0x811D5EF6, a, 4) == 5 * interval + 10 - (0 if state == 47 else early)
                for n in range(1, 5):
                    for delta in (-1, 0, 1):
                        t = (n + 1) * interval - early + delta
                        m.put(a + 2852, t)
                        for fn, cap in [(0x811D388A, 3), (0x811D39E2, 4)]:
                            assert m.call(fn, a, cap) == min(cap, n - int(delta < 0)), (state, t)
    print("Vita: all 74 action types, rank 3/4, Focus +/- and 37/57/77, 33/53/73/93 passed")

    # 81744DA0 after admission and the source-type exclusions. r8 is the
    # resolved block (0 normal, 1 Setsuna, 2 special). Stack[0] is raw power.
    heals, flashes = [], []
    m.trap(0x8184344C, lambda owner, n, *_: heals.append((owner, n)))
    m.trap(0x81F96734, lambda owner, j, family, *_: flashes.append((owner, j, family)))
    sp = MEM + 0x300000
    for kind in (0, 1, 2):
        for power in (14, 15, 39, 40):
            for flag in (0, 0x80):
                for full in (False, True):
                    heals.clear()
                    flashes.clear()
                    m.put(sp, power)
                    m.put(a + 1174, flag)
                    m.put(a + 2854, 200)
                    m.put(a + 2860, 200 if full else 250)
                    for reg, value in ((arm.UC_ARM_REG_R5, a), (arm.UC_ARM_REG_R8, kind),
                                       (arm.UC_ARM_REG_R11, 0), (arm.UC_ARM_REG_SP, sp)):
                        m.c.reg_write(reg, value)
                    m.c.emu_start(0x817450A1, 0x817450BA, count=500)
                    assert m.c.reg_read(arm.UC_ARM_REG_PC) == 0x817450BA
                    i = (14, 15, 39, 40).index(power)
                    if kind == 0:
                        n = ((1, 2, 2, 10) if flag else (1, 1, 1, 10))[i]
                    elif kind == 1:
                        n = 10
                    else:
                        n = ((1, 1, 1, 5) if flag else (0, 0, 0, 5))[i]
                    assert heals == ([(a, n)] if n and not full else [])
                    assert flashes == ([(a, 18, 21)] if n else [])
    print("Vita: 48 cases of raw power, special, timed block, full bar and flash passed")


def setup(sdk, reverse=False):
    g = garou.setup(start(sdk, reverse=reverse))
    menu.set_lion(g, False)
    kenshin.setup(g)
    write(g, g.eq + 1236, "B", 0)
    write(g, g.lion_remote_eq + 1236, "B", 0)
    return g


def charge(g):
    change = api(g)[1]
    a = g.actor
    def bits(x):
        return struct.unpack("<I", struct.pack("<f", x))[0]

    def threshold(actor, slot, value):
        write(g, actor + 9478, "H2xH", 16, slot)
        g.cpu.reg_write(arm.UC_ARM_REG_S0, bits(value))
        g.run(0x11681DC, actor)
        return struct.unpack("<f", struct.pack("<I", g.cpu.reg_read(arm.UC_ARM_REG_S0)))[0]

    scales = {5: 0.8, 6: 1.2, 7: 0.5, 8: 0.6, 35: 0.7, 42: 0.4}
    g.stub(0x282870, lambda _, i, *_args: g.cpu.reg_write(arm.UC_ARM_REG_S0, bits(scales[i])))
    for slot in (0, 49, 50, 59, 70, 71, 77, 80, 98, 99, 100, 101):
        for skill in (0, 152, 153):
            for i in (152, 153):
                garou.skill(g, i, i == skill)
            assert change(0, 3)
            original = threshold(a, slot, 50.)
            assert change(0, 4)
            value = threshold(a, slot, 50.)
            assert abs(value - original + 6.) < 0.001, (slot, skill, value, original)
    assert change(0, 4)
    assert abs(threshold(a, 0, 100.) - 114.) < 0.001, threshold(a, 0, 100.)
    garou.skill(g, 153, False)
    assert threshold(a, 0, 9999.) == 9999.
    assert threshold(g.remote, 0, 100.) == 100.
    assert threshold(a, 0, 140.) == 134.
    write(g, g.eq + 1236, "B", 14)
    assert threshold(a, 0, 140.) == 140.
    write(g, g.eq + 1236, "B", 0)
    assert change(0, 0)
    assert threshold(a, 0, 140.) == 140.
    print("GU native charge: all four scaling paths, unscaled, Focus/Slow, remote, sentinel passed")


def particles(g, a):
    pel = reflect_fx.load_pel(g, "frontier_hiden", 15)
    units = []
    _, manager = reflect_fx.scene_queue(g, units, lambda *_: pel)
    g.put(0x188A0D4, manager)
    g.put(0x2126F48, g.alloc(16))
    g.put(a + 1172, g.alloc(20 * 160))
    g.put(a + 1176, g.alloc(256))
    g.cpu.mem_write(g.get(a + 1176), bytes(range(20)) + bytes([255]) * 236)
    matrix = g.run(0xC1628, a, 12)
    write(g, matrix, "16f", 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 20, 30, 40, 1)
    g.put(pel + 80, 1)
    return units


def blocks(g, sdk):
    change = api(g)[1]
    a = g.actor
    write(g, a + 9478, "H2xH", 32, 0)
    g.put(a + 9488, 16)
    write(g, a + 5088, "f", 900.)
    g.put(a + 12768, 1)
    recoil = []
    for offset, fn in [(1412, lambda *_: 0), (1416, lambda *_: power),
                       (1420, lambda *_: special), (1428, lambda *_: 0),
                       (1424, lambda *x: recoil.append(x)), (2164, lambda *_: 7)]:
        thunk = g.alloc(4)
        g.put(g.get(a) + offset, thunk)
        g.stub(thunk, fn)
    g.stub(0x2EE144, lambda *_: 1)
    g.stub(0x2EDD2C, lambda *_: 0)
    garou.skill(g, 171, True)

    def block(expected, flags=0, source=1, initial=200):
        g.put(a + 10100, initial)
        write(g, a + 12820, "HBBHHh", flags, 1, power, 0, source, 25)
        assert g.run(0x2EE508, a) == 1
        assert g.get(a + 10100) == initial + expected, (power, special, g.get(a + 10100), expected)

    power, special = 40, 0
    assert change(0, 3)
    block(-10)
    assert change(0, 4)
    for power, amount in [(1, 1), (14, 1), (15, 1), (39, 1), (40, 10), (65, 10)]:
        block(amount)
    power = 15
    block(2, 0x20)
    power = 50
    block(2, initial=248)
    block(-10, source=65535)
    assert kenshin.wear(g, -10) == -10
    special = 1
    block(5)
    power = 14
    block(0)
    block(1, 0x20)
    assert change(0, 4)
    tick(g)
    special = 0
    recoil.clear()
    block(10)
    assert not recoil
    print("GU block: regular/Guard Up/GP/timed, cap, other source and attack costs passed")

    dest = setup(sdk, True)
    units = particles(g, a)
    remote = particles(dest, dest.remote)
    take = peer_fx.capture(g)
    block(0, initial=g.get(a + 10104))
    assert [g.get(u + 68) for u in units] == list(range(6))
    assert all(struct.unpack("<3f", g.cpu.mem_read(u + 304, 12)) == (30., 28., 230.) for u in units)
    tick(g)
    pkt = take(1)
    ptr = dest.alloc(24)
    before = dest.get(dest.remote + 10100)
    for _ in range(2):
        dest.cpu.mem_write(ptr, pkt)
        dest.run(0x203C68, 0, ptr, 1)
    assert [dest.get(u + 68) for u in remote] == list(range(6))
    assert dest.get(dest.remote + 10100) == before
    print("GU family 21: model 64/65, joint 12, full sharpness, duplicate F51D and peer isolation passed")


if __name__ == "__main__":
    sdk, vita, dat = map(Path, sys.argv[1:])
    source(vita, dat)
    g = setup(sdk)
    charge(g)
    blocks(g, sdk)
    cold = start(sdk, missing=0x11681DC)
    write(cold, cold.eq + 1236, "B", 0)
    _, set_rank, rank = api(cold)
    assert set_rank(0, 4) and rank(0) == 0
    assert set_rank(0, 3) and rank(0) == 3
    print("Missing charge hook: full rank suspended, lower ranks retained")
