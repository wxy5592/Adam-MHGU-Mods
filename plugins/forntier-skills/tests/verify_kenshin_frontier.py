"""E525 PC rows, Vita Thumb debit, timer, sword eligibility, scaling and feedback."""
from pathlib import Path
import struct
import sys

from unicorn import UC_HOOK_CODE, arm_const as arm
from hashlib import sha256

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_lion_frontier import DATA, STOP, load_dat, machine, ELF


def verify(elf, dat):
    code, data = elf.read_bytes(), load_dat(dat)
    assert sha256(code).hexdigest() == ELF
    vm = machine(code)
    vm.mem_map(0x100000, 0x10000)
    vm.mem_map(DATA, (len(data) + 4095) & ~4095)
    vm.mem_write(DATA, data)
    actor, hit, state = 0x101000, 0x104000, 0x83AED500

    def get(addr, fmt="I"):
        return struct.unpack("<" + fmt, vm.mem_read(addr, struct.calcsize("<" + fmt)))[0]

    def put(addr, value, fmt="I"):
        vm.mem_write(addr, struct.pack("<" + fmt, value))

    def run(pc, *args):
        for i, val in enumerate(args):
            vm.reg_write(arm.UC_ARM_REG_R0 + i, val)
        vm.reg_write(arm.UC_ARM_REG_SP, STOP - 32)
        vm.reg_write(arm.UC_ARM_REG_LR, STOP | 1)
        vm.emu_start(pc | 1, STOP, count=5000)
        assert vm.reg_read(arm.UC_ARM_REG_PC) == STOP
        return vm.reg_read(arm.UC_ARM_REG_R0)

    rows = get(DATA + 236)
    assert struct.unpack_from("<17h", data, rows + 23 * 34)[:13] == (
        200, -25, 0, -15, 0, -10, 0, 10, 492, 20, 493, 25, 525)
    combo = get(DATA + 1428)
    children = (33, 293, 368, 38)
    for i, child in enumerate(children, 231):
        assert struct.unpack_from("<7I", data, combo + i * 28) == (525, 1, child, 0, 0, 0, 0)
    active = {525, *children}
    put(0x82BB48C0, DATA)
    for offset in (16, 1628, 1836):
        put(DATA + offset, DATA + get(DATA + offset))
    directory = get(DATA + 0xB94)
    assert directory == 0xC79A80 and get(DATA + directory + 20, "f") == 15.
    put(DATA + 0xB90, DATA + directory)
    sounds = []

    def answer(cpu, pc, *_):
        value = {0x81818BF8: state, 0x8182B03C: 1, 0x818FE0BE: rng}.get(pc, 0)
        if pc == 0x8114690C:
            value = int(cpu.reg_read(arm.UC_ARM_REG_R1) in active)
        if pc == 0x818DCD54:
            sounds.append((cpu.reg_read(arm.UC_ARM_REG_R1), get(cpu.reg_read(arm.UC_ARM_REG_SP) + 12, "H")))
        assert pc not in (0x81FD38F4, 0x81F49976, 0x81F49E98, 0x81F85E88)
        cpu.reg_write(arm.UC_ARM_REG_R0, value)
        cpu.reg_write(arm.UC_ARM_REG_PC, cpu.reg_read(arm.UC_ARM_REG_LR))

    # Supply the hunter, neutral unrelated buffs, normal action, sound sink and RNG.
    for pc in (0x81818BF8, 0x8114690C, 0x812787FA, 0x8182B03C, 0x819251B8, 0x816C8478,
               0x8120216C, 0x8181D906, 0x818FE0BE, 0x81843064, 0x816D84F2, 0x8182B166,
               0x816D6482, 0x8190089C, 0x818D287E, 0x81E8D694, 0x818DCD54,
               0x81FD38F4, 0x81F49976, 0x81F49E98, 0x81F85E88):
        vm.hook_add(UC_HOOK_CODE, answer, begin=pc, end=pc)

    put(actor + 2860, 350, "H")
    timer = state + 1660
    for duration in (0., 15.):
        put(timer, duration, "f")
        for rng in (0, 1):
            for cost in range(1, 7):
                put(actor + 2854, 200, "H")
                run(0x818431FE, actor, -cost, 1)
                expected = 0 if duration else (1 - rng if cost <= 3 else cost // 2)
                assert get(actor + 2854, "H") == 200 - expected
            run(0x818431FE, actor, 350, 1)
            assert get(actor + 2854, "H") == 350
    vm.reg_write(arm.UC_ARM_REG_R5, state)
    vm.reg_write(arm.UC_ARM_REG_R10, actor)
    for frame in range(1, 452):
        vm.emu_start(0x8180F5C9, 0x8180F60E, count=80)
        assert (get(timer, "f") > 0) == (frame < 450)

    put(hit + 172, actor)
    for kind in range(14):
        put(actor + 3, kind, "B")
        assert run(0x81DBC534, actor, hit) == int(kind not in (1, 5, 10))
    put(actor + 3, 0, "B")
    put(hit + 4, 104, "H")
    assert run(0x81DBC534, actor, hit) == 0  # E518
    put(hit + 4, 0, "H")
    for state_id in (2, 1, 0):
        put(hit + 253, state_id, "B")
        assert run(0x816F26FA, actor, hit) == int(state_id == 2)
    run(0x81DBDC4A, hit)
    assert vm.reg_read(arm.UC_ARM_REG_S0) == 0x3E4CCCCD
    fields = [(108, "H", 39), (128, "I", 68), (134, "B", 27),
              (137, "B", 14), (140, "I", 44), (324, "I", 35)]
    for offset, fmt, value in fields:
        put(hit + offset, value, fmt)
    run(0x81DBC40E, hit)
    assert [get(hit + off, fmt) for off, fmt, _ in fields] == [7, 13, 5, 2, 8, 7]
    fx = 0x106000
    for flag in (2, 6):
        put(fx + 6, flag, "B")
        run(0x81F9F864, fx, fx + 40, actor)
    assert sounds == [(110, 0), (110, 65535)], sounds
    print("E525 rows 231-234, 450 ticks, E293, E368 melee gate, 20% fields and sound flags passed")


if __name__ == "__main__":
    verify(Path(sys.argv[1]), Path(sys.argv[2]))
