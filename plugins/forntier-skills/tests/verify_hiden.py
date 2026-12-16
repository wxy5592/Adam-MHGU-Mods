"""HID1 and FSK1 against the release NRO, standard SDK and GU 1.4."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from verify_skills import start
from verify_style import api_for, select_character
import kenshin
from lion import write
import lion_stats

WEAPONS = [1, 11, 0, 7, 2, 12, 3, 9, 4, 6, 10, 17, 8, 16]


def api(g):
    service = api_for(g, b"adam::HidenV1", b"HID1")
    read, change, rank = [g.get(service + i) for i in (0, 4, 8)]
    return (lambda w: g.run(read, w), lambda w, v: g.run(change, w, v),
            lambda w: g.run(rank, w))


def verify_shared(sdk):
    import gouhou
    from verify_levels import select
    g = start(sdk)
    gouhou.setup(g)
    write(g, g.eq + 1236, "B", 1)
    read, change, rank = api(g)
    def protected():
        return bool(g.run(0x2F1918, g.actor, 43, 0, 1))
    assert change(1, 3) and not protected()
    assert change(1, 4) and protected()
    select(g, "豪放", "豪放+3")
    assert change(1, 0) and protected()
    select(g, "豪放", "关")
    assert not protected()
    # A missing roar source invalidates the complete root, not an unrelated
    # lower rank for the same weapon. Keep the saved rank.
    g = start(sdk, missing=0x2F1918)
    write(g, g.eq + 1236, "B", 1)
    read, change, rank = api(g)
    assert change(1, 4) and read(1) == 4 and not rank(1)
    assert change(1, 3) and rank(1) == 3
    print("E288 final-source removal and missing roar isolation passed")


def verify(sdk):
    g = start(sdk)
    read, change, rank = api(g)
    assert all(read(w) == 0 for w in WEAPONS)
    for w in (5, 13, 14, 15, 18, 256, 0xFFFFFFFF):
        assert read(w) == 0xFFFFFFFF and not change(w, 4) and not rank(w)
    for value in (5, 7, 8, 9, 10, 11, 12, 13, 16, 0xFFFFFFFF):
        assert not change(1, value)
    kenshin.setup(g)
    lion_stats.prepare(g)
    registry = api_for(g, b"mhgu::WeaponRegistryV9", b"WPN9")
    custom = 0
    g.stub(g.get(registry + 4), lambda *_: custom)

    def equip(w):
        nonlocal custom
        custom = 0x10000 + w if w >= 16 else 0
        write(g, g.eq + 1236, "B", 0 if custom else w)

    def attack(actor, eq):
        # Keep GU E3FF8 (including the Adam panel callback) and neutralize
        # native category-specific raw adjustments for this controlled input.
        write(g, eq + 830, "h", 240)
        g.run(0xE3FF8, eq + 4, actor)
        return g.half(eq + 830)

    for w in WEAPONS:
        equip(w)
        for level in range(5):
            value = level
            assert change(w, value) and read(w) == value
            assert rank(w) == level, (w, value, rank(w), g.logs[-4:])
            assert not rank(1 if w != 1 else 0)
            factor = ([100, 80, 100, 120, 130] if w == 1 else
                      [100, 80, 100, 110, 130] if w in (4, 6, 10) else
                      [100, 80, 100, 110, 120])[level]
            got = attack(g.actor, g.eq)
            assert got == 240 * factor // 100, (w, value, got)
            assert attack(g.remote, g.lion_remote_eq) == 240
            if w not in (4, 6, 10):
                assert g.run(0x2864C4, g.actor, 87) == int(level >= 2)
                assert g.run(0x26FE08, g.eq, 83) == 0
            assert g.run(0x2864C4, g.actor, 166) == int(w == 4 and level >= 2)
        assert change(w, 4)
    print("All 56 roots, /100 attack, custom carriers, local only, E033/367/457 passed")

    equip(7)
    for gauge in (0, 99, 100, 101, 0):
        g.put(g.actor + 10112, gauge)
        assert g.run(g.symbols["skills_lookup"], g.actor, 85, 0x2AD32C) == int(gauge >= 100)
    # All ranks remain saved at 4. Unknown custom classes share the GS
    # carrier. A wide ID must not alias GS or Tonfa via its low byte either.
    for w in (13, 14, 18, 19, 0x100, 0x111, 0xFFFF):
        equip(w)
        assert all(not rank(k) for k in WEAPONS)
        assert attack(g.actor, g.eq) == 240
        assert not g.run(0x2864C4, g.actor, 87)
        assert not g.run(0x26FE08, g.eq, 83)
    equip(0)
    write(g, g.get(0x1885B58) + 40028, "B", 1)
    assert rank(0) == 0 and read(0) == 4
    write(g, g.get(0x1885B58) + 40028, "B", 0)
    assert rank(0) == 4
    for i, w in enumerate(WEAPONS):
        assert change(w, i % 5)
    select_character(g, 1)
    assert all(read(w) == 0 for w in WEAPONS)
    assert change(0, 4)
    # Build a pre-1.26.2 FSK1 in memory. Set every retired bit, preserving
    # all 14 independently chosen base ranks and a separate character.
    import struct
    files = dict(g.files)
    path = next(p for p in files if p.endswith("05-forntier-skills-0.bin"))
    words = list(struct.unpack("<35I", files[path]))
    for i in range(14):
        bit = 408 + 3 * i
        words[2 + bit // 32] |= 1 << (bit % 32)
    checksum = words[0] ^ words[1]
    for word in words[2:-1]:
        checksum = ((checksum << 5) & 0xFFFFFFFF | checksum >> 27) ^ word
    words[-1] = checksum
    files[path] = struct.pack("<35I", *words)
    cold = start(sdk, files=dict(files), reverse=True)
    read, change, rank = api(cold)
    assert cold.files[path] == files[path]
    for i, w in enumerate(WEAPONS):
        assert read(w) == (i % 5)
    for w in (2, 6):
        write(cold, cold.eq + 1236, "B", w)
        assert rank(w) == 4
        assert not change(w, 12) and read(w) == 4
    assert change(1, 1)
    saved = struct.unpack("<35I", cold.files[path])
    for i in range(14):
        bit = 408 + 3 * i
        assert not saved[2 + bit // 32] & (1 << (bit % 32))
    select_character(cold, 1)
    assert read(0) == 4 and read(1) == 0
    select_character(cold, 2)
    assert all(read(w) == 0 for w in WEAPONS)
    print("Katana E293, Prowler, IG/CB/accel axe, unknown custom IDs, three slots, reverse reload passed")


if __name__ == "__main__":
    verify_shared(Path(sys.argv[1]))
    verify(Path(sys.argv[1]))
