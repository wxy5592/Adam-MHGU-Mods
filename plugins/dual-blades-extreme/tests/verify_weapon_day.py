"""Compare w06 upkeep on the Vita with the actual GU style, 05 and 07."""
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_polish import ROOT, arm, install_flavor, style
from verify_skills import start
from frontier_resistance import setup, UC_HOOK_CODE
from verify_lion_frontier import HUNTER, DATA, STOP, WORLD
from zetsurin import DRAIN, menu, skill, write, setup as setup_stamina


def source(elf, dat):
    vm, data, put, run, effects = setup(elf, dat, (
        0x81898A2C, 0x819026B2, 0x817CBDC2, 0x8164DDE2, 0x8181DC60, 0x8182B5C6))
    p, = struct.unpack_from("<I", data, 0x928)
    assert p == 0xCCDCC0 and struct.unpack_from("<2I", data, p + 308) == (2, 2)
    put(DATA + 0x92C, DATA + p)
    put(0x82C3B320, WORLD)
    vm.mem_write(HUNTER + 3, b"\x06")
    vm.mem_write(HUNTER + 18, b"\x01")
    table, = struct.unpack("<I", vm.mem_read(0x82C371E4, 4))
    assert table == 0x825916BC

    def calendar(cpu, *_):
        cpu.reg_write(arm.UC_ARM_REG_R0, table if enabled else 0)
        cpu.reg_write(arm.UC_ARM_REG_PC, cpu.reg_read(arm.UC_ARM_REG_LR))

    vm.hook_add(UC_HOOK_CODE, calendar, begin=0x81869E3A, end=0x81869E3A)
    vm.hook_add(UC_HOOK_CODE, lambda cpu, *_: cpu.reg_write(arm.UC_ARM_REG_R0, 1),
                begin=0x81843C76, end=0x81843C76)
    for enabled in (False, True):
        for effect in (0, 184, 289):
            effects.clear()
            effects.add(effect)
            for phase in (2, 3):
                run(0x811EE130, HUNTER, 13, phase)
                assert vm.mem_read(HUNTER + 3572, 1)[0] == (48 if enabled else 24)
            vm.reg_write(arm.UC_ARM_REG_SP, STOP - 16)
            vm.reg_write(arm.UC_ARM_REG_R0, HUNTER)
            vm.reg_write(arm.UC_ARM_REG_R1, 0xFFFFFFFF)
            vm.emu_start(0x81843C37, 0x818439EC, count=500)
            assert vm.reg_read(arm.UC_ARM_REG_PC) == 0x818439EC
            amount = 4096 // (1 + enabled + bool(effect))
            assert vm.reg_read(arm.UC_ARM_REG_R1) == (-amount & 0xFFFFFFFF)
    print("Vita: event 13, weapon row 6, E184/E289, 24/48 ticks and Q12 drain passed")


def check(sdk):
    g = start(sdk, files={style.SAVE: style.character_save({11: 11})})
    a = g.actor
    g.put(a, 0x174F2B4)
    setup_stamina(g)
    write(g, g.eq + 1236, "B", 11)
    write(g, a + 4, "B", 1)
    write(g, a + 5078, "hhh", 100, 150, 100)
    write(g, a + 5088, "ff", 600., 900.)
    write(g, a + 1284, "f", 240.)
    g.put(a + 240, g.alloc(128))
    path = ROOT / "dist/dual-blades-extreme/romfs/nativeNX/plugins/dual_blades_extreme.nro"
    assert path.read_bytes() == (ROOT / path.name).read_bytes()
    update = g.style_update(style.load_registered_style(g, path, base=0x9600000))
    action = style.setup_controller(g, a)
    for addr in (0x2864C4, 0x2A2560, DRAIN, 0x283238, 0x2A25A8):
        g.cpu.hook_del(g.traps.pop(addr))
    for addr in (0x2B6E5C, 0x2AD288, 0xDD4C4):
        g.stub(addr, lambda *_: 0)
    g.stub(0xDF814, lambda *_: g.eq)
    inputs = g.alloc(40)

    def debit(who, value, kind, _):
        assert who == a and kind == 4
        write(g, a + 5078, "H", (g.half(a + 5078) + value) & 65535)
    g.stub(0x2A451C, debit)

    def tick(frame, dt=0.):
        write(g, a + 28, "f", dt)
        write(g, a + 1276, "ff", frame + 1, frame)
        g.run(update, a, inputs)

    def enter(mode):
        g.exit_controller(update, 0)
        g.put(inputs, 1 << 27)
        action(16, 0x8000 + 65)
        tick(0)
        tick((0, 0, 32, 63)[mode])
        assert g.half(a + 13168) & 3 == (1 if mode == 1 else 3)
        g.put(inputs, 0)
        action(1, 0)
        write(g, a + 1204, "H", 0)

    def cost(step=1.):
        write(g, a + 5088, "ff", 600., 900.)
        tick(0, step)
        return 600. - struct.unpack("<f", g.cpu.mem_read(a + 5088, 4))[0]

    enter(1)
    assert cost() == 1.
    toggle = install_flavor(g, 4, adam_loaded=True)
    assert cost() == 1.
    toggle(True)
    assert cost() == 0.5
    skill(g, 154, True)
    assert cost(2.) == 2730 / 4096
    skill(g, 154, False)
    menu.set_batsunou(g)
    assert cost() == 1365 / 4096, cost()
    skill(g, 154, True)
    assert cost() == 1365 / 4096
    skill(g, 154, False)
    write(g, a + 10500, "f", 12.)
    assert cost() == 0.
    write(g, a + 10500, "f", 0.)
    toggle(False)
    assert cost() == 0.5
    menu.set_batsunou(g, False)
    toggle(True)
    action(16, 0x8000 + 89)
    assert cost() == 1.
    for mode in (2, 3):
        for enabled in (True, False):
            toggle(enabled)
            enter(mode)
            write(g, a + 5078, "hhh", 100, 150, 100)
            tick(0, (96 if enabled else 48) - 1)
            assert g.half(a + 5078) == 100
            toggle(not enabled)
            tick(0, 1)
            assert g.half(a + 5078) == 99
            tick(0, (48 if enabled else 96) * 2)
            assert g.half(a + 5078) == 97
    g.exit_controller(update, a)
    assert g.half(a + 13168) & 3 == 0
    assert g.half(g.remote + 5078) == 0
    print("GU: absent/late 07, Runner, 05 Zetsurin, cap, Dash Juice, sprint, phases, toggle and exit passed")


if __name__ == "__main__":
    sdk, elf, dat = map(Path, sys.argv[1:])
    source(elf, dat)
    check(sdk)
