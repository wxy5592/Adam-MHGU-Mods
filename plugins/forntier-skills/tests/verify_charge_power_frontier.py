"""T179 on Vita. Relocate PC rows, replacing only the equipped-skill predicate."""
from hashlib import sha256
from pathlib import Path
import struct
import sys

from unicorn import arm_const as arm, UC_HOOK_CODE
sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_lion_frontier import DATA, STOP, ELF, machine, load_dat


def verify(elf, database):
    code, data = elf.read_bytes(), load_dat(database)
    assert sha256(code).hexdigest() == ELF
    vm = machine(code)
    vm.mem_map(0x100000, 0x10000)
    vm.mem_map(DATA, (len(data) + 4095) & ~4095)
    vm.mem_write(DATA, data)
    actor, hit = 0x101000, 0x102000

    def get(offset, fmt="I"):
        return struct.unpack_from("<" + fmt, data, offset)[0]

    def put(addr, value, fmt="I"):
        vm.mem_write(addr, struct.pack("<" + fmt, value))

    def read(addr, fmt="I"):
        return struct.unpack("<" + fmt, vm.mem_read(addr, struct.calcsize("<" + fmt)))[0]

    def query(cpu, *_):
        cpu.reg_write(arm.UC_ARM_REG_R0, int(cpu.reg_read(arm.UC_ARM_REG_R1) in active))
        cpu.reg_write(arm.UC_ARM_REG_PC, cpu.reg_read(arm.UC_ARM_REG_LR))

    vm.hook_add(UC_HOOK_CODE, query, begin=0x8114690C, end=0x8114690C)

    def run(pc, *args):
        for j, value in enumerate(args):
            vm.reg_write(arm.UC_ARM_REG_R0 + j, value)
        vm.reg_write(arm.UC_ARM_REG_SP, STOP - 64)
        vm.reg_write(arm.UC_ARM_REG_LR, STOP | 1)
        vm.emu_start(pc | 1, STOP, count=1000)
        assert vm.reg_read(arm.UC_ARM_REG_PC) == STOP
        return vm.reg_read(arm.UC_ARM_REG_R0)

    assert struct.unpack_from("<11h", data, get(236) + 56*34) == (
         179, -25, 0, -15, 0, -10, 0, 10, 455, 20, 456)
    for i in range(get(get(0x988) + 2, "H")):
        parent, kind, child = struct.unpack_from("<3I", data, get(1428) + i*28)
        assert kind != 1 or 456 not in (parent, child)
    base = get(0x984)
    assert base == 0xC7A280
    put(0x82BB48C0, DATA)
    put(DATA + 0x980, DATA + base)
    put(hit, 1, "H")
    elements = (128, 324, 328, 332, 336, 340)
    counts = []
    for weapon in range(14):
        entry = base + 16*weapon
        put(DATA + entry, DATA + get(entry))
        put(actor + 3, weapon, "B")
        count = 0
        for i in range(-1, get(entry+4, "H")):
            row = get(entry) + 10*i
            put(hit+4, get(row) if i >= 0 else 0xABCDEF)
            count += int(i >= 0 and get(row+5, "B") != 0)
            for active in (set(), {455}, {456}, {455, 456}):
                level = 2 if 456 in active else int(455 in active)
                expected = get(row+3+level, "B") if i >= 0 and level else 0
                put(hit+108, 27, "H")
                assert run(0x81DBBF82, actor, hit) == expected
                run(0x81DBC010, hit, actor)
                assert read(hit+108, "H") == 27+expected
                for d in (*elements, 140):
                    put(hit+d, 37)
                run(0x81DBC7A8, hit, actor, 0)
                ratio = (1, 1.20, 1.30) if weapon == 0 else (1, 1.05, 1.10)
                assert all(read(hit+d) == int(37*ratio[level if i >= 0 else 0]) for d in elements)
                assert read(hit+140) == 37
        counts.append(count)
    assert counts == [8, 0, 22, 2, 0, 0, 0, 17, 0, 0, 0, 6, 6, 1]
    put(actor+3, 10, "B")
    put(hit+4, 14 << 16)
    active = {456}
    vm.reg_write(arm.UC_ARM_REG_R7, actor)
    vm.reg_write(arm.UC_ARM_REG_R8, hit)
    for level in range(-1, 6):
        put(actor+2856, level, "b")
        put(hit+128, 37)
        vm.emu_start(0x81E31933, 0x81E3194E, count=500)
        assert vm.reg_read(arm.UC_ARM_REG_PC) == 0x81E3194E
        assert read(hit+128) == (40 if 1 <= level <= 3 else 37)
        assert read(hit+140) == 37 and read(hit+108, "H") == 27
    print("E456: 62 positive rows, 336 predicate cases and seven bow boundaries passed")


if __name__ == "__main__":
    verify(*map(Path, sys.argv[1:]))
