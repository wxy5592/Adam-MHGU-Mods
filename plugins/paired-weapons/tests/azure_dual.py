"""Replay 74/228 against PC/Vita and GU w11, then optionally load the matching 07 NRO."""
import argparse
import math
from pathlib import Path
import struct
import sys
import zlib

from unicorn import UC_HOOK_CODE

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from unittest.mock import patch
from azure_sdk import selected_styles, use_sdk
from verify_menu import BASE, SITES, active_sites
sys.path.insert(0, str(ROOT.parent / "dual-blades-extreme/tests"))
from verify_polish import Machine, network_scene, style, symbols
from azure_source import verify, load_dat


def source(vita, dat):
    # Includes 74/5, real three-slot row 13514, all 8 original reach codes,
    # nonmatching distractors, saturation and the once-only -25 at 816D81D4.
    verify(vita, dat)
    data = load_dat(dat)
    directory, = struct.unpack_from("<I", data, 0xD8)
    for shape, joints in ((9, [14]), (10, [18]), (11, [14, 18]), (34, [14]), (35, [18])):
        for reach, start, end in ((0, 30, 80), (3, 30, 140), (4, 180, 200)):
            pos, = struct.unpack_from("<I", data, directory + 32 * shape + 4 * reach)
            if shape >= 34:
                end = 120 if reach == 0 else 210
            for joint in joints:
                assert struct.unpack_from("<HHII7f", data, pos) == (
                    joint, 1, 0, 0, 49, 0, 0, start, 0, 0, end)
                pos += 40
            assert data[pos:pos+2] == b"\xff\xff"
    m = Machine(vita, True)
    table, = struct.unpack("<I", m.c.mem_read(0x82C7D008 + 6 * 4, 4))
    assert list(struct.iter_unpack("<HH", m.c.mem_read(table, 20))) == [
        (3013, 26), (3013, 25), (0, 0), (3013, 27), (3013, 28)]
    print("74/5: PC both blades, extended moves, gap and Vita 3013:27/28 passed")


def install_pair(g, sym, actor, eq):
    def item(slot, catalogue, raw):
        return struct.pack("<4IiiI7H2x4I", 11, slot, 0, catalogue, raw, 0, 7,
                           40, 80, 120, 240, 300, 400, 450, 0, 0, 0, 0)
    rows = [item(0, 3, 120), item(1, 5, 240)]
    lookup, primary, save = g.alloc(4), g.alloc(64), g.alloc(90000)
    g.cpu.mem_write(primary, rows[0])
    g.stub(lookup, lambda i, out, *_: g.cpu.mem_write(out, rows[i]) or 1)
    g.put(0x1856FE8, save)
    g.put(0x1856B18, g.alloc(256))
    category = next(i for i in range(7, 22) if g.run(0xDAEA4, i) == 11)
    for i, code in enumerate((3, 5)):
        g.put(save + 32 + 44*i, category | (code << 16))
    g.put(eq + 800, 120)
    g.put(actor + 10100, 300)
    g.put(actor + 10104, 300)
    g.put(actor + 5104, 4)
    weapon, vt = g.alloc(256), g.alloc(256)
    g.put(weapon, vt)
    for off, value in ((48, 7), (216, weapon), (132, 4)):
        fn = g.alloc(4)
        g.put(vt + off, fn)
        g.stub(fn, lambda *_, value=value: value)
    def calc(stats, *_):
        g.cpu.mem_write(stats + 826, bytes(g.cpu.mem_read(stats + 332, 4)) + bytes(8))
    for pc, fn in ((0xE100C, lambda *_: 0), (0x26FE08, lambda *_: 0),
                   (0x13F03C, lambda *_: weapon), (0xE23C8, calc),
                   (0xE2DB4, lambda *_: 0), (0xE3FF8, lambda *_: 0)):
        g.stub(pc, fn)
    def select(key):
        def press(k, slot=0):
            return g.run(sym["paired_menu"], 42, primary, k, slot, lookup)
        assert [press(k) for k in (0, key, 0x2000)] == [1, 1, 3]
        assert press(0x2000, 1) == 0
        g.run(sym["paired_start"], actor, 11)
    return select


def run(live):
    with patch("verify_gs_db_multiplayer.character_save", selected_styles):
        g, _, _, _, _, packet, actor, peer, _, sender, target = network_scene(
            11, "dual-blades-extreme", 0x174F2B4)
    monster, status, collision, _ = target
    eq = g.get(actor + 5060)
    stock = g.get(actor + 12700)
    g.cpu.mem_write(eq + 1236, b"\x0b")
    # The stock HDP is independent of the style's event program.
    hdp = next(zlib.decompress(b) for _, k, b in style.quest_entries("w11.arc") if k == 0x4E2EF008)
    assert len(hdp) == 16 + 152 * 56
    shapes = [hdp[48 + i * 56] for i in range(152)]
    assert [shapes[i] for i in (1, 2, 62, 61)] == [0, 1, 3, 4]
    assert set(shapes) == set(range(12)) - {2}
    g.cpu.hook_del(g.traps.pop(0x2B76CC))

    def put(a, fmt, *args):
        g.cpu.mem_write(a, struct.pack("<" + fmt, *args))

    def get(a, fmt):
        return struct.unpack("<" + fmt, g.cpu.mem_read(a, struct.calcsize("<" + fmt)))

    def toggle(bit, on):
        assert g.run(sym["flavor_set"], bit, int(on)) == 1

    # Two separate, rotated wrists. GU C1628 uses 160-byte joints and a +16 matrix.
    mat, mapping = g.alloc(512), g.alloc(256)
    for owner in (actor, peer):
        g.put(owner + 1172, mat)
        g.put(owner + 1176, mapping)
        put(owner + 4180, "B", 0)  # network_scene displays area zero.
    put(mapping + 8, "B", 1)
    put(mapping + 12, "B", 2)
    put(mat + 176, "16f", 0, 0, -1, 0, 0, 1, 0, 0, 1, 0, 0, 0, 10, 20, 100, 1)
    put(mat + 336, "16f", 1, 0, 0, 0, 0, 0, 1, 0, 0, -1, 0, 0, 20, 40, 200, 1)
    g.put(actor + 1188, 1)
    put(actor + 9478, "4H", 16, 1, 3, 0)
    seen = []
    if live:
        g.inline_hooks |= SITES
        g.grid_hooks |= SITES | {0x2AD288, 0x16C0C0, 0x17885C}
        g.put(0x188C76C, style.MANAGER)
        style.select_character(g, 0)
        sys.path.append(str(ROOT / "tests"))
        import components
        components.prepare(g)
        ex = g.load(ROOT / "paired_weapons.nro", BASE, {"mhgu_sdk_runtime_wait_for_host": lambda *_: 0})
        for fn in ("forge_onLoad", "forge_onInit", "forge_onUpdate"):
            if fn in ex:
                g.run(ex[fn], style.MANAGER)
        sym = dict(symbols(ROOT / "target/armv7a-none-eabi/release/libpaired_weapons.so", BASE))
        assert active_sites(g) <= set(g.hooks) and not g.run(sym["azure_level"], actor)
        pc = g.originals[0x16C0C8]
        g.cpu.hook_add(UC_HOOK_CODE, lambda *_: seen.append(g.half(gear + 800)), begin=pc, end=pc)

    # GU retail 2B7240 and an actual Extreme netPlAction both feed the same HTS.
    put(sender + 9478, "H2xH", 16, 0x8000)
    g.run(0x1FED90, packet, sender, 0)
    g.put(packet + 16, g.get(packet + 16) | (8 << 16))
    g.run(0x1FF308, packet, peer)
    put(peer + 1280, "f", 0)
    g.run(0x282DA8, peer)
    assert g.half(peer + 1204) == 1401
    controls = {}

    def expand(hit, group, level, index=0):
        g.put(collision + 10288, index)
        before = bytes(g.cpu.mem_read(hit + 132, 8))
        count = g.run(0x1696FC, hit)
        assert g.get(hit + 28) == index and g.get(collision + 10288) == index + count
        assert g.cpu.mem_read(hit + 132, 8) == before
        rows = [get(collision + 0x2030 + 32 * (index + i), "B3x7f") for i in range(count)]
        if group > 4:
            # A sphere's second endpoint is undefined stack data.
            stable = [row[:5] if row[0] == 1 else row for row in rows]
            assert stable == controls.setdefault(group, stable)
            return
        hands = (0, 1) if group == 2 else (int(group in (1, 4)),)
        assert count == 2 * len(hands)
        for i, left in enumerate(hands):
            if level:
                radius = 49
                start = 30 if level == 1 else 180
                end = 210 if group >= 3 else 140 if level == 1 else 200
            else:
                radius, start, end = [(49, 30, 80), (53, 0, 40), None, (60, 30, 110), (60, 0, 70)][
                    left if group == 2 else group]

            def at(z):
                return (20, 40 - z, 200) if left else (10 + z, 20, 100)

            # GU 16DE70 may connect the tip to the previous frame. The FZ
            # selector contains only the current capsule, with no stock trail.
            tip = rows[i + len(hands)]
            assert tip[0] in (1, 2)
            for row, expected in [(rows[i], (2, radius, *at(start), *at(end))),
                                  (tip, (1 if level else tip[0], radius, *at(end)))]:
                assert all(math.isclose(x, y, abs_tol=0.0001) for x, y in zip(row, expected)), (
                    level, group, row, expected)
        return rows[0][2:5]

    def resolve(hit, center, level, raw=100):
        nonlocal gear
        gear = g.get(g.get(hit + 12) + 5060)
        previous = g.half(gear + 800)
        put(collision + 28, "B3x4f", 1, 2, *center)
        seen.clear()
        before = g.half(status + 1160)
        g.run(0x16C0C0, collision, hit, monster)
        if live:
            assert seen == [max(1, raw - 25) if level else raw], (level, raw, seen)
        assert g.half(gear + 800) == previous
        return g.half(status + 1160) - before

    gear = eq
    for level in ((0, 1, 2, 3, 0) if live else (0,)):
        if live:
            toggle(523 + level if level else 526, bool(level))
            assert g.run(sym["azure_level"], actor) == level
        for row, hand in ((1, 0), (2, 1), (62, 0), (61, 1)):
            g.run(0x2B7240, actor, hand, row, 0)
            hit = actor + 12320 + 184 * hand
            group = shapes[row]
            assert g.get(hit + 132) == stock and g.get(hit + 136) == group
            assert g.get(hit + 12) == actor and g.half(hit + 56) == hdp[20 + row * 56]
            expand(hit, group, level, 62)
            center = expand(hit, group, level)
            assert resolve(hit, center, level) > 0
        for group in (2, *range(5, 12)):
            g.put(hit + 136, group)
            expand(hit, group, level)
        for i in (0, 1):
            h = peer + 12320 + i * 184
            assert g.get(h + 12) == peer and g.get(h + 136) == i and g.half(h + 56) == (10, 13)[i]
            center = expand(h, i, 0)
            assert resolve(h, center, 0) > 0
    print("GU 2B7240, 1FF308 Extreme, 1696FC both wrists/tips and 16C0C0 passed", "07" if live else "baseline")
    if not live:
        return

    process = g.alloc(48)
    g.put(process + 36, 1)
    g.put(0x1897F78, g.alloc(17600))
    g.stub(0x9FBA6C, lambda *_: 0)
    g.stub(g.originals[0x9FC3D8], lambda _, __, payload, ___:
           g.cpu.mem_write(packet, bytes(g.cpu.mem_read(payload, 48))) or 1)
    toggle(3, True)
    toggle(15, True)
    for level in (1, 2, 3, 0):
        toggle(523 + level if level else 526, bool(level))
        g.run(0x200438, process, actor)
        bits = g.get(packet + 44)
        assert bits >> 28 == 7 and (bits >> 25) & 3 == level, hex(bits)
        for flags in (bits, level << 25 | 0xA0):
            g.put(packet + 44, flags)
            g.run(0x1FFFF4, packet, peer)
            assert g.run(sym["azure_level"], peer) == level
            put(peer + 4180, "B", 1)
            assert not g.run(sym["azure_level"], peer)
            put(peer + 4180, "B", 0)
            for i in (0, 1):
                hit = peer + 12320 + 184 * i
                center = expand(hit, i, level)
                assert resolve(hit, center, level) > 0
    print("07: GU native and SDK w11 packets, both weapon bits and remote contacts passed")
    toggle(3, False)
    toggle(15, False)
    choose = install_pair(g, sym, actor, eq)
    for key, raws in ((0x40, (240, 120)), (0x10, (120, 240))):
        choose(key)
        for level in (0, 1, 2, 3):
            toggle(523 + level if level else 526, bool(level))
            for group, raw in enumerate((*raws, 180)):
                hand = int(group == 1)
                hit = actor + 12320 + 184 * hand
                g.run(0x2B7240, actor, hand, group + 1, 0)
                if group == 2:  # Stock combined group, unused by the 152 retail HDP rows.
                    g.put(hit + 136, 2)
                center = expand(hit, group, level)
                damage = resolve(hit, center, level, raw)
                assert damage == (raw - (25 if level else 0)) * g.half(hit + 56) // 100, (
                    key, level, group, raw, damage)
                assert g.half(eq + 800) == 120
        # Immediate release. Re-enabling DB pairing alone cannot revive the offhand.
        toggle(0, False)
        for state in (False, True):
            toggle(0, state)
            for i in (0, 1):
                g.run(0x2B7240, actor, i, i + 1, 0)
                hit = actor + 12320 + 184 * i
                resolve(hit, expand(hit, i, 3), 3, 120)
    print("07: swap, single and simultaneous -25, restore and pairing reset passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("vita", type=Path)
    parser.add_argument("dat", type=Path)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    use_sdk(style, args.sdk)
    source(args.vita, args.dat)
    run(args.live)
