"""Check all nine T157 x Z020 combinations in the original Vita resolver."""
import struct
import sys
from pathlib import Path
from hashlib import sha256
from unicorn import UC_HOOK_CODE, arm_const as arm

sys.path.insert(0, str(Path(__file__).parent))
from verify_lion_frontier import machine, load_dat, STOP, DATA, HUNTER, ELF


def verify(path, dat):
    elf = path.read_bytes()
    assert sha256(elf).hexdigest() == ELF
    vm = machine(elf)
    d = load_dat(dat)

    def u(offset):
        return struct.unpack_from("<I", d, offset)[0]

    vm.mem_map(0x100000, 0x10000)
    vm.mem_map(DATA, (len(d) + 4095) & ~4095)
    vm.mem_write(DATA, d)

    def put(address, *values):
        vm.mem_write(address, struct.pack("<" + "I" * len(values), *values))

    put(0x82BB48C0, DATA)
    for dst, src in ((236,236), (2436,2440), (2724,2728)):
        put(DATA + dst, DATA + u(src))
    index = 0x103000
    put(0x82D9700C, index)
    put(index + 4 * 157, 30)
    ranks = (402, 403, 404, 518)
    for effect in ranks:
        put(index + 900 + 4 * effect, 30)

    # Supply eligibility only. The original code handles promotion and overflow.
    def stub(cpu, pc, *_):
        cpu.reg_write(arm.UC_ARM_REG_R0, int(pc == 0x818134E6))
        cpu.reg_write(arm.UC_ARM_REG_PC, cpu.reg_read(arm.UC_ARM_REG_LR))

    for pc in (0x818134E6, 0x818173BE):
        vm.hook_add(UC_HOOK_CODE, stub, begin=pc, end=pc)
    for base, effect in enumerate(ranks[:3]):
        for boost in (1, 2, 3):
            row = 43 + boost
            assert struct.unpack_from("<5H", d, u(2728) + 10 * row) == (20, boost, 157, boost, 0)
            put(STOP - 32, 0x101000, 0x101004, 0x101008, HUNTER)
            put(0x101000, 0, 0, 0, 0)
            for i, value in enumerate((row, effect, 0x10100C, 7)):
                vm.reg_write(arm.UC_ARM_REG_R0 + i, value)
            vm.reg_write(arm.UC_ARM_REG_SP, STOP - 32)
            vm.reg_write(arm.UC_ARM_REG_LR, STOP | 1)
            vm.emu_start(0x8122AFA1, STOP, count=5000)
            assert vm.reg_read(arm.UC_ARM_REG_PC) == STOP
            actual = struct.unpack("<4I", vm.mem_read(0x101000, 16))
            rank = base + boost
            assert actual == (1, max(0, rank - 3), effect, ranks[min(3, rank)]), actual
    print("Vita 8122AFA0 / PC L044..046 all nine T157 + Z020 ranks and overflow passed")


if __name__ == "__main__":
    verify(Path(sys.argv[1]), Path(sys.argv[2]))
