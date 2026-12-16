"""Replay T212 promotion, Q020, shield stock, cooldown and sigil stacking."""
from hashlib import sha256
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).parent))
from verify_lion_frontier import machine, load_dat, STOP, DATA, HUNTER, ELF
from unicorn import UC_HOOK_CODE, arm_const as arm


def verify(path, dat):
    elf = path.read_bytes()
    assert sha256(elf).hexdigest() == ELF
    data = load_dat(dat)
    assert sha256(data).hexdigest() == "9331becf8fad14237f9dbd714c876863d79817ae6497aa9ff9291b26917b8814"

    def row(fmt, offset):
        return struct.unpack_from("<" + fmt, data, offset)

    def table(offset):
        return row("I", offset)[0]

    assert row("4h", table(236) + 34 * 105 + 14) == (10, 511, 15, 512)
    for index, children in enumerate(((40, 184, 353), (41, 289, 353))):
        for i, child in enumerate(children):
            assert row("3I", table(1428) + 28 * (354 + index * 3 + i)) == (511 + index, 1, child)
        assert row("5H", table(0xAA8) + 10 * (38 + index)) == (17, index + 1, 5, index + 1, 0)
        assert row("3H", table(0xAB0) + 6 * (35 + index)) == (38 + index, 20, 1)
    assert row("16h", table(0x648) + 50) == (19, 50, 13, 25, -10, -50, -75, -180,
                                             -10, -25, -50, -180, -10, -50, -100, -360)

    vm = machine(elf)
    vm.mem_map(0x100000, 0x10000)
    vm.mem_map(DATA, (len(data) + 4095) & ~4095)
    vm.mem_write(DATA, data)

    def put(address, *values):
        vm.mem_write(address, struct.pack("<" + "I" * len(values), *values))

    def call(address, *args):
        for i, value in enumerate(args):
            vm.reg_write(arm.UC_ARM_REG_R0 + i, value)
        vm.reg_write(arm.UC_ARM_REG_SP, STOP - 32)
        vm.reg_write(arm.UC_ARM_REG_LR, STOP | 1)
        vm.emu_start(address | 1, STOP, count=5000)
        assert vm.reg_read(arm.UC_ARM_REG_PC) == STOP
        return vm.reg_read(arm.UC_ARM_REG_R0)

    put(0x82BB48C0, DATA)
    # Remap only the PC directory entries used by the Vita functions.
    for dst, src in ((236, 236), (2436, 2440), (2724, 2728), (1428, 1428),
                     (2732, 2736), (0x660, 0x660), (0x65C, 0x65C), (2716, 0xAA0)):
        put(DATA + dst, DATA + table(src))
    index = 0x103000
    put(0x82D9700C, index)
    for system, i in ((212, 105), (5, 106), (67, 156)):
        put(index + 4 * system, i)
        for effect in row("17H", table(236) + 34 * i)[2::2]:
            if effect:
                put(index + 900 + 4 * effect, i)
    for effect, i in ((511, 354), (512, 357)):
        put(index + 3040 + 4 * effect, i)
        put(index + 5180 + 4 * effect, 3)

    # Fix equipment, guard capability, sigil and unrelated skill inputs.
    inputs = {0x818134E6: 1, 0x818173BE: 3, 0x81818BF8: 0x101000,
              0x8122A608: 0, 0x8182C996: 0, 0x816D699A: 0}

    def stub(cpu, pc, *_):
        if pc == 0x8122A608:
            assert cpu.reg_read(arm.UC_ARM_REG_R1) == 20
        if pc == 0x816D699A:
            assert (cpu.reg_read(arm.UC_ARM_REG_R1), cpu.reg_read(arm.UC_ARM_REG_R2)) == (97, 2)
        cpu.reg_write(arm.UC_ARM_REG_R0, inputs[pc])
        cpu.reg_write(arm.UC_ARM_REG_PC, cpu.reg_read(arm.UC_ARM_REG_LR))

    for pc in inputs:
        vm.hook_add(UC_HOOK_CODE, stub, begin=pc, end=pc)
    conditions = index + 7856
    for eligible, weapon in ((1, 3), (0, 3), (1, 1)):
        inputs[0x818134E6], inputs[0x818173BE] = eligible, weapon
        for effect in (511, 512, 184):
            for level in (38, 39):
                put(STOP - 32, 0x101000, 0x101004, 0x101008, HUNTER)
                put(0x101000, 0, 0, 0, 0)
                ret = call(0x8122AFA0, level, effect, 0x10100C, 7)
                count, excess, source, upgrade = struct.unpack("<4I", vm.mem_read(0x101000, 16))
                valid = eligible and weapon != 1 and effect != 184
                assert ret == int(valid), (weapon, effect, ret)
                expected = level - 38 + (effect == 512) if valid else 0
                assert excess == expected
                assert (count, source, upgrade) == (
                    (1, 40, 41) if valid and effect == 511 else (0, 41 if valid else 0, 0))
                vm.mem_write(conditions + 2 * level, struct.pack("<H", level - 3))
                vm.mem_write(conditions + 106 + 2 * level, b"\x01\x00")
                assert call(0x8102B578, conditions, level, excess, 20) == int(excess > 0)
    inputs[0x818134E6], inputs[0x818173BE] = 1, 12
    for boost in (0, 1):
        inputs[0x8122A608] = boost
        put(0x101200, 0)
        for i in range(1, 11):
            call(0x811E54F0, HUNTER)
            assert vm.mem_read(0x101200, 1)[0] == min(3, i // (3 - boost))
        for expert in (0, 4):
            inputs[0x8182C996] = expert
            vm.reg_write(arm.UC_ARM_REG_R6, HUNTER)
            vm.emu_start(0x81206E15, 0x81206E92, count=100)
            assert vm.reg_read(arm.UC_ARM_REG_PC) == 0x81206E92
            ticks, = struct.unpack("<H", vm.mem_read(HUNTER + 2852, 2))
            assert ticks == (960 if boost else 1200) // (2 if expert else 1)
        vm.mem_write(HUNTER + 3, b"\x0c")
        for sigil in (0, 1):
            inputs[0x816D699A] = sigil
            for angle in (89, 91, 99, 101, 109, 111):
                accepted = call(0x81813350, HUNTER, 32768 + round(angle * 65536 / 360), 0, 0)
                assert accepted == int(angle < 90 + 10 * (boost + sigil))
    print("Vita T212, Z017, Q020, lance stock, GL timer and axe sigil 97 passed")


if __name__ == "__main__":
    verify(Path(sys.argv[1]), Path(sys.argv[2]))
