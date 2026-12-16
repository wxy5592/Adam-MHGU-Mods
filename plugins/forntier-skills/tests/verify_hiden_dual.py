"""Double Dragon. Vita damage callbacks, GU native contacts and Extreme w06."""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_hiden import api, start
from verify_lion_frontier import HUNTER, DATA, CONTACT, OBJECT, WORLD, arm
from frontier_resistance import setup, UC_HOOK_CODE
from lion import tick, write
import garou
import menu
import verify_style as style

ROOT = Path(__file__).resolve().parents[2] / "dual-blades-extreme"
NORMAL = {7, 18, 34, 35, 64}
RELEASE = set(range(65, 72))


def source(elf, dat):
    vm, data, put, run, effects = setup(elf, dat, (
        0x816BC05C, 0x81DBE558, 0x8120A1CC, 0x81900FDE, 0x816BE94C,
        0x818FE0BE, 0x81014B4C))
    params, = struct.unpack_from("<I", data, 0x660)
    assert params == 0xE575C0 and data[params + 188] == 6
    assert data[params + 168:params + 172] == struct.pack("<f", 1.1)
    put(DATA + 0x660, DATA + params)
    put(0x82C3B320, WORLD)
    put(CONTACT + 172, HUNTER)
    put(CONTACT + 180, OBJECT)
    vm.mem_write(HUNTER + 3, b"\x06")

    def gains(cpu, *_):
        values.append((cpu.reg_read(arm.UC_ARM_REG_R1), cpu.reg_read(arm.UC_ARM_REG_R2)))
        cpu.reg_write(arm.UC_ARM_REG_PC, cpu.reg_read(arm.UC_ARM_REG_LR))

    vm.hook_add(UC_HOOK_CODE, gains, begin=0x818439EC, end=0x818439EC)
    for entry in (0x81DBF4C8, 0x81DBF600):
        for phase in range(4):
            for effect in (309, 310):
                effects.clear()
                effects.add(effect)
                vm.mem_write(HUNTER + 3148, bytes([phase]))
                for kind in (1, 29, 86, 87, 88, 168):
                    values = []
                    put(CONTACT + 8, 3)
                    put(OBJECT + 16, 1)
                    vm.mem_write(OBJECT + 3, bytes([kind]))
                    run(entry, CONTACT)
                    expected = phase and effect == 309 and kind == 1
                    assert values == ([(6 << 12, 1)] if expected else []), (entry, phase, kind, values)
    # Exit before the unrelated movement, command and network updates.
    def done(cpu, *_):
        cpu.emu_stop()

    vm.hook_add(UC_HOOK_CODE, done, begin=0x817C569A, end=0x817C569A)
    from verify_lion_frontier import STOP
    vm.mem_write(HUNTER + 3148, b"\0")
    for effect in (309, 310):
        effects.clear()
        effects.add(effect)
        for state in range(89):
            for i, value in enumerate((HUNTER, 1, state, 0)):
                vm.reg_write(arm.UC_ARM_REG_R0 + i, value)
            vm.reg_write(arm.UC_ARM_REG_SP, STOP - 16)
            vm.emu_start(0x8182CA23, STOP, count=4000)
            assert vm.reg_read(arm.UC_ARM_REG_PC) == 0x817C569A
            scale = 1.2 if state in NORMAL else 1.1 if state in RELEASE else 1.
            assert vm.mem_read(HUNTER + 3108, 4) == struct.pack("<f", scale if effect == 309 else 1.)
    print("Vita w06 Q12 6, excluded targets, both damage callbacks and 89 action rates passed")


def exercise(sdk, extreme):
    files = {style.SAVE: style.character_save({11: 11})} if extreme else {}
    g = garou.setup(start(sdk, files=files, reverse=extreme))
    menu.set_lion(g, False)
    a = g.actor
    g.put(a, 0x174F2B4)
    write(g, g.eq + 1236, "B", 11)
    write(g, a + 5078, "hhh", 100, 150, 100)
    write(g, a + 1284, "f", 240.)
    write(g, a + 28, "f", 0.25)
    write(g, a + 5088, "ff", 600., 900.)
    g.stub(0x27C6F8, lambda *_: 0)
    _, change, rank = api(g)

    def rate(slot, expected, actor=a, group=16):
        write(g, actor + 9478, "H2xH", group, slot)
        got = g.run(g.symbols["skills_rate_factor"], actor)
        assert struct.pack("<I", got) == struct.pack("<f", expected), (slot, expected, hex(got))

    def stamina():
        return struct.unpack("<f", g.cpu.mem_read(a + 5088, 4))[0]

    if extreme:
        path = ROOT / "dist/dual-blades-extreme/romfs/nativeNX/plugins/dual_blades_extreme.nro"
        assert path.read_bytes() == (ROOT / path.name).read_bytes()
        g.put(a + 240, g.alloc(128))
        update = g.style_update(style.load_registered_style(g, path, base=0x9600000))
        action = style.setup_controller(g, a)
        for addr in (0x2864C4, 0x2A2560, 0x2A5CE4, 0x283238, 0x2A25A8):
            g.cpu.hook_del(g.traps.pop(addr))
        for addr in (0x2B6E5C, 0x2AD288, 0xDD4C4):
            g.stub(addr, lambda *_: 0)
        g.stub(0xDF814, lambda *_: g.eq)
        inputs = g.alloc(40)

        def enter(phase):
            g.exit_controller(update, 0)
            g.put(inputs, 1 << 27)
            action(16, 0x8000 + 65)
            for frame in (0, (0, 0, 32, 63)[phase]):
                write(g, a + 28, "f", 0.)
                write(g, a + 1276, "ff", frame + 1, frame)
                g.run(update, a, inputs)
            assert g.half(a + 13168) & 3 == (1 if phase == 1 else 3)
            g.put(inputs, 0)
            action(1, 0)
            write(g, a + 1204, "H", 0)

    row = g.alloc(56)
    g.stub(g.trampolines[0x2B76CC], lambda *_: 17)

    def accept(_, contact, target, p):
        g.put(contact + 176, target)
        write(g, contact + 180, "B", 1)
        return 42

    g.stub(g.trampolines[0x176AD0], accept)

    def arm_blade(hand, serial, delay=0., actor=a, kind=1, power=10, start=0):
        c = actor + 12320 + hand * 184
        g.cpu.mem_write(c, bytes(184))
        g.put(c + 12, actor)
        g.put(c + 48, 0x20)
        write(g, c + 52, "H2xhB", serial, power, kind)
        write(g, c + 109, "B", 1)
        write(g, row, "h", start)
        assert g.run(0x2B76CC, actor, c, row, 7) == 17
        write(g, c + 92, "f", delay)
        return c

    def hit(c, gain):
        before = stamina()
        assert g.run(0x176AD0, g.collision, c, g.enemy, 0, 0, 0, 0, 0) == 42
        assert stamina() == before + gain, (before, gain, stamina())

    write(g, a + 13168, "B", 1)
    for value in (0, 1, 2, 3):
        assert change(11, value)
        rate(13, 1.)
        hit(arm_blade(0, 2), 0)
    assert change(11, 4) and rank(11) == 4
    for slot in range(83):
        rate(slot, 1.2 if slot in (13, 14, 15, 68) else 1.)
    rate(13, 1., group=1)
    rate(13, 1., actor=g.remote)
    for state in range(89):
        expected = 1.2 if state in NORMAL else 1.1 if state in RELEASE else 1.
        rate(0x8000 + state, expected if extreme else 1.)
    for flags in (0, 2, 1, 3):
        write(g, a + 13168, "B", flags)
        hit(arm_blade(0, 7), 12 if flags & 1 else 0)
    assert change(11, 4) and rank(11) == 4
    rate(13, 1.2)
    if extreme:
        for phase in (1, 2, 3):
            enter(phase)
            hit(arm_blade(0, 8), 12)
    write(g, a + 5088, "f", 600.)
    write(g, a + 9478, "H2xH", 16, 0x8054 if extreme else 5)
    # Simultaneous paired contact, including a second target or late hit.
    one, two = arm_blade(0, 10), arm_blade(1, 11)
    tick(g)
    hit(two, 12)
    tick(g)
    hit(one, 0)
    hit(two, 0)
    # Actual multihits, with the same issue frame or distinct frames.
    for delay, frame, hdp in ((4., 0., 0), (0., 10., 0), (0., 0., 2)):
        write(g, a + 1280, "f", 0.)
        one = arm_blade(0, 12)
        write(g, a + 1280, "f", frame)
        two = arm_blade(1, 13, delay, start=hdp)
        tick(g)
        hit(one, 12)
        hit(two, 12)
        hit(two, 0)
    hit(arm_blade(0, 15, actor=g.remote), 0)
    hit(arm_blade(0, 16, kind=66), 0)
    hit(arm_blade(0, 17, power=0), 0)
    write(g, a + 5088, "f", 895.)
    hit(arm_blade(0, 18), 5)
    write(g, a + 5088, "f", 600.)
    assert change(11, 0)
    hit(arm_blade(0, 19), 0)
    rate(13, 1.)
    print("GU", "Extreme" if extreme else "native", "rates, paired and separate contacts, cap, tiers, peer exclusion passed")


if __name__ == "__main__":
    sdk, elf, dat = map(Path, sys.argv[1:])
    source(elf, dat)
    exercise(sdk, False)
    exercise(sdk, True)
