"""T183. Run the Vita promotion, proc, attack accumulator, FX request and reset."""
from hashlib import sha256
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from unicorn import UC_HOOK_CODE, arm_const as arm
from verify_lion_frontier import machine, load_dat, STOP, DATA, HUNTER, ELF

STATE = 0x101000
GAIN = (7, 4, 5, 4, 4, 3, 3, 4, 5, 4, 4, 3, 4, 6)


def verify(path, dat):
    elf = path.read_bytes()
    assert sha256(elf).hexdigest() == ELF
    d = load_dat(dat)
    vm = machine(elf)
    vm.mem_map(0x100000, 0x10000)
    vm.mem_map(DATA, (len(d)+4095) & ~4095)
    vm.mem_write(DATA, d)

    def word(a):
        return struct.unpack_from("<I", d, a)[0]

    def put(a, *values):
        vm.mem_write(a, struct.pack(f"<{len(values)}I", *values))

    def call(pc, *args):
        for i, x in enumerate(args):
            vm.reg_write(arm.UC_ARM_REG_R0 + i, x)
        vm.reg_write(arm.UC_ARM_REG_SP, STOP - 32)
        vm.reg_write(arm.UC_ARM_REG_LR, STOP | 1)
        vm.emu_start(pc | 1, STOP, count=5000)
        assert vm.reg_read(arm.UC_ARM_REG_PC) == STOP
        return vm.reg_read(arm.UC_ARM_REG_R0)

    assert struct.unpack_from("<7H", d, word(236)+60*34+14)[:6] == (10, 460, 20, 461, 30, 461)
    assert struct.unpack_from("<14H", d, word(word(2724))) == GAIN
    assert d[word(1952):word(1952)+56] == bytes([3, 60, 5, 80])*14
    for i in range(382):
        a = word(1428)+28*i
        if word(a+4) == 1:
            assert {word(a), word(a+8)}.isdisjoint({460, 461})
    put(0x82BB48C0, DATA)
    for dst, src in ((236,236), (2436,2440), (1952,1952), (2720,2724), (2724,2728), (1632,1632)):
        put(DATA+dst, DATA+word(src))
    put(DATA+word(2724), DATA+word(word(2724)))
    index = 0x103000
    put(0x82D9700C, index)
    put(index+4*183, 60)
    for e in (460, 461):
        put(index+900+4*e, 60)

    effect, roll, overflow = 0, 0, 0
    heals, cues = [], []

    def stub(cpu, pc, *_):
        arg = cpu.reg_read(arm.UC_ARM_REG_R1)
        if pc == 0x8183F05C:
            assert cpu.reg_read(arm.UC_ARM_REG_R2) == 2
            heals.append(arg)
        if pc == 0x81E703E0:
            assert arg == 3010 and cpu.reg_read(arm.UC_ARM_REG_R3) == 10
            assert struct.unpack("<II", cpu.mem_read(cpu.reg_read(arm.UC_ARM_REG_SP), 8)) == (60, 10)
            cues.append(cpu.reg_read(arm.UC_ARM_REG_R2))
        if pc == 0x8122A608:
            assert arg == 16
        result = {0x818134E6: 1, 0x8182B03C: 1, 0x8114690C: int(arg == effect),
                  0x818FE0BE: roll, 0x8122A608: int(overflow > 0), 0x81818BF8: STATE}.get(pc, 0)
        cpu.reg_write(arm.UC_ARM_REG_R0, result)
        cpu.reg_write(arm.UC_ARM_REG_PC, cpu.reg_read(arm.UC_ARM_REG_LR))

    # Stub player eligibility, the skill/provider queries, RNG, HP and FX sinks.
    for pc in (0x818134E6, 0x818173BE, 0x8182B03C, 0x817C7E9E, 0x816AF94C,
               0x8114690C, 0x818FE0BE, 0x8122A608, 0x8183F05C, 0x81818BF8, 0x81E703E0):
        vm.hook_add(UC_HOOK_CODE, stub, begin=pc, end=pc)
    for base in (460, 461):
        for z in (0, 1, 2):
            effect, overflow = base, 0
            if z:
                row = 31+z
                assert struct.unpack_from("<5H", d, word(2728)+10*row) == (13,z,183,z,0)
                assert struct.unpack_from("<3H", d, word(2736)+6*(row-3)) == (row,16,1)
                put(STOP-32, STATE, STATE+4, STATE+8, HUNTER)
                put(STATE, 0, 0, 0, 0)
                call(0x8122AFA0, row, base, STATE+12, 7)
                changed, overflow, before, after = struct.unpack("<4I", vm.mem_read(STATE, 16))
                effect = after if changed else base
                assert (effect, overflow, before) == (461, base+z-461, base)
            chance = min(100, 60+20*(base-460+z))
            for w, gain in enumerate(GAIN):
                put(HUNTER, w << 24)
                call(0x81148A26, HUNTER)
                heals.clear()
                cues.clear()
                for roll in range(100):
                    assert call(0x816F1DF4, HUNTER, 0, 100, 0) == int(roll < chance)
                assert heals == [3 if effect == 460 else 5]*chance
                assert cues == [12 if i*gain < 80 else 31 for i in range(1, chance+1)]
                roll = 0
                for amount in (1, 30000):
                    call(0x816F1DF4, HUNTER, 0, amount, 0)
                assert heals[-2:] == [1, 20 if effect == 460 else 30]
                for damage in (0, 1):
                    call(0x81148A5E, HUNTER, damage)
                    assert call(0x81148B5C, HUNTER, 240) == (240 if damage else 320)
    print("T183 Vita/PC: 6 combinations x 14 rows x 100 rolls, limits, 3010:12/31, +80 and loss passed")


if __name__ == "__main__":
    verify(Path(sys.argv[1]), Path(sys.argv[2]))
