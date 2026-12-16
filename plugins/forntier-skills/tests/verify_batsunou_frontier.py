"""PC stance tables and the original MHF-Z E496/E497 Thumb dispatch."""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frontier_resistance import setup, arm
from verify_lion_frontier import HUNTER, DATA, STOP, WORLD


def verify(elf, dat):
    vm, d, put, run, effects = setup(elf, dat, (0x8186A038, 0x8183F048))
    put(0x82C3B320, WORLD)
    assert struct.unpack_from("<H", d, 0xC7D600 + 31 * 34) == (203,)
    vm.mem_write(0x82D97028 + 2 * 203, struct.pack("<H", 31))
    assert [run(0x81145D94, 203, n) for n in (9, 10, 14, 15, 20)] == [0, 496, 496, 497, 497]
    for row in range(382):
        parent, kind, child = struct.unpack_from("<3I", d, 0xC7A760 + row * 28)
        assert kind != 1 or not {parent, child}.intersection((496, 497))
    base, = struct.unpack_from("<I", d, 0x9B0)
    assert base == 0xC7A120
    put(DATA + 0x9AC, DATA + base)
    tables = ((357, 27, 353), (184, 177, 353), (356, 28, 353), (289, 178, 353))
    for i, row in enumerate(tables):
        off = base + 8 + 4 * i
        ptr, = struct.unpack_from("<I", d, off)
        assert struct.unpack_from("<4H", d, ptr) == (*row, 535)
        put(DATA + off, DATA + ptr)

    def part(start, end, **regs):
        vm.reg_write(arm.UC_ARM_REG_SP, STOP - 16)
        for reg, value in regs.items():
            vm.reg_write(getattr(arm, "UC_ARM_REG_" + reg), value)
        vm.emu_start(start | 1, end, count=400)
        assert vm.reg_read(arm.UC_ARM_REG_PC) == end
        return vm.reg_read(arm.UC_ARM_REG_R0)

    # Only the equipped parent answers are supplied. Keep real flag writes,
    # live stance byte and the full range of queries on the dynamic branch.
    for ids, level in [((496,), 1), ((497,), 2), ((496, 497), 1), ((), 0)]:
        effects.clear()
        effects.update(ids)
        part(0x81819096, 0x818190BA, R5=HUNTER)
        assert run(0x81814DAE, HUNTER) == level
        for drawn in (0, 1):
            vm.mem_write(HUNTER + 18, bytes([drawn]))
            found = {e for e in range(535) if part(0x81146898, 0x811468F6, R4=e, R6=HUNTER)}
            assert found == (set(tables[2 * (level - 1) + drawn]) if level else set())
    for e, expected in [(0, 101), (357, 151), (356, 202)]:
        effects.clear()
        effects.add(e)
        part(0x81843AEA, 0x81843B16, R4=101, R5=HUNTER, R7=0)
        assert vm.reg_read(arm.UC_ARM_REG_R4) == expected
    for e in (0, 27, 28):
        effects.clear()
        effects.add(e)
        assert run(0x8181D952, HUNTER) == 24  # Does not establish the red HP rate.
    # 8181DF10 is assembly-only. This is the actual +3520 HP recovery
    # interval, before special area and extra level overrides.
    for e, interval in [(0, 60), (27, 30), (28, 15), (29, 120), (30, 240)]:
        effects.clear()
        effects.add(e)
        part(0x8181F500, 0x8181F584, R8=HUNTER, R6=0x83AED500)
        assert struct.unpack("<h", vm.mem_read(HUNTER + 3520, 2)) == (interval,)
    print("PC T203, Vita activation, switching, 535 queries per state, stamina and HP intervals passed")


if __name__ == "__main__":
    verify(*map(Path, sys.argv[1:]))
