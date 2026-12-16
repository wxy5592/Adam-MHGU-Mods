"""Replay the installed styles' gates, GU settlement and chained Switch Axe hops."""
from hashlib import sha256
from pathlib import Path
import argparse
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from verify_skills import start
from verify_style import SAVE, character_save, load_registered_style, setup_controller
from zetsurin import DISCRETE, DRAIN, setup, skill, write, menu

# Matching local ARM NROs, soft-float has_evade_stamina(actor, 150.f).
GATES = (
    ("dual_blades_extreme", "800e333340c59ea4", 0x12854),
    ("great_sword_extreme", "dfdbbbf84ff54258", 0x17D38),
    ("gunlance_extreme", "20c26226f104307b", 0x1D258),
    ("long_sword_extreme", "c15d90b54e83a922", 0x1D1C4),
    ("sword_shield_extreme", "5dddc7b2831afb3b", 0xE988),
    ("tonfa", "7e3b3cbd0cfbea13", 0x26558),
    ("magnet_spike", "a167fb3d79f42399", 0x31EAC),
    ("switch_axe_extreme", "9d81c0b172c08ef4", 0x1CD48),
)


BRIDGE = bytes.fromhex("101a00ee0010a0e312ff2fe100c090e590c09ce5")


def reserve(g):
    return struct.unpack("<ff", g.cpu.mem_read(g.actor + 5088, 8))


def verify(sdk, plugins, *, debit=75., minimum=75.):
    g = start(sdk)
    setup(g)
    menu.set_garou(g)
    # mhgu_style_stamina (vmov s0,r1; mov r1,#0; bx r2), then movement_rate.
    for i, (name, digest, offset) in enumerate(GATES):
        path = plugins / (name + ".nro")
        nro = path.read_bytes()
        assert sha256(nro).hexdigest().startswith(digest), path
        assert nro.count(BRIDGE) == 1
        base = 0x9500000 + i * 0x200000
        g.load(path, base)
        gate, spend = base + offset, base + nro.index(BRIDGE)
        for on, threshold in ((False, 150.), (True, minimum), (False, 150.)):
            menu.set_batsunou(g, on)
            for left in (threshold - .01, threshold, 74.5, 75., 150.):
                write(g, g.actor + 5088, "ff", left, 150.)
                assert g.run(gate, g.actor, 0x43160000) == int(left >= threshold)
                if left >= threshold:
                    g.run(spend, g.actor, 0xC3160000, DISCRETE)
                    assert reserve(g) == (max(0., left - (debit if on else 150.)), 150.)
            if on:
                for left, expected in ((12.49, 0), (12.5, 1)):
                    write(g, g.actor + 5088, "ff", left, 150.)
                    assert g.run(gate, g.actor, 0x41C80000) == expected
                # MOVW r1,#156 has the same meaning as MOV r1,#156 but a
                # different signature. An unknown caller must retain 75.
                mov = struct.pack("<I", 0xE3A0109C)
                site = base + nro.index(mov, offset, offset + 104)
                g.put(site, 0xE300109C)
                write(g, g.actor + 5088, "ff", 74., 150.)
                assert not g.run(gate, g.actor, 0x43160000)
                g.put(site, 0xE3A0109C)
                assert g.run(gate, g.actor, 0x43160000) == int(74. >= minimum)
                write(g, g.remote + 5088, "ff", minimum, 150.)
                assert not g.run(gate, g.remote, 0x43160000)
                g.run(0x2A2560, g.actor, 0)
                write(g, g.actor + 5088, "ff", minimum, 150.)
                assert not g.run(gate, g.actor, 0x43160000)
                g.run(0x2A2560, g.actor, 1)
        skill(g, 156, True)
        write(g, g.actor + 5088, "ff", 74., 150.)
        assert not g.run(gate, g.actor, 0x43160000)
        skill(g, 156, False)
        print(name, f"evade threshold {minimum:g} and GU debit {debit:g}, on/off passed")
    for drain in (False, True):
        switch_axe(sdk, plugins / "switch_axe_extreme.nro", drain, debit=debit, minimum=minimum)


def switch_axe(sdk, path, drain, *, debit=75., minimum=75.):
    g = start(sdk, files={SAVE: character_save({8: 13})})
    a = g.actor
    g.put(a, 0x174D838)
    setup(g)
    menu.set_garou(g)
    menu.set_batsunou(g)
    write(g, g.eq + 1236, "B", 8)
    write(g, a + 4, "B", 1)
    write(g, a + 5078, "hhh", 100, 150, 100)
    g.put(0x188AD90, g.alloc(512))
    g.put(g.get(0x188AD90) + 164, g.alloc(4096))
    base = 0x9500000
    tick = g.style_update(load_registered_style(g, path, base=base))
    set_action = setup_controller(g, a)
    # Keep the real skill, stamina, drawn flag and input-strength routines.
    for addr in (0x2864C4, 0x2A2560, DRAIN, 0x283238, 0x27F5D0, 0x27E608):
        g.cpu.hook_del(g.traps.pop(addr))
    g.stub(0x27F5D0, lambda *_: 0x4000)
    for addr in (0x2A645C, 0x2DF834, 0x2DF9D0):
        g.stub(addr, lambda *_: 0)
    g.put(a + 240, g.alloc(128))
    g.put(a + 13100, 100)
    inputs = g.alloc(40)
    write(g, a + 1284, "f", 180.)
    write(g, a + 5088, "ff", 150., 150.)
    g.run(0x2A2560, a, 1)
    # Synthetic one-tick charge drain, not part of the side hop.
    if drain:
        bridge = path.read_bytes().index(BRIDGE)
        g.run(base + bridge, a, 0xBF800000, DRAIN)
        assert reserve(g) == (149.5, 150.)
    write(g, a + 28, "f", 2.)
    set_action(16, 0x8000 + 37)
    # Start in the first side hop. Request B on the same side through
    # the chain window. No refill or reset of the actor between the hops.
    first = 150. - .5 * drain - debit
    for n in range(0, 31, 2):
        g.put(inputs, 8 if n > 8 and n % 4 == 0 else 0)
        write(g, inputs + 32, "Hh", 0x4000, 100)
        write(g, a + 5132, "H2xh", 0x8000, 100)
        write(g, a + 1280, "f", n)
        g.run(tick, a, inputs)
        expected = first - (debit if n >= 28 and first >= minimum else 0.)
        assert reserve(g) == (max(0., expected), 150.), (n, reserve(g))
    print(f"Switch Axe pre-drain {0.5 * drain:g}, first {first:g}, after second input {reserve(g)[0]:g}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("plugins", type=Path)
    parser.add_argument("--quest", type=Path, help="GU romfs/nativeNX/arc/player/quest for retail B rows")
    args = parser.parse_args()
    verify(args.sdk, args.plugins)
    if args.quest:
        import zetsurin_native
        zetsurin_native.verify(args.sdk, args.plugins / "switch_axe_extreme.nro", args.quest)
