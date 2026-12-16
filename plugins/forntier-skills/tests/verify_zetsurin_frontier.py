"""Check PC T067, Vita E289 and the T091 name collision."""
import argparse
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frontier_resistance import setup, arm, UC_HOOK_CODE
from verify_lion_frontier import HUNTER, DATA, STOP


def main(elf, dat):
    # Assume neutral arena, extra stamina levels, buffs and debuffs.
    vm, data, put, run, effects = setup(elf, dat, (
        0x81898A2C, 0x819026B2, 0x817CBDC2, 0x8164DDE2, 0x8181DC60, 0x8182B5C6, 0x8186A038))
    for system, row, expected in [(67, 156, (0, 184, 184, 289)), (91, 176, (0, 219, 219, 359))]:
        assert struct.unpack_from("<H", data, 0xC7D600 + row * 34)[0] == system
        vm.mem_write(0x82D97028 + 2 * system, struct.pack("<H", row))
        assert tuple(run(0x81145D94, system, x) for x in (9, 10, 19, 20)) == expected
    rows = [struct.unpack_from("<3I", data, 0xC7A760 + 28 * i) for i in range(382)]
    assert [(i, p) for i, (p, kind, c) in enumerate(rows) if kind == 1 and c == 289] == [
        (83, 517), (358, 512)]
    assert not any(p == 289 and kind == 1 for p, kind, _ in rows)

    # PC directory -4 relative to this Vita field. Check both parameter arrays.
    p, = struct.unpack_from("<I", data, 0x928)
    assert p == 0xCCDCC0
    assert struct.unpack_from("<2f", data, p + 276) == (.75, .5)
    assert struct.unpack_from("<2I", data, p + 308) == (2, 2)
    put(DATA + 0x92C, DATA + p)
    vm.mem_write(HUNTER + 18, bytes([1]))

    def local(cpu, *_):
        cpu.reg_write(arm.UC_ARM_REG_R0, 1)

    # Resume just after the ownership call. Stop before the current-value writer.
    vm.hook_add(UC_HOOK_CODE, local, begin=0x81843C76, end=0x81843C76)
    for effect, level, cost, divisor in [(0, 0, 75, 1), (219, 0, 75, 1), (359, 0, 75, 1),
                                         (184, 1, 56, 2), (289, 2, 37, 2)]:
        effects.clear()
        if effect:
            effects.add(effect)
        assert run(0x8184352C, HUNTER) == level
        assert run(0x8184373A, HUNTER) == cost
        if effect == 289:
            assert [run(0x81843580, HUNTER, x) for x in (1, 74, 75, 76, 100)] == [0, 37, 37, 38, 50]
        vm.reg_write(arm.UC_ARM_REG_SP, STOP - 16)
        vm.reg_write(arm.UC_ARM_REG_R0, HUNTER)
        vm.reg_write(arm.UC_ARM_REG_R1, 0xFFFFFFFF)
        vm.emu_start(0x81843C37, 0x818439EC, count=500)
        assert vm.reg_read(arm.UC_ARM_REG_PC) == 0x818439EC
        assert vm.reg_read(arm.UC_ARM_REG_R1) == (-4096 // divisor) & 0xffffffff
        # Isolate the ordinary guard branch, after any prior cost adjustments.
        if effect != 184:
            for power in (1, 74, 75, 100):
                vm.reg_write(arm.UC_ARM_REG_R4, power)
                vm.reg_write(arm.UC_ARM_REG_R5, HUNTER)
                vm.emu_start(0x817453E5, 0x81745238, count=100)
                assert vm.reg_read(arm.UC_ARM_REG_PC) == 0x81745238
                assert vm.reg_read(arm.UC_ARM_REG_R4) == power // divisor
    print("PC T067/091, Vita E289 evade, ordinary guard and fixed-point drain passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("elf", type=Path)
    parser.add_argument("dat", type=Path)
    args = parser.parse_args()
    main(args.elf, args.dat)
