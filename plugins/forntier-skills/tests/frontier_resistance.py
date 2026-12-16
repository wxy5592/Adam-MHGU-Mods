"""Vita ELF and decoded PC tables shared by resistance replays."""
from hashlib import sha256
import struct

from unicorn import UC_HOOK_CODE, arm_const as arm
from verify_lion_frontier import DATA, ELF, STOP, load_dat, machine


def setup(elf, dat, neutral=()):
    data = load_dat(dat)
    code = elf.read_bytes()
    assert sha256(code).hexdigest() == ELF
    vm = machine(code)
    vm.mem_map(0x100000, 0x10000)
    vm.mem_map(DATA, (len(data) + 4095) & ~4095)
    vm.mem_write(DATA, data)

    def put(p, value):
        vm.mem_write(p, struct.pack("<I", value))

    def run(entry, *args):
        for index, value in enumerate(args):
            vm.reg_write(arm.UC_ARM_REG_R0 + index, value)
        vm.reg_write(arm.UC_ARM_REG_SP, STOP - 16)
        vm.reg_write(arm.UC_ARM_REG_LR, STOP | 1)
        vm.emu_start(entry | 1, STOP, count=10000)
        assert vm.reg_read(arm.UC_ARM_REG_PC) == STOP
        return vm.reg_read(arm.UC_ARM_REG_R0)

    put(0x82BB48C0, DATA)
    for offset, pointer in ((236, 0xC7D600), (1428, 0xC7A760)):
        assert struct.unpack_from("<I", data, offset) == (pointer,)
        put(DATA + offset, DATA + pointer)
    # Provide the current skill set and neutral states for other buffs, items
    # and Zenith enhancements. Keep both Thumb jump tables and real queries.
    effects = set()

    def answer(cpu, address, size, user):
        value = address == 0x8114690C and cpu.reg_read(arm.UC_ARM_REG_R1) in effects
        cpu.reg_write(arm.UC_ARM_REG_R0, int(value))
        cpu.reg_write(arm.UC_ARM_REG_PC, cpu.reg_read(arm.UC_ARM_REG_LR))

    for address in (0x8114690C, 0x8182B03C, 0x8184286A, 0x818295C0, 0x8181D906,
                    0x818412EE, 0x8182E22C, 0x8122A608, 0x81110DAE, 0x8102FA5E, *neutral):
        vm.hook_add(UC_HOOK_CODE, answer, begin=address, end=address)

    def unexpected(cpu, address, *_):
        raise AssertionError(f"unexpected particle/model call at {address:x}")

    for address in (0x81FD38F4, 0x81F49976, 0x81F49E98, 0x81F85E88):
        vm.hook_add(UC_HOOK_CODE, unexpected, begin=address, end=address)

    return vm, data, put, run, effects
