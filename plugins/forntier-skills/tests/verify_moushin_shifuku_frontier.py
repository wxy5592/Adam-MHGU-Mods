"""Replay the E514/E516 guard and timer blocks in the MHF-Z Vita executable."""
from hashlib import sha256
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_lion_frontier import arm, DATA, ELF, HUNTER, STOP, UC_HOOK_CODE, WORLD, load_dat, machine


def verify(elf, dat):
    code = elf.read_bytes()
    assert sha256(code).hexdigest() == ELF
    vm = machine(code)
    vm.mem_map(0x100000, 0x10000)
    data = load_dat(dat)
    vm.mem_map(DATA, (len(data) + 4095) & ~4095)
    vm.mem_write(DATA, data)
    state, jewel = 0x83AED500, 0x105000

    def put(addr, fmt, *values):
        vm.mem_write(addr, struct.pack("<" + fmt, *values))

    def read(addr, fmt="I"):
        return struct.unpack("<" + fmt, vm.mem_read(addr, struct.calcsize("<" + fmt)))

    def move(off, dest=None):
        ptr, = read(DATA + off)
        assert 0 < ptr < len(data)
        put(DATA + (off if dest is None else dest), "I", DATA + ptr)
        return ptr

    def run(start, end):
        # Preserve the parent routines' actor and aligned scratch space.
        registers = dict(SP=STOP - 0x300, LR=STOP | 1, R7=HUNTER, R8=HUNTER, R11=STOP - 0x2F0)
        for name, value in registers.items():
            vm.reg_write(getattr(arm, "UC_ARM_REG_" + name), value)
        vm.emu_start(start | 1, end, count=10000)
        assert vm.reg_read(arm.UC_ARM_REG_PC) == end, hex(start)

    def stub(addr, fn):
        def call(cpu, *_):
            value = fn(*(cpu.reg_read(arm.UC_ARM_REG_R0 + i) for i in range(3)))
            cpu.reg_write(arm.UC_ARM_REG_R0, value or 0)
            cpu.reg_write(arm.UC_ARM_REG_PC, cpu.reg_read(arm.UC_ARM_REG_LR))
        vm.hook_add(UC_HOOK_CODE, call, begin=addr, end=addr)

    put(0x82BB48C0, "I", DATA)
    put(0x82C3B320, "I", WORLD)
    put(0x82D97A4C, "I", 1)
    move(0x648)
    move(0x65C)
    directory = move(0xB94, 0xB90)
    move(directory + 4)
    for off, count in ((0xAA0, 2), (0xB78, 4)):
        base = move(off, off - 4)
        for i in range(count):
            move(base + 4 * i)
    assert read(0x82590B74, "9I") == (21, 19, 30, 22, 20, 20, 32, 31, 20)
    put(HUNTER, "B", 1)
    put(HUNTER + 3, "B", 12)  # Switch Axe F, extreme style, slot 0
    put(HUNTER + 3394, "B", 3)
    put(HUNTER + 2854, "H", 100)
    put(HUNTER + 2860, "H", 100)
    stub(0x8182B54E, lambda *_: 1)
    stub(0x8182B03C, lambda *_: 1)
    stub(0x8114690C, lambda a, e, _: int(e in active))
    stub(0x8122A608, lambda a, q, _: int(q in boosts))
    stub(0x816D4F28, lambda *_: jewel)
    stub(0x818DCFA2, lambda *_: 0)  # Rise sound
    stub(0x81812400, lambda *_: 0)  # Unrelated E520

    # Keep 81FD38F4's real attachment copy. Replace allocation and capture
    # the bank, selector, joint, offset and visibility callback before drawing.
    def allocate(*_):
        obj = 0x106000 + (len(events) % 32) * 256
        put(obj + 24, "I", obj + 64)
        return obj

    def emit(obj, bank, selector):
        p, = read(obj + 24)
        assert read(p + 64, "2I") == (bank, selector) and read(p + 76) == (HUNTER,)
        joint, = read(p + 82, "H")
        if bank == 3013:
            assert selector == 12 and joint == 0
            y = 0
        elif selector in (17, 18, 29, 30):
            assert bank == 3017 and joint == 0
            y = 100
        else:
            assert bank == 3017 and joint == 10
            y = 10
        assert read(p, "3f") == (0., y, 0.)
        assert read(p + 104) == (0x8182A931 if joint == 10 else 0,)
        events.append((tick, bank, selector))

    stub(0x81F818E2, allocate)
    stub(0x81F49406, emit)

    def reset():
        vm.mem_write(state + 1384, bytes(16))
        put(state + 1656, "f", 0.)
        events.clear()

    def guard():
        # Enter 81745C1E after contact confirmation, before the Q025 branch.
        run(0x81745C96, 0x81745CCA)

    def advance():
        # Two slices of 8181DF10 in order, skipping unrelated player updates.
        run(0x8181ED48, 0x8181ED54)
        run(0x8181F938, 0x8181FA92)

    events, active = [], (514, 516)
    for boosts, timed, selector, stacks in (((), 0, 17, 1), ((25, 28), 0, 17, 1),
                                            ((25, 28), 1, 29, 3)):
        reset()
        tick = 0
        put(jewel + 12, "B", timed)
        guard()
        assert read(state + 1384, "HHB") == (30, 0, stacks)
        assert events == [(0, 3017, selector)]
        advance()
        assert read(state + 1384, "HHB") == (29, 30, stacks)
        assert events[1:] == [(0, 3013, 12), (0, 3017, 21), (0, 3017, 19)]
    print("First guard: lock/aura 30/0 -> 29/30, E514 guard then 3013:12 + 3017:21/19")

    boosts = (25, 28)
    # Simulate full gauges without a guard. The last stage decides the rise.
    reset()
    put(state + 1388, "B", 6)
    put(state + 1392, "I", 200000)
    put(state + 1656, "f", 30.)
    for tick in range(61):
        advance()
    assert events == [(0, 3013, 12), (0, 3017, 32), (0, 3017, 31),
                      (20, 3017, 31), (30, 3013, 12), (40, 3017, 31),
                      (60, 3013, 12), (60, 3017, 31)], events
    print("Full gauges without guard: 3013:12 at 0/30/60, 3017:32 at 0 and 31 at 0/20/40/60")

    for flag in (None, 2089, 2090):
        events.clear()
        tick = 0
        put(state + 1386, "H", 0)
        put(state + 1396, "BB", 3, 0)
        if flag:
            put(HUNTER + flag, "B", 1)
        advance()
        assert events == ([(0, 3013, 12)] if flag else [(0, 3013, 12), (0, 3017, 31)])
        assert read(state + 1397, "B") == (1,)
        if flag:
            put(HUNTER + flag, "B", 0)
    print("Steady stage 3: no rise. Local +2089 or +2090 suppresses only E516, timer advances")

    put(jewel + 12, "B", 0)
    separate = []
    for active in ((514,), (516,), (514, 516)):
        reset()
        for tick in range(631):
            if tick < 600 and tick % 30 == 0:
                guard()
            advance()
        if len(active) == 1:
            separate.extend(events)
    assert len(events) == 73 and sorted(events) == sorted(separate)
    assert [sel for t, _, sel in events if t == 570] == [18, 12, 32, 31]
    print(f"20 guards: {len(events)} requests match the two single-skill runs, tick 570 = 18/12/32/31")


if __name__ == "__main__":
    verify(*map(Path, sys.argv[1:]))
