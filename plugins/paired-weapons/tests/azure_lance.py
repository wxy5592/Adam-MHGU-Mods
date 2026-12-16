"""GU retail HDP and HTS fixture, including w03 and w02 Azure regression probes."""
import argparse
import itertools
import math
import struct
import sys
import zlib
from pathlib import Path
from types import SimpleNamespace
from unicorn import arm_const as arm, UC_HOOK_CODE

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_menu import BASE, ROOT, MANAGER, boot, skills, start
from verify_style import hunters, select_character, quest_entries
from verify_skills import symbols
from azure_source import verify, load_dat
from damage_target import damage_target


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("vita", type=Path)
    parser.add_argument("dat", type=Path)
    parser.add_argument("--live", action="store_true", help="load the newly built 07 NRO")
    parser.set_defaults(plugin=ROOT / "paired_weapons.nro")
    return parser.parse_args()


def scene(args, weapon):
    if args.live:
        g = start(args)
        select_character(g, 0)
        setter = dict(symbols(ROOT / "target/armv7a-none-eabi/release/libpaired_weapons.so", BASE))["flavor_set"]
    else:
        g = boot(skills.ELF, None, order=())
        sdk = g.load(args.sdk, 0x9000000)
        for cb in ("forge_onLoad", "forge_onInit", "forge_onUpdate"):
            if cb in sdk:
                g.run(sdk[cb], MANAGER)
    actor, eq, _ = hunters(g)
    vt = {2: 0x174AC20, 3: 0x174B4F0, 10: 0x174E9E0}[weapon]
    g.put(g.run(g.get(vt + 20)) + 16, 0x1886BB8)
    g.put(actor, vt)
    hit = actor + 12320

    def write(addr, fmt, *values):
        g.cpu.mem_write(addr, struct.pack("<" + fmt, *values))

    for pc in (0x887648, 0x887660, 0x13EFDC4):
        if pc not in g.traps:
            g.stub(pc, lambda *_: 0)
    for pc in (0x7AF3A0, 0x7AF37C):
        g.stub(pc, lambda size, *_: g.alloc(size))
    for pc, fn in ((0x13EFDE8, math.sin), (0x13EFDF4, math.cos)):
        def trig(*_, fn=fn):
            angle, = struct.unpack("<f", struct.pack("<I", g.cpu.reg_read(arm.UC_ARM_REG_S0)))
            bits, = struct.unpack("<I", struct.pack("<f", fn(angle)))
            g.cpu.reg_write(arm.UC_ARM_REG_S0, bits)
        g.stub(pc, trig)
    serial = itertools.count(1)
    g.stub(0x16B920, lambda *_: next(serial))
    g.put(actor + 240, g.alloc(128))
    g.put(actor + 1188, 1)
    g.put(actor + 5078, 100)
    g.put(0x188CA48, g.alloc(128))
    write(actor + 9478, "4H", 16, 1, 3, 0)
    write(eq + 1236, "B", weapon)
    write(eq + 800, "h", 100)
    write(actor + 4180, "B", 7)
    g.run(0x1687A8, hit)
    resources = {kind: zlib.decompress(raw) for name, kind, raw in quest_entries(f"w{weapon:02}.arc")
                 if kind in (0x4E2EF008, 0x5653C1B0)}
    hdp, hts = resources[0x4E2EF008], resources[0x5653C1B0]
    for offset, content in ((12696, hdp), (12700, hts)):
        obj, methods, data = g.alloc(112), g.alloc(72), g.alloc(len(content))
        g.put(actor + offset, obj)
        g.put(obj, methods)
        g.put(obj + 80, 1)
        g.put(obj + 100, data)
        g.cpu.mem_write(data, content)
        if offset == 12696:
            g.put(methods + 64, 0x270D8C)
            g.put(methods + 68, 0x270D98)
            g.put(obj + 104, data + 16)
        else:
            g.put(methods + 64, 0x16A4D8)
            g.put(methods + 68, 0x16A4E4)
            assert g.run(0x16A1D8, obj) == 1
    joints, mapping = g.alloc(16 + 160 * 4), g.alloc(256)
    g.put(actor + 1172, joints)
    g.put(actor + 1176, mapping)
    wrist = joints + 176
    for joint, index in ((8, 1), (12, 2), (0, 3)):
        write(mapping + joint, "B", index)
        write(joints + 16 + 160 * index, "16f", 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)
    monster, status, _, _, collision, credit = damage_target(g, vt)

    def expand(row, scale=1.):
        group = hdp[16 + row * 56 + 32]
        g.run(0x2B7240, actor, 0, row, 0)
        assert g.get(hit + 136) == group
        write(hit + 20, "f", scale)
        g.put(collision + 10288, 0)
        count = g.run(0x1696FC, hit)
        assert count == g.get(collision + 10288) == hts[16 + 8 * group]
        return [struct.unpack("<B3x7f", g.cpu.mem_read(collision + 0x2030 + 32 * i, 32))
                for i in range(count)]

    def foreign(row, baseline):
        # Keep the same serial, but let another owner supply its HTS.
        expand(row)
        g.put(actor + 12700, 0)
        try:
            g.put(collision + 10288, 0)
            assert g.run(0x1696FC, hit) == 1
            near(struct.unpack("<B3x7f", g.cpu.mem_read(collision + 0x2030, 32)), baseline)
        finally:
            g.put(actor + 12700, obj)

    observed = []
    if args.live:
        settle = g.originals[0x16C0C8]
        g.cpu.hook_add(UC_HOOK_CODE, lambda *_: observed.append(g.half(eq + 800)), begin=settle, end=settle)

    def tier(level):
        if not args.live:
            assert level == 0
            return
        first = {2: 527, 3: 515}[weapon]
        for i in range(3):
            assert g.run(setter, first + i, i + 1 == level)

    def probe(row, center, damage, reduced):
        expand(row)
        write(collision + 28, "B3x4f", 1, 2., *center)
        observed.clear()
        credit.clear()
        g.put(status + 880, 1000)
        g.run(0x16C0C0, collision, hit, monster)
        if args.live:
            assert observed == [75 if reduced else 100], (row, center, observed)
        assert g.half(eq + 800) == 100
        assert credit == ([(0, 0, damage)] if damage else []), (row, center, credit, damage)
        if damage:
            g.run(0x97DDC, monster)
            assert g.get(status + 880) == 1000 - damage
            g.run(0x9D67C, monster)

    return SimpleNamespace(**locals())

def shape_source(args):
    verify(args.vita, args.dat)
    data = load_dat(args.dat)
    directory, = struct.unpack_from("<I", data, 0xD8)

    def row(shape, code):
        offset, = struct.unpack_from("<I", data, directory + 32 * shape + 4 * code)
        assert data[offset + 40:offset + 42] == bytes([255, 255])
        return struct.unpack_from("<HHII7f", data, offset)

    return row


def near(got, expected):
    # Unused sphere tail is stack padding in GU's union.
    assert all(math.isclose(a, b, abs_tol=0.0002) for a, b in zip(got, expected)), (got, expected)


def pose(s, rotated):
    if rotated:
        s.write(s.wrist, "16f", 0, 0, -1, 0, 0, 1, 0, 0, 1, 0, 0, 0, 7, 20, -10, 1)
        return lambda x, y, z: (7 + z, 20 + y, -10 - x)
    s.write(s.wrist, "16f", 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)
    return lambda x, y, z: (x, y, z)


def verify_lance(args):
    source = shape_source(args)
    for index, (r, start, end) in enumerate(((40, 40, 240), (40, 60, 300), (45, 380, 440))):
        code = (0, 3, 4)[index]
        for shape, mul, extra in ((5, 1, 0), (30, 2, 0), (31, 1, 100)):
            assert source(shape, code) == (126, 0, 0, 0, r * mul, 0, 0, start, 0, 0, end + extra)
        assert source(22, code) == source(22, 0)

    s = scene(args, 3)
    assert s.hts[8] == 4 and s.hdp[8] == 36
    for group, r in ((0, 40), (2, 60)):
        at, = struct.unpack_from("<I", s.hts, 20 + 8 * group)
        near(struct.unpack_from("<HHII9f", s.hts, at),
             (8, 0, 3, 0, r, -3.6, 31, 5.4, 0, 40, 0, 240, 0))
    # GU 16E9E4 uses quantized Euler angles, not the unrotated wrist Z.
    axis = (0.50581741, 0.11075161, 0.85550147)
    point = lambda distance: tuple(i * distance for i in axis)
    for level in ((0, 1, 2, 3, 0) if args.live else (0,)):
        s.tier(level)
        r, start, end = ((40, 40, 240), (40, 60, 300), (45, 380, 440))[min(level, 2)]
        for rotated in (True, False):
            world = pose(s, rotated)
            for row in range(1, 36):
                group = s.hdp[16 + 56 * row + 32]
                (got,) = s.expand(row)
                if group in (0, 2):
                    near(got, (2, r * (1 if group == 0 else 1.5), *world(*point(start)), *world(*point(end))))
                elif group == 1:
                    near(got, (2, 53, 0, 0, 0, 0, 0, 40))
                else:
                    near(got, (2, 140, 0, 0, 0, 0, 0, 700))
        near(s.expand(1, 1.25)[0], (2, r * 1.25, *point(start), *point(end)))
        s.foreign(1, (2, 40, *point(40), *point(240)))
        s.probe(1, point(end + r + 3), 0, level != 0)
        s.probe(1, point(end + r + 1), 15 if level else 20, level != 0)
        if level >= 2:
            s.probe(1, point(start - r - 3), 0, True)
            s.probe(1, point(start - r - 1), 15, True)
    print("Azure lance: 35 HDP rows, rotated axis, shield/art exclusions, 1.25 scale and HP passed",
          "07 active" if args.live else "retail")


if __name__ == "__main__":
    verify_lance(arguments())
