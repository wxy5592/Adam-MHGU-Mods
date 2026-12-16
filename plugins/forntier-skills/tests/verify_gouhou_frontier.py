"""Replay T156, compound enumeration and the Vita resistance predicates with PC data."""
import argparse
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_lion_frontier import HUNTER
from frontier_resistance import setup

LEVELS = {
    0: ((), (), ()),
    399: ((92, 197, 145), (14, 15, 4), (18, 20, 26)),
    400: ((93, 197, 146), (14, 5, 15, 4, 21), (18, 20, 26)),
    401: ((288, 350, 349), (14, 5, 38, 15, 4, 21), (18, 20, 26, 46, 53, 54, 55)),
}


def main(elf, dat):
    vm, data, put, run, effects = setup(elf, dat)
    assert struct.unpack_from("<H12x6H", data, 0xC7D600 + 29 * 34) == (156, 10, 399, 15, 400, 20, 401)
    vm.mem_write(0x82D97028 + 156 * 2, struct.pack("<H", 29))
    assert [run(0x81145D94, 156, x) for x in (9, 10, 14, 15, 19, 20, 30)] == [
        0, 399, 399, 400, 400, 401, 401]

    scratch, output, contact = 0x101000, 0x105000, 0x106000
    for effect, (expected, sound_wind, tremor) in LEVELS.items():
        if effect:
            row = 63 + 3 * (effect - 399)
            for i, child in enumerate(expected):
                assert struct.unpack_from("<7I", data, 0xC7A760 + (row + i) * 28) == (
                    effect, 1, child, 0, 0, 0, 0)
            put(scratch + effect * 4, row)
            put(scratch + effect * 4 + 2140, 3)
        n = run(0x8102B1AE, scratch, effect, output, 16)
        assert struct.unpack("<" + "H" * n, vm.mem_read(output, n * 2)) == expected
        effects.clear()
        effects.update(expected)
        for addr, cases, accepted in (
            (0x81745FDA, (14, 5, 38, 15, 4, 21, 1), sound_wind),
            (0x81812F2C, (18, 20, 26, 46, 53, 54, 55, 165, 166, 167, 1), tremor),
        ):
            assert tuple(k for k in cases if run(addr, HUNTER, k)) == accepted
        for kind in (1, 4, 5, 14, 15, 18, 20, 21, 26, 38, 46, 53, 54, 55, 56):
            put(contact + 110, kind)
            assert run(0x8114B220, HUNTER, contact) == int(
                kind in tremor or (effect == 401 and kind == 56))
    print("PC T156 and Vita E399-401 thresholds, combinations, resistance and E529 exclusions passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("elf", type=Path)
    parser.add_argument("mhfdat", type=Path)
    args = parser.parse_args()
    main(args.elf, args.mhfdat)
