"""T138/T139 block checks in the Vita ELF and the GU 1.4 collision pass."""
from hashlib import sha256
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_hiden import api, start
from verify_style import select_character
from verify_lion_frontier import ELF, HUNTER, STOP, UC_HOOK_CODE, arm, machine
from lion import write


def source(path):
    elf = path.read_bytes()
    assert sha256(elf).hexdigest() == ELF
    vm = machine(elf)
    vm.mem_map(0x100000, 0x10000)
    shot, monster = 0x101000, 0x102000
    seed = 0x84369626

    def stub(cpu, *_):
        assert cpu.reg_read(arm.UC_ARM_REG_R0) == HUNTER
        assert cpu.reg_read(arm.UC_ARM_REG_R1) == weapon
        cpu.reg_write(arm.UC_ARM_REG_R0, level)
        cpu.reg_write(arm.UC_ARM_REG_PC, cpu.reg_read(arm.UC_ARM_REG_LR))

    def run(begin, end=STOP, **regs):
        for key, value in dict(SP=STOP - 16, LR=STOP | 1, **regs).items():
            vm.reg_write(getattr(arm, 'UC_ARM_REG_' + key), value)
        vm.emu_start(begin | 1, end, count=2000)
        assert vm.reg_read(arm.UC_ARM_REG_PC) == end
        return vm.reg_read(arm.UC_ARM_REG_R0)

    # 8182C996 itself is tested against all E in verify_hiden_source.py.
    vm.hook_add(UC_HOOK_CODE, stub, begin=0x8182C996, end=0x8182C996)
    vm.mem_write(monster + 3, bytes([58]))
    vm.mem_write(shot + 4, struct.pack('<HH', 6, 0))
    for weapon in (5, 10):
        for level in range(5):
            for s in (0, 1, 371, 372, 400, 742, 743, 65535):
                vm.mem_write(seed, struct.pack('<H', s))
                vm.mem_write(shot + 144, struct.pack('<H', 0x99))
                if weapon == 5:
                    run(0x81DC7690, 0x81DC76BA, R10=HUNTER, R4=shot)
                else:
                    run(0x81E3197C, 0x81E3199A, R7=HUNTER, R8=shot)
                rng = 176 * max(1, s) % 65363 if weapon == 5 and level >= 2 else s
                assert struct.unpack('<H', vm.mem_read(seed, 2))[0] == rng
                active = level >= 2 and (weapon == 10 or rng & 1)
                assert struct.unpack('<H', vm.mem_read(shot + 144, 2))[0] == (0x2088 if active else 0x99)
                assert run(0x816F8820, R0=shot, R1=monster) == int(not active)
    # 816F9DFA: 0x2000 bypasses species exceptions but leaving bit
    # 0x10 set would still reach the return attack.
    frame, body = 0x104000, 0x105000
    vm.mem_write(frame + 0x114, struct.pack('<I', body))
    vm.mem_write(body + 10, b'\x01')
    vm.mem_write(monster + 3249, b'\x01')
    for flags, reflected in ((0, True), (0x10, True), (0x2000, False), (0x2010, True)):
        vm.mem_write(shot + 144, struct.pack('<H', flags))
        vm.mem_write(shot + 8, b'\x01')
        vm.mem_write(shot + 180, bytes(4))
        run(0x816FA404, 0x816FA4F0 if reflected else 0x816FB940,
            R10=shot, R6=monster, R11=frame)
        assert vm.mem_read(shot + 8, 1)[0] == (5 if reflected else 1)
        assert struct.unpack('<I', vm.mem_read(shot + 180, 4))[0] == (monster if reflected else 0)
    for value in (0, 39, 40, 99, 100, 139, 140):
        assert run(0x81DBB5A4, R0=shot, R1=value) == int(value % 100 < 40)
    print('Vita: bow, light, RNG, collision mask, 816F8820 and 81DBB5A4 passed')


def verify(sdk):
    g = start(sdk)
    _, change, rank = api(g)
    manager, p, settings, body, monster, status, zone, gauges = (
        g.alloc(n) for n in (10600, 6000, 128, 64, 53000, 25000, 16, 8))
    g.put(p + 4972, settings)
    g.put(settings + 12, g.actor)
    h = p + 5032
    g.put(manager + 8224, h)
    g.put(h + 12, p)
    write(g, h + 5, 'BBBB', 1, 255, 7, 2)
    write(g, h + 16, 'B', 2)
    g.put(h + 48, 0x200005)
    write(g, h + 52, 'H', 101)
    g.put(monster + 5160, status)
    g.put(monster + 51904, g.alloc(64))
    g.put(status + 24044, 1)
    write(g, zone + 2, 'B', 50)
    write(g, body + 10, 'H', 0x4000)
    g.stub(0xBAB60, lambda *_: zone)
    g.stub(0xBAD1C, lambda *_: 0)
    for site in (0x17260C, 0x17C11C):
        g.stub(g.trampolines[site], lambda m, *_: m)

    def begin():
        assert g.run(0x17260C, manager) == manager

    def end():
        assert g.run(0x17C11C, manager) == manager

    def shield(flags, accepted):
        write(g, body + 10, 'H', flags)
        for reg, value in ((arm.UC_ARM_REG_R4, h), (arm.UC_ARM_REG_R5, monster),
                           (arm.UC_ARM_REG_R7, body)):
            g.cpu.reg_write(reg, value)
        g.run(0x16C4C8, until=0x16C448 if accepted else 0x16C6D8, count=100)

    def hit(result):
        write(g, h + 82, 'H', 13)
        got = g.run(0x178660, manager, h, monster, body, 0, gauges, gauges + 4)
        assert got == int(result != 3), (got, result)
        assert g.cpu.mem_read(h + 6, 1)[0] == result
        assert g.half(h + 82) == (13 if result == 3 else 19)
        assert g.get(gauges) == 0x3F000000  # 50% shot zone

    # Native +792 handlers. Only return 2 takes the physical return path.
    for vt, mode, result in ((0x17B44E8, 1, 6), (0x17B5588, 1, 6),
                             (0x17B6EB4, 1, 7), (0x17B8324, 1, 3),
                             (0x17B9378, 1, 7), (0x17BD69C, 1, 7),
                             (0x17BA7A8, 1, 7), (0x17BA7A8, 3, 6)):
        g.put(monster, vt)
        write(g, status + 443, 'B', mode)
        hit(result)
    for s in (0, 39, 40, 99, 100, 139, 140):
        assert g.run(0x4A2D60, p, s) == int(s % 100 < 40)
    # Stop at shooter lookup. Replace only the contact constructor.
    vt, constructor = g.alloc(360), g.alloc(4)
    g.put(p, vt)
    g.put(vt + 320, constructor)
    calls = []
    g.stub(constructor, lambda obj, _, row, *args: calls.append((obj, row)))
    for handler, seed_offset, turn, stop in ((0x46CDA4, 5548, 0x46CE5C, 0x46CFD8),
                                             (0x479AF4, 5604, 0x479BAC, 0x479D28)):
        for outcome, s in ((7, 1), (6, 40), (6, 39)):
            returning = outcome == 6 and s < 40
            calls.clear()
            g.put(h + 48, 0x200005)
            write(g, p + seed_offset, 'H', s)
            g.run(handler, p, outcome, until=turn if returning else stop)
            assert bool(g.get(h + 48) & 0x40) == returning
            assert len(calls) == int(returning)
            if returning and handler == 0x46CDA4:
                assert calls == [(p, 44)]
    g.put(h + 48, 0x200005)
    for weapon, family in ((6, 42), (10, 52)):
        write(g, g.eq + 1236, 'B', weapon)
        g.put(settings + 4, family)
        for raw in (0, 1, 2, 3, 4):
            assert change(weapon, raw)
            assert rank(weapon) == raw
            for s in (0, 1, 371, 372, 400, 742, 743, 65535):
                write(g, p + 5548, 'H', s)
                active = raw >= 2 and (weapon == 10 or g.run(0x3F8358, 0, s) & 1)
                before = bytes(g.cpu.mem_read(p, 6000))
                begin()
                assert g.get(h + 48) == (0x200001 if active else 0x200005), (weapon, raw, s)
                shield(0x8000, not active)
                shield(0x4000, True)
                hit(3 if active else 6)
                shield(0, True)
                hit(3)
                end()
                write(g, h + 6, 'B', before[5038])
                g.cpu.mem_write(h + 82, before[5114:5118])
                assert bytes(g.cpu.mem_read(p, 6000)) == before

        write(g, p + 5548, 'H', 400)
        for addr, value in ((settings + 12, g.remote), (settings + 4, 53),
                            (h + 48, 0x200045), (h + 48, 0x200001), (h + 16, 1)):
            base = g.get(addr)
            g.put(addr, value)
            flags = g.get(h + 48)
            begin()
            assert g.get(h + 48) == flags
            end()
            g.put(addr, base)

        second, other = p + 5216, g.alloc(6000)
        foreign = other + 5032
        for record, owner in ((second, p), (foreign, other)):
            g.cpu.mem_write(record, bytes(g.cpu.mem_read(h, 184)))
            g.put(record + 12, owner)
        g.put(other + 4972, g.alloc(128))
        g.put(g.get(other + 4972) + 12, g.remote)
        g.put(g.get(other + 4972) + 4, family)
        write(g, other + 5548, 'H', 400)
        g.put(h + 44, second)
        g.put(second + 44, foreign)
        begin()
        assert g.get(h + 48) == 0x200001
        assert g.get(second + 48) == g.get(foreign + 48) == 0x200005
        end()
        g.put(h + 44, 0)
        # A recycled record must not receive the old bit.
        begin()
        write(g, h + 52, 'H', g.half(h + 52) + 1)
        end()
        assert g.get(h + 48) == 0x200001
        g.put(h + 48, 0x200005)
        begin()
        begin()
        end()
        assert g.get(h + 48) == 0x200001
        assert change(weapon, 0)
        g.put(h + 48, 0x200081)
        end()
        assert g.get(h + 48) == 0x200085
        g.put(h + 48, 0x200005)
        assert change(weapon, 4)
        begin()
        assert g.get(h + 48) == 0x200001
        select_character(g, 1)
        end()
        assert g.get(h + 48) == 0x200005 and rank(weapon) == 0
        select_character(g, 0)
    print('GU: 16C0C0, 178660, eight monster cases, nested passes, peers and character switch passed')

    for missing in (0x17260C, 0x17C11C):
        g = start(sdk, missing=missing)
        _, change, rank = api(g)
        for weapon in (6, 10):
            write(g, g.eq + 1236, 'B', weapon)
            assert change(weapon, 2) and not rank(weapon)
            assert change(weapon, 1) and rank(weapon) == 1
    print('Missing pass hooks disable Expert, keep lower ranks')


if __name__ == '__main__':
    source(Path(sys.argv[2]))
    verify(Path(sys.argv[1]))
