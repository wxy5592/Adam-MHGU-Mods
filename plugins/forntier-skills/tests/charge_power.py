"""E456: replay both public sites in the packaged plugin. No save I/O."""
from unicorn import arm_const as arm
import lion
import kenshin
import menu
from lion import write

sites = {0x176AD0, 0x2B76CC}


def capture(g, h, row, state=None):
    a = g.actor
    if not hasattr(g, "charge_rows"):
        g.charge_rows = g.alloc(120 * 56)
        obj = g.alloc(112)
        g.put(a + 12696, obj)
        g.put(obj + 104, g.charge_rows)
        g.stub(g.trampolines[0x2B76CC], lambda *_: 17)
    descriptor = g.charge_rows + row * 56 if state is None else g.alloc(56)
    write(g, descriptor + 4, "H", g.half(h + 56))
    write(g, a + 9478, "H2xH", 16, 0 if state is None else 0x8000 + state)
    assert g.run(0x2B76CC, a, h, descriptor, 7) == 17
    write(g, a + 9478, "H2xH", 2, 0)  # Already in recovery by contact time.


def verify(g):
    lion.prepare(g)
    menu.set_charge(g)
    a, h = g.actor, g.actor + 12320
    calls = []

    def dispatch(manager, c, target, point):
        calls.append((g.half(c+56), g.half(c+80)))
        return 42

    g.stub(g.skill_resume, dispatch)

    def check(c, add, multiplier):
        power = g.half(c+56)
        old = bytes(g.cpu.mem_read(c, 184))
        amount = g.half(c+80)
        expected = (power + add, int(amount * multiplier))
        for _ in range(2):
            assert g.run(g.skill_contact, g.collision, c, g.enemy, 0, 0, 0, 0, 0) == 42
            assert calls == [expected], (weapon, row, power, expected, calls)
            calls.clear()
            assert old == bytes(g.cpu.mem_read(c, 184))

    def base(c, power):
        g.cpu.mem_write(c, bytes(184))
        g.put(c+12, a)
        g.put(c+48, 0x20)
        write(g, c+52, "H2xHB", 16, power, 1)
        g.put(c+72, 16)
        write(g, c+80, "H", 37)
        write(g, c+109, "B", 1)

    for weapon, row, power, add in (
        (0, 1, 48, 0), (0, 2, 65, 10), (0, 4, 100, 15), (0, 38, 190, 0),
        (2, 3, 90, 0), (2, 9, 76, 14), (3, 19, 67, 16),
        (14, 4, 42, 8), (14, 5, 33, 4), (14, 12, 42, 0), (14, 63, 42, 8),
        (0, -29, 85, 10), (0, -32, 146, 15), (0, -58, 200, 20), (0, -59, 27, 20),
        (7, -51, 12, 2), (7, -65, 90, 22), (7, -72, 70, 16),
        (8, -116, 33, 4), (8, -166, 79, 8), (8, -177, 33, 0),
        (16, -35, 338, 35), (16, -36, 338, 0),
        (17, -133, 8, 0), (17, -133, 16, 4), (17, -135, 115, 22),
        (18, -12, 25, 4), (18, -12, 67, 8), (18, -4, 21, 0),
    ):
        write(g, g.eq+1236, "B", weapon)
        base(h, power)
        capture(g, h, row, -row if row < 0 else None)
        check(h, add, (1.3 if weapon == 0 else 1.1) if add else 1.)
        g.put(h+72, 2)
        check(h, add, 1.)
        g.put(h+12, g.remote)
        check(h, 0, 1.)
        g.put(h+12, a)
        write(g, h+52, "H", 17)
        check(h, 0, 1.)

    weapon = 7
    write(g, g.eq+1236, "B", weapon)
    waves = [g.alloc(184) for _ in range(2)]
    for c in waves:
        base(c, 70)
        capture(g, c, 0, 65)
    unrelated = g.alloc(184)
    base(unrelated, 70)
    capture(g, unrelated, 0, 12)
    check(unrelated, 0, 1.)
    for c in waves:
        check(c, 18, 1.1)
    capture(g, waves[0], 0, 12)
    check(waves[0], 0, 1.)
    check(waves[1], 18, 1.1)

    projectile = g.alloc(5712)
    setup = g.alloc(80)
    c = projectile + 5032
    base(c, 60)
    g.put(c+12, projectile)
    write(g, c+16, "B", 2)
    g.put(c+112, a)
    g.put(projectile+4972, setup)
    g.put(setup+12, a)
    write(g, g.eq+1236, "B", 10)
    for family, offset in ((52, 17), (53, 48)):
        g.put(setup+4, family)
        for level in range(5):
            write(g, setup+offset, "B", level)
            check(c, 0, 1.1 if 1 <= level <= 3 else 1.)
        write(g, setup+offset, "B", 2)
        g.put(c+72, 0x20000)
        check(c, 0, 1.)
        g.put(c+72, 0x200)
    write(g, g.eq+1236, "B", 13)
    g.put(projectile, 0x17623F8)
    # Use the GU shell constructor and the actual kinsect owner rewrite.
    # HDS fields from shell/pl/w13.arc, pl_w13_000_hitdata.
    hds, shape = g.alloc(56), g.alloc(128)
    write(g, a+4178, "B", 0)
    g.put(a+12, 1)
    for pc in (0x887648, 0x887660):
        if pc not in g.traps:
            g.stub(pc, lambda *_: 0)
    for state, power, part, cut, add in ((0, 22, 44, 20, 0), (1, 60, 120, 40, 8),
            (5, 30, 0, 0, 4), (7, 70, 100, 80, 8), (12, 60, 120, 40, 0), (15, 50, 120, 30, 4)):
        write(g, hds, "4H", 0, 99, power, 1)
        write(g, hds+8, "H", 16)
        write(g, hds+46, "HH", part, cut)
        write(g, projectile+5566, "H", state)
        g.run(0x168E98, c, 2, projectile, hds, shape, 0, 10, 1)
        for reg, val in ((4, c+16), (5, a), (7, projectile), (11, 0)):
            g.cpu.reg_write(arm.UC_ARM_REG_R0+reg, val)
        g.run(0x481750, until=0x481780)
        assert (g.get(c+112), g.half(c+166), g.half(c+168)) == (a, part, cut)
        assert g.cpu.mem_read(c+16, 1)[0] == 6
        g.put(c+72, 0x10)
        write(g, c+80, "H", 37)
        check(c, add, 1.1 if add else 1.)
    write(g, g.eq+1236, "B", 0)
    base(h, 100)
    capture(g, h, 4)
    check(h, 15, 1.3)
    menu.set_charge(g, False)
    check(h, 0, 1.)
    menu.set_charge(g)
    check(h, 0, 1.)
    print("E456 melee, delayed waves, bow, kinsect, status, ownership, serial and toggle passed")


def native_gs(g):
    """Exercise GU's HDP lookup and contact creation before the shared hook."""
    lion.prepare(g)
    menu.set_charge(g)
    a, h = g.actor, g.actor + 12320
    g.put(a + 240, g.alloc(128))
    g.put(a + 1188, 1)
    g.put(a + 12700, g.alloc(256))
    obj, vt, data = g.alloc(112), g.alloc(72), g.alloc(16 + 61*56)
    g.put(obj, vt)
    g.put(vt + 64, 0x270D8C)
    g.put(vt + 68, 0x270D98)
    g.put(obj + 100, data)
    g.put(obj + 104, data + 16)
    g.put(data + 8, 61)
    g.put(a + 12696, obj)
    for pc in (0x887648, 0x887660, 0x13EFDC4):
        if pc not in g.traps:
            g.stub(pc, lambda *_: 0)
    write(g, a + 9478, "4H", 16, 1, 800, 0)
    write(g, g.eq + 1236, "B", 0)
    g.run(0x1687A8, h)
    g.stub(g.skill_resume, lambda manager, c, *_: g.half(c+56))
    for i, power, add in ((1, 48, 0), (4, 100, 15), (1, 48, 0)):
        row = data + 16 + i*56
        write(g, row, "10H", 34, 10, power, 0, 1, 30, 2, 0, 2, 0)
        write(g, row + 40, "ff", 1., 1.)
        g.run(0x2B7240, a, 0, i, 0)
        assert g.half(h+56) == power, (i, g.half(h+56))
        observed = g.run(g.skill_contact, g.collision, h, g.enemy, 0, 0, 0, 0, 0)
        assert observed == power + add and g.half(h+56) == power, (i, observed)
    print("E456 GU GS HDP lookup and native attack creation passed")


def hammer(sdk):
    from verify_hiden_hammer import snapshot
    from verify_skills import start
    from verify_levels import select
    g = start(sdk)
    lion.prepare(g)
    snapshot(g)
    a, h = g.actor, g.actor + 12320
    write(g, g.eq + 1236, "B", 2)
    g.cpu.mem_write(h, bytes(184))
    g.put(h + 12, a)
    g.put(h + 48, 0x20)
    write(g, h + 52, "H2xHB", 16, 70, 1)
    g.put(h + 72, 16)
    write(g, h + 80, "H", 37)
    write(g, h + 109, "B", 1)
    values = []
    g.stub(g.skill_resume, lambda _, c, *_args: values.append((g.half(c + 56), g.half(c + 80))) or 42)
    for level in (1, 2):
        select(g, "蓄力威力提升", f"蓄力威力提升+{level}")
        for first, second, rows in (
            (4, 6, (8, 10, 116)), (1, 2, (9, 13, 14, 148)), (9, 14, (11,)),
            (7, 10, (200, 259)), (3, 4, (12, 123, 215, 217)), (5, 8, (15,)),
            (5, 7, (199, 258)), (8, 12, (149, 219)), (2, 3, (214, 218)),
            (3, 5, (216,)), (0, 0, (0, 32, 34, 139)),
        ):
            for row in rows:
                state = {216: 43, 258: 143, 259: 144}.get(row, 7)
                g.hammer_view = (row << 16) | (44 if state >= 43 else state + 1)
                capture(g, h, row, state)
                g.hammer_view = 0
                g.run(g.skill_contact, g.collision, h, g.enemy, 0, 0, 0, 0, 0)
                expected = (70 + (first if level == 1 else second),
                            (38 if level == 1 else 40) if first else 37)
                assert values.pop() == expected, (level, row, expected)
                assert (g.half(h + 56), g.half(h + 80)) == (70, 37)
    print("PASS E455/456 w02: 22 SDT rows, all finishers, unlisted attacks and restoration")


def matrix(sdk, paired, recomp):
    from verify_skills import start

    def charged(vm, hit, zone):
        menu.set_charge(vm)
        capture(vm, hit, 4)

    native_gs(start(sdk))
    hammer(sdk)
    for reverse in (False, True):
        g = start(sdk, reverse=reverse)
        kenshin.settlement(g, before=charged, charged=True)
        if paired:
            verify(start(sdk, reverse=reverse, paired=paired))
    for site in sites:
        g = start(sdk, missing=site)
        assert any("E456 disabled" in line for _, line in g.logs)
    if recomp:
        kenshin.settlement(start(sdk), recomp.read_bytes(), before=charged, charged=True)
