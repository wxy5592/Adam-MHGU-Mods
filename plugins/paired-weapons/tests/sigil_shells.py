"""Vita 84/1 and 84/2, PC shell profiles and the GU wbc.arc projectile dispatchers."""
import argparse
import math
from pathlib import Path
import struct
import sys
import zlib

from unicorn import arm_const as arm

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT.parents[1] / "tools")]
from verify_menu import start, BASE, PLUGIN, active_sites
from verify_skills import symbols
from verify_style import hunters, select_character, quest_entries
from verify_assets import Machine, MEM
from mhfz_dat import load_dat
from damage_target import damage_target
import reflect_fx


def source(vita, dat):
    b = load_dat(dat)

    def word(off):
        return struct.unpack_from("<I", b, off)[0]

    # PC adds a directory entry before Vita's +2668. Verify the stock
    # scatter and pierce rows before following the variant selectors.
    d = word(0xA70)
    rows = word(d)
    assert (d, rows) == (0xC3F240, 0xC3F900)
    m = Machine(vita, True)
    h, work, owner, bank, table, slot = (MEM + n * 0x10000 for n in range(1, 7))
    m.put(h + 28, work)
    m.put(h + 172, owner)
    m.put(0x82BB48C0, bank)
    m.trap(0x8192D78E, lambda *_: 0)  # neutral affinity
    m.c.mem_write(work + 24, struct.pack("<ff", 1., 1.))
    assert m.call(0x81145C5A, owner, 5) == 5 and m.call(0x81145C5A, owner, 9) == 9
    for i in range(3):
        variant = m.call(0x81145C5A, owner, 6 + i)
        assert variant == 49 + i
        stock = rows + (6 + i) * 36
        assert b[stock] == 4 and b[stock+34:stock+36] == bytes([9, i + 3])
        shot = rows + variant * 36
        row = struct.unpack_from("<4Bhh6f4B", b, shot)
        assert row[:6] == (0, 255, 0, 1, 18 + i, 0)
        assert row[-4:] == (12, 0, 8, (2, 3, 5)[i])
        assert all(math.isclose(x, y, abs_tol=1e-6) for x, y in zip(
            row[6:12], (115., -10., 0.8, 0.25, 0.0035, 5.)))
        for p, times in ((8, (0, 4, 4)), (20, (0, 3, 4))):
            curve = word(word(d + p) + 4 * row[4])
            assert struct.unpack_from("<6h", b, curve) == (*times, 7, 15 + 2*i, -1)
        for weapon in (1, 5):
            m.c.mem_write(owner + 3, bytes([weapon]))
            for ammo, base, ko in ((6 + i, 5, 0), (variant, (10, 9, 7)[i], 8)):
                for skills in (0, 4, 256, 260):
                    m.c.mem_write(h + 104, bytes(m.c.mem_read(0x8270E96C + (ammo + 1) * 40, 40)))
                    m.c.mem_write(h + 4, struct.pack("<HH", 6, ammo))
                    m.put(work + 72, skills)
                    m.call(0x81DC5FAE, h)
                    expected = base
                    if ammo < 9 and skills & 4:
                        expected = int(base * 1.3)
                    if ammo == variant and skills & 256:
                        expected = int(base * 1.1)
                    assert m.c.mem_read(h + 108, 2) == struct.pack("<H", expected), (ammo, skills)
                    assert m.c.mem_read(h + 137, 1)[0] == ko
    print("84/2: Vita 6..8 to 49..51, both weapons, E056/E434, KO, PC trajectory and limits passed")
    params = word(0x72C)
    record = params + 140 * 32
    assert struct.unpack_from("<4f4i", b, record) == (0., 2300., 40., 0., 1600, 1600, 1600, 0)
    m.put(bank + 1836, table)
    m.put(bank + 16, table + 8192)
    m.c.mem_write(table + 8192 + 658, struct.pack("<H", 141))
    m.c.mem_write(table + 140 * 32, b[record:record+32])
    m.trap(0x81818BF8, lambda *_: slot)
    assert struct.unpack_from("<6h", b, word(d + 28)) == (33, 3, 33, 4, 33, 5)
    for i in range(3):
        normal = rows + (12 + i) * 36
        variant = rows + (46 + i) * 36
        assert b[normal:normal+34] == b[variant:variant+34]
        assert b[normal+34:normal+36] == bytes([7, i])
        assert b[variant+34:variant+36] == bytes([12+i, 55])
    for ammo in range(11, 16):
        for roll in (0, 1, 99, 100, 101, 65535):
            for flags in (0, 8, 16, 24):
                m.put(slot + 1668, flags)
                m.put(owner + 1096, roll)
                proc = 12 <= ammo <= 14 and roll % 100 == 0 and flags != 24
                assert m.call(0x817C4378, owner, ammo) == (ammo + 34 if proc else ammo)
                assert m.c.mem_read(slot + 1668, 4) == struct.pack("<I", flags | (8 if proc else 0))
    # 81DC9D06 sets bit 16 only after attachment to a valid body part.
    m.put(bank + 2668, table + 9000)
    m.put(table + 9000, table + 10000)
    m.c.mem_write(table + 10000, b[rows:rows + 36*52])
    for attach in (False, True):
        m.put(slot + 1668, 0)
        m.put(owner + 1096, 100)
        assert m.call(0x817C4378, owner, 14) == 48
        if attach:
            m.call(0x818179AE, owner, 16, 1)
        m.c.mem_write(h + 4, struct.pack("<HH", 6, 48))
        m.call(0x81DCAC2C, h)
        assert m.call(0x8181786A, owner, 24) == 24 * attach
        assert m.call(0x817C4378, owner, 14) == (14 if attach else 48)
    # 817C440C applies the big blast to family 9 IDs 120..122 only.
    m.put(h, 1)
    for ammo in (120, 121, 122):
        raw = m.c.mem_read(0x82713EB8 + 40 * (ammo + 1), 40)
        assert struct.unpack_from("<9H", raw) == (0, 40, 0, 3, 0, 148, 57344, 2354, 63)
        assert raw[20:28] == bytes(8)
    assert m.c.mem_read(0x82C77E64 + 63 * 4, 4) == struct.pack("<I", 0x82713D78)
    assert struct.unpack("<4f", m.c.mem_read(0x82713D78 + 4, 16)) == (0., 0., 1., 0.)
    for family in (6, 9):
        for ammo in range(119, 124):
            m.c.mem_write(h + 4, struct.pack("<HH", family, ammo))
            m.c.mem_write(h + 106, struct.pack("<HH", 1, 2))
            m.put(h + 236, 0)
            m.call(0x817C440C, h)
            active = family == 9 and 120 <= ammo <= 122
            assert m.c.mem_read(h + 106, 4) == struct.pack("<HH", *((40, 1600) if active else (1, 2)))
            assert m.c.mem_read(h + 236, 4) == struct.pack("<f", 2300. if active else 0.)
    events = []
    m.put(0x823D43DC, 0x823D43E0)
    m.trap(0x81EC8454, lambda *_: 1)
    m.trap(0x8170469E, lambda *_: m.c.reg_write(arm.UC_ARM_REG_S0, 0))
    m.trap(0x81F497FC, lambda bank, fx, pos, _: events.append(
        (bank, fx, struct.unpack("<3f", m.c.mem_read(pos, 12)))))
    m.trap(0x818DD204, lambda who, index, *_: events.append((who, index)))
    for y in (0., 1000., 1001.):
        events.clear()
        m.c.mem_write(h + 56, struct.pack("<3f", 2., y, 5.))
        m.call(0x817C4492, h)
        expected = [(3004, 6 if y > 1000 else 4, (2., y, 5.))]
        if y <= 1000:
            expected.append((3004, 5, (2., 0., 5.)))
        assert events == [*expected, (5, 44)], events
    print("84/1: Vita roll, flags, PC fallback, 120..122, ground/air FX and sound passed")


def replay(args, reverse=False):
    g = start(args, combo=bool(args.skills), reverse=reverse)
    select_character(g, 0)
    actor, eq, peer = hunters(g)
    g.put(actor, 0x174D838)
    g.put(peer, 0x174D838)
    g.put(actor + 12, 1)
    g.put(peer + 12, 1)
    g.put(g.get(0x1885B58) + 32, peer)
    sym = dict(symbols(ROOT / "target/armv7a-none-eabi/release/libpaired_weapons.so", BASE))
    assert {0x470E70, 0x178684, 0x4A30DC, 0x4A3164} <= active_sites(g) <= set(g.hooks)

    def write(a, f, *values):
        g.cpu.mem_write(a, struct.pack("<" + f, *values))

    def toggle(i, on):
        assert g.run(sym["flavor_set"], i, int(on))

    shell, setup, vt, resource, raw, rows = (g.alloc(n) for n in (5900, 48, 128, 128, 48, 90*4))
    hit = shell + 5032
    g.put(shell, 0x1760820)
    g.put(shell + 4972, setup)
    g.put(shell + 4996, resource)
    g.put(resource, vt)
    g.put(raw + 16, rows)
    write(setup, "4I", 0x1760998, 42, 6, actor)
    g.put(hit + 12, shell)
    write(hit + 16, "B", 2)
    g.put(hit + 48, 0x200001)
    write(hit + 109, "B", 1)
    g.put(hit + 112, actor)
    shots = {n.decode().split("\\")[-1]: zlib.decompress(blob)
             for n, _, blob in quest_entries("wbc.arc") if b"pl_w04_000" in n}
    hdp = shots["pl_w04_000_hitdata"]
    assert hdp[:4] == b"HDS\0"
    profiles = {}
    for i in (3, 6, 7, 8, 12, 13, 14, 80):
        data = shots[f"pl_w04_000_sh{i:03}"]
        profile = struct.unpack_from("<14i7f", data, 20)
        node, obj = g.alloc(32), g.alloc(16)
        g.put(rows + 4 * i, node)
        g.put(node + 20, obj)
        g.put(obj, vt)
        profiles[obj] = profile

    def parameter(obj, index, *_):
        value = profiles[obj][index+14]
        g.cpu.reg_write(arm.UC_ARM_REG_S0, struct.unpack("<I", struct.pack("<f", value))[0])

    for offset, fn in ((64, lambda *_: raw), (68, lambda obj, key, *_: profiles[obj][key] & 0xFFFFFFFF),
                       (76, parameter)):
        p = g.alloc(4)
        g.put(vt + offset, p)
        g.stub(p, fn)
    parent, zone, target, part, physical, factor = (g.alloc(n) for n in (256, 16, 48000, 128, 4, 4))
    g.stub(g.get(0x1760820 + 304), lambda *_: parent)
    g.stub(g.get(0x174D838 + 740), lambda *_: 0)
    g.stub(0xBAB60, lambda *_: zone)
    g.stub(0xBAD1C, lambda *_: 0)
    g.stub(0x27BCD0, lambda *_: 0)
    stops = []
    g.stub(0x4A24B8, lambda *_: stops.append(1))
    write(zone, "3B", 20, 75, 40)
    units = []
    reflect_fx.NX = (PLUGIN.parents[4] / "Adam-2-武器纹章/romfs/nativeNX")
    pel = reflect_fx.load_pel(g, "frontier_scatter", 2)
    g.put(pel + 80, 1)
    cluster = reflect_fx.load_pel(g, "frontier_cluster", 338)
    g.put(cluster + 80, 1)
    banks = {4: g.alloc(160), 6: g.alloc(160)}
    paths = {r"effect\frontier_scatter\particles": pel, r"effect\frontier_cluster\particles": cluster}
    for w, key in ((4, "blast1"), (6, "blast5")):
        paths["sound\\se\\pl\\frontier_cluster\\" + key] = banks[w]
        g.put(banks[w] + 80, 1)
        data = (reflect_fx.NX / f"sound/se/pl/frontier_cluster/{key}.srqr").read_bytes()
        assert struct.pack("<H", 4096+43) in data and struct.pack("<H", 4096+44) in data

    def load(_, kind, path, flags):
        return paths[g.string(path)]

    _, manager = reflect_fx.scene_queue(g, units, load)
    g.put(0x188A0D4, manager)
    for addr in (0x2126F48, 0x2126554):
        g.put(addr, g.alloc(16))
    for who in (actor, peer):
        write(who + 4180, "B", 7)

    def check(i, active):
        g.put(setup + 8, i)
        stock = struct.unpack_from("<14i7f", shots[f"pl_w04_000_sh{i:03}"], 20)
        power, = struct.unpack_from("<H", hdp, 20 + 56*i)
        actual = [g.run(0x4A30DC, shell, key, 0xFFFFFFFF) for key in range(14)]
        expected = [k & 0xFFFFFFFF for k in stock[:14]]
        if active:
            expected[0] = 0
            expected[4:12] = [8, (2, 3, 5)[i-6], 0, 14, 16+4*(i-6), *([0xFFFFFFFF]*3)]
        assert actual == expected, (i, actual, expected)
        assert g.run(0x4A30DC, shell, 4, 3) == 8
        for key in range(7):
            g.run(0x4A3164, shell, key, 0xFFFFFFFF)
            result, = struct.unpack("<f", struct.pack("<I", g.cpu.reg_read(arm.UC_ARM_REG_S0)))
            expected = (57.5, -5., 0.2, 0.0625, 0.00175, 2.5, 0.)[key] if active else stock[14+key]
            assert math.isclose(result, expected, abs_tol=1e-6), (i, key, result, expected)
        if i not in (6, 7, 8):
            return
        stops.clear()
        write(shell + 5592, "B", 0)
        before = len(units)
        count = (2, 3, 5)[i-6] if active else 1
        for serial in range(count):
            write(hit + 56, "H", power)
            write(hit + 86, "B", 0)
            g.put(shell + 5608, 4)
            write(shell + 5540, "ff", 1., 1.)
            g.run(0x470E70, shell)
            assert g.get(shell + 5608) == 4
            assert g.half(hit + 56) == ((10, 9, 7)[i-6] if active else 6)
            assert g.cpu.mem_read(hit + 86, 1)[0] == (8 if active else 0)
            assert len(units) == before + 2 * active
            assert all(g.get(u + 320) == parent and g.half(u + 194) == 0xFFFF for u in units[before:])
            g.run(0x178660, 0, hit, target, part, actor, physical, factor)
            mult, = struct.unpack("<f", g.cpu.mem_read(physical, 4))
            assert abs(mult - (0.75 if active else 0.40)) < 1e-6, mult
            assert g.cpu.mem_read(zone, 3) == bytes([20, 75, 40])
            if active:
                # The rearm timer counts down to zero before each new contact.
                g.put(shell + 5588, 0)
                g.run(0x46CFFC, shell)
                assert g.cpu.mem_read(shell + 5592, 1)[0] == serial + 1
                assert len(stops) == serial + 1
                assert g.get(shell + 5588) == (0x40800000 if serial + 1 < count else 0)

    for weapon, bit in ((6, 531), (4, 534)):
        write(eq + 1236, "B", weapon)
        for value in (0, 1, 0):
            toggle(bit, value)
            for i in (3, 6, 7, 8, 12, 13, 14, 80):
                check(i, bool(value and i in (6, 7, 8)))
            if value:
                for field, wrong, good in ((4, 48, 42), (12, peer, actor), (16, shell, 0)):
                    g.put(setup + field, wrong)
                    check(6, False)
                    g.put(setup + field, good)
    print("GU 84/2: wbc.arc, 4A30DC/4A3164, 46CFFC, 470E70, 178660 and 3017:0 passed", reverse)
    # Retain the real GU 46CFFC/46D810 and its 471BD0/4705A0 bone tracking.
    for addr in (0xBAB60, 0x4A24B8):
        g.cpu.hook_del(g.traps.pop(addr))
    t, status, t_vt, part, collision, credit = damage_target(g, g.get(actor))
    g.put(g.run(g.get(g.get(actor) + 20)) + 16, 0x1886BB8)
    g.put(actor + 5078, 100)
    g.put(actor + 240, g.alloc(128))
    g.put(actor + 1188, 1)
    write(eq + 800, "h", 100)
    write(actor + 28, "f", 2.)
    write(t + 4180, "B", 7)
    write(shell + 4180, "B", 7)
    write(status + 437, "B", 6)
    write(part, "H", 12)
    hts = shots['pl_w04_000_hitsize']
    obj, methods, data = g.alloc(112), g.alloc(72), g.alloc(len(hts))
    g.put(hit + 132, obj)
    g.put(obj, methods)
    g.put(obj + 80, 1)
    g.put(obj + 100, data)
    g.cpu.mem_write(data, hts)
    g.put(methods + 64, 0x16A4D8)
    g.put(methods + 68, 0x16A4E4)

    g.put(0x1851FE0, g.alloc(512))
    g.put(0x21270E0, g.alloc(256))
    g.put(0x1896F5C, g.alloc(128))
    write(0x281F08, "II", 0xECBD8B04, 0xE8BD88F0)
    bone, mat = g.alloc(4), g.alloc(64)
    g.put(t_vt + 208, bone)
    g.stub(bone, lambda _first, joint, *_: mat if joint == 12 else 0)
    g.stub(0x7FF44, lambda *_: 0)
    g.stub(0x5CEB4, lambda _first, n, *_: t if n == 6 else 0)
    g.stub(0x18192C, lambda *_: write(g.get(g.cpu.reg_read(arm.UC_ARM_REG_SP)+4), "f", 0.) or 1)
    g.stub(0x13EFDC4, lambda *_: 0)
    g.stub(0x16B920, lambda *_: 77)
    for pc in (0x7AF3A0, 0x7AF37C):
        g.stub(pc, lambda size, *_: g.alloc(size))
    assert g.run(0x16A1D8, obj) == 1
    allocation, methods, new = g.alloc(16), g.alloc(48), g.alloc(4)
    g.put(allocation, methods)
    g.put(methods + 32, new)
    g.stub(new, lambda _first, n, *_: g.alloc(n))
    g.stub(0x7AA47C, lambda *_: allocation)
    children, sounds = [], []
    g.stub(0x48C4F0, lambda _first, p, *_: children.append((g.get(p + 8), g.get(p + 16), g.get(p + 24))))
    g.stub(0xB68280, lambda bank, cue, *_: int(bank in banks.values() and cue in (4139, 4140)))
    g.stub(0x4EEAA4, lambda _first, group, bank, cue: sounds.append((group, bank, cue)) or 1)

    for fn in (0x13EFD7C, 0x2F2BA0, 0x2F0998, 0x17FC78, g.get(g.get(actor)+624)):
        g.stub(fn, lambda *_:0)
    g.put(peer + 5060, eq)
    def impact(i, seed, expected, cat=1):
        children.clear()
        write(mat, "16f", 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 10., 0., 0., 1.)
        write(shell + 4, "I", 0)
        write(shell + 5064, "3f", 15., 20., 30.)
        write(shell + 5204, "IIB", part, t, cat)
        write(setup + 28, "H", seed)
        g.put(setup + 8, i)
        g.run(0x46CFFC, shell)
        assert children == [(39, shell, j) for j in range(expected)], children
        if not expected:
            assert g.get(shell + 4) == 1 << 16
            assert g.half(shell + 5550) == 12 and g.half(shell + 5552) == 6

    def frame():
        g.put(collision + 8224, 0)
        g.run(0x281EF8, actor)
        return g.get(collision + 8224)

    for w, bit in ((6, 530), (4, 533)):
        write(eq + 1236, "B", w)
        for i in (12, 13, 14):
            impact(i, 100, i-9)
        toggle(bit, True)
        impact(12, 99, 3)
        impact(13, 0, 4, 0)
        impact(14, 101, 5)
        g.put(setup + 12, peer)
        impact(12, 0, 3)
        g.put(setup + 12, actor)
        units.clear()
        sounds.clear()
        impact(12, 100, 0)
        assert sounds == [(7, banks[w], 4139)], sounds
        assert len(units) == 27 and all(g.get(u+320) == parent for u in units)
        height = 1000. if w == 6 else 1001.
        write(mat + 48, "3f", 40., height-20., 2.)
        write(shell + 4984, "f", 109.)
        g.run(0x46D810, shell)
        center = (45., height, 32.)
        assert struct.unpack("<3f", g.cpu.mem_read(shell+64, 12)) == center
        assert not g.get(collision + 8224)
        write(shell + 4984, "f", 110.)
        g.run(0x46D810, shell)
        child = g.get(collision + 8224)
        assert child and g.get(child+12) == actor and g.get(child+48) == 0x02000440
        # 46F42C uses the second hit039 row as the GU explosion reaction.
        row, = struct.unpack_from("<I", shots["pl_w04_000_hit039"], 24)
        assert row == 45
        hds = hdp[16+56*row:72+56*row]
        for offset, source_offset, n in ((54, 8, 2), (58, 6, 1), (60, 11, 1), (64, 12, 4), (82, 26, 2)):
            assert g.cpu.mem_read(child+offset, n) == hds[source_offset:source_offset+n]
        for victim in (actor, peer, t):
            assert g.run(0x169350, child, victim) == 0 and g.run(0x169878, child, victim) == 1
        for victim in (actor, peer):
            write(victim+12828,'h',0)
            g.run(0x175FF4, collision, child, victim, mat, mat, mat)
            assert g.cpu.mem_read(victim + 12820, 4) == bytes([16, 0, 2, 30])
            assert g.half(victim + 12828) == 0
        assert g.half(child+56) == 1600 and g.half(child+80) == 0
        assert sounds[-1] == (7, banks[w], 4140)
        assert len(units) == 27 + 24 + 8 * (w == 6), len(units)
        g.put(collision + 10288, 0)
        assert g.run(0x1696FC, child) == 1
        assert struct.unpack("<B3x4f", g.cpu.mem_read(collision + 0x2030, 20)) == (1, 2300., *center)
        write(collision + 28, "B3x4f", 1, 2., *center)
        credit.clear()
        g.put(status + 880, 5000)
        g.run(0x16c0c0, collision, child, t)
        assert credit == [(0, 0, 1600)], credit
        g.run(0x97DDC, t)
        assert g.get(status + 880) == 3400
        g.run(0x9D67C, t)
        for tick in range(39):
            before = len(units)
            assert frame() == child
            assert len(units) - before <= 24
        assert len(units) == 27 + (149 if w == 6 else 162)
        assert not frame() and not g.get(child + 132)
        impact(14, 0, 5)
        for cancel in ("toggle", "area", "identity"):
            g.run(sym["pair_leave"], actor)
            impact(13, 0, 0)
            before = len(units)
            if cancel == "toggle":
                toggle(bit, False)
            elif cancel == "area":
                write(actor + 4180, "B", 8)
            else:
                g.put(t + 5160, g.alloc(512))
            assert not frame()
            write(shell + 4984, "f", 110.)
            g.run(0x46D810, shell)
            assert len(units) == before and not g.get(collision + 8224)
            assert g.cpu.mem_read(shell+4, 1)[0] == 5
            g.put(t + 5160, status)
            write(actor + 4180, "B", 7)
            toggle(bit, True)
            impact(13, 100, 4)
        toggle(bit, False)
        g.run(sym["pair_leave"], actor)
    print("GU 84/1: fallback children, RNG, attachment, 110/80 frames, ground/air bursts, 1600 HP, owner/peer reaction without HP, cancellation passed", reverse)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("vita", type=Path)
    parser.add_argument("dat", type=Path)
    parser.add_argument("--skills", type=Path)
    parser.add_argument("--plugin", type=Path, default=ROOT / "paired_weapons.nro")
    args = parser.parse_args()
    source(args.vita, args.dat)
    replay(args)
    if args.skills:
        replay(args, True)
