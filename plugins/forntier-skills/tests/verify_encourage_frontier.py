"""PC T162 and original Vita resolver, four party slots and incoming stun."""
from pathlib import Path
import struct
import sys
sys.path.insert(0, str(Path(__file__).parent))
from frontier_resistance import setup, DATA, STOP, arm, UC_HOOK_CODE
from verify_lion_frontier import HUNTER, WORLD


def verify(elf, dat):
    neutral = (0x81818BF8, 0x8188F1FC, 0x8182B166, 0x82018968,
               0x81818552, 0x8181797E, 0x8122A5E0, 0x81838548, 0x818DB20E,
               0x818DB2A6, 0x8127A0EE, 0x8183EF72, 0x8183F006, 0x818D3148, 0x818173BE)
    vm, d, put, run, effects = setup(elf, dat, neutral)

    def u(pos):
        return struct.unpack_from("<I", d, pos)[0]

    ranks = (413, 414, 517)
    row = struct.unpack_from("<17h", d, u(236)+32*34)
    assert row[0] == 162 and row[7:13] == (10, 413, 20, 414, 16384, 517)
    idx = 0x108000
    put(0x82D9700C, idx)
    put(idx + 162*4, 32)
    for effect, start, children, tag in ((413, 72, (212, 177, 7), 23),
                                         (414, 76, (212, 178, 8), 24),
                                         (517, 80, (212, 178, 8, 289, 356), 25)):
        put(idx + 900 + effect*4, 32)
        put(idx + 3040 + effect*4, start)
        put(idx + 3040 + 2140 + effect*4, len(children)+1)
        assert run(0x8102B1AE, idx+3040, effect, 0x101000, 16) == len(children)
        assert struct.unpack("<%dH" % len(children), vm.mem_read(0x101000, len(children)*2)) == children
        assert [k for k in range(23, 26) if run(0x816C7D3A, k, effect)] == [tag]

    # Stub eligibility, retain the real promotion and overflow logic.
    def allow(cpu, *_):
        cpu.reg_write(arm.UC_ARM_REG_R0, 1)
        cpu.reg_write(arm.UC_ARM_REG_PC, cpu.reg_read(arm.UC_ARM_REG_LR))

    vm.hook_add(UC_HOOK_CODE, allow, begin=0x818134E6, end=0x818134E6)
    for offset in (2436, 2724):
        put(DATA+offset, DATA+u(offset+4))
    for base, effect in enumerate(ranks[:2]):
        for boost in (1, 2):
            level = 41+boost
            assert struct.unpack_from("<5H", d, u(2728)+10*level) == (19, boost, 162, boost, 0)
            assert struct.unpack_from("<3H", d, u(2736)+6*(38+boost)) == (level, 22, 1)
            vm.mem_write(STOP-16, struct.pack("<4I", 0x101000, 0x101004, 0x101008, HUNTER))
            vm.mem_write(0x101000, bytes(16))
            run(0x8122AFA0, level, effect, 0x10100C, 7)
            n = base+boost
            assert struct.unpack("<4I", vm.mem_read(0x101000, 16)) == (
                1, max(0, n-2), effect, ranks[min(2, n)])

    put(0x82C3B320, WORLD)
    party = [HUNTER + 4176*i for i in range(4)]
    for i, actor in enumerate(party):
        put(actor, 1)
        put(actor+12, i)
        put(actor+2040, i+1)
    put(WORLD+9672, 0x01010101)
    for team in ((0,0,0,0), (0,413,0,0), (0,414,413,0), (0,413,517,414),
                 (517,413,414,0), (413,413,413,413)):
        for actor, effect in zip(party, team):
            put(actor+3020, effect)
        expected = (0, *ranks).index(max(team))
        assert run(0x818130DC) == expected
        assert run(0x816C85FA, HUNTER) & 14 == (1 << expected if expected else 0)

    for flags in ((), (7,), (8,), (7, 8)):
        effects.clear()
        effects.update(flags)
        for n in (1, 2, 3, 19, 20, 51):
            vm.mem_write(HUNTER+2162, struct.pack("<3H", 0, 0, n))
            vm.reg_write(arm.UC_ARM_REG_R0, HUNTER)
            vm.reg_write(arm.UC_ARM_REG_SP, STOP-32)
            vm.emu_start(0x81743CF5, 0x81743D76, count=1000)
            assert vm.reg_read(arm.UC_ARM_REG_PC) == 0x81743D76
            result, = struct.unpack("<H", vm.mem_read(HUNTER+2162, 2))
            assert result == (0 if 8 in flags else n//2 if 7 in flags else n)
    print("T162 rows, Z019 promotion/overflow, type 1/5, cross-area party max and stun passed")


if __name__ == "__main__":
    verify(Path(sys.argv[1]), Path(sys.argv[2]))
