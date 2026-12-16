"""E497 stance switching using actual GU queries and the packaged skill graph."""
import struct

from unicorn import arm_const as arm

import menu
from udeki import rate
from zetsurin import BASE, ZETSURIN, costs, setup, skill, write

sites = {0x2864C4, 0x29BF34, 0x2A5CBC}


def sample(g, a):
    # GU natural recovery after its movement/delay gates, and red HP interval
    # before status multipliers. Read S16 before the actual stamina write.
    g.cpu.reg_write(arm.UC_ARM_REG_R4, a)
    g.cpu.reg_write(arm.UC_ARM_REG_S18, 0x40000000)
    g.run(0x29DE00, until=0x29DE54)
    def value():
        return struct.unpack("<f", struct.pack("<I", g.cpu.reg_read(arm.UC_ARM_REG_S16)))[0]
    stamina = value()
    g.cpu.reg_write(arm.UC_ARM_REG_R4, a)
    g.run(0x2A3AB4, until=0x2A3B28)
    return stamina, value()


def prepare(g):
    setup(g)
    g.stub(0xDF814, lambda *_: 0)
    write(g, g.eq + 1236, "B", 0)
    return g.actor


def verify(g):
    a = prepare(g)
    assert sample(g, a) == (2, 120)
    menu.set_batsunou(g)
    for drawn in (1, 0, 1, 0):
        g.run(0x2A2560, a, drawn)
        assert costs(g) == (ZETSURIN if drawn else BASE)
        assert g.run(0x2A69DC, a) == 2 * drawn
        assert sample(g, a) == ((2, 120) if drawn else (4, 30))
        assert [rate(g, (1, slot)) for slot in (1, 2, 3, 22, 161, 162)] == [1.333] * 6
        assert rate(g, (1, 2), 1.3) == 1.333
        assert rate(g, (1, 4)) == rate(g, (16, 800)) == 1
        assert not any(g.run(0x2864C4, a, i) for i in (160, 163, 213, 214, 215, 216))
    for native, baseline in [(214, 60), (213, 30), (215, 240), (216, 480)]:
        skill(g, native, True)
        assert sample(g, a) == (4, 30)
        g.run(0x2A2560, a, 1)
        assert sample(g, a) == (2, baseline)
        g.run(0x2A2560, a, 0)
        skill(g, native, False)
    skill(g, 160, True)
    assert sample(g, a) == (4, 30)
    skill(g, 160, False)
    menu.set_udeki(g)
    assert rate(g, (1, 2)) == 1.333
    menu.set_batsunou(g, False)
    assert sample(g, a) == (2, 120) and rate(g, (1, 2)) == 1.333
    menu.set_udeki(g, False)
    assert rate(g, (1, 2)) == 1
    print("E497 live stance, guard, evasion, HP/stamina rates, native gear and E519 overlap passed")


def peers(left, right):
    for g in (left, right):
        prepare(g)
    for x, y in ((True, False), (False, True), (True, True), (False, False)):
        for g, on in ((left, x), (right, y)):
            menu.set_batsunou(g, on)
            for a in (g.actor, g.remote):
                g.run(0x2A2560, a, 0)
                assert sample(g, a) == ((4, 30) if on and a == g.actor else (2, 120))
    print("E497 sheathed recovery on two clients, both load orders and remote isolation passed")


def legacy(g):
    # Include a live E518 to distinguish valid legacy data from rejected input.
    path = "savedata:/05-forntier-skills-0.bin"
    old = struct.pack("<4sII124xI", b"FSK1", 0, 1025, 0x394B5346 ^ 32)
    g = g.reboot({path: old})
    a = prepare(g)
    assert menu.enabled(g) and costs(g) == BASE and rate(g, (1, 2)) == 1
    menu.set_batsunou(g)
    assert costs(g) == ZETSURIN and struct.unpack_from("<I", g.files[path], 8) == (3073,)
    menu.set_batsunou(g, False)
    assert g.files[path] == old
    print("FSK1 retired bit 10 inert and preserved, E497 independent bit 11 passed")
