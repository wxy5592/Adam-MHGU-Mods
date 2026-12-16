"""T132. GU 1.4 retail actions and the shipped Extreme controller on one HID1 provider."""
import sys
from pathlib import Path
from unicorn import arm_const as arm

sys.path.insert(0, str(Path(__file__).parent))
from verify_hiden import api, start
from verify_style import character_save, SAVE, load_registered_style, setup_controller
from lion import write
import kenshin
import menu


def native(g):
    a, vt = g.actor, g.get(g.actor)
    _, change, rank = api(g)
    # Keep the test's RNG and sharpness vtable, restore w07's real art timer.
    for offset, address in ((0x470, 0x2A3054), (0x474, 0x2A309C), (0x758, 0x2B4AB8)):
        assert g.get(0x174CF64 + offset) == address
        g.put(vt + offset, address)
    lookup = g.alloc(4)
    g.put(vt + 0x168, lookup)
    g.stub(lookup, lambda *_: style)

    def draw(value):
        g.put(a + 10112, value)
        return g.run(0x1198BB4, a, 2)

    def debit(pc, value, actor=a):
        g.put(actor + 10112, 100)
        g.cpu.reg_write(arm.UC_ARM_REG_R4, actor)
        g.run(pc, until=pc + 24)  # ldr vtable through blx r3
        assert g.get(actor + 10112) == 100 - value, (hex(pc), value)

    g.put(a + 13104, 3)
    write(g, a + 13108, "f", 900.)
    for style in range(6):
        assert change(7, 0)
        low, high = draw(14), draw(15)
        assert low != high
        for value in (1, 2, 3, 4, 0):
            assert change(7, value)
            full = value == 4
            assert draw(6) == low and draw(7) == (high if full else low)
            for pc, base in ((0x119AD58, 15), (0x119B45C, 20), (0x119B78C, 25), (0x119E5C8, 10)):
                debit(pc, base // 2 if full else base)
            assert g.get(a + 13104) == 3
    assert change(7, 4) and rank(7) == 4
    debit(0x119AD58, 15, g.remote)
    g.put(g.remote + 10112, 7)
    assert not g.run(0x2A3054, g.remote, 15)
    debit(0x119EF9C, 1)
    assert kenshin.wear(g, -3) == -3
    g.run(0x2A309C, a, 1, -1)
    assert g.get(a + 10112) == 100 and kenshin.wear(g, -3) == -1
    g.run(0x2A309C, a, -100, -1)
    assert not g.get(a + 10112) and kenshin.wear(g, -3) == -3
    menu.set_kenshin(g)
    assert kenshin.wear(g, -3) == -1
    menu.set_kenshin(g, False)
    assert kenshin.wear(g, -3) == -3
    write(g, a + 0x3338, "f", 1.)
    debit(0x119AD58, 0)
    write(g, a + 0x3338, "f", 0.)
    write(g, g.eq + 1236, "B", 14)
    assert not rank(7)
    debit(0x119AD58, 15)
    write(g, g.eq + 1236, "B", 7)
    print("GU w07: six draw paths, native costs, decay, reset, art, E293, other weapon and guest passed")


def extreme(g):
    a = g.actor
    _, change, _ = api(g)
    path = Path(__file__).resolve().parents[2] / "long-sword-extreme"
    nro = path / "dist/long-sword-extreme/romfs/nativeNX/plugins/long_sword_extreme.nro"
    assert nro.read_bytes() == (path / nro.name).read_bytes()
    desc = load_registered_style(g, nro, base=0xA400000)
    update = g.style_update(desc)
    inputs = g.alloc(40)
    g.put(a, 0x174CF64)
    g.put(a + 240, g.alloc(512))
    action = setup_controller(g, a)
    for addr in (0x2A309C, 0x2864C4):
        g.cpu.hook_del(g.traps.pop(addr))
    g.stub(0x53B55C, lambda *_: 0)
    write(g, a + 28, "f", 2.)
    write(g, a + 5088, "f", 900.)

    def frame(at, bits=0):
        g.cpu.mem_write(inputs, bits.to_bytes(16, "little"))
        write(g, a + 1276, "3f", at + 1., at, 240.)
        g.run(update, a, inputs)
        return g.half(a + 9482) - 0x8000

    def begin(state, gauge):
        g.exit_controller(update, 0)
        action(16, 0x8000 + state)
        g.put(a + 10112, gauge)
        frame(0)
        return g.get(a + 10112)

    shoulder = 1 << 27

    def hold(gauge):
        g.exit_controller(update, 0)
        g.put(a + 10112, gauge)
        action(1, 0)
        frame(0, (1 << 70) | shoulder)
        for _ in range(13):
            state = frame(0, shoulder)
        return state, g.get(a + 10112)

    for value in (0, 3, 4):
        assert change(7, value)
        divisor = 2 if value >= 4 else 1
        for state, cost in ((7, 15), (9, 20), (15, 25), (28, 15), (30, 15), (31, 0)):
            assert begin(state, 100) == 100 - cost // divisor
        first, low, mid, high = [n // divisor for n in (15, 50, 75, 100)]
        for gauge, state in ((first - 1, 18), (first, 7), (low - 1, 7), (low, 54),
                             (mid - 1, 54), (mid, 55), (high - 1, 55), (high, 56)):
            left = gauge if state == 18 else gauge - first if state == 7 else 0
            assert hold(gauge) == (state, left), (value, gauge, state)
            assert not g.get(a + 13104)
        dash = 20 // divisor
        for gauge in (dash - 1, dash):
            begin(85, gauge)
            assert frame(2, shoulder) == (71 if gauge == dash else 82)
        write(g, inputs + 34, "h", 120)
        write(g, a + 5136, "h", 120)
        begin(71, dash)
        for t in range(2, 94, 2):
            assert frame(t, shoulder) == 71
        assert frame(94) == 72 and not g.get(a + 10112)
        write(g, inputs + 34, "h", 0)
        write(g, a + 5136, "h", 0)
    write(g, a + 0x3338, "f", 42.)
    assert hold(50) == (56, 50) and begin(7, 100) == 100
    write(g, a + 0x3338, "f", 0.)
    assert hold(50) == (56, 0)
    print("HID1 and Extreme w07: three stages, draw, sprint, all discharge thresholds and free art passed")


def verify(sdk):
    g = start(sdk, files={SAVE: character_save({7: 12})})
    kenshin.setup(g)
    write(g, g.eq + 1236, "B", 7)
    native(g)
    extreme(g)
    for site in (0x2A3054, 0x2A309C):
        for failure in ("missing", "rejected"):
            h = start(sdk, **{failure: site})
            write(h, h.eq + 1236, "B", 7)
            read, change, rank = api(h)
            assert change(7, 4) and read(7) == 4 and not rank(7)
            assert change(7, 3) and rank(7) == 3
    print("Spirit hook signature failures and Forge rejections isolated")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
