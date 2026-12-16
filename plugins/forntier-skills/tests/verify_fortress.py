"""T212 in GU 1.4 with actual skill lookups, chip callers, stance and menu."""
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).parent))
import verify_skills as replay
from verify_levels import select
from verify_style import api_for
from unicorn import arm_const as arm
from lion import write
import menu
import udeki
import zetsurin


def setup(g):
    zetsurin.setup(g)
    a = g.actor
    for off in (1412, 1428, 1432, 2168):
        callback = g.alloc(4)
        g.stub(callback, lambda *_: 0)
        g.put(g.get(a) + off, callback)
    for owner in (a, g.remote):
        g.put(owner + 9488, 16)
        write(g, owner + 9478, "H2xH", 32, 0)
        write(g, owner + 12820, "HBBHHh", 0, 1, 65, 0, 1, 80)
        write(g, owner + 5088, "ff", 900., 900.)
    write(g, g.eq + 1236, "B", 3)
    return a


def timer(g, actor):
    write(g, actor + 13096, "f", 2400.)
    g.cpu.reg_write(arm.UC_ARM_REG_R4, actor)
    g.run(0x11B0A44, until=0x11B0A4C)
    return struct.unpack("<f", g.cpu.mem_read(actor + 13096, 4))[0]


def verify(sdk):
    g = replay.start(sdk)
    a = setup(g)
    api = g.get(api_for(g, b"frontier::GuardBoostV1", b"FGB1"))

    def state():
        return tuple(g.run(0x2864C4, a, i) for i in (169, 168, 171)) + (
            g.run(api, a), g.run(0x2F4A2C, a))

    def block(angle, flags=0):
        write(g, a + 12820, "H", flags)
        return g.run(0x2F2BA0, a, round(angle * 65536 / 360))

    base, low, high, over = (0, 0, 0, 0, 65), (1, 0, 0, 0, 55), (0, 1, 1, 0, 45), (0, 1, 1, 1, 35)
    assert state() == base, state()
    assert not block(179) and not block(0, 32)
    label = "防御性能强化"
    menu.preference(g, "要塞", label, label + "+1", "关")
    for level, expected in [(1, (low, high, over)), (2, (high, over, over))]:
        select(g, "要塞", "要塞+" + str(level))
        for i, target in enumerate(expected):
            if i:
                menu.preference(g, "要塞", label, "关" if i == 1 else label + "+1", label + "+" + str(i))
            assert state() == target, (level, i, target, state())
            assert block(179) == target[3], (level, i, target, g.half(a + 9478), g.half(a + 9482), g.get(a + 9488))
            assert block(0, 32) == target[2]
            assert not block(0, 0x100)
            assert not g.run(api, g.remote)
            assert g.run(0x2F4A2C, g.remote) == 65
            write(g, g.eq + 1236, "B", 9)
            assert timer(g, a) == (1920 if target[3] else 2400)
            assert timer(g, g.remote) == 2400
            write(g, g.eq + 1236, "B", 3)
        if level == 1:
            menu.preference(g, "要塞", label, label + "+2", "关")
            assert zetsurin.cost(g) == 112, zetsurin.cost(g)
            g.food.add(4)
            assert zetsurin.cost(g) == 75
            g.food.clear()
            for skill in (156, 275, 293):
                zetsurin.skill(g, skill, True)
                assert zetsurin.cost(g) == 75
                zetsurin.skill(g, skill, False)
            assert zetsurin.cost(g, zetsurin.DRAIN, 1.) == .5
            assert udeki.rate(g, (1, 1)) == 1.333
            assert udeki.rate(g, (1, 1), actor=g.remote) == 1.
            write(g, a + 9478, "H2xH", 32, 0)
            select(g, "要塞", "关")
            assert state() == base and zetsurin.cost(g) == 150
    print("T212 x Z017, 168/169/171, power, angle, cooldown, stamina and local scope passed")
    write(g, g.eq + 1236, "B", 0)
    assert not block(101) and block(99)
    write(g, g.eq + 1236, "B", 4)
    assert not g.run(api, a)
    for weapon in (3, 9):
        write(g, g.eq + 1236, "B", weapon)
        for stance in (0, 1, 9):
            write(g, a + 9478, "H2xH", 32, stance)
            assert block(180)
        write(g, a + 9478, "H2xH", 32, 2)
        assert block(119) and not block(121)
        g.put(a + 9488, 0)
        assert not block(119)
        g.put(a + 9488, 16)
        write(g, a + 9478, "H2xH", 32, 0)
        write(g, a + 12823, "B", 12)
        assert g.run(0x2F4A2C, a) == 1
        write(g, a + 12823, "B", 65)
    write(g, g.eq + 1236, "B", 3)
    assert zetsurin.cost(g) == 75
    for power, front, rear in [(12, 25, 50), (20, 50, 100), (50, 180, 360)]:
        g.guard_power = power
        for angle, expected in [(0, front), (32768, rear)]:
            write(g, a + 12824, "H", angle)
            write(g, a + 5088, "ff", 900., 900.)
            g.run(0x2C535C, a, until=0x2C5360)
            debit = 900. - struct.unpack("<f", g.cpu.mem_read(a + 5088, 4))[0]
            assert debit == expected, (power, angle, debit)
    write(g, a + 5078, "h", 150)
    seen = []
    g.stub(g.trampolines[0x2F0C9C], lambda actor, hp, *_: seen.append(-hp & 0xffffffff) or 0)
    for pc in (0x2F4BE8, 0x2F4D48):
        g.run(pc, a, -90, g.alloc(4), 0, until=pc+4)
    g.run(0x2F0C9C, a, -90, g.alloc(4), 0)
    assert seen == [13, 25, 90], seen
    cold = g.reboot(g.files)
    setup(cold)
    menu.preference(cold, "要塞", "技能等级", "要塞+2")
    menu.preference(cold, "要塞", label, label + "+2")
    menu.preference(cold, "要塞", "技能等级", "关", slot=1)
    menu.preference(cold, "要塞", label, label + "+1", slot=1)
    menu.preference(cold, "要塞", "技能等级", "关", slot=2)
    menu.preference(cold, "要塞", label, label + "+1", slot=2)
    menu.set_batsunou(g)
    select(g, "要塞", "关")
    assert state() == base and zetsurin.cost(g) == 75
    menu.set_batsunou(g, False)
    assert zetsurin.cost(g) == 150
    print("Guard debit tiers, chip caps, shared E289, close and FSK1 reload passed")
    for site in replay.FORTRESS:
        for key in ("missing", "rejected"):
            alt = replay.start(sdk, **{key: site})
            actor = setup(alt)
            select(alt, "要塞", "要塞+2")
            assert not alt.run(0x2864C4, actor, 168)
            assert zetsurin.cost(alt) == 150
    for site in (0x2F2D68, 0x11B0A44):
        alt = replay.start(sdk, missing=site, preceding=8)
        actor = setup(alt)
        select(alt, "要塞", "要塞+2")
        assert alt.run(0x2F4A2C, actor) == 65
    print("Failed hook and signature isolation passed")


def verify_clients(sdk):
    clients = [replay.start(sdk, reverse=order) for order in (False, True)]
    for g in clients:
        setup(g)
    for left, right in ((2, 0), (1, 2), (0, 2), (2, 2), (0, 0)):
        for g, level in zip(clients, (left, right)):
            select(g, "要塞", "要塞+" + str(level) if level else "关")
        for g, level in zip(clients, (left, right)):
            for flag in (1, 5, 9, 0, 1):
                g.put(g.actor + 5068, flag)
                expected = (65, 45, 35)[level] if flag == 1 else 65
                assert g.run(0x2F4A2C, g.actor) == expected
                assert g.run(0x2F4A2C, g.remote) == 65
    print("Two independent clients, both orders, local quest only and remote replicas passed")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
    verify_clients(Path(sys.argv[1]))
