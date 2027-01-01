"""Replay E514 and Q025 in the supplied MHF-Z Vita ELF with PC tables."""
from hashlib import sha256
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_lion_frontier import arm, DATA, ELF, HUNTER, STOP, UC_HOOK_CODE, load_dat, machine


def verify(elf, dat, effect):
    data = load_dat(dat)
    code = elf.read_bytes()
    assert sha256(code).hexdigest() == ELF
    vm = machine(code)
    vm.mem_map(0x100000, 0x10000)
    vm.mem_map(DATA, (len(data) + 4095) & ~4095)
    vm.mem_write(DATA, data)
    actor, state, jewel = HUNTER, 0x83AED500, 0x102000

    def put(addr, fmt, *values):
        vm.mem_write(addr, struct.pack("<" + fmt, *values))

    def read(addr, fmt="I"):
        return struct.unpack("<" + fmt, vm.mem_read(addr, struct.calcsize("<" + fmt)))

    def table(offset):
        return DATA + read(DATA + offset)[0]

    def run(addr, arg=0):
        for reg, value in ((arm.UC_ARM_REG_R0, actor), (arm.UC_ARM_REG_R1, arg),
                           (arm.UC_ARM_REG_SP, STOP - 16), (arm.UC_ARM_REG_LR, STOP | 1)):
            vm.reg_write(reg, value)
        vm.emu_start(addr | 1, STOP, count=10000)
        assert vm.reg_read(arm.UC_ARM_REG_PC) == STOP, hex(addr)
        return vm.reg_read(arm.UC_ARM_REG_R0)

    def stub(addr, func):
        def call(cpu, *_):
            value = func(*(cpu.reg_read(arm.UC_ARM_REG_R0 + i) for i in range(3)))
            cpu.reg_write(arm.UC_ARM_REG_R0, value or 0)
            cpu.reg_write(arm.UC_ARM_REG_PC, cpu.reg_read(arm.UC_ARM_REG_LR))
        vm.hook_add(UC_HOOK_CODE, call, begin=addr, end=addr)

    assert read(table(0xEC) + 104 * 34, "H12xhHhHhHhHhH") == (
        214, 10, 514, 15, 514, 20, 514, 20, 514, 20, 514)
    assert read(table(0xAA8) + 490, "5H") == (23, 1, 214, 1, 0)
    assert read(table(0xAB0) + 43 * 6, "3H") == (49, 25, 1)
    assert all(514 not in read(table(0x594) + 28 * i, "7I") for i in range(382))
    assert read(table(0xF0) + 86 * 48 + 40, "2h") == (3, 5)
    assert read(table(0xAA0) + 8, "H") == (30,)
    put(0x82BB48C0, "I", DATA)
    for directory, count in ((0xAA0, 2), (0xB78, 4)):
        ptr = table(directory)
        put(DATA + directory - 4, "I", ptr)
        for i in range(count):
            sub = ptr + 4 * i
            put(sub, "I", DATA + read(sub)[0])
    put(0x82D97A4C, "I", 1)  # already initialized C++ static
    put(actor, "B", 1)
    put(actor + 2854, "H", 45)
    put(actor + 2860, "H", 100)
    # Emulate skill lookup, slot ownership, the incoming timing result,
    # dispatch to the renderer and calls to the sharpness subsystem.
    stub(0x81846E40, lambda *_: 1)  # even HBG with shield is excluded
    stub(0x81818BF8, lambda *_: state)
    stub(0x816D4F28, lambda *_: jewel)
    stub(0x8114690C, lambda a, e, x: int(e == 514 and enabled))
    stub(0x8122A608, lambda a, q, x: int(q == 25 and boost))
    stub(0x8182B5C6, lambda a, flag, x: int(flag == 0x10000000 and locked))
    stub(0x81FD38F4, lambda p, *_: fx.append(read(p + 64, "2I")))
    stub(0x8184344C, lambda a, d, x: sharp.append(d))
    stub(0x81F96734, lambda a, node, kind: glint.append((node, kind)))
    stub(0x818431FE, lambda a, d, mode: deferred.append((d, mode)))
    enabled, locked, boost = True, False, True
    plus = {0: (5, 15), 3: (2, 10), 4: (4, 12), 7: (5, 11),
            9: (5, 20), 11: (5, 13), 12: (4, 10), 13: (4, 10)}
    for w in range(14):
        put(actor + 3, "B", w)
        for style in range(4):
            put(actor + 3394, "B", style)
            allowed = w in plus and (w != 7 or style == 3) and (w != 12 or style >= 2)
            assert bool(run(0x81146D5A)) == allowed
            assert bool(run(0x81838D56)) == (allowed and (w, style) != (0, 2))
        for boost, timed in ((False, False), (True, False), (True, True)):
            put(state + 1384, "HHBB", 0, 0, 0, 0)
            put(jewel + 12, "B", timed)
            fx, sharp, glint, values = [], [], [], []
            guard = 0x81149AFE if boost else 0x81146E1A
            n = 2 if timed else 6 if boost else 10
            for _ in range(n + 1):
                run(guard)
                values.append(run(0x81149A0C if boost else 0x81146FD4, 250) - 250)
                if allowed:
                    assert read(state + 1384, "H") == (30,)
                for _ in range(29):
                    run(0x8114706E)
                old = read(state + 1384, "HHBB")
                run(guard)
                assert read(state + 1384, "HHBB") == old
                run(0x8114706E)
                assert read(state + 1384, "H") == (0,)
            run(0x811470C0)
            run(0x811470C0)
            if not allowed:
                assert not any(values) and not fx and not glint and not sharp
                continue
            base, early, late = ((15, 50, 25) if w in (0, 12, 13)
                                 else (10, 30, 20) if w == 7 else (20, 70, 30))
            curve = [early] * 3 + [late] * 3 if boost else [base * 2] * 5 + [base] * 5
            assert values == [sum(curve[:i * (3 if timed else 1)]) for i in range(1, n + 2)]
            normal = 29 if timed else 17
            assert fx == [(3017, normal)] * (n - 1) + [(3017, normal + 1)] * 2 + [(3013, 12)]
            assert sharp == ([plus[w][timed]] if boost else [])
            assert glint == ([(2 if w in (3, 4, 9) else 18, 21)] if boost else [])
            run(0x81146DCA)
            assert read(state + 1384, "HHBB") == (0, 0, 0, 0)

    put(actor + 3, "B", 9)
    put(actor + 2854, "H", 100)
    enabled = False
    run(0x81149AFE)
    assert read(state + 1388, "B") == (0,)
    enabled = locked = True
    deferred, sharp, glint = [], [], []
    for timed in (True, True, True, False):
        put(jewel + 12, "B", timed)
        put(state + 1384, "H", 0)
        run(0x81149AFE)
    run(0x81149DE4)
    assert not deferred and not sharp and not glint and read(state + 1596, "H") == (25,)
    locked = False
    run(0x81149DE4)
    assert deferred == [(25, 0)] and read(state + 1596, "H") == (0,)

    for pc in (0x81847110, 0x8182D39E, 0x8173CAB2, 0x8182B03C):
        stub(pc, lambda *_: 0)
    put(actor + 3344, "I", 0x101000)
    for source in (0, 1):
        put(0x101010, "B", source)
        for reaction in range(5):
            put(state + 1384, "HHBB", 10, 10, 4, 3)
            put(actor + 1040, "B", reaction)
            run(0x817E8CEE)
            expected = (0, 0, 0, 0) if source and reaction in (2, 3) else (10, 10, 4, 3)
            assert read(state + 1384, "HHBB") == expected

    # Four lower launches (7:0..3) also set airborne mode, independently
    # of the two high launches (7:10..11). Keep native 8182DFB6 and 817E8CEE.
    motion = []
    stub(0x8183E574, lambda a, clip, x: motion.append(clip))
    stub(0x8168CA9C, lambda a, flags, pos: put(pos, "3f", 0., 0., 0.))
    for pc in (0x8183EB56, 0x81719EF2, 0x8100C134, 0x8183E7A8):
        stub(pc, lambda *_: 0)
    for action in range(4):
        slot = 0x82590670 + action * 36
        assert round(read(slot, "f")[0], 2) == (-11.17, 11.5)[action % 2]
        put(state + 1384, "HHBB", 10, 10, 4, 3)
        put(actor + 5, "B", 0)
        put(actor + 20, "BB", action, 7)
        put(actor + 1040, "B", 0)
        run(0x817E9730, action)
        assert motion.pop() == (205, 208)[action % 2]
        assert read(actor + 1040, "B") == (2,)
        run(0x817E8CEE)
        assert read(state + 1384, "HHBB") == (0, 0, 0, 0)

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "paired-weapons/tests"))
    from azure_pc import EFFECT, jkr, member, short
    raw = effect.read_bytes()
    assert sha256(raw).hexdigest() == EFFECT
    banks = jkr(member(raw, 18))
    for slot, group, expected in (
            (9, 3013, [(12, 32, 33)]),
            (13, 3017, [(17, 67, 72), (18, 72, 82), (29, 123, 128), (30, 128, 138)])):
        assert short(member(banks, 0), 6 + 4 * slot) == group
        bank = member(banks, slot + 1)
        for selector, first, last in expected:
            assert [i for i in range(short(bank, 2))
                    if short(bank, 28 + i * 112 + 80) == selector] == list(range(first, last))
    print("E514/Q025 Vita 14 weapons x 4 styles, lock, curves, sharpness, ignition, reset and FX passed")


if __name__ == "__main__":
    verify(*(Path(arg) for arg in sys.argv[1:4]))
