"""E525. Exercise the installed hooks against GU code, with in-memory saves."""
from unicorn import arm_const as arm
import menu
import lion
from lion import write, tick

sites = {0xE0DA0, 0x2AD2D8, 0x2864C4, 0x176AD0, 0x17260C, 0x177554, 0x9D89C, 0x1770AC}


def setup(g):
    a = g.actor
    g.put(a + 5068, 1)
    write(g, a + 4, "B", 1)
    write(g, a + 5078, "h", 100)
    write(g, g.eq + 340, "h", 4)
    g.put(a + 10100, 250)
    g.put(a + 10104, 250)
    vt = g.alloc(2240)
    g.cpu.mem_write(vt, bytes(g.cpu.mem_read(g.get(a), 2240)))
    g.put(a, vt)
    g.rolls = []
    g.rng = 0
    g.buff = 0
    for off, fn in [(508, lambda *_: 3), (940, lambda *_: 0), (432, lambda *_: g.buff)]:
        code = g.alloc(4)
        g.put(vt + off, code)
        g.stub(code, fn)
    for addr in (0x27B918, 0x27C7EC):
        g.stub(addr, lambda *_: 0)
    g.stub(0x29CDFC, lambda *_: 3)
    g.stub(0x27C8F8, lambda *_: g.rolls.append(g.rng) or g.rng)
    g.skills = g.alloc(1200)
    g.put(g.eq + 396, g.skills)


def wear(g, amount, fixed=0):
    old = g.get(g.actor + 10100)
    g.run(0x2AD288, g.actor, amount, fixed)
    return g.get(g.actor + 10100) - old


def grind(g):
    # 2D6634 at commit. Run the real restore, full check and skill 89 query.
    g.cpu.reg_write(arm.UC_ARM_REG_R4, g.actor)
    g.run(0x2D685C, until=0x2D68B8)


def abilities(g):
    a = g.actor
    return (g.run(0x26FE08, g.eq, 83), g.run(0x2864C4, a, 87),
            g.run(g.symbols["skills_lookup"], a, 81, 0x2D670C),
            g.run(g.symbols["skills_lookup"], a, 85, 0x2AD32C))


def village(g):
    setup(g)
    a, eq = g.actor, g.eq
    town = g.alloc(4)
    g.stub(town, lambda *_: 0)
    g.put(g.get(a) + 20, town)
    g.put(a + 5068, 0)
    write(g, a + 5078, "h", 0)
    # Village equipment has no quest gauge. Use sentinels to catch writes.
    g.put(a + 10100, 37)
    g.put(a + 10104, 110)
    g.put(a + 5104, 2)
    g.run(0xE1EEC, eq + 4)
    assert g.half(eq + 828) == 4
    menu.set_kenshin(g)
    assert g.half(eq + 828) == 6 and abilities(g) == (1, 0, 0, 0)

    # 674880 passes the live weapon record but a recalculated equipment
    # copy to 57F468. Run GU's 57F9BC through the 5859F4 sharpness widget.
    panel, view = g.alloc(300), g.alloc(1376)
    weapon, vt = g.alloc(256), g.alloc(256)
    g.put(weapon, vt)
    g.stub(0x13C208, lambda *_: weapon)
    for off, value in [(216, weapon), (36, 4), (124, 0), (128, 0)]:
        cb = g.alloc(4)
        g.put(vt + off, cb)
        g.stub(cb, lambda *_, n=value: n)
    for addr in (0x58565C, 0x54533C, 0x585910, 0x55BC4C, 0x56E808, 0x56E530,
                 0x546AFC, 0x560E90, 0x56E6FC, 0x545CE8, 0x545C78):
        g.stub(addr, lambda *_: 0)
    write(g, 0x57FA10, "II", 0xE28DD030, 0xE8BD81F0)  # skip remaining widgets
    g.put(panel + 80, 0x8000)
    g.put(panel + 184, view)
    g.cpu.mem_write(view, bytes(g.cpu.mem_read(eq, 1376)))
    g.run(0xE1EEC, view + 4)
    assert not g.run(0x26FE08, view, 83)
    for addr in (0xE1964, 0xDEE34, 0xE1BBC, 0xE1E7C):
        g.stub(addr, lambda *_: 0)

    def rank(record):
        g.run(0x57F468, panel, record, 0, view, 0, 0x8000, 0, 0, until=0x26FC6C)
        return g.half(view + 828)

    assert rank(view + 24) == 4 and rank(eq + 24) == 6
    shown = []
    g.stub(0x56FFAC, lambda *_: shown.append(g.get(g.cpu.reg_read(arm.UC_ARM_REG_SP))))
    g.run(0x57F9BC, panel, eq + 24, 0)
    assert shown == [2], shown
    shown.clear()
    g.run(0x57F9BC, panel, view + 24, 0)
    assert not shown
    for kind in (4, 6, 10):
        write(g, eq + 1236, "B", kind)
        assert not g.run(0x26FE08, eq, 83)
    write(g, eq + 1236, "B", 0)
    write(g, g.get(0x1885B58) + 40028, "B", 1)
    assert not g.run(0x26FE08, eq, 83)
    write(g, g.get(0x1885B58) + 40028, "B", 0)
    menu.set_kenshin(g, False)
    assert rank(eq + 24) == 4
    g.run(0x57F9BC, panel, eq + 24, 0)
    assert not shown and g.half(eq + 828) == 4
    assert (g.get(a + 10100), g.get(a + 10104), g.get(a + 5104)) == (37, 110, 2)
    print("Village rank 4->6->4, native copied detail +2, ranged and Prowler isolation passed")


def verify(g):
    lion.prepare(g)
    setup(g)
    a = g.actor
    assert abilities(g) == (0, 0, 0, 0) and wear(g, -3) == -3
    menu.set_kenshin(g)
    assert abilities(g) == (1, 1, 1, 1), abilities(g)
    assert g.get(a + 10104) == 300 and g.get(a + 10100) == 297
    menu.set_kenshin(g, False)
    assert g.get(a + 10100) == 250
    menu.set_kenshin(g)
    assert g.get(a + 10100) == 300
    # The unlocked segment can be 50, 25 (rank 11 or native +1) or zero.
    for rank, native, limit, top in [(4, 0, 250, 300), (11, 0, 425, 450),
                                     (4, 84, 275, 300), (4, 83, 300, 300)]:
        write(g, g.eq + 340, "h", rank)
        g.put(g.skills + 996, (1 << (native - 64)) if native else 0)
        g.put(a + 10104, top)
        for loss in (0, 24, 25, 26, 49, 50, 51, top):
            g.put(a + 10100, top - loss)
            menu.set_kenshin(g, False)
            remaining = min(top - loss, limit)
            assert (g.get(a + 10100), g.get(a + 10104)) == (remaining, limit)
            menu.set_kenshin(g)
            assert g.get(a + 10100) == (remaining + top - limit if remaining else 0)
    g.put(g.skills + 996, 0)
    g.put(a + 10100, 300)
    assert g.half(g.eq + 828) == 6
    assert not g.run(0x26FE08, g.lion_remote_eq, 83)
    assert not g.run(0x2864C4, a, 89)
    for g.rng in (0, 1):
        g.rolls.clear()
        assert [wear(g, -n) for n in range(1, 7)] == [g.rng - 1] * 3 + [-2, -2, -3]
        assert g.rolls == [g.rng] * 3
    assert wear(g, -3, 1) == -3
    # Native cap at rank 12. No bonus beyond 450.
    write(g, g.eq + 340, "h", 11)
    g.run(0xE1EEC, g.eq + 4)
    assert g.half(g.eq + 828) == 12
    write(g, g.eq + 340, "h", 4)
    g.run(0xE1EEC, g.eq + 4)
    g.put(a + 10100, 1)
    grind(g)
    assert g.get(a + 10100) == 300 and g.get(a + 10108) == 0
    assert wear(g, -6) == wear(g, -4, 1) == 0
    for _ in range(8):
        tick(g, 100)
    tick(g, 99)
    assert wear(g, -6) == 0
    tick(g, 1)
    assert wear(g, -6) == -3
    grind(g)
    tick(g, 100)
    grind(g)
    for _ in range(8):
        tick(g, 100)
    assert wear(g, -6) == 0
    write(g, a + 5078, "h", 0)
    tick(g)
    write(g, a + 5078, "h", 100)
    assert wear(g, -6) == -3
    grind(g)
    g.put(g.quest + 164, g.alloc(128))
    tick(g)
    assert wear(g, -6) == -3
    grind(g)
    menu.set_kenshin(g, False)
    assert g.get(a + 10104) == 250 and g.get(a + 10100) == 250
    assert wear(g, -6) == -6
    menu.set_kenshin(g)
    assert wear(g, -6) == -3
    # Real armor retains its own Handicraft, Razor Sharp and Protective Polish.
    word = g.skills + 988 + 8
    g.put(word, sum(1 << (i - 64) for i in (83, 85, 89)))
    g.buff = 1
    assert wear(g, -5) == 0
    menu.set_kenshin(g, False)
    assert wear(g, -5) == 0 and g.get(a + 10104) == 300
    g.buff = 0
    assert wear(g, -5) == -2
    g.put(word, 0)
    menu.set_kenshin(g)
    strikes(g)


def strikes(g):
    hit = g.actor + 12320
    calls = []
    accept = True

    def dispatch(manager, h, target, point):
        assert h == hit
        calls.append((g.half(h + 56), g.half(h + 80), g.get(h + 48), g.half(h + 86)))
        if accept:
            g.put(h + 176, target)
            write(g, h + 180, "B", 1)
        return 42

    g.stub(g.skill_resume, dispatch)

    def strike(actor, flags=0x20, kind=1):
        g.put(hit + 12, actor)
        g.put(hit + 48, flags)
        write(g, hit + 56, "hB", 68, kind)
        write(g, hit + 80, "H", 44)
        write(g, hit + 86, "B", 27)
        write(g, hit + 109, "B", 1)
        g.put(hit + 176, 0)
        g.put(hit + 180, 0)
        calls.clear()
        assert g.run(g.skill_contact, g.collision, hit, g.enemy, 0, 0, 0, 0, 0) == 42
        assert (g.half(hit + 56), g.half(hit + 80), g.get(hit + 48)) == (68, 44, flags)
        return len(calls)

    assert strike(g.actor) == 2
    assert calls == [(68, 44, 32, 27), (13, 8, 0x08000020, 5)]
    assert lion.state(g)[0] == (68 + 13) * 120, lion.state(g)
    for weapon in range(19):
        write(g, g.eq + 1236, "B", weapon)
        assert strike(g.actor) == (1 if weapon in (4, 5, 6, 10, 15) else 2)
    write(g, g.eq + 1236, "B", 0)
    assert strike(g.remote) == strike(g.actor, 0x02000000) == strike(g.actor, kind=66) == 1
    accept = False
    assert strike(g.actor) == 1
    accept = True
    write(g, g.enemy + 29728, "B", 0)
    assert strike(g.actor) == 2
    menu.set_kenshin(g, False)
    assert strike(g.actor) == 1


def verify_peers(left, right):
    for g in (left, right):
        setup(g)
    for x, y in ((True, False), (False, True), (True, True), (False, False)):
        for g, on in ((left, x), (right, y)):
            menu.set_kenshin(g, on)
            assert abilities(g) == (int(on),) * 4
            assert not g.run(0x2864C4, g.remote, 87)
            assert wear(g, -6) == (-3 if on else -6)
    print("E525 both SDK orders, separate peers and native sharpness passed")


def settlement(g, exe=None, case=None, before=None, defense=1., charged=False, physical=50, position=None):
    """Run 170968 with 200 attack, 50 motion, 25 fire and one breakable part."""
    lion.prepare(g)
    setup(g)
    a, enemy = g.actor, g.enemy
    status = g.get(enemy + 5160)
    menu.set_kenshin(g)
    if case:
        menu.set_kaiki(g, case[0])
    h = a + 12320
    point, body, zone, shape = [g.alloc(64) for _ in range(4)]
    if position is not None:
        write(g, point, "3f", *position)
    write(g, a + 4177, 'B', 2)
    write(g, a + 11120, 'I', 50)
    write(g, g.eq + 800, 'h', 200)
    write(g, body + 8, 'B', 3)
    write(g, zone, '10B', physical, physical, physical, 20, 20, 20, 20, 20, 20, 20)
    write(g, status + 904, 'f', defense)
    g.put(h + 12, a)
    g.put(h + 48, 0x20)
    write(g, h + 56, 'hB', 50, 1)
    g.put(h + 64, 0x101)
    g.put(h + 72, 0x10)
    write(g, h + 80, 'H', 25)
    write(g, h + 109, 'B', 1)
    write(g, h + 148, 'ff', 1., 1.)
    for obj, offs in [(a, (436, 1400)), (enemy, (796, 760, 960, 880))]:
        for offset in offs:
            cb = g.alloc(4)
            g.put(g.get(obj) + offset, cb)
            g.stub(cb, lambda *_: 0)

    g.put(g.get(enemy) + 1036, 0x9D8B4)
    rows, resource, table = g.alloc(88), g.alloc(8), g.alloc(80)
    g.put(enemy + 30156, resource)
    g.put(resource, table)
    cb = g.alloc(4)
    g.put(table + 64, cb)
    g.stub(cb, lambda *_: rows)
    write(g, rows, "H4xBxBxHH", 1, 0, 3, 0, 0)
    write(g, rows + 44, "H", 65535)

    # Neutral monster-specific callbacks, hitstop, camera, RNG, rendering and audio.
    for pc in (0x812A8, 0x1722C0, 0x17240C, 0x172474, 0x172A90, 0x17251C, 0x170758,
               0x2864D4, 0x3A8D68, 0x1720D4, 0x1725D8, 0x16DB68, 0x172AC4, 0x1798CC, 0x18015C,
               0x9DB38, 0x67254, 0x16DA88, 0xBAD1C, 0x81C6C):
        g.stub(pc, lambda *_: 0)
    g.stub(0xBAB60, lambda *_: zone)
    credit = []
    g.stub(0x9DD40, lambda *args: credit.append(args))
    write(g, enemy + 5164, 'f', 1.)
    tune, parts, kinds = g.alloc(296), g.alloc(80), g.alloc(4)
    g.put(enemy + 30188, tune)
    g.put(tune + 104, parts)
    g.put(tune + 108, kinds)
    write(g, kinds, '3B', 0, 1, 255)
    write(g, parts + 30, 'H', 500)
    write(g, status + 958 + 36, 'H', 500)
    write(g, status + 23856, 'h', -1)
    g.put(status + 884, 3000)

    def flush():
        g.run(0x170968, g.collision, h, enemy, point, point, point, body, shape)

    amounts = (40, 8) if charged else (31, 6)
    if case:
        enabled, weapon, flag, active, amounts = case
        write(g, g.eq + 1236, "B", weapon)
        g.put(h + 72, flag)
        write(g, h + 80, "H", 9)
        write(g, status + 24072, "B", active)
    if before:
        before(g, h, zone)
    zone_snapshot = bytes(g.cpu.mem_read(zone, 10))
    # GU applies paralysis enhancement and truncates each contact independently.
    damage = sum(max(1, int(n * defense * (1.1 if case and active & 4 else 1))) for n in amounts)
    if exe:
        import hitsync
        write(g, status + 424, "B", 8)
        write(g, enemy + 29732, "B", 1)
        write(g, enemy + 29728, "B", 0)
        hitsync.replay(exe, g, enemy, status, flush, credit, amounts=amounts, damage=damage, hp=3000)
        assert g.get(status + 880) == 3000
    else:
        flush()
        assert credit == [(enemy, 0, 2, n) for n in amounts], (case, credit)
        g.put(enemy, 0x1734D44)
        g.run(0x97DDC, enemy, until=0x9A828)
        assert g.get(status + 880) == 3000-damage and g.half(status + 994) == 500-damage, (case, g.get(status+880), g.half(status+994))
    if case:
        assert bytes(g.cpu.mem_read(zone, 10)) == zone_snapshot and g.half(h+80) == getattr(g, "expected_status", 9)
        return
    if charged:
        assert g.half(h+56) == 50 and g.half(h+80) == 25
        assert lion.state(g)[0] == (65+13)*120 and g.get(a+10100) == 299
        print("E456+E525+E529: 40+8, one debit, charge +9360 passed")
        return
    assert g.get(a + 10100) == 299 and lion.state(g)[0] == 7200
    print("E525 GU 170968, 176AD0, 178030, 9D6F8 and 97DDC: 31+6, one debit, E529 +7200")


def paired_handicraft(g, late=False, capped=False):
    import kaiki
    import struct
    lion.prepare(g)
    setup(g)
    a, eq = g.actor, g.eq
    write(g, eq + 1236, "B", 11)
    base = 450 if capped else 250
    rank = 12 if capped else 4
    write(g, eq + 340, "h", rank)
    g.put(a + 10100, base)
    g.put(a + 10104, base)
    if late:
        g.put(a + 5068, 0)
        menu.set_kenshin(g)
    g.run(0xE1EEC, eq + 4)
    sym, weapon, vt = kaiki.equip_dual(g, (rank, 5), 0x10 if capped else 0x40)
    # Read the exact snapshot consumed by both ImGui and other_grade.
    gauge = next(addr for name, addr in sym.items() if "6combat5GAUGE." in name)

    def check(main, maximum, secondary, limit):
        assert (g.get(a + 10100), g.get(a + 10104)) == (main, maximum)
        # The reentrant paired component binds the gauge to the active cEquip.
        data = struct.unpack("<7I", g.cpu.mem_read(gauge, 28))
        assert data == (1, a, eq, secondary, limit, main, maximum), data

    check(base, base, 275, 275)
    if late:
        g.put(a + 5068, 1)
        tick(g)
    else:
        menu.set_kenshin(g)
    top = min(450, base + 50)
    check(top, top, 325, 325)
    assert wear(g, -3, 1) == -3
    tick(g)
    check(top - 3, top, 322, 325)
    menu.set_kenshin(g, False)
    check(min(top - 3, base), base, 275, 275)
    menu.set_kenshin(g)
    check(top - 3 if capped else top, top, 325, 325)
    for loss in (49, 50, 51):
        wear(g, 450)
        assert wear(g, -loss, 1) == -loss
        menu.set_kenshin(g, False)
        check(min(top - loss, base), base, min(325 - loss, 275), 275)
        menu.set_kenshin(g)
    wear(g, 450)
    assert wear(g, -3, 1) == -3
    check(top - 3, top, 322, 325)
    # The real secondary grade query must see the same points as the HUD.
    samples = []
    grade = g.alloc(4)
    g.put(vt + 132, grade)
    g.stub(grade, lambda obj, points, *_: samples.append(points) or 3)
    g.put(a + 5104, 3)
    for entering in (1, 0):
        g.run(sym["paired_contact"], a, 11, a + 12320, entering)
    assert samples == [322], samples
    if capped:
        assert wear(g, -330, 1) == -330
        menu.set_kenshin(g, False)
        menu.set_kenshin(g)
        check(117, 450, 0, 325)
        return

    # Route both detail pages to the real GU sharpness widget only.
    panel, child, cursor = g.alloc(300), g.alloc(300), g.alloc(32)
    g.put(panel + 76, cursor)
    g.put(panel + 12, child)
    g.put(child + 8, panel)
    for ui in (panel, child):
        g.put(ui, 0x176E344)
        g.put(ui + 36, g.alloc(688))
        g.put(ui + 84, 9)
        g.put(ui + 24, 1)
    for offset, value in [(80, 0x18000), (92, 1), (184, eq), (248, 1)]:
        g.put(panel + offset, value)
    write(g, eq + 342, "hh", 7, 0)
    write(g, eq + 834, "hh", 7, 0)  # force a private main-hand view too
    for addr in (sym["next_details"], 0x57F9BC):
        write(g, addr, "II", 0xE51FF004, 0x5859F4)
    g.stub(0x13C208, lambda *_: weapon)
    for off, value in [(36, rank), (124, 0), (128, 0)]:
        cb = g.alloc(4)
        g.put(vt + off, cb)
        g.stub(cb, lambda *_, n=value: n)
    for addr in (0xE3FF8, 0x55BC4C, 0x56E808, 0x56E530, 0x546AFC, 0x560E90, 0x56E6FC,
                 0x545CE8, 0x545C78, 0x57E698, 0x545D60, 0x56EA08, 0x560E5C, 0x56E6A8):
        g.stub(addr, lambda *_: 0)
    shown = []

    def label(ui, group, part, fmt):
        assert (group, part) == (2, 20)
        shown.append((ui, g.get(g.cpu.reg_read(arm.UC_ARM_REG_SP)),
                      g.half(g.get(ui + 184) + 828)))

    g.stub(0x56FFAC, label)
    type_slot = g.get(a) + 20
    quest_type, village = g.get(type_slot), g.alloc(4)
    g.stub(village, lambda *_: 0)
    for bonus, preview in ((2, False), (2, True), (0, False), (1, False)):
        g.put(type_slot, village if preview else quest_type)
        if bonus == 0:
            menu.set_kenshin(g, False)
        if bonus == 1:
            g.put(g.skills + 996, 1 << (84 - 64))
            g.run(0xE1EEC, eq + 4)
        shown.clear()
        snapshot = bytes(g.cpu.mem_read(eq, 1376))
        g.run(sym["pair_details"], panel, eq + 24, 0)
        assert shown == ([(panel, bonus, 4 + bonus), (child, bonus, 5 + bonus)] if bonus else []), shown
        assert bytes(g.cpu.mem_read(eq, 1376)) == snapshot
        assert g.get(panel + 184) == eq and not g.get(child + 184)
        assert g.run(0x26FE08, eq, 83) == int(bonus == 2)
        assert not g.run(0x26FE08, g.lion_remote_eq, 83)
    print("Paired sharpness, wear, grades and both GU Handicraft labels passed")


def paired(g):
    setup(g)
    menu.set_kenshin(g)
    from verify_style import api_for
    try:
        api = api_for(g, b"mhgu::WeaponRegistryV9", b"WPN9")
    except AssertionError:
        api = api_for(g, b"mhgu::WeaponRegistryV8", b"WPN8")
    g.stub(g.get(api + 4), lambda *_: custom)
    for weapon, custom in ((11, 0), (0, 0x10011)):
        write(g, g.eq + 1236, "B", weapon)
        g.rng = 0
        g.rolls.clear()
        assert wear(g, -3) == -1
        assert g.rolls == [0, 0], (weapon, g.rolls)
        g.rng = 1
        g.rolls.clear()
        assert wear(g, -3) == 0
        assert g.rolls == [1]
    print("SDK, E525 and paired debit chain passed")
