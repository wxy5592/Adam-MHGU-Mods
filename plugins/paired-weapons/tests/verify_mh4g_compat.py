"""Run MH4G ARM callbacks and Adam side by side in the in-memory GU fixture.

Only the handlers under test are mapped. The 4G quest, Wystone state,
multiplier lookup and notification are fixtures. No game process or saves.
"""
import argparse
import hashlib
import struct
import sys
from pathlib import Path
from unittest.mock import patch

from unicorn import arm_const as arm

HERE = Path(__file__).resolve().parent
ITEMS = HERE.parents[1] / "extra-items"
sys.path.insert(0, str(ITEMS / "tests"))
sys.path.insert(0, str(HERE))
import verify as items
import release_items
from verify_menu import SITES, MANAGER, components, skills
from verify_style import select_character
from gu_replay import STACK

CORE = 0xB800000
PAIR = 0x9800000
DIGEST = "059ae43d2bdd3991e73847dc1e3feed3cd8698f6c5f87e1e12e5cbc8d4ebb6cc"


def install(g, blob):
    # Use the package's real guarded two-word registrations and continuation
    # table. The guest main module has address zero in this harness.
    g.cpu.mem_map(CORE, 0x300000)
    g.cpu.mem_write(CORE, blob)
    for index, site in enumerate((0x2D6700, 0x2D67A8, 0x2D68CC, 0x177500)):
        addr, low, high, fn, original = struct.unpack_from("<5I", blob, 0xD7DD8 + index*20)
        assert addr == site and original == 0
        assert g.get(addr) == low and g.get(addr+4) == high
        assert all(abs(pc - addr) >= 8 for pc in g.hooks)
        g.hook(g.alloc(24), addr, CORE+fn, 0)
    assert struct.unpack_from("<7I", blob, 0xD83B8) == (
        0x2D6708, 0x2D674C, 0x2D67B0, 0x2D68B8, 0x2D68D4, 0x2D69B4, 0x177508)
    g.stub(CORE+0x3BCD4, lambda *_: 1)
    g.stones = []
    g.stub(CORE+0x47690, lambda actor, kind, *_: g.stones.append((actor, kind)))
    g.stub(CORE+0x48190, lambda _, __, out, ___: g.cpu.mem_write(out, struct.pack("<ff", 2., .5)))
    g.stub(CORE+0x48634, lambda *_: 0)


def play(args, data, first):
    original = items.boot

    def boot(*params, **kwargs):
        g = original(*params, **kwargs)
        if first:
            install(g, data)
        return g

    with patch.object(items, "boot", boot):
        g = items.setup(plugin=args.items / "extra_items.nro")
    g.inline_hooks |= SITES
    g.grid_hooks |= SITES
    components.load(g, ("weapon-sigils",))
    ex = g.load(args.paired / "paired_weapons.nro", PAIR)
    for key in ("forge_onLoad", "forge_onInit", "forge_onUpdate"):
        g.run(ex[key], MANAGER)
    if not first:
        install(g, data)
    assert {0x2D6714, 0x2D67B0, 0x177508} <= g.hooks.keys()
    select_character(g, 0)
    setter = dict(skills.symbols(args.paired/"target/armv7a-none-eabi/release/libpaired_weapons.so", PAIR))["flavor_set"]
    alloc, stub, byte, half, *_ = release_items.fixture(g)
    with patch.object(release_items, "ROOT", args.items):
        release_items.scan(g)
    actor, eq, vt = alloc(16384), alloc(4096), alloc(2000)
    mgr, pouch = alloc(41000), alloc(4096)
    g.put(0x1885B58, mgr)
    g.put(0x18584B8, pouch)
    g.put(mgr+28, actor)
    g.put(actor, vt)
    g.put(actor+5060, eq)
    g.put(actor+5068, 1)
    half(actor+5078, 100)
    g.put(actor+10104, 425)
    g.put(vt+20, alloc(16))
    stub(g.get(vt+20), lambda *_: 0x1886BB8)
    g.put(vt+864, 0x3015E0)
    stub(0x2864C4, lambda *_: 0)
    half(pouch+26, 24750)
    half(pouch+28, 1)
    half(pouch+30, 56)
    half(pouch+32, 1)
    # The first four stones have alternate IDs. Test both sets plus all
    # eleven additional stones, including the native sharpening FX branch.
    expected = []
    for item, kind in enumerate([1, 2, 3, 4, *range(1, 16)], start=42500):
        half(actor+9504, item)
        g.cpu.reg_write(arm.UC_ARM_REG_R4, actor)
        g.run(0x2D6700, until=0x2D674C)
        g.run(0x2D67A8, until=0x2D68B8)
        g.run(0x2D68CC, until=0x2D69B4)
        expected.append((actor, kind))
        assert g.stones == expected, (item, kind)
        assert g.half(pouch+28) == g.half(pouch+32) == 1
    for item, speed, end, reply in (
        (24750, 0x2D674C, 0x2D6860, 850),
        (56, 0x2D6944, 0x2D6860, 150),
        (24750, 0x2D674C, 0x2D68B8, None),
    ):
        half(actor+9504, item)
        g.cpu.reg_write(arm.UC_ARM_REG_R4, actor)
        g.run(0x2D6700, until=speed)
        g.run(0x2D67A8, until=end)
        if reply is not None:
            assert g.cpu.reg_read(arm.UC_ARM_REG_R1) == reply
        assert g.run(0x2D68CC, until=0x2D68D4) == eq
        assert g.stones == expected
        assert g.half(pouch+28) == 0
    assert g.half(pouch+32) == 0

    # Charge 3 uncoated bow, 200 attack and a 50% physical hitzone.
    # Truncate 1.85 * 0.5 * 1.5 * 2 separately => +2.
    contact, owner, setup = alloc(300), alloc(6000), alloc(128)
    byte(eq+1236, 10)
    half(eq+800, 200)
    g.put(contact+12, owner)
    byte(contact+16, 2)
    g.put(contact+48, 0x200001)
    half(contact+56, 50)
    byte(contact+109, 1)
    g.put(contact+112, actor)
    g.put(owner+4972, setup)
    g.put(setup+4, 52)
    g.put(setup+12, actor)
    byte(setup+17, 3)
    g.put(STACK+0x38, alloc(16))

    def bits(value):
        return struct.unpack("<I", struct.pack("<f", value))[0]

    for on, x, y, result in ((0, 0., 0., 0), (0, .125, 0., 1), (0, 10., 3., 21),
                              (1, 10., 3., 23), (1, .125, 0., 2)):
        assert g.run(setter, 535, on)
        for reg, val in ((5, actor), (6, contact), (9, alloc(16)), (11, alloc(16))):
            g.cpu.reg_write(arm.UC_ARM_REG_R0+reg, val)
        for reg, val in ((16, x), (18, .5), (20, y)):
            g.cpu.reg_write(arm.UC_ARM_REG_S0+reg, bits(val))
        got = g.run(0x1774F8, until=0x177524)
        assert got == result, (first, on, x, y, got, result)
        assert g.cpu.reg_read(arm.UC_ARM_REG_S16) == bits(x*2)
        assert g.cpu.reg_read(arm.UC_ARM_REG_S20) == bits(y*.5)
        assert g.cpu.reg_read(arm.UC_ARM_REG_SP) == STACK
    print("PASS", "MH4G first" if first else "Adam first", "19 Wystone IDs, F4750, GU56, bow, minimum and split totals")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("core", type=Path)
    parser.add_argument("--paired", type=Path, default=HERE.parent)
    parser.add_argument("--items", type=Path, default=ITEMS)
    args = parser.parse_args()
    data = args.core.read_bytes()
    assert hashlib.sha256(data).hexdigest() == DIGEST
    for first in (True, False):
        play(args, data, first)
