"""Exercise the real XR armor and Hagyoku skill queries after Forge init."""
import argparse
import sys
from pathlib import Path
from unittest.mock import patch

from unicorn import UC_HOOK_CODE

sys.path.insert(0, str(Path(__file__).parent))
from verify_monster_compat import NX, api_for, game, gap, skills, tick, write


# Preserve em164's high guest address from the affected 0.23.5 launch.
XR, BOW, HBG, X = 0xF11B0000, 0xA700000, 0xA800000, 0xA400000
ENTRY = {XR: 0xB534, BOW: 0x2D08, HBG: 0x4138, X: 0x2590}
TAIL = {XR: 0xB68C, BOW: 0x2D94, HBG: 0x4194}
SITE = 0x2864C4


def loaded(args, order, **options):
    style = args.xr / "霸玉风格" / NX
    paths = {
        XR: args.xr / "mhxr-monsters" / NX / "em164_landconquest_lagiacrus.nro",
        BOW: style / "hagyoku_bow.nro",
        HBG: style / "hagyoku_hbg.nro",
        X: args.x / NX / "hc_espinas_gear.nro",
    }
    g = game(args, query_plugins=[(paths[base], base) for base in order], **options)
    assert g.chains[SITE][:len(order)] == [base + ENTRY[base] for base in order]
    return g


def check_armor(g):
    # No em164 callbacks are stubbed. +B098 checks the actual drawn flag,
    # actor identity and all five GU armor slots through the native +A028.
    lookup = lambda skill: g.run(SITE, g.actor, skill)
    assert not lookup(1)
    for n in range(5):
        write(g, g.eq + 0x48 + n*44, "HH", (n+1) | (3 << 5), 50000)
    write(g, g.actor+0x2749, "B", 1)
    assert g.run(XR+0xA028, g.actor, 4) == 5
    assert g.run(XR+0xB098, g.actor) == 1
    for skill in (1, 3, 5, 7, 10, 11, 12, 13, 14, 15, 23, 26, 27, 60, 311):
        assert lookup(skill) == 1, skill
    assert not lookup(2) and not lookup(312)
    write(g, g.actor+0x2749, "B", 0)
    assert not lookup(1)
    write(g, g.actor+0x2749, "B", 1)
    write(g, g.eq+0x48, "H", 1 | (2 << 5))
    assert g.run(XR+0xA028, g.actor, 4) == 4 and not lookup(1)
    write(g, g.actor+0x2749, "B", 0)


def check_styles(g, order):
    # Only the current stance owner is supplied by this fixture. Run the
    # controllers' own scope checks and native fallback for every query.
    for base, slot, granted, others in (
        (BOW, 0x21D00, (147, 152), (10, 14, 153)),
        (BOW, 0x21D04, range(10, 15), (9, 15, 147, 152)),
        (HBG, 0x20080, range(10, 15), (9, 15, 147, 152)),
    ):
        if base not in order:
            continue
        for owner, expected in ((g.remote, 0), (g.actor, 1), (0, 0)):
            g.put(base+slot, owner)
            for skill in granted:
                assert g.run(SITE, g.actor, skill) == expected, (base, slot, skill, owner)
            for skill in others:
                assert g.run(SITE, g.actor, skill) == 0


def check_x(g):
    # Model X's equipment lookup for a qualifying weapon. Its predicate,
    # ID filter, bitset and return branch all execute in the real NRO.
    def record(out, *_):
        g.put(out, 0)
        write(g, out+4, "H", 0xA228)
        return 0

    g.stub(X+0x5268, lambda *_: 1)
    g.stub(X+0x5290, record)
    for weapon, result in ((0, 0), (7, 1), (0, 0)):
        g.put(g.actor+5104, weapon)
        assert g.run(SITE, g.actor, 87) == result


def exercise(args, order):
    g = loaded(args, order)
    assert api_for(g, b"adam::HearingRanksV1", b"HRK1")
    name = g.alloc(32)
    g.cpu.mem_write(name, b"adam::WindRanksV1\0")
    assert not g.run(0x7AEF68, g.run(0x7CBDB4, name, 0xFFFFFFFF) & 0x7FFFFFFF)
    gap.setup(g)
    gap.weapon(g, 10)
    gap.choose(g)
    tick(g)
    write(g, g.gap+12, "f", 30.)
    gap.charge(g, (48, 96, 144))
    # A neutral query must traverse each detour once before reaching GU.
    seen, handles = [], []
    expected = list(reversed(g.chains[SITE])) + [SITE+8]
    for site in expected:
        handles.append(g.cpu.hook_add(UC_HOOK_CODE, lambda _, pc, *_a: seen.append(pc),
                                      begin=site, end=site))
    assert g.run(SITE, g.actor, 312) == 0
    assert seen == expected, (seen, expected)
    for handle in handles:
        g.cpu.hook_del(handle)
    if XR in order:
        check_armor(g)
    check_styles(g, order)
    if X in order:
        check_x(g)
    print("OK, HRK1 only, E523 48/96/144 and queries", *map(hex, seen))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mods", type=Path)
    parser.add_argument("mh3g", type=Path)
    parser.add_argument("x", type=Path)
    parser.add_argument("xr", type=Path)
    parser.add_argument("--previous", type=Path, help="old combat build directory")
    args = parser.parse_args()
    if args.previous:
        with patch.multiple(skills, PLUGIN=args.previous/"frontier_skills.nro", BUILD=args.previous):
            loaded(args, [XR], expect_refusal=True)
            print("Old build with 3G and XR, no X: reproduced 64 x 0x400")
    for order in ([XR], [BOW], [HBG], [XR, BOW, HBG, X], [X, HBG, XR, BOW],
                  [X, XR, BOW, HBG], [X, BOW, HBG, XR]):
        exercise(args, order)
    for base in (XR, BOW, HBG):
        for offset in (0x40, ENTRY[base], TAIL[base]):
            def corrupt(g):
                g.put(base+offset, g.get(base+offset) ^ 1)
            g = loaded(args, [base], tamper=corrupt, expect_refusal=True)
            assert g.get(SITE) == 0xE51FF004 and g.get(SITE+4) == base+ENTRY[base]
            print("Rejected altered image, detour intact", hex(base), hex(offset))


if __name__ == "__main__":
    main()
