"""E289, actual GU 1.4 drain, run, guard and evade settlement with the release NRO."""
import struct
from unicorn import arm_const as arm

from garou import skill
from lion import write
import menu

sites = {0x2864C4, 0x29BF34, 0x2A5CBC}
EVADE = 0x2CFD90  # Native roll BL. 2A609C also enters DISCRETE for guards.
DISCRETE, GUARD, DRAIN, RUN = 0x2A5EBC, 0x2A609C, 0x2A5CE4, 0x2A60EC


def setup(g):
    # Supply neutral actor states and the food query. Keep native equipment
    # lookup, both calls to Runner and the final 2A3E50 stamina write.
    g.food = set()
    g.guard_power = 12
    g.skills = g.alloc(1200)
    g.put(g.eq + 396, g.skills)
    vt = g.alloc(2240)
    g.cpu.mem_write(vt, bytes(g.cpu.mem_read(g.get(g.actor), 2240)))
    for offset, fun in ((432, lambda *_: 0), (436, lambda *_: 0),
                        (528, lambda a, i, *_: int(i == 5 and g.get(a + 10768) != 0)),
                        (984, lambda *_: 0), (1416, lambda *_: g.guard_power)):
        target = g.alloc(4)
        g.put(vt + offset, target)
        g.stub(target, fun)
    for a in (g.actor, g.remote):
        g.put(a, vt)
        g.run(0x2A2560, a, 1)
        g.put(a + 5068, 1)
        write(g, a + 28, "f", 1.)
    g.stub(0x27C6F8, lambda *_: 0)
    g.stub(0x2864D4, lambda _, index, *__: int(index in g.food))


def cost(g, entry=EVADE, amount=150., actor=None, current=600., flag=0):
    a = actor or g.actor
    write(g, a + 5088, "ff", current, 900.)
    g.cpu.reg_write(arm.UC_ARM_REG_S0, struct.unpack("<I", struct.pack("<f", -amount))[0])
    if entry == EVADE:
        g.run(entry, a, flag, 0, until=entry + 4)
    else:
        g.run(entry, a, flag, 0)
    after, cap = struct.unpack("<ff", g.cpu.mem_read(a + 5088, 8))
    assert cap == 900.
    return current - after


def costs(g, actor=None):
    return tuple(cost(g, entry, amount, actor) for entry, amount in
                 [(EVADE, 150.), (GUARD, 0.), (DRAIN, 1.), (RUN, 0.)])


BASE = (150., 150., 1., 1.)
CONSTITUTION = (75., 75., 1., 1.)
ZETSURIN = (75., 75., .5, .5)


def command_skill(g):
    # GU command evaluator, after the separate fixed stamina check.
    # 157 must be absent so the initial branch reaches the 156 query.
    g.cpu.reg_write(arm.UC_ARM_REG_R4, g.actor)
    return g.run(0x2EC130, until=0x2EC150)


def verify(g):
    setup(g)
    a = g.actor
    assert costs(g) == BASE, costs(g)
    assert command_skill(g) == 0
    skill(g, 156, True)
    assert costs(g) == CONSTITUTION and command_skill(g) == 1
    skill(g, 156, False)
    menu.set_batsunou(g)
    assert command_skill(g) == 1
    menu.set_batsunou(g, False)
    skill(g, 157, True)
    assert cost(g) == 112.5
    menu.set_batsunou(g)
    assert costs(g) == ZETSURIN, costs(g)
    assert g.run(0x2864C4, a, 154) == 0  # outside the drain functions
    assert g.run(0x2864C4, a, 156) == 1  # SDK style pre-check
    assert g.run(0x2864C4, g.remote, 156) == 0
    for power, expected in [(14, 75.), (15, 100.), (39, 100.), (40, 180.)]:
        g.guard_power = power
        assert cost(g, GUARD) == expected
    g.guard_power = 12
    assert cost(g, current=74.) == 74.
    assert cost(g, current=75.) == 75.
    assert cost(g, DISCRETE) == 75.  # Unidentified 150-unit debit.
    assert costs(g, actor=g.remote) == (112.5, 112.5, 1., 1.)
    # Trigger actual GU roll settlement twice without resetting the reservoir.
    menu.set_garou(g)
    write(g, a + 5088, "ff", 150., 150.)
    for left in (75., 0.):
        g.cpu.reg_write(arm.UC_ARM_REG_R4, a)
        g.cpu.reg_write(arm.UC_ARM_REG_R5, a + 10296)
        g.cpu.reg_write(arm.UC_ARM_REG_R6, 0)
        g.run(0x2CFD34, until=0x2CFD94)
        assert struct.unpack("<ff", g.cpu.mem_read(a + 5088, 8)) == (left, 150.)
    menu.set_garou(g, False)
    assert cost(g, amount=25.) == 12.5
    assert cost(g, DRAIN, -5.) == -5.
    assert cost(g, 0x2A3E50, 100., flag=1) == 100.
    for kind in (*range(14), 16, 17, 18):
        write(g, g.eq + 1236, "B", kind)
        assert costs(g) == ZETSURIN
    write(g, g.eq + 1236, "B", 0)
    for off in (10500, 10768):
        write(g, a + off, "f", 30.)
        assert costs(g) == (0.,) * 4
        write(g, a + off, "f", 0.)
    for flags in (5, 9, 0):
        g.put(a + 5068, flags)
        assert g.run(0x2864C4, a, 156) == 0
    g.put(a + 5068, 1)
    g.food.update([4, 33])
    assert cost(g, flag=1) == 75.
    for native in (154, 156):
        skill(g, native, True)
    assert costs(g) == ZETSURIN
    menu.set_batsunou(g, False)
    assert costs(g) == (75., 75., .5, .5)
    g.food.clear()
    for native in (154, 156):
        skill(g, native, False)
    assert cost(g) == 112.5
    skill(g, 157, False)
    assert costs(g) == BASE
    print("E289 actual GU discrete, guard tiers, continuous, sprint, waivers, food and gear passed")


def verify_peers(left, right):
    for g in (left, right):
        setup(g)
    for x, y in ((True, False), (False, True), (True, True), (False, False)):
        for g, enabled in ((left, x), (right, y)):
            menu.set_batsunou(g, enabled)
            assert costs(g) == (ZETSURIN if enabled else BASE)
            assert g.run(0x2864C4, g.remote, 156) == 0
    print("E289 two independent clients, both load orders and remote isolation passed")


def with_garou(g):
    import garou
    garou.setup(g)
    g.run(0x2A2560, g.actor, 1)
    menu.set_garou(g)
    menu.set_batsunou(g)
    g.put(g.eq + 396, g.skills)
    for cap, expected in ((150., 2), (151., 0), (150., 2)):
        garou.capacity(g, cap, 75.)
        assert g.run(0x2A69DC, g.actor) == 2
        assert g.run(0x2864C4, g.actor, 156) == 1
        g.run(0x2A2560, g.actor, 0)
        assert g.run(0x2A69DC, g.actor) == expected
        assert g.run(0x2864C4, g.actor, 156) == 0
        g.run(0x2A2560, g.actor, 1)
    menu.set_batsunou(g, False)
    assert g.run(0x2864C4, g.actor, 156) == 0
    assert g.run(0x2A69DC, g.actor) == 2
    print("E289 and E252 independent cost and evasion checks passed")


def unavailable(g):
    setup(g)
    menu.set_batsunou(g)
    assert costs(g) == BASE
    assert any("E497 disabled" in text for _, text in g.logs)
    print("E289 fail-closed on a rejected shared skill hook passed")
