"""T148 thresholds, compound rows and E491 versus ordinary immunity."""
import argparse
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_lion_frontier import HUNTER
from frontier_resistance import setup


def main(elf, dat):
    # Substitute the secondary hunter record, unrelated item/context and buff
    # services. The incoming values, resistance predicates and writes are native.
    vm, data, put, run, effects = setup(elf, dat, (
        0x81818BF8, 0x8183EF72, 0x8183F006, 0x818D3148, 0x81039ECC,
    ))
    assert struct.unpack_from("<H12x6H", data, 0xC7D600 + 83 * 34) == (148, 10, 369, 20, 370, 30, 491)
    vm.mem_write(0x82D97028 + 148 * 2, struct.pack("<H", 83))
    assert [run(0x81145D94, 148, x) for x in (9, 10, 19, 20, 29, 30, 31)] == [
        0, 369, 369, 370, 370, 491, 491]
    scratch, output = 0x101000, 0x105000
    basic = (11, 2, 5)
    multi = basic + (17, 14, 199, 366, 386, 390, 388, 498, 503)
    for effect, row, children in ((370, 235, basic), (491, 213, multi)):
        for i, child in enumerate(children):
            assert struct.unpack_from("<7I", data, 0xC7A760 + (row + i) * 28) == (
                effect, 1, child, 0, 0, 0, 0)
        put(scratch + effect * 4, row)
        put(scratch + effect * 4 + 2140, len(children))
        n = run(0x8102B1AE, scratch, effect, output, 16)
        assert struct.unpack("<" + "H" * n, vm.mem_read(output, n * 2)) == children
    for effect in (0, 370, 491):
        effects.clear()
        effects.add(effect)
        assert run(0x81817AD2, HUNTER) == (effect == 491)
        assert run(0x81817ADE, HUNTER) == (effect != 0)
        # Only supply the parent ID to test direct E491 checks.
        vm.mem_write(HUNTER, bytes(4100))
        for source in (2158, 2166, 2180, 2188, 2236, 3196, 3200):
            vm.mem_write(HUNTER + source, struct.pack("<h", 10))
        run(0x81743CF4, HUNTER)
        def field(offset):
            return struct.unpack("<h", vm.mem_read(HUNTER + offset, 2))[0]
        assert field(2162) == 10  # stun is separate
        assert [field(x) for x in (2156, 2182, 2186)] == [0 if effect else 10] * 3
        assert all((field(x) > 0) == (effect != 491) for x in (2232, 3198, 3202))
    print("PC T148 and Vita E370/E491 thresholds, subskills, resistance and stun exclusion passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("elf", type=Path)
    parser.add_argument("mhfdat", type=Path)
    args = parser.parse_args()
    main(args.elf, args.mhfdat)
