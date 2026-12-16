"""Compare the Vita GS feature and PC table to GU draw, counter and pulse hits."""
import itertools
import struct
import sys
from pathlib import Path
from unicorn import UC_HOOK_CODE

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import verify_style
from verify_assets import Machine, MEM, arm
sys.path.insert(0, str(ROOT.parent / "sword-shield-extreme/tests"))
from verify_flavor import load_flavor, track_flashes
sys.path.insert(0, str(ROOT.parents[1] / "tools"))
from mhfz_dat import load_dat


def source(path, dat):
    data = load_dat(dat)
    offset, = struct.unpack_from("<I", data, 0xA1C)
    assert offset == 0xC7A080 and struct.unpack_from("<4H", data, offset) == (7000, 7000, 30, 30)
    m = Machine(path, True)
    actor, bank, table, extension = [MEM + i * 0x10000 for i in range(1, 5)]
    day_table, = struct.unpack("<I", m.c.mem_read(0x82C371E4, 4))
    assert day_table == 0x825916BC and struct.unpack("<I", m.c.mem_read(day_table, 4)) == (3,)
    m.put(0x82BB48C0, bank)
    m.put(bank + 0xA18, table)
    m.c.mem_write(table, data[offset:offset+8])
    m.c.mem_write(actor, b"\x01")
    m.c.mem_write(actor + 18, b"\x01")
    m.trap(0x81869E3A, lambda *_: day_table if day else 0)
    m.trap(0x81818BF8, lambda *_: extension)
    m.trap(0x8114690C, lambda *_: 0)
    m.trap(0x8122A608, lambda *_: 0)
    m.trap(0x8192D78E, lambda *_: affinity)
    for day in (0, 1):
        for state, bits, eligible in ((0, 0x440, False), (38, 0x400, True),
                                      (68, 0x440, True), (69, 0x440, True), (59, 0x40, True)):
            m.put(extension + 1668, bits)
            m.c.mem_write(actor + 20, bytes([state, 1]))
            enabled = eligible and day
            assert m.call(0x818178D6, actor) == enabled
            assert m.call(0x818DA804, 130, actor) == (130 if enabled else 100)
            for affinity, bonus in ((75, 0), (100, 0), (101, 7), (119, 30), (125, 35), (200, 70)):
                actual = m.call(0x811472B8, actor, 200)
                assert actual == 200 + bonus * enabled, (state, affinity, actual)
    print("Vita day trigger, overflow cap, PC square-root parameters and non-day fallback passed")


def check(g, actor, neutral, tick, skills):
    toggle = load_flavor(g)
    flashes = track_flashes(g)
    eq = g.get(actor + 5060)
    hit = actor + 12320

    def verify(affinity=125, power=235):
        actual = g.half(hit + 144)
        assert actual == affinity, (actual, affinity, g.half(actor + 9482), hex(g.get(hit + 48)),
                                    g.get(actor + 5060), g.half(eq + 800), g.half(eq + 802),
                                    g.get(0x188C76C), g.cpu.mem_read(eq + 1236, 1))
        g.run(0x169548, hit)
        factor, = struct.unpack("<f", struct.pack("<I", g.cpu.reg_read(arm.UC_ARM_REG_S0)))
        assert abs(factor - power / 100) < 0.0001, (factor, power, actual)
        assert g.half(eq + 800) == 200

    for active, draw, crit, base, final, attack in (
        (False, True, False, 25, 25, 200),
        (True, True, False, -25, 75, 200),
        (True, True, False, 19, 119, 230),
        (True, True, True, 0, 200, 270),
        (True, False, True, 25, 25, 200),
        (False, True, False, 25, 25, 200),
    ):
        toggle(9, active)
        g.cpu.mem_write(eq + 800, struct.pack("<hh", 200, base))
        neutral()
        if crit:
            skills.add(91)
        if draw:
            g.cpu.mem_write(actor + 10057, b"\0")
            tick(0, held=0x20, pressed=0x20, draw=True)
            end, = struct.unpack("<f", g.cpu.mem_read(actor + 1284, 4))
            tick(end)
        else:
            tick(0, held=0x100, pressed=0x100)
        skills.clear()
        verify(final, attack)
        assert g.half(eq + 802) == base & 0xffff
    toggle(9, True)
    packet = g.alloc(192)
    g.stub(g.originals[0x1FED90], lambda *_: 0)

    def check_marker(active):
        g.put(packet + 16, 0)
        g.run(g.hooks[0x1FED90], packet, actor, 0)
        assert (((g.get(packet + 16) >> 16) & 15) == 14) == active

    for active in (True, False):
        flashes.clear()
        toggle(27, active)
        toggle(28, active)
        neutral()
        tick(0, held=0x100, pressed=0x100)
        assert g.half(hit + 56) == (59 if active else 46)
        assert flashes == ([actor] if active else [])
        check_marker(active)
        verify(25, 200)
        neutral()
        tick(0, held=0x120, pressed=0x120)
        tick(54)
        assert g.half(hit + 56) == (75 if active else 58)
        assert flashes == ([actor, actor] if active else [])
        check_marker(active)
        verify(25, 200)
    def jump(terrain):
        # Keep the stock constructor, HDP, GS virtual and affinity roll.
        # The empty fixture has no skinned bones for retail shape expansion.
        serials = itertools.count(2)
        g.cpu.hook_del(g.traps.pop(0x16B920))
        g.stub(0x16B920, lambda *_: next(serials))
        expand = verify_style.HIT_EXPAND
        g.stub(g.originals[expand], lambda *_: 4)
        calls = []

        def observe(cpu, *_):
            calls.append(tuple(cpu.reg_read(r) for r in
                               (arm.UC_ARM_REG_LR, arm.UC_ARM_REG_R2, arm.UC_ARM_REG_R3)))

        handle = g.cpu.hook_add(UC_HOOK_CODE, observe, begin=0x2B7240, end=0x2B7240)
        for slot, on, skill, fallback, base, final, power in (
            (38, False, True, False, 0, 100, 200),
            (38, True, True, False, 0, 200, 270),
            (67, True, True, False, 25, 125, 235),
            (67, True, False, False, -25, 75, 200),
            (67, True, False, True, 19, 119, 230),
            (67, False, False, False, 25, 25, 200),
        ):
            toggle(9, on)
            g.cpu.mem_write(eq + 800, struct.pack("<hh", 200, base))
            neutral()
            terrain(False)
            calls.clear()
            g.cpu.mem_write(actor + 10057, bytes([int(slot == 67)]))
            g.run(verify_style.GS_CHANGE_ACTION, actor, 16, slot, 0)
            tick(0)
            assert not calls
            if skill:
                skills.update((91, 92))
            if fallback:
                terrain(True)
                g.cpu.mem_write(actor + 6, bytes(1))
                g.stub(0x280C1C, lambda *_: 0)
                g.stub(0x280E4C, lambda *_: 0)
            tick(54)
            if fallback:
                for pc in (0x280C1C, 0x280E4C):
                    g.cpu.hook_del(g.traps.pop(pc))
            skills.clear()
            assert calls == [(0x1163340 if fallback else 0x1163228, 7, 3)], calls
            assert g.half(hit + 56) == 48
            assert bool(g.cpu.mem_read(actor + 10057, 1)[0] & 8) == (slot == 38)
            snapshot = bytes(g.cpu.mem_read(hit, 184))
            for _ in range(2):
                assert g.run(expand, hit) == 4
                verify(final, power)
                current = bytes(g.cpu.mem_read(hit, 184))
                assert snapshot[:144] + snapshot[146:] == current[:144] + current[146:]
            if not fallback:
                terrain(True)
                tick(54)
            key = 0x20 if slot == 38 else 0x100
            tick(54, held=key, pressed=key)
            assert g.half(actor + 9482) == 0x8000 + (40 if slot == 38 else 0)
            assert g.run(expand, hit) == 4
            verify(base & 0xffff, 200)
        toggle(9, True)
        # The same weapon and 07 character keep the switch on, while
        # the style registry is temporarily set back to retail.
        original = g.files[verify_style.SAVE]
        g.files[verify_style.SAVE] = verify_style.character_save({})
        verify_style.select_character(g, 0)
        assert g.run(verify_style.service(g)[1], 0) == 0
        toggle(9, True)
        neutral()
        terrain(False)
        calls.clear()
        g.run(verify_style.GS_CHANGE_ACTION, actor, 16, 67, 0)
        tick(0)
        tick(54)
        assert calls == [(0x1163228, 7, 3)], calls
        assert g.run(expand, hit) == 4
        verify(25, 200)
        g.files[verify_style.SAVE] = original
        verify_style.select_character(g, 0)
        assert g.run(verify_style.service(g)[1], 0) == 10
        toggle(9, True)
        g.cpu.hook_del(handle)
        g.cpu.hook_del(g.traps.pop(g.originals[expand]))
        print("07 GS jump: both hit sites, duplicate expansion, day off, retail style and landing passed")

    return verify, jump


if __name__ == "__main__":
    verify_style.PROVIDER, vita, dat = map(Path, sys.argv[1:])
    source(vita, dat)
    elf = (ROOT.parents[1] / "mhgu/main.elf").read_bytes()
    game = verify_style.boot(elf, verify_style.character_save({0: 10}))
    verify_style.verify_great_sword(game, check)
    print("07 GS day: draws, Critical Draw stacking, counter and every radiance pulse passed")
