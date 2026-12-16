"""Check T222, Focus and the directional predicate with the Vita ELF and PC data."""
from pathlib import Path
import argparse
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frontier_resistance import setup, arm, UC_HOOK_CODE
from verify_lion_frontier import HUNTER


def main(elf, dat):
    vm, data, put, run, effects = setup(elf, dat, (0x81849D88, 0x81849E08, 0x81818BF8))
    assert struct.unpack_from("<H12x4H", data, 0xC7D600 + 43 * 34) == (222, 10, 527, 15, 528)
    vm.mem_write(0x82D97028 + 444, struct.pack("<H", 43))
    assert [run(0x81145D94, 222, x) for x in (9, 10, 14, 15, 20, 30)] == [
        0, 527, 527, 528, 528, 528]
    scratch, output = 0x101000, 0x105000
    for skill, row, expected, times in (
        (0, 0, (), (9, 30, 40, 60)),
        (527, 371, (303, 219), (8, 27, 36, 54)),
        (528, 373, (302, 359), (7, 24, 32, 48)),
    ):
        for i, child in enumerate(expected):
            assert struct.unpack_from("<7I", data, 0xC7A760 + (row+i)*28) == (skill, 1, child, 0, 0, 0, 0)
        put(scratch + 4*skill, row)
        put(scratch + 4*skill + 2140, len(expected))
        n = run(0x8102B1AE, scratch, skill, output, 16)
        assert struct.unpack("<" + "H"*n, vm.mem_read(output, 2*n)) == expected
        effects.clear()
        effects.update(expected)
        assert tuple(run(0x818183F6, HUNTER, x) for x in (9, 30, 40, 60)) == times
    vm.mem_write(HUNTER + 3, b"\x01")
    assert run(0x8183E754, HUNTER) == 24

    # Supply E528 only for the selected owner. Keep the actual status gate,
    # source lookup, query argument and return branches.
    source = HUNTER + 4176
    def role(cpu, *_):
        if cpu.reg_read(arm.UC_ARM_REG_R0) == owner:
            effects.add(528)
        else:
            effects.discard(528)
    vm.hook_add(UC_HOOK_CODE, role, begin=0x81742AB4, end=0x81742AB4)
    for owner, flag, src, expected in (
        (HUNTER, 0, source, 0), (source, 0, source, 1),
        (source, 8, source, 0), (source, 0, 0, 0),
    ):
        put(HUNTER + 1564, flag)
        put(HUNTER + 3344, src)
        assert run(0x81742A20, HUNTER) == expected
    # Check the actual literal pair at 8180E00C, then the interval predicate.
    assert bytes(vm.mem_read(0x8180E00C, 20)) == bytes.fromhex(
        "0020c4f2982000ee100a0020c4f26a3000ee900a")
    for frame in (75.99, 76, 233.99, 234):
        vm.mem_write(HUNTER + 476, struct.pack("<f", frame))
        vm.reg_write(arm.UC_ARM_REG_S0, 0x42980000)
        vm.reg_write(arm.UC_ARM_REG_S1, 0x436a0000)
        assert run(0x81733346, HUNTER, 0) == int(76 <= frame < 234)
    print("PC T222 and Vita E527/528 combinations, timer, attacker and recovery bounds passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("elf", type=Path)
    parser.add_argument("dat", type=Path)
    args = parser.parse_args()
    main(args.elf, args.dat)
