"""T148 E491. Run the GU damage and ailment functions with the packaged NRO."""
import gouhou
import menu
from lion import write

sites = {0x2F0F04, 0x2864C4}
# Pending value, status field. Entries are independent attacks, not an OR mask.
CASES = ((12830, 10380), (12832, 10380), (12834, 10380), (12836, 10412),
         (12840, 10404), (12848, 10460), (12850, 10464), (12852, 10440),
         (12854, 10444), (12880, 10560), (12882, 10560), (12884, 10560))
SNOW = ((21, 10532), (22, 10540), (48, 10552), (56, 10552),
        (60, 10552), (61, 10552), (62, 10560))


def setup(g):
    gouhou.setup(g)
    g.cpu.hook_del(g.traps.pop(0x2F38F8))
    # Keep the query, HP and status writes. Record poison grade flags instead
    # of displaying them. Omit action changes and secondary stat refresh.
    vt = g.get(g.actor)
    for offset in (604, 1536):
        g.put(vt + offset, g.get(vt + 520))
    g.grades = []
    setter = g.alloc(4)
    g.stub(setter, lambda _, mask, *rest: g.grades.append(mask))
    g.put(vt + 608, setter)
    for pc in (0x282828, 0x2831E0, 0x2A9820, 0x2A3FDC):
        if pc not in g.traps:
            g.stub(pc, lambda *_: 0)


def hit(g, field=12834, owner=None, kind=3, damage=23):
    a = owner or g.actor
    g.cpu.mem_write(a + 10380, bytes(380))
    g.cpu.mem_write(a + 12830, bytes(60))
    # A second bubble would normally cause the full-body status.
    if field in (12880, 12882, 12884):
        write(g, a + 10596, "f", 128.)
    fields = field if isinstance(field, tuple) else (field,)
    for offset in fields:
        if offset:
            write(g, a + offset, "h", 10)
    g.grades.clear()
    reaction = gouhou.hit(g, kind, damage, a)
    assert g.half(a + 12834) == (10 if 12834 in fields else 0)
    return reaction


def verify(g):
    setup(g)
    a = g.actor
    g.put(g.skills + 988, 1 << 1)
    hit(g)
    assert g.half(a + 10380) == 10 and 0x10000 in g.grades  # native downgrade
    menu.set_immunity(g)
    hit(g)
    assert not g.half(a + 10380) and not g.grades
    g.put(g.skills + 988, 0)
    for on in (False, True, False):
        menu.set_immunity(g, on)
        for src, dst in CASES:
            reaction = hit(g, src)
            assert bool(g.get(a + dst)) != on, (src, dst, on)
            if on:
                assert reaction and not g.grades
        for kind, dst in SNOW:
            hit(g, 0, kind=kind)
            assert bool(g.get(a + dst)) != on, (kind, dst, on)
        for src, dst in ((12838, 10392), (12876, 10668)):
            hit(g, src)
            assert g.half(a + dst) == 10  # stun and bleeding still accumulate
        # No virtual equipment, recipe bonuses or forced active-skill bits.
        for skill in (1, 3, 5, 15, 23, 26, 27, 60, 78):
            assert not g.run(0x2864C4, a, skill)
        assert not g.get(g.skills + 988)
        g.put(g.skills + 988, 1 << 26)
        assert g.run(0x2864C4, a, 26) == 1
        g.put(g.skills + 988, 0)
    menu.set_immunity(g)
    # Check the final packaged code against each GU BL in the allowlist.
    callers = {1: (0x2A58CC, 0x2F44A4), 3: (0x2F4040, 0x2FC918), 5: (0x2F3EE0,),
               15: (0x2A4C98, 0x2EEBCC, 0x2EED48, 0x2EEDD0, 0x2EEE60, 0x2EF710,
                    0x2F20A4, 0x2F2160, 0x2F3E38, 0x2F47F0),
               23: (0x2F2FC4, 0x2F3108), 26: (0x2F3208, 0x2F3A64, 0x2FC83C)}
    for skill, returns in callers.items():
        for lr in returns:
            assert g.get(lr - 4) == (0xEB000000 | (((0x2864C4 - lr - 4) >> 2) & 0xFFFFFF))
            assert g.run(g.symbols["skills_lookup"], a, skill, lr) == 1
            assert not g.run(g.symbols["skills_lookup"], a, skill, lr + 4)
    for weapon in (0, 3, 16, 17, 18):
        write(g, g.eq + 1236, "B", weapon)
        hit(g, (12830, 12832, 12834, 12836, 12840, 12850, 12852))
        assert not any(g.get(a + dst) for _, dst in CASES) and not g.grades
    write(g, g.eq + 1236, "B", 1)
    for flags in (0, 9):
        g.put(a + 5068, flags)
        g.grades.clear()
        write(g, a + 12834, "h", 10)
        g.put(a + 13000, 0)
        g.run(0x2F0F04, a, 0, a + 13000)
        assert 0x10000000 in g.grades
    g.put(a + 5068, 1)
    g.put(g.get(menu.SAVE) + 64, 1)
    hit(g)
    assert 0x10000000 in g.grades
    g.put(g.get(menu.SAVE) + 64, 0)
    menu.set_gouhou(g)
    assert not hit(g, kind=43) and not g.half(a + 10380)
    for damage in (0, 105):
        hit(g, damage=damage)
        assert not g.half(a + 10380)
    print("E491: all poison grades, 12 inputs, 7 reactions, HP, slots, exclusions and E401 passed")


def verify_peers(left, right):
    for g in (left, right):
        setup(g)
    for pair in ((True, False), (False, True), (True, True), (False, False)):
        for g, on in zip((left, right), pair):
            menu.set_immunity(g, on)
        for g, on in zip((left, right), pair):
            for actor in (g.actor, g.remote):
                for src, dst in CASES:
                    hit(g, src, actor)
                    assert bool(g.get(actor + dst)) != (on and actor == g.actor)
    print("E491: both GU instances, local and remote, all toggle combinations passed")


def unavailable(g):
    setup(g)
    menu.set_immunity(g)
    hit(g)
    assert g.half(g.actor + 10380) == 10 and 0x10000000 in g.grades
