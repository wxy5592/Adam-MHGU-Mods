"""GU 1.4 ARM replay for Extreme LBG launch, aim, ammunition and reload.

Run against the matching NRO and unstripped ELF. --native-only exercises the
stock GU dispatcher without a plugin. We supply an in-memory hunter, loadout,
pouch backend, projectile factory/resources, skill answers, joint samples,
math imports and no-op audio/visual/animation services. The shell's trajectory
uses a constant speed fixture. Damage, collision and network traffic are outside
this replay. Nothing in the installed game or its saves is written.
"""

import argparse
import hashlib
import math
from pathlib import Path
import struct
import sys

from unicorn import UC_HOOK_CODE, arm_const as arm

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
sys.path.insert(0, str(ROOT.parent / "mhgu-sdk-runtime/tests"))
from gu_replay import Game, MANAGER

BASE = 0x9800000
NRO = ROOT / "light_bowgun_extreme.nro"
ELF = ROOT / "target/armv7a-none-eabi/release/liblight_bowgun_extreme.so"
CHAMBER = (0x2AD4F4, 0x119447C)
POUCH = (0x3016F0, 0x11944D0)


def bits(x):
    return struct.unpack("<I", struct.pack("<f", x))[0]


def float32(x):
    return struct.unpack("<f", struct.pack("<I", x))[0]


def fire_symbols(nro, elf):
    # These are the regular, non-exported functions from this build. Compare
    # their machine code to reject stale test symbols before entering ARM.
    image = nro.read_bytes()
    so = elf.read_bytes()
    offset, = struct.unpack_from("<I", so, 32)
    stride, count = struct.unpack_from("<HH", so, 46)
    sections = [struct.unpack_from("<10I", so, offset + i * stride) for i in range(count)]
    symbols = {}
    for _, kind, _, _, pos, length, link, _, _, size in sections:
        if kind != 2:
            continue
        strings = sections[link][4]
        for i in range(pos, pos + length, size):
            name, value, n, _, _, section = struct.unpack_from("<IIIBBH", so, i)
            start = strings + name
            mangled = so[start:so.index(0, start)].decode()
            for key in ("read_ammo", "fire_round", "reload"):
                if f"4fire{len(key)}{key}" in mangled:
                    addr, pos_in_elf = sections[section][3:5]
                    p = pos_in_elf + value - addr
                    assert n and so[p:p+n] == image[value:value+n], (key, "stale symbol ELF")
                    symbols[key] = BASE + value
    assert len(symbols) == 3, symbols
    return symbols


class LightBowgun:
    def __init__(self, main):
        g = self.g = Game(main)
        a = self.actor = g.alloc(0x5000)
        eq = self.eq = g.alloc(2048)
        g.put(a, 0x174C694)
        assert g.get(g.get(a) + 804) == 0x118D334
        assert g.get(g.get(a) + 1492) == 0x119539C
        g.put(a + 12, 1)
        g.put(a + 5068, 1)
        g.put(a + 5060, eq)
        self.put(eq + 1236, "B", 6)
        self.put(eq + 800 + 2 * 28, "hh", 3, 9)
        g.put(0x1853F3C, 1)
        self.table = g.alloc(8 + 12 * 75) + 8
        self.put(self.table - 8, "II", 12, 75)
        g.put(eq + 1060, self.table)
        shells = g.alloc(112)
        self.costs = g.alloc(8 * 75)
        g.put(a + 13132, shells)
        g.put(shells + 100, 75)
        g.put(shells + 108, self.costs)
        self.items = {}
        for i in range(120):
            p = 0x16280A4 + 4 * i
            self.items.setdefault(g.half(p + 2), g.half(p))
        assert set(self.items) == set(range(75))
        pouch = g.alloc(256)
        g.put(0x18584B8, pouch)
        self.slot = pouch + 26 + 4 * 5
        self.itemdef = g.alloc(32)
        g.stub(0x194228, lambda *_: self.itemdef)
        self.debits = []
        self.callers = []
        self.save = False
        self.style = 0
        g.stub(0x3015E0, self.debit)
        g.stub(0x2864C4, lambda _, skill, *_rest: int(skill == 139 and self.save))
        g.stub(0x268818, lambda *_: self.style)
        for addr in (0x2AD4F4, 0x3016F0):
            g.cpu.hook_add(UC_HOOK_CODE, self.trace, begin=addr, end=addr)
        for addr in (0x3A5ED0, 0x191C8, 0x28B9C0, 0x28B9FC,
                     0x950BCC, 0x281998, 0x282348, 0x2E9B7C):
            g.stub(addr, lambda *_: 0)
        self.projectiles()
        self.out = g.alloc(12)
        self.lock = g.alloc(8)
        self.put(a + 64, "fff", 20.0, 30.0, -10.0)
        self.put(a + 11994, "HH", 0x100, 0x350)
        self.put(a + 12000, "III", 0x1000, 0x2000, 0x450)
        self.put(a + 5280, "I", 0x3100)
        self.put(a + 5304, "f", 50.0)

    def put(self, addr, fmt, *values):
        self.g.cpu.mem_write(addr, struct.pack("<" + fmt, *values))

    def get(self, addr, fmt):
        return struct.unpack("<" + fmt, self.g.cpu.mem_read(addr, struct.calcsize("<" + fmt)))

    def trace(self, cpu, pc, *_):
        self.callers.append((pc, cpu.reg_read(arm.UC_ARM_REG_LR)))

    def debit(self, actor, item, amount, mode):
        assert (actor, item, amount, mode) == (self.actor, self.g.half(self.slot), 0xFFFFFFFF, 1)
        remaining = self.g.half(self.slot + 2)
        assert remaining
        self.debits.append(item)
        self.put(self.slot + 2, "H", remaining - 1)
        return 1

    def projectiles(self):
        g = self.g
        self.manager = g.alloc(30000)
        g.put(0x1892550, self.manager)
        g.put(self.manager + 28 + 42 * 4, g.alloc(200))
        factory, vt, kind = g.alloc(12), g.alloc(340), g.alloc(32)
        g.put(0x18912D8, factory)
        g.put(kind + 28, 1)

        def method(table, offset, fn):
            addr = g.alloc(4)
            g.stub(addr, fn)
            g.put(table + offset, addr)

        def create(*_):
            shell = g.alloc(0x1800)
            g.put(shell, vt)
            g.put(shell + 12, 1)
            return shell

        method(factory, 8, create)
        method(vt, 20, lambda *_: kind)
        method(vt, 304, lambda *_: 0)
        g.put(vt + 316, 0x46B70C)
        g.stub(0x46B6D0, g.alloc)
        g.stub(0x4A24F8, lambda shell, setup, *_: g.put(shell + 4972, setup) or 1)
        for addr in (0x887648, 0x887660, 0x40B10, 0x40B50, 0x4A1D34, 0x4A2F5C,
                     0x4A1E50, 0x4A2E90, 0xC067EC, 0x48C7F4, 0x46FCDC, 0x46F810,
                     0x4A30DC, 0x2B2A10):
            g.stub(addr, lambda *_: 0)
        joint = g.alloc(16)
        self.put(joint, "fff", -3, 10, 20)
        g.stub(0x282898, lambda *_: joint)
        s0 = arm.UC_ARM_REG_S0
        g.stub(0x4A3164, lambda _, i, *_rest: g.cpu.reg_write(s0, bits(0.0 if i else 60.0)))
        for addr, fn in ((0x13EFDE8, math.sin), (0x13EFDF4, math.cos)):
            g.stub(addr, lambda *_, op=fn: g.cpu.reg_write(s0, bits(op(float32(g.cpu.reg_read(s0))))))

    def select(self, index=1, *, loaded=3, capacity=4, stock=9, rapid=False, recoil=8, speed=4):
        g, a = self.g, self.actor
        self.index = index
        self.row = self.table + 12 * index
        self.put(self.row + 4, "BBxxBBB", 3 if rapid else 1, capacity, 3, 70, 0)
        self.put(self.costs + 8 * index + 4, "HH", recoil, speed)
        self.put(self.slot, "HH", self.items[index], stock)
        self.put(self.itemdef + 12, "B", 4 if index >= 33 else 1)
        self.put(a + 11136, "BxBxB", 5, loaded, capacity)
        g.put(a + 11128, index)
        self.put(a + 9478, "H2xH", 16, 103 if rapid else 100)
        self.put(a + 1284, "f", 120)
        self.put(a + 5332, "f", 1)
        g.put(a + 4, 0x02000100 if rapid else 0x100)
        self.callers.clear()
        self.debits.clear()

    def counters(self):
        return self.get(self.actor + 11138, "B")[0], self.g.half(self.slot + 2)

    def boot(self, path, base):
        print(path.name, "SHA-256", hashlib.sha256(path.read_bytes()).hexdigest())
        exports = self.g.load(path, base)
        for callback in ("forge_onLoad", "forge_onInit"):
            self.g.run(exports[callback], MANAGER)

    def ammo(self):
        if self.g.run(self.symbols["read_ammo"], self.actor, self.out):
            return self.get(self.out, "6B")
        return None

    def shoot(self, aim, power, *, horizontal=False, peer=False, index=None):
        self.put(self.lock, "3H", *aim)
        # The optimized private function uses S0 for the power argument.
        self.g.cpu.reg_write(arm.UC_ARM_REG_S0, bits(power))
        return self.g.run(self.symbols["fire_round"], self.actor,
                          self.index if index is None else index, self.lock, int(horizontal), int(peer))

    def reload(self):
        return self.g.run(self.symbols["reload"], self.actor, self.index)

    def frame(self, frame):
        self.put(self.actor + 5328, "f", frame - 1)
        self.g.run(0x118D334, self.actor)

    def aim(self):
        self.g.run(0x2A740C, self.actor, self.out, 0)
        return self.get(self.out, "3I")

    def empty(self):
        assert not self.g.get(self.manager + 28044)

    def check(self, aim, power, first=True, *, actor=None):
        g = self.g
        shell = g.get(self.manager + 28044)
        assert shell and not g.get(self.manager + 28048), ("shell count", self.index)
        setup = g.get(shell + 4972)
        projectile = g.get(0x16AD880 + 4 * (self.index - 1)) if self.index else 0
        assert self.get(setup + 4, "3I") == (42, projectile, actor or self.actor)
        assert g.get(setup + 32) == 0 and self.get(setup + 45, "B") == (first,)
        assert g.get(setup + 20) == g.get(shell + 5544)
        assert math.isclose(float32(g.get(shell + 5544)), power, abs_tol=0.000001)
        assert self.get(shell + 4072, "3I") == aim, (self.get(shell + 4072, "3I"), aim)
        pitch, yaw = [v * 0.000095874 for v in aim[:2]]
        expected = (math.cos(pitch) * math.sin(yaw), -math.sin(pitch), math.cos(pitch) * math.cos(yaw))
        velocity = self.get(shell + 4112, "3f")
        assert all(abs(v - 60 * d) < 0.001 for v, d in zip(velocity, expected)), (velocity, expected)
        assert self.get(shell + 64, "3f") == self.get(shell + 4096, "3f") != (0., 0., 0.)
        g.put(self.manager + 28044, 0)


def commands(t):
    g, a = t.g, t.actor
    t.select()
    for keys, command in ((0x20, 0x200020), (0x100, 0x100010), (0x120, 0x800000),
                          (0x160, 0x1000000), (0x1000, 0x40), (0x4000, 0x40)):
        g.put(a + 5188, 0)
        for frame in range(3):
            g.cpu.mem_write(a + 5140, bytes(32))
            g.put(a + 5108, keys)
            g.put(a + 5112, keys if frame == 0 else 0)
            g.run(0x27CA28, a)
            g.run(0x118C920, a)
            when = 2 if keys in (0x20, 0x100) else 0
            assert g.get(a + 5156) == (command if frame == when else 0), (keys, frame)
    g.cpu.mem_write(a + 5108, bytes(88))
    print("PASS GU 27CA28/118C920: X, A, X+A, shoulder chord, special attack")


def native(t):
    g, a = t.g, t.actor
    aim = t.aim()
    assert aim[0] != 0 and aim[1:] == (0x3100, 0x100)
    for index in range(74):
        if index == 33:
            continue  # Wyvern uses the separate 107..109 charge actions.
        t.select(index)
        t.frame(3)
        t.empty()
        assert t.counters() == (3, 9) and not t.callers
        t.frame(4)
        assert t.get(a + 5, "BB") == (2, 1)
        t.check(aim, 1.0)
        t.frame(4)
        t.empty()
        assert t.counters() == (2, 9 if index == 0 else 8)
        assert t.callers == ([CHAMBER] if index == 0 else [CHAMBER, POUCH]), t.callers
    t.select(rapid=True)
    for i in range(3):
        if i:
            t.frame(26)
            t.empty()
        t.frame(4)
        t.check(aim, 0.7, first=i == 0)
    assert t.counters() == (2, 8) and t.debits == [101]
    assert t.callers == [CHAMBER, POUCH]
    assert g.get(a + 4) == 0x10200
    print("PASS GU 118D334/118E534: 73 non-charge rows, frame 4, aim/velocity, rapid x3 costs one")


def followups(t):
    g, a = t.g, t.actor
    aim = t.aim()
    for index in range(74):
        t.select(index)
        if index == 33:
            assert t.ammo() == (33, 3, 4, 0, 3, 0)
            assert not t.shoot(aim, 1.4) and not t.callers
            t.empty()
            continue
        assert t.ammo() == (index, 3, 4, 0, 0, 0), (index, t.ammo())
        assert t.shoot(aim, 1.4)
        support = 28 <= index <= 31 or 64 <= index <= 73
        t.check(aim, 1.0 if support else 1.4)
        assert t.counters() == (2, 9 if index == 0 else 8)
        assert t.callers == ([CHAMBER] if index == 0 else [CHAMBER, POUCH]), t.callers
        assert t.debits == ([] if index == 0 else [t.items[index]])
    for band, costs in enumerate(((8, 4), (9, 5), (11, 8))):
        t.select(recoil=costs[0], speed=costs[1])
        assert t.ammo() == (1, 3, 4, 0, band, band), t.ammo()
    print("PASS NRO: all GU ammo rows, native projectile IDs, support scaling, recoil & reload bands")

    # Real stock shot, change yaw, pitch, slope, cant. The two private shots
    # use the original direction, then GU must see the new aim unchanged.
    t.select(loaded=3, capacity=3)
    t.frame(4)
    t.check(aim, 1.0)
    assert t.counters() == (2, 8)
    g.put(a + 5280, 0xE200)
    t.put(a + 5304, "f", -44.0)
    t.put(a + 11994, "HH", 0xEA00, 0xFFFE)
    t.put(a + 12000, "III", 0xE123, 0x413, 0xF010)
    now = t.aim()
    original = t.get(a + 12000, "III")
    assert now != aim
    for power, left in ((1.3, 1), (2.6, 0)):
        assert t.shoot(aim, power)
        t.check(aim, power)
        assert t.counters() == (left, 6 + left)
        assert t.aim() == now and t.get(a + 12000, "III") == original
    assert t.callers == [CHAMBER, POUCH] * 3
    assert not t.shoot(aim, 1.3)
    t.empty()
    assert t.reload() and t.counters() == (3, 6)
    assert g.half(a + 11138) == 0x0303
    assert not t.reload()
    assert t.shoot(aim, 0.84, horizontal=True)
    t.check((0, aim[1], 0), 0.84)
    assert t.counters() == (2, 5) and t.aim() == now
    print("PASS NRO: normal + precise + finisher, empty, reload, horizontal dodge, angle restoration")


def exclusions(t):
    g, a = t.g, t.actor
    aim = t.aim()

    def blocked(**kw):
        before = t.counters()
        assert not t.shoot(aim, kw.pop("power", 1.3), **kw)
        assert t.counters() == before and not t.callers and not t.debits
        t.empty()

    for opts in (dict(loaded=0), dict(stock=0), dict(loaded=1, capacity=1),
                 dict(loaded=3, capacity=2), dict(rapid=True)):
        t.select(**opts)
        blocked()
    t.select(32)
    t.style = 4
    assert t.ammo()[3] == 1
    blocked()
    t.style = 0
    t.select(loaded=1, capacity=2)
    t.put(t.row + 5, "B", 1)  # Base capacity 1, effective capacity 2.
    assert t.shoot(aim, 1.3)
    t.check(aim, 1.3)
    assert t.counters() == (0, 8)
    t.select()
    for power in (0.0, -1.0, math.inf, math.nan):
        blocked(power=power)
    for index in (0, 2, 74, 255):
        blocked(index=index)
    for addr, fmt, bad in ((a + 11136, "B", 255), (t.eq + 1236, "B", 5),
                           (t.row + 4, "B", 0), (t.table - 4, "I", 74),
                           (a + 11128, "I", 0), (t.slot, "H", 102),
                           (t.slot, "H", 206), (t.slot, "H", 0)):
        old, = t.get(addr, fmt)
        t.put(addr, fmt, bad)
        assert not t.ammo() and not t.reload()
        blocked()
        t.put(addr, fmt, old)
    blocked(peer=True)
    g.put(a + 5068, 0)
    blocked()
    assert not t.reload()
    assert t.shoot(aim, 1.3, peer=True)
    t.check(aim, 1.3)
    assert not t.callers and t.counters() == (3, 9)
    g.put(a + 5068, 1)
    print("PASS NRO: eligibility, last round, selection races, invalid inputs, peer shell without debit")


def consumption(t):
    g, a = t.g, t.actor
    aim = t.aim()
    for seed in (19, 20, 119, 120):
        t.select()
        t.save = True
        t.put(a + 9506, "H", seed)
        assert t.shoot(aim, 1.3)
        t.check(aim, 1.3)
        assert t.counters() == (2, 9 if seed % 100 < 20 else 8)
        assert t.callers == [CHAMBER, POUCH] and g.half(a + 9506) == seed
    t.save = False
    for index in (1, 3, 32, 60, 73):
        t.select(index, loaded=0, stock=2, rapid=index == 3)
        g.put(a + 11128, 74)
        g.put(a + 10096, 1)
        assert not t.reload()
        g.put(a + 10096, 0)
        assert t.reload() and g.get(a + 11128) == index
        assert t.counters() == (2, 2) and not t.reload()
        assert not t.debits and len(t.callers) == 1 and t.callers[0][0] == CHAMBER[0]
    g.put(a + 13128, 1)
    for index, item, cache in ((1, 101, 76), (1, 133, 1), (73, 204, 73)):
        t.select(index, loaded=0)
        t.put(t.slot, "H", item)
        assert t.reload() and t.get(a + 11142 + cache, "B") == (4,)
        assert t.shoot(aim, 1.3)
        t.check(aim, 1.0 if index == 73 else 1.3)
        assert t.get(a + 11142 + cache, "B") == (3,) and t.counters() == (3, 8)
    g.put(a + 13128, 0)
    print("PASS NRO: GU 139 boundaries, 119447C/11944D0 callers, stock clamp, selector, Full House")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", nargs="?", type=Path, help="installed 0-mhgu-sdk NRO")
    parser.add_argument("--native-only", action="store_true")
    parser.add_argument("--nro", type=Path, default=NRO)
    parser.add_argument("--elf", type=Path, default=ELF)
    args = parser.parse_args()
    main = (REPO / "mhgu/main.elf").read_bytes()
    print("GU 1.4 SHA-256", hashlib.sha256(main).hexdigest())
    fixture = LightBowgun(main)
    if args.sdk:
        fixture.boot(args.sdk, 0x9000000)
    if not args.native_only:
        fixture.symbols = fire_symbols(args.nro, args.elf)
        fixture.boot(args.nro, BASE)
    commands(fixture)
    native(fixture)
    if not args.native_only:
        followups(fixture)
        exclusions(fixture)
        consumption(fixture)
