"""Replay category 74 in the Vita ELF against the decoded PC weapon and shape tables."""

import argparse
from pathlib import Path
import struct
import sys

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO / "tools"), str(REPO / "plugins/great-sword-extreme/tests")]
from mhfz_dat import load_dat
from verify_assets import MEM, Machine


# Vita weapon id, PC melee weapon row with three slots, primary shape selectors.
# The position in this list (one-based) is the category 74 argument.
WEAPONS = (
    (4, 13511, (6, 7, 23, 28, 29)),
    (3, 13529, (5, 30, 31)),
    (0, 13517, (0, 24, 39)),
    (7, 13520, (0, 32, 33)),
    (6, 13514, (9, 10, 11, 34, 35)),
    (2, 13523, (3, 4, 26, 37)),
)
ORDER = (2, 1, 0, 3, 4)


def verify(vita, dat):
    data = load_dat(dat)

    def word(off):
        return struct.unpack_from("<I", data, off)[0]

    directory, params, melee = map(word, (0xD8, 0x65C, 0x7C))
    assert (directory, params, melee) == (0x18F1180, 0xE57C20, 0x987B20)
    assert all(struct.unpack_from("<h", data, params + 228 * w + 200)[0] == 25 for w in range(14))

    def pointer(shape, reach):
        return word(directory + 32 * shape + 4 * reach)

    def records(shape, reach):
        pos = pointer(shape, reach)
        rows = []
        while data[pos:pos + 2] != b"\xff\xff":
            rows.append(struct.unpack_from("<HHII7f", data, pos))
            assert len(rows) <= 3
            pos += 40
        return rows

    # FZ node 14, capsule, radius and local Z endpoints. Extreme long has a gap.
    blade = ((49, 30, 80), (45, 20, 20), (30, 10, 10), (49, 30, 140), (60, 170, 240))
    for reach, (radius, start, end) in enumerate(blade):
        assert records(6, reach) == [(14, 1, 0, 0, radius, 0, 0, start, 0, 0, end)]
    for shape in (7, 23, 28, 29, 22, 1):  # SnS shield, lance shield, GS kick
        assert all(records(shape, i) == records(shape, 0) for i in range(1, 8))
    for _, _, shapes in WEAPONS[1:]:
        for shape in shapes:
            base, long, longest = (records(shape, i) for i in (0, 3, 4))
            assert base != long and long != longest, shape

    m = Machine(vita, thumb=True)
    assert m.c.mem_read(0x82585A80, 5) == bytes(ORDER)
    bank, actor, ctx, cost, shapes, weapons = (MEM + i * 0x10000 for i in range(1, 7))
    m.put(0x82BB48C0, bank)
    m.put(0x82C3B320, ctx)
    m.c.mem_write(ctx + 9215, b"\x01")
    m.put(bank + 0x7C, weapons)
    m.put(bank + 0x65C, cost)
    m.c.mem_write(cost, data[params:params + 228 * 14])
    m.put(bank + 0xD8, shapes)
    # 816D815C returns the PC file offset unchanged. No shape pointer is dereferenced by Vita.
    m.c.mem_write(shapes, data[directory:directory + 42 * 32 + 4])
    m.put(0x82BB33D8, 0)
    # Only the imported libc abs is replaced. Slot count and weapon id run in the ELF.
    m.trap(0x823D20A0, lambda x, *_: abs(struct.unpack("<i", struct.pack("<I", x))[0]))
    item, slots = actor + 1024, actor + 2336
    for arg, (w, row, selectors) in enumerate(WEAPONS, 1):
        src, dst = melee + 52 * row, weapons + 52 * row
        assert data[src + 3] == w and data[src + 28] == 0
        m.c.mem_write(dst, data[src:src + 52])
        m.c.mem_write(actor + 3, bytes([w]))
        m.c.mem_write(item + 1, struct.pack("<BH", 6, row))
        assert m.call(0x81843026, item) == w and m.call(0x816D5C58, item) == 3
        for base in range(8):
            # Sweep all reach values independently of which weapons the player owns.
            m.c.mem_write(dst + 28, bytes([base]))
            for layers in range(4):
                for i in range(3):
                    # Distractors use the wrong parameter or the wrong category.
                    keys = [74, 74, 63]
                    args = [arg % 6 + 1, arg % 6 + 1, arg]
                    if i < layers:
                        keys[i], args[i] = 74, arg
                    m.c.mem_write(slots + 16 * i, struct.pack("<8H", *keys, *args, 0, 0))
                effective = ORDER[min(4, ORDER.index(base) + layers)] if base in ORDER else base
                case = w, base, layers
                assert m.call(0x816D7ED4, slots, item) == layers, case
                assert m.call(0x816D8016, item, slots) == effective, case
                raw = m.call(0x816D81D4, actor, 200, 0, 0)
                assert raw == (175 if effective != base else 200), case
                for shape in selectors:
                    assert m.call(0x816D815C, actor, shape, 0) == pointer(shape, effective), (case, shape)
        print(f"Vita 74/{arg} w{w:02} PC row {row}: 8 reaches x 0..3 layers, shapes {selectors}, cost passed")

    # Real 63/1 and 74/1 slots, 87/1 creation, table selection and first update.
    # Stand in for the object pool, scene checks, hit serial, attributes and AV.
    wave, work, settings, counts = (MEM + i * 0x10000 for i in range(7, 11))
    m.put(bank + 16, counts)
    m.c.mem_write(counts, data[word(16):word(16)+700])
    m.put(bank + 1836, settings)
    m.c.mem_write(settings, data[word(1836):word(1836)+198*32])
    m.c.mem_write(actor + 3, b"\x04")
    m.c.mem_write(item + 1, struct.pack("<BH", 6, 13511))
    m.c.mem_write(weapons + 52*13511 + 28, b"\0")
    m.put(0x823D43DC, 0x823D43E0)
    m.trap(0x823D2010, lambda d, s, n, _: m.c.mem_write(d, bytes(m.c.mem_read(s, n))) or d)
    m.trap(0x81DBAD70, lambda *_: wave)
    for addr in (0x8182B03C, 0x81EC73D0, 0x81F1A07C, 0x81F1A0E4, 0x816F28AE,
                 0x8114690C, 0x81EC7692, 0x8182D3CC, 0x816D84FE, 0x8182B4AA):
        m.trap(addr, lambda *_: 0)
    for addr in (0x81919CAE, 0x81919D28):
        m.trap(addr, lambda *_: 0xffff)
    m.trap(0x81F4963A, lambda _, effect, selector, __: emitted.append((effect, selector)) or 0)
    for n in range(4):
        for vacuum in (False, True):
            emitted = []
            for j in range(3):
                m.c.mem_write(slots + 16*j, struct.pack("<8H", 74 if j < n else 0,
                              63 if j == 0 and vacuum else 0, 0, 1, 1, 0, 0, 0))
            assert m.call(0x816D815C, actor, 6, 0) == pointer(6, (0, 3, 4, 4)[n])
            m.c.mem_write(wave, bytes(416))
            m.c.mem_write(work, bytes(100))
            m.put(wave+28, work)
            assert m.call(0x81E97DDC, actor) == (wave if vacuum else 0)
            if not vacuum:
                continue
            assert struct.unpack("<2H", m.c.mem_read(wave+4, 4)) == (87, 1)
            m.call(0x81E98E8A, wave)
            assert emitted == [(3013, 10)]
            assert struct.unpack("<3f", m.c.mem_read(wave+56, 12)) == (0., 100., 0.)
            assert struct.unpack("<H", m.c.mem_read(wave+148, 2)) == (16,)  # 17 minus first tick
            assert struct.unpack("<I", m.c.mem_read(wave+160, 4)) == (0x8279B330,)
            assert struct.unpack("<f", m.c.mem_read(0x8279B330+12, 4)) == (200.,)
            assert struct.unpack("<f", m.c.mem_read(wave+236, 4)) == (1.,)
            assert struct.unpack("<f", m.c.mem_read(wave+88, 4)) == (10.,)
            assert struct.unpack("<H", m.c.mem_read(wave+108, 2)) == (16,)
            m.call(0x81E98E8A, wave)
            assert emitted == [(3013, 10)]
    print("Vita SnS 63/1 on/off x Azure 0..3: blade reach changes, wave r200 x1, speed 10, MV16, one 3013:10")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vita", type=Path)
    parser.add_argument("dat", type=Path)
    args = parser.parse_args()
    verify(args.vita, args.dat)
