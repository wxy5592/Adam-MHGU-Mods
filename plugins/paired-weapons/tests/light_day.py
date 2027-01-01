"""GU 1.4 w06. Exercise day 9, E523 and older in-memory FWP1 saves."""
import argparse
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_components import setup, api_for, API, BASE, PLUGIN, ROOT, SETTER
from verify_menu import PATH, adam
from verify_style import select_character
from verify_skills import start, symbols
import gap


def legacy(sdk):
    # The highest two active options in the old UI are 755 and 756.
    # Exercise unrelated settings as well as a valid DB01 invalidation tail.
    words = [0] * 32
    for bit in (2, 261, 280, 360, 530, 531, 755, 756):
        words[bit // 32] |= 1 << (bit % 32)
    words[-8:] = (1, 20, 31, 88, 99, 2, 3, 0x80000000)
    checksum = int.from_bytes(b"FWP1", "little")
    for word in words:
        checksum = ((checksum << 5 | checksum >> 27) & 0xffffffff) ^ word
    record = struct.pack("<4sI33I", b"FWP1", 0, *words, checksum)
    g = setup(sdk, 12, False, {PATH: record})
    query = g.get(api_for(g, API, b"WFL1"))
    assert g.run(query, 261) and g.run(query, 280)
    assert all(not g.run(query, i) for i in range(270, 279))
    assert not g.run(query, 757) and not g.run(query, 758)
    assert g.run(SETTER, 757, 1) and g.run(SETTER, 758, 1)
    saved = g.files[PATH]
    assert len(saved) == 140 and saved[:100] == record[:100]
    assert saved[104:136] == record[104:136]
    assert struct.unpack_from("<I", saved, 100)[0] == words[23] | 3 << 21
    select_character(g, 1)
    assert not g.run(query, 757) and not g.run(query, 758)
    for mask in (4, 8, 12):
        g = setup(sdk, mask, True, {PATH: saved})
        query = g.get(api_for(g, API, b"WFL1"))
        assert g.run(query, 757) == bool(mask & 4)
        assert g.run(query, 758) == bool(mask & 8)
        assert g.files[PATH] == saved
    assert g.run(SETTER, 757, 0) and g.run(SETTER, 758, 0)
    assert g.files[PATH] == record
    assert g.run(SETTER, 278, 1)
    for mask in (4, 8, 12):
        g = setup(sdk, mask, False, dict(g.files))
        query = g.get(api_for(g, API, b"WFL1"))
        assert g.run(query, 278) == bool(mask & 8)
    assert g.run(SETTER, 278, 0) and g.files[PATH] == record


def shots(sdk, reverse):
    def hooks(g):
        g.inline_hooks |= {0x4A30DC, 0x4A3164}
        g.grid_hooks |= {0x4A30DC, 0x4A3164}

    g = start(sdk, paired=PLUGIN, reverse=reverse, registration_host=hooks)
    shoot = gap.setup(g)
    gap.weapon(g, 6)
    style = 19
    service = api_for(g, b"mhgu::StyleRegistryV4", b"SRG4")
    g.stub(g.get(service + 4), lambda w, *_: style if w == 6 else 0)
    so = ROOT / "target/armv7a-none-eabi/release/libpaired_weapons.so"
    bridge = dict(symbols(so, BASE))["next_collide"]
    # GU 16C0C0 -> 170968 -> HXR1. Replace only the geometry and monster
    # prechecks between the real Adam collision wrapper and the HXR1 claim.
    # Pass the real manager, hit, enemy, and zeros for the five unused args.
    caller = g.alloc(48)
    g.cpu.mem_write(bridge, struct.pack("<2I", 0xE51FF004, caller))
    g.cpu.mem_write(caller, struct.pack(
        "<10I", 0xE92D4010, 0xE3A03000, 0xE3A04000, 0xE92D0018, 0xE92D0018,
        0xE59FC008, 0xE12FFF3C, 0xE28DD010, 0xE8BD8010, g.skill_contact,
    ))
    g.skill_contact = 0x16C0C0
    assert shoot() == (150, 150)
    assert g.run(SETTER, 757, 1)
    assert shoot() == (150, 170)
    assert shoot(raw=13) == (19, 22)
    assert shoot(raw=500) == (700, 700)
    assert shoot(age=12) == (150, 170)
    for kwargs in ({"remote": True}, {"kind": 29}, {"kind": 66}, {"secondary": 1},
                   {"family": 48}, {"flags": 0x18001}):
        assert shoot(forced=12, **kwargs) == (100, 100)
    assert shoot(forced=13) == (100, 100)
    assert shoot(6, forced=12) == (100, 100)
    for i, mask, expected in ((22, 1, 43), (24, 2, 43), (26, 4, 43),
                              (38, 0x20000, 43), (44, 0x20000, 43),
                              (22, 0, 36), (22, 8, 36), (12, 1, 36)):
        assert shoot(i, forced=12, status=mask, buildup=36) == (100, 100)
        assert g.buildup == expected, (i, mask, g.buildup)
    style = 0
    assert shoot() == (150, 150)
    assert shoot(22, forced=12, status=1, buildup=36) == (100, 100)
    assert g.buildup == 36
    style = 19
    gap.choose(g)
    gap.tick(g)
    assert shoot(age=11) == (150, 214)
    assert shoot(age=12) == (150, 170)
    assert shoot(raw=13) == (19, 27)
    assert shoot(raw=500) == (700, 700)
    assert shoot(3, 21) == (150, 214)
    assert shoot(3, 22) == (150, 170)
    assert shoot(9, 8) == (150, 214)
    assert g.run(SETTER, 531, 1)
    for index in (6, 7, 8):
        assert shoot(index, 7) == (150, 214)
        assert shoot(index, 8) == (150, 170)
    assert g.run(SETTER, 531, 0)
    assert shoot(6, forced=12) == (100, 100)
    assert g.run(SETTER, 757, 0)
    assert shoot() == (150, 160)
    assert shoot(age=12) == (150, 150)
    band = g.get(api_for(g, b"adam::LightBowgunDayBandV1", b"LDB1"))
    assert not g.run(band, 1, 170)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("--adam-sdk", type=Path, default=adam.PLUGIN)
    args = parser.parse_args()
    sdk, adam.PLUGIN = args.sdk, args.adam_sdk
    legacy(sdk)
    for reverse in (False, True):
        shots(sdk, reverse)
    print("GU w06 FWP1, WFL1, LDB1/E523, ordinary and converted pellets, status and both NRO orders passed")
