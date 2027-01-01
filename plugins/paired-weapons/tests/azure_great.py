"""Vita/PC shape rows, retail GU collision and the actual Great Sword controller."""
import argparse
import itertools
import math
from pathlib import Path
import struct
import sys
from unittest.mock import patch
import zlib

from unicorn import UC_HOOK_CODE, arm_const

ROOT = Path(__file__).resolve().parents[1]
PLUGINS = ROOT.parent
REPO = PLUGINS.parent
sys.path[:0] = [str(ROOT / "tests"), str(REPO / "tools"), str(PLUGINS / "great-sword-extreme/tests"),
                str(PLUGINS / "sword-shield-extreme/tests")]
from azure_sdk import selected_styles, use_sdk
import verify_style as style
from verify_flavor import load_flavor
from verify_assets import Machine
from damage_target import damage_target
from mhfz_dat import load_dat


def options():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("sdk", "elf", "dat"):
        ap.add_argument(name, type=Path)
    ap.add_argument("--live", action="store_true", help="Load the paired-weapons build with the new bits")
    args = ap.parse_args()
    use_sdk(style, args.sdk)
    return args


def source(args, weapon, selectors):
    data = load_dat(args.dat)
    elf = Machine(args.elf, True)
    effects, = struct.unpack("<I", elf.c.mem_read(0x82C7D008 + 4 * weapon, 4))
    first = {0: 15, 7: 19}[weapon]
    assert list(struct.iter_unpack("<HH", elf.c.mem_read(effects + 12, 8))) == [(3013, first), (3013, first + 1)]
    directory, = struct.unpack_from("<I", data, 0xD8)
    params, = struct.unpack_from("<I", data, 0x65C)
    assert struct.unpack_from("<h", data, params + 228 * weapon + 200) == (25,)
    shapes = {}
    for selector in selectors:
        for level, reach in enumerate((0, 3, 4)):
            p, = struct.unpack_from("<I", data, directory + 32 * selector + 4 * reach)
            rows = []
            while data[p:p+2] != b"\xff\xff":
                node, kind, _, _, *values = struct.unpack_from("<HHII7f", data, p)
                assert kind == 1 and node == {24: 18, 33: 18, 39: 0}.get(selector, 14)
                rows.append((2, *values))
                p += 40
            assert len(rows) == (1 if selector == 39 else 3)
            shapes[selector, level] = rows
    print(f"w{weapon:02}: PC {selectors}, Vita 3013/{first}-{first+1}, raw cost 25 passed")
    return shapes


class Combat:
    """Load the real HDP, HTS groups, physical callbacks and GU expansion/damage code."""
    def __init__(self, weapon, native, live):
        name, vt, bit = {0: ("great-sword-extreme", 0x1749A88, 518),
                         7: ("long-sword-extreme", 0x174CF64, 521)}[weapon]
        nx = PLUGINS / name / "dist" / name / "romfs/nativeNX"
        config = selected_styles({} if native else {weapon: style.STYLE_IDS[name]})
        entries = {0x1696FC, 0x16C0C0, 0x1FFFF4, 0x2B76CC, 0x281EF8, 0x17885C, 0x178030}
        with patch.object(style.Game, "grid_hooks", style.Game.grid_hooks | entries):
            g = self.g = style.boot((REPO / "mhgu/main.elf").read_bytes(), config, ("registry",))
        if not native:
            desc = style.load_registered_style(g, nx / "plugins" / (name.replace("-", "_") + ".nro"))
            self.controller = g.style_update(desc)
        self.a, self.eq, _ = style.hunters(g)
        a, eq = self.a, self.eq
        self.hit = a + 12320
        self.action = style.setup_controller(g, a)
        self.inputs = g.alloc(40)
        g.put(a, vt)
        g.put(a + 240, g.alloc(128))
        g.put(a + 5078, 100)
        g.put(a + 1188, 1)
        g.put(a + 5068, 1)
        g.cpu.mem_write(eq + 1236, bytes([weapon]))
        g.cpu.mem_write(eq + 800, struct.pack("<h", 100))
        g.cpu.mem_write(a + 10057, bytes([1]))
        g.cpu.mem_write(a + 5088, struct.pack("<2f", 600., 900.))
        g.cpu.mem_write(a + 1284, struct.pack("<f", 240.))
        g.put(0x188CA48, g.alloc(128))
        for pc in (0x887648, 0x887660, 0x2B6E5C, 0xDD4C4, 0x2864D4, 0x2DF9D0, 0x2A645C, 0x2DF834):
            if pc not in g.traps:
                g.stub(pc, lambda *_: 0)
        g.stub(0x13EFDC4, lambda dest, size, *_: g.cpu.mem_write(dest, bytes(size)))
        serial = itertools.count(1)
        g.stub(0x16B920, lambda *_: next(serial))
        for slot in (12320, 12504):
            g.run(0x1687A8, a + slot)
        tables = {k: zlib.decompress(raw) for n, k, raw in style.quest_entries(f"w{weapon:02}.arc")
                  if n.endswith((b"_hitdata", b"_hitsize"))}
        hdp = tables[0x4E2EF008]
        bank, raw, vtable = g.alloc(112), g.alloc(len(hdp)), g.alloc(72)
        g.cpu.mem_write(raw, hdp)
        g.put(a + 12696, bank)
        g.put(bank, vtable)
        g.put(vtable + 64, 0x270D8C)
        g.put(vtable + 68, 0x270D98)
        g.put(bank + 100, raw)
        g.put(bank + 104, raw + 16)
        manager, mvt, loader, svt, getter = [g.alloc(size) for size in (16, 64, 4, 72, 4)]
        g.put(0x2126A64, manager)
        g.put(manager, mvt)
        g.put(mvt + 48, loader)
        g.put(svt + 68, getter)
        g.stub(getter, lambda obj, i, *_: g.get(g.get(obj + 104) + 4 * i)
               if i < g.get(g.get(obj + 100) + 8) else 0)
        for pc in (0x7AF3A0, 0x7AF37C):
            g.stub(pc, lambda size, *_: g.alloc(size))
        assets = {}
        for stem, data in [("retail", tables[0x5653C1B0]),
                           *((p.stem, p.read_bytes()) for p in (nx / "player/hit").rglob("*.hts"))]:
            obj, raw = g.alloc(112), g.alloc(len(data))
            g.cpu.mem_write(raw, data)
            g.put(obj, svt)
            g.put(obj + 80, 1)
            g.put(obj + 100, raw)
            assert g.run(0x16A1D8, obj) == 1
            assets[stem] = obj
        lmt = g.alloc(176)
        g.put(lmt + 80, 1)
        g.stub(0xB49E54, lambda *_: 1)
        g.stub(loader, lambda _, kind, path, __: assets.get(g.string(path).split("\\")[-1], 0)
               if kind == 0x1857810 else lmt if kind == 0x2125210 else 0)
        # GU's kind-5 tip sweep calls imported sinf/cosf.
        def trig(fn):
            reg = arm_const.UC_ARM_REG_S0
            angle, = struct.unpack("<f", struct.pack("<I", g.cpu.reg_read(reg)))
            g.cpu.reg_write(reg, struct.unpack("<I", struct.pack("<f", fn(angle)))[0])
        g.stub(0x13EFDE8, lambda *_: trig(math.sin))
        g.stub(0x13EFDF4, lambda *_: trig(math.cos))
        g.put(a + 12700, assets["retail"])
        self.assets = assets
        self.joints, mapping = g.alloc(176 * 6), g.alloc(256)
        g.put(a + 1172, self.joints)
        g.put(a + 1176, mapping)
        for i, joint in enumerate((8, 12, 15, 16), 1):
            g.cpu.mem_write(mapping + joint, bytes([i]))
            self.pose(i)
        self.monster, self.status, _, _, self.manager, self.credit = damage_target(g, vt)
        self.bit = bit
        self.toggle = load_flavor(g) if live else None
        self.seen = []
        if live:
            pc = g.originals[0x16C0C8]
            g.cpu.hook_add(UC_HOOK_CODE, lambda *_: self.seen.append(g.half(eq + 800)), begin=pc, end=pc)

    def pose(self, i, rotate=False):
        x, z = (0, 1) if rotate else (1, 0)
        mat = (x, 0, -z, 0, 0, 1, 0, 0, z, 0, x, 0, 0, 0, 0, 1)
        self.g.cpu.mem_write(self.joints + i * 160 + 16, struct.pack("<16f", *mat))

    def issue(self, row, frame=None):
        g, a = self.g, self.a
        serial = g.half(self.hit + 52)
        if frame is None:
            self.action(16, 1)
            g.run(0x2B7240, a, 0, row, 0)
        else:
            g.exit_controller(self.controller, 0)
            self.action(16, 0x8000 + row)
            for t in (0, frame):
                g.cpu.mem_write(a + 1276, struct.pack("<ff", t + 1, t))
                g.run(self.controller, a, self.inputs)
        assert serial != g.half(self.hit + 52), (row, frame)
        return g.half(self.hit + 56)

    def expand(self, level):
        g, hit, manager = self.g, self.hit, self.manager
        if self.toggle:
            if level:
                self.toggle(self.bit + level - 1, True)
            else:
                for i in range(3):
                    self.toggle(self.bit + i, False)
        g.put(manager + 10288, 1)
        count = g.run(0x1696FC, hit)
        assert g.get(hit + 28) == 1 and g.get(manager + 10288) == 1 + count
        return list(struct.iter_unpack("<B3x7f", g.cpu.mem_read(manager + 8240 + 32, 32 * count)))

    def check(self, expect, extra=0):
        for level in ((0, 1, 2, 3, 0) if self.toggle else (0,)):
            actual = self.expand(level)
            rows = expect[min(level, 2)]
            assert len(actual) == len(rows) + extra, actual
            for got, target in zip(actual, rows):
                assert all(abs(x - y) < 0.001 for x, y in zip(got, target)), (level, got, target)

    def settle(self, level, center, damage):
        g = self.g
        self.expand(level)
        self.seen.clear()
        before = len(self.credit)
        g.cpu.mem_write(self.manager + 28, struct.pack("<B3x4f", 1, 2., *center))
        g.run(0x16C0C0, self.manager, self.hit, self.monster)
        assert self.credit[before:] == ([] if not damage else [(0, 0, damage)]), self.credit
        if self.toggle:
            assert self.seen == [75 if level else 100] and g.half(self.eq + 800) == 100


def great(args):
    rows = source(args, 0, (0, 24, 39))
    for native in (True, False):
        c = Combat(0, native, args.live)
        power = c.issue(1) if native else c.issue(0, 52)
        assert power == (48 if native else 46)
        c.check([rows[0, i] for i in range(3)])
        if args.live:
            c.settle(2, (0, 0, 100), 0)
            c.settle(2, (0, 0, 470), power * 75 // 100)
        else:
            c.settle(0, (0, 0, 260), power)
        if native:
            for hdp in (8, 36, 46):
                c.issue(hdp)
                baseline = c.expand(0)
                assert baseline and c.expand(2) == baseline
        else:
            assert c.issue(68, 86) == 200
            c.check([rows[39, i] for i in range(3)])
            c.g.put(c.a + 4076, 0x4000)
            c.g.cpu.mem_write(c.a + 64, struct.pack("<3f", 80, 5, -10))
            c.check([[(2, 200, 80 + z, 255, -10, 80 + z, 55, -10)] for z in (200, 250, 350)])
            c.g.put(c.a + 4076, 0)
            c.g.cpu.mem_write(c.a + 64, bytes(12))
            assert c.issue(69, 36) == 125
            c.check([rows[24, i] for i in range(3)])
            c.pose(2, True)
            # Standard GU uses hand 8. Azure SDT 261 explicitly selects joint 12.
            c.check([rows[0, 0]] + [[(2, r, z, 0, 0, end, 0, 0)
                       for _, r, _, _, z, _, _, end in rows[24, i]] for i in (1, 2)])
        print("w00", "native" if native else "Extreme", "HTS, actual intersections and raw damage passed")


if __name__ == "__main__":
    great(options())
