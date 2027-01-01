"""Host QueryMemory shim and isolated ARM replay of the read-only NRO locator."""
import struct
import sys
from pathlib import Path

from unicorn import UC_HOOK_INTR
from unicorn import arm_const as arm

ROOT = Path(__file__).resolve().parents[1]
NAMES = ('great_sword_extreme', 'dual_blades_extreme', 'long_sword_extreme',
         'switch_axe_extreme', 'sword_shield_extreme', 'gunlance_extreme',
         'magnet_spike', 'tonfa')


def mapped_nros(cpu):
    """Split gu_replay.Game's coarse allocation as the PC Forge loader does."""
    for base, last, perm in sorted(cpu.mem_regions()):
        if not perm & 1 or last - base < 0x3f:
            continue
        header = cpu.mem_read(base, 0x40)
        if header[16:20] != b'NRO0':
            continue
        text, _, ro, _, data, size, bss = struct.unpack_from('<7I', header, 32)
        end = (data + size + bss + 4095) & ~4095
        assert text < ro < data < end <= last - base + 1
        yield base + text, ro - text, 3, 5
        yield base + ro, data - ro, 3, 1
        yield base + data, end - data, 4, 3


class QueryMemory:
    def __init__(self, cpu):
        self.regions = mapped_nros
        self.calls = 0
        self.handle = cpu.hook_add(UC_HOOK_INTR, self.query)

    def query(self, cpu, vector, _):
        pc = cpu.reg_read(arm.UC_ARM_REG_PC)
        assert vector == 2 and cpu.mem_read(pc - 4, 4) == struct.pack('<I', 0xef000006)
        self.calls += 1
        address = cpu.reg_read(arm.UC_ARM_REG_R2)
        out = cpu.reg_read(arm.UC_ARM_REG_R0)
        if not address:
            self.maps = list(self.regions(cpu))
        cursor = 0
        for base, size, kind, perm in self.maps:
            if address < base:
                base, size, kind, perm = cursor, base - cursor, 0, 0
                break
            if address < base + size:
                break
            cursor = base + size
        else:
            base, size, kind, perm = cursor, (1 << 32) - cursor, 0, 0
        cpu.mem_write(out, struct.pack('<QQ6I', base, size, kind, 0, perm, 0, 0, 0))
        cpu.reg_write(arm.UC_ARM_REG_R0, 0)
        cpu.reg_write(arm.UC_ARM_REG_R1, 0)


def install(g):
    """Call before the first forge_onUpdate. Each game gets exactly one SVC handler."""
    if not hasattr(g, 'stock_query_memory'):
        g.stock_query_memory = QueryMemory(g.cpu)
    return g.stock_query_memory


def verify(folder, reverse):
    sys.path[:0] = [str(ROOT.parent / d / 'tests') for d in
                    ('mhgu-sdk-runtime', 'forntier-skills')]
    from gu_replay import Game
    from verify_skills import symbols
    g = Game((ROOT.parents[1] / 'mhgu/main.elf').read_bytes())
    query = install(g)
    assert install(g) is query
    hooks = ROOT / 'hooks'
    elf = hooks / 'target/armv7a-none-eabi/release/libadam_weapon_hooks.so'
    home = 0x9300000
    addr = dict(symbols(elf, home))['paired_stock_locate']
    out = g.alloc(32)

    def scan():
        assert g.run(addr, out)
        return list(struct.unpack('<8I', g.cpu.mem_read(out, 32)))

    def host():
        g.load(hooks / 'adam_weapon_hooks.nro', home)

    def stock(i, base):
        g.load(folder / (NAMES[i] + '.nro'), base)

    if not reverse:
        host()
        assert scan() == [0] * 8
    bases = [0] * 8
    for i in range(8):
        index = 7 - i if reverse else i
        bases[index] = (0xe0000000 if reverse else 0x3200000) + i * 0x120000
        stock(index, bases[index])
    if reverse:
        host()
    assert scan() == bases
    stock(2, 0xc000000)
    bases[2] = 0
    assert scan() == bases
    # A stale ID, malformed segment and broken MOD0 must each fail independently.
    for i, offset in ((1, 0x50), (3, 0x34), (5, g.get(bases[5] + 4))):
        p = bases[i] + offset
        g.put(p, g.get(p) ^ 1)
        bases[i] = 0
    assert scan() == bases
    ro = bases[7] + g.get(bases[7] + 0x28)
    query.regions = lambda cpu: ((b, n, k, 3 if b == ro else perm)
                                 for b, n, k, perm in mapped_nros(cpu))
    bases[7] = 0
    assert scan() == bases
    query.regions = lambda cpu: [(0, 0x100000001, 0, 0)]
    assert not g.run(addr, out)
    assert not g.hooks
    print('NRO discovery: eight builds, duplicates, ID, layout, MOD0, permissions, '
          'overflow and read-only pass OK, reverse =', reverse)


if __name__ == '__main__':
    for reverse in (False, True):
        verify(Path(sys.argv[1]), reverse)
