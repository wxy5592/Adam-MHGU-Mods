"""Exercise E529 in the release NRO with GU's settlement sites and virtual clock."""
import struct

from unicorn import UC_HOOK_CODE, arm_const as arm
from verify_style import api_for

import lion_stats
import menu

sites = {0x17260C, 0x16BEA0, 0x2F0F04, 0x2EECC4} | lion_stats.sites


def settle_body(g, manager, hit, actor, point=0):
    """Run GU's BL through the monster callback, then our two displaced instructions."""
    for reg, value in ((arm.UC_ARM_REG_R4, actor), (arm.UC_ARM_REG_R5, hit),
                       (arm.UC_ARM_REG_R6, manager), (arm.UC_ARM_REG_R8, actor + 10057)):
        g.cpu.reg_write(reg, value)
    result = g.run(0x16BE9C, manager, hit, actor, point, point, point, until=0x16BEA8)
    assert result == g.half(actor + 10058) & 255
    assert g.cpu.reg_read(arm.UC_ARM_REG_R1) == 0x8000
    assert g.cpu.reg_read(arm.UC_ARM_REG_R4) == actor
    assert g.cpu.reg_read(arm.UC_ARM_REG_R5) == hit


def write(g, addr, fmt, *values):
    g.cpu.mem_write(addr, struct.pack("<" + fmt, *values))


def tick(g, frames=2):
    write(g, g.clock + 104, "f", frames)
    assert g.run(0x17260C, g.collision) == g.collision


def state(g):
    return struct.unpack("<III", g.cpu.mem_read(g.gauge, 12))


def watch_gauge(g):
    def record(cpu, *_):
        g.gauge = cpu.reg_read(arm.UC_ARM_REG_R0)

    addr = g.symbols["lion_tick"]
    return g.cpu.hook_add(UC_HOOK_CODE, record, begin=addr, end=addr)


def prepare(g):
    menu.set_lion(g)
    lion_stats.prepare(g)
    write(g, g.actor + 4, "B", 1)
    write(g, g.actor + 4180, "B", 7)
    write(g, g.actor + 5088, "f", 900.)
    g.put(g.actor + 5068, 1)
    g.clock, g.collision, g.quest = (g.alloc(n) for n in (128, 10600, 512))
    g.put(0x188AD90, g.quest)
    g.put(g.quest + 164, g.alloc(4096))
    g.put(0x2126764, g.clock)
    g.put(0x1857830, g.collision)
    roster = g.alloc(100)
    g.put(0x1851FE0, roster)
    a, status, vt, excluded = (g.alloc(n) for n in (48000, 25000, 1200, 4))
    g.enemy = a
    g.put(roster + 28, a)
    g.put(a, vt)
    g.put(a + 5160, status)
    g.put(vt + 1012, excluded)
    g.stub(excluded, lambda *_: 0)
    for off, val in [(46585, 1), (30290, 1), (4180, 7), (29728, 1)]:
        write(g, a + off, "B", val)
    write(g, a + 46576, "H", 0x1001)
    write(g, status + 416, "B", 1)
    g.put(status + 880, 3000)

    watch_gauge(g)
    g.cues = []
    if "lion_emit" in g.symbols:
        g.stub(g.symbols["lion_emit"], lambda a, stage, rise, _: g.cues.append((a, stage, rise)))
    g.stub(g.trampolines[0x17260C], lambda mgr, *_: mgr)
    tick(g)
    assert state(g) == (0, 0, 0)
    return g


def set_level(g, stage):
    # Only the panel and packet tests supply a specific stage. Combat tests
    # below reach it entirely through normal event dispatch.
    tick(g)
    g.put(g.gauge + 8, stage)
    write(g, g.gauge + 12, "BB", 0, 0)


def combat(g):
    a, enemy, manager = g.actor, g.enemy, g.collision
    strike, body = g.alloc(184), g.alloc(184)
    accepted = True
    source = 17
    calls = []

    def dispatch(_, contact, target, point):
        calls.append((contact, target))
        if accepted:
            g.put(contact + 176, target)
            write(g, contact + 180, "B", 1)
        return 42

    def incoming(_, contact, actor, point):
        g.put(actor + 12768, 1)
        write(g, actor + 12820, "HBBHHh", 0, g.half(contact + 58), 0, 0, source, 5)
        return 1

    g.stub(g.trampolines[0x176AD0], dispatch)
    g.stub(g.trampolines.get(0x178B00, 0x178B00), incoming)
    g.stub(g.trampolines[0x2F0F04], lambda *_: 9)
    g.stub(0x2EDD2C, lambda *_: 1)
    g.stub(0x2EE144, lambda *_: 1)
    g.stub(0x2A609C, lambda *_: 0)
    g.stub(0x2864C4, lambda *_: 1)
    vt = g.alloc(2240)
    g.cpu.mem_write(vt, bytes(g.cpu.mem_read(g.get(a), 2240)))
    g.put(a, vt)
    for offset in (1412, 1416, 1420, 1424, 1428, 2164):
        fn = g.alloc(4)
        g.put(vt + offset, fn)
        g.stub(fn, lambda *_: 0)
    g.put(vt + 1784, g.get(0x174F2B4 + 1784))
    g.stub(0x17B9C4, lambda *_: 0)
    g.stub(0x2A2720, lambda *_: 0)

    def hit(power, actor=a, kind=1):
        g.put(strike + 12, actor)
        g.put(strike + 48, 0x20)
        write(g, strike + 56, "hB", power, kind)
        write(g, strike + 109, "B", 1)
        g.put(strike + 176, 0)
        g.put(strike + 180, 0)
        calls.clear()
        assert g.run(0x176AD0, manager, strike, enemy, 0, 0, 0, 0, 0) == 42
        assert calls == [(strike, enemy)]

    def hurt(power, kind=1, ally=False, settle=True):
        nonlocal source
        source = 0xFFFF if ally else 17
        write(g, body + 56, "hB", power, kind)
        settle_body(g, manager, body, a)
        if settle:
            assert g.run(0x2F0F04, a, 5, 0) == 9

    def response(style=3, guard=False, ally=False, kind=1):
        write(g, g.eq + 1241, "B", style)
        g.put(a + 9488, 16 if guard else 0)
        hurt(25, kind=kind, ally=ally, settle=False)
        if style == 5:
            write(g, a + 12820, "H", 0x40)
        end = 0x2EE5C0 if guard else (0x2EE9CC if style == 5 else 0x2EECCC)
        g.run(0x2EE508, a, until=end)
        write(g, g.eq + 1241, "B", 0)

    def weapon(raw):
        write(g, g.eq + 1236, "B", raw)
        g.put(a + 9488, 0)
        g.put(a + 13120, 0)
        write(g, a + 9478, "H2xH", 0, 0)
        tick(g)
        assert state(g) == (0, 0, 0)

    # A rejected dispatch, a tap, another hunter and nonpositive power give nothing.
    accepted = False
    hit(400)
    accepted = True
    hit(100, kind=66)
    hit(1, g.remote)
    hit(0)
    hit(-1)
    assert state(g) == (0, 0, 0)
    hit(99)
    response()
    assert state(g) == (11880, 16000, 0), state(g)
    tick(g)
    assert state(g) == (11880, 16000, 0)
    hit(1)
    assert state(g) == (12000, 16000, 0)
    for stage, midpoint in enumerate((38000, 132000, 220000), 1):
        if stage > 1:
            hit(2000)
            assert state(g)[0] == 240000
            for _ in range(2 if stage == 2 else 5):
                response()
        tick(g, 1)
        assert state(g)[2] == stage - 1
        tick(g, 1)
        assert state(g) == (midpoint, midpoint, stage), state(g)
        assert lion_stats._snapshot(g, a) == lion_stats.EXPECTED[stage]
        if "lion_emit" in g.symbols:
            assert g.cues.pop() == (a, stage, 1)
            tick(g, 36)
            assert not g.cues
            tick(g)
            assert g.cues.pop() == (a, stage, 0)
            tick(g, 30)
            assert g.cues.pop() == (a, stage, 0)
    if 0x2F1918 in g.hooks:
        menu.set_gouhou(g)
        for kind in (7, 18, 19):
            hurt(21, kind)
            tick(g)
            assert state(g) == (220000, 220000, 3)
        menu.set_gouhou(g, False)
    for args in [(20,), (0, 2), (80, 1, True), (99, 1, False, False)]:
        hurt(*args)
        tick(g)
        assert state(g) == (220000, 220000, 3)
    # With the toggle back off, the very same storm contact demotes E529.
    for stage, value in ((2, 132000), (1, 38000), (0, 6000), (0, 0)):
        hurt(21 if stage else 1, 7 if stage == 2 else (1 if stage else 2))
        tick(g)
        assert state(g) == (value, value, stage)
        assert lion_stats._snapshot(g, a) == lion_stats.EXPECTED[stage]
    print("E529 skill gates, both thresholds, cap, rise/idle cues and unguarded demotion passed")


# Guard-age uses 60 Hz GU time for the 3-tick Frontier window. Held guard
    # outside the window gives nothing unless GU actually returns command 77.
    weapon(3)
    write(g, a + 9478, "H2xH", 32, 0)
    g.put(a + 9488, 16)
    for i in range(4):
        tick(g)
        response(style=0, guard=True, ally=i == 0)
        assert state(g) == (0, min(3, i + 1) * 16000, 0), (i, state(g))
    response(guard=True, ally=True)
    assert state(g) == (0, 64000, 0), state(g)
    g.put(a + 9488, 0)
    tick(g)
    g.put(a + 9488, 16)
    tick(g)
    response(style=0, guard=True)
    assert state(g) == (0, 64000, 0)
    tick(g, 20)
    response(style=0, guard=True)
    assert state(g) == (0, 64000, 0)
    g.put(a + 9488, 0)
    tick(g)
    g.put(a + 9488, 16)
    tick(g)
    response(style=0, guard=True)
    assert state(g) == (0, 80000, 0)
    weapon(1)
    g.put(a + 9488, 16)
    write(g, a + 5088, "f", 149.)
    tick(g)
    write(g, a + 5088, "f", 900.)
    tick(g)
    response(style=0, guard=True)
    assert state(g) == (0, 0, 0)
    g.put(a + 9488, 0)
    tick(g)
    g.put(a + 9488, 16)
    tick(g)
    response(style=0, guard=True)
    assert state(g) == (0, 16000, 0)
    for raw, slot in [(7, 107), (3, 54), (9, 80), (3, 22), (9, 136),
                      (7, 0x804E), (9, 0x8025), (8, 0x8059)]:
        weapon(raw)
        write(g, a + 9478, "H2xH", 16, slot)
        g.put(a + 9488, 16)
        tick(g)
        if raw == 8:
            # GU has no native SA guard. Supply the imported policy's success.
            g.run(g.symbols["skills_guarded"], a, 0, 0)
        else:
            response(style=0, guard=True)
        assert state(g) == (0, 12000, 0), (raw, slot, state(g))
    weapon(14)
    g.put(a + 13120, 0x20)
    g.put(a + 9488, 16)
    tick(g)
    response(style=0, guard=True)
    hit(5)
    assert state(g) == (600, 12000, 0), state(g)
    weapon(11)
    response(style=5)
    assert state(g) == (0, 0, 0)
    write(g, a + 9478, "H2xH", 16, 82)
    response(style=5)
    assert state(g) == (0, 12000, 0), state(g)
    weapon(13)
    hit(5)
    response()
    assert state(g) == (550, 10000, 0)
    print("GU first three guard ticks, held guard, ally, Just Guard, Valor, DB/CB GP and IG passed")

    # An immune contact still awards the actual guard. Use fresh weapons
    # to separate the ordinary timed lance guard from the CB guard point.
    if 0x2F1918 in g.hooks:
        for enabled in (False, True):
            menu.set_gouhou(g, enabled)
            for kind in (37, 43, 6, 18, 2):
                for raw, expected in ((3, 16000), (14, 12000)):
                    weapon(raw)
                    g.put(a + 10308, 0x80 if kind == 2 else 0)
                    if raw == 14:
                        g.put(a + 13120, 0x20)
                    g.put(a + 9488, 16)
                    tick(g)
                    response(style=0, guard=True, kind=kind)
                    assert state(g) == (0, expected, 0), (enabled, kind, raw, state(g))
        g.put(a + 10308, 0)
        menu.set_gouhou(g, False)
        print("Timed lance and CB guard points gain once with native skills, E401 and art 9")

    # Real SDK scene traversal and GU capsule/sphere intersection. Sampling
    # twice inside one immunity window counts one serial when the window ends.
    weapon(0)
    write(g, a + 9478, "H2xH", 32, 0)
    g.put(a + 9488, 16)
    tick(g, 8)
    tick(g)
    response(style=0, guard=True)
    assert state(g) == (0, 0, 0)
    write(g, a + 9478, "H2xH", 1, 6)
    g.put(a + 9488, 0)
    tick(g)
    g.put(a + 12896, 0)
    write(g, manager + 28, "B3x7f", 2, 10, 0, 0, 0, 0, 30, 0)
    g.put(manager + 8224, body)
    write(g, body + 5, "BxBB", 1, 7, 1)
    write(g, body + 16, "B", 1)
    write(g, body + 52, "H2xHB", 77, 20, 1)
    write(g, body + 96, "f", 40)
    resource, vt, fn, group, rows = (g.alloc(n) for n in (8, 80, 4, 16, 4))
    g.put(body + 132, resource)
    g.put(resource, vt)
    g.put(vt + 68, fn)
    g.stub(fn, lambda *_: group)
    g.put(group + 4, 1)
    g.put(group + 8, rows)
    g.put(rows, 1)
    g.put(manager + 10288, 1)
    for x, valor, amount in [(200, False, 0), (0, True, 0), (0, False, 16000)]:
        write(g, manager + 8240, "B3x7f", 1, 10, x, 0, 0, 0, 0, 0)
        if valor:
            response(style=5)
        for frames in (4., 2., 0.):
            write(g, a + 11072, "f", frames)
            tick(g)
            assert state(g) == (0, 0 if frames else amount, 0), (frames, state(g))
    g.put(manager + 8224, 0)
    hit(100)
    hurt(21)
    tick(g)
    assert state(g) == (38000, 38000, 1)
    tick(g)
    assert state(g) == (6000, 6000, 0)
    hit(50)
    response()
    write(g, enemy + 46576, "H", 1)
    tick(g)
    assert state(g) == (37980, 38000, 1), state(g)
    write(g, a + 4180, "B", 8)
    tick(g, 10)
    assert state(g) == (37980, 38000, 1)
    write(g, a + 4180, "B", 7)
    for _ in range(21):
        tick(g, 120)
    tick(g, 78)
    assert state(g) == (12000, 38000, 1)
    tick(g)
    assert state(g) == (11980, 38000, 1)
    tick(g)
    assert state(g) == (5980, 6000, 0)
    hit(1)
    g.put(g.quest + 164, g.alloc(4096))
    tick(g)
    assert state(g) == (0, 0, 0)
    hit(1)
    write(g, a + 5078, "h", 0)
    tick(g)
    write(g, a + 5078, "h", 100)
    tick(g)
    assert state(g) == (0, 0, 0)
    print("Native body overlap, deduplication, simultaneous up/down, decay floor, area/quest and faint passed")

    for raw, expected in [(1, 125), (2, 125), (3, 100), (4, 4), (6, 3), (7, 110),
                          (8, 90), (9, 80), (10, 4), (11, 110), (12, 150), (13, 110),
                          (14, 120), (0, 120)]:
        weapon(raw)
        hit(501)
        assert state(g)[0] == 501 * expected, (raw, state(g))
    if 0x2F0670 in g.hooks:
        try:
            api = api_for(g, b"mhgu::WeaponRegistryV9", b"WPN9")
        except AssertionError:
            api = api_for(g, b"mhgu::WeaponRegistryV8", b"WPN8")
        # Expansion weapons can have GU's private GS cEquip. Only the
        # returned equipped ID changes. Each new ID must reset both gauges.
        selected = g.get(api + 4)
        g.stub(selected, lambda *_: custom)
        for custom, raw, expected in ((0x10010, 0, 90), (0x10011, 0, 100),
                                      (0x10012, 0, 90), (0, 8, 90), (0x10012, 8, 90), (0, 0, 120)):
            weapon(raw)
            hit(501)
            assert state(g) == (501 * expected, 0, 0), (custom, state(g))
            if custom == 0x10012:
                for slot, gain in ((18, 0), (19, 0), (89, 0), (12, 12000)):
                    write(g, a + 9478, "H2xH", 16, 0x8000 + slot)
                    tick(g)
                    before = state(g)[1]
                    g.run(g.symbols["skills_guarded"], a, 0, 0)
                    assert state(g)[1] - before == gain, (slot, state(g))
        custom = 0x10012
        weapon(0)
        write(g, a + 9478, "H2xH", 16, 0x800C)
        g.put(manager + 8224, body)
        for serial, immunity, block, defense in [
            (101, 4, False, 0), (101, 2, False, 0), (101, 0, True, 12000),
            (101, 0, True, 12000), (102, 0, True, 24000),
            (103, 4, False, 24000), (104, 2, True, 36000), (104, 0, False, 48000)
        ]:
            write(g, body + 52, "H", serial)
            write(g, a + 11072, "f", immunity)
            tick(g)
            if block:
                hurt(40, settle=False)
                g.run(g.symbols["skills_guarded"], a, 0, 0)
            assert state(g) == (0, defense, 0), (serial, immunity, state(g))
        g.put(manager + 8224, 0)
        tick(g)
        # Ally confirmation counts independently. A recycled serial after
        # retirement must not inherit the old strike's credit.
        for ally in (True, False):
            hurt(40, ally=ally, settle=False)
            g.run(g.symbols["skills_guarded"], a, 0, 0)
        assert state(g) == (0, 72000, 0)
        print("Accel Axe immunity to GP: one reward per live strike; independent ally and serial reuse passed")
        g.cpu.hook_del(g.traps.pop(selected))
    print("GU weapon coefficients and available SDK equipment mappings passed")


def verify(g):
    combat(prepare(g))
    lion_stats.verify(prepare(g.reboot({})), set_level)
    lion_stats.verify_sync(prepare(g.reboot({})), prepare(g.reboot({})), set_level)
