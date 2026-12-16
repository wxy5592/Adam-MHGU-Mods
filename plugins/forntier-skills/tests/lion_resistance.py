"""E529 and GU 1.4: compare a real reaction decision to the next gauge tick."""
import gouhou
import lion
import menu
from lion import write, state, tick

sites = gouhou.sites | lion.sites


def verify(g):
    lion.prepare(g)
    gouhou.setup(g)
    a = g.actor
    # Restore the native 64-bit buff predicate, reduction and super armour.
    # Keep the real 2EE508, 2F147C, 2F2874, 2F1918 and HP write.
    g.put(g.get(a) + 432, 0x269338)
    g.put(g.get(a) + 608, g.get(g.get(a) + 520))
    for fn in (0x2F4EE0, 0x2A4780):
        g.cpu.hook_del(g.traps.pop(fn))
    body = g.alloc(184)
    g.stub(g.trampolines.get(0x178B00, 0x178B00), lambda *_: 1)
    g.stub(g.symbols["lion_refresh"], lambda *_: 0)

    def attack(k, skill=0, art=0, power=40):
        g.cpu.mem_write(g.skills + 988, bytes(44))
        if skill:
            g.put(g.skills + 988 + 4 * (skill // 32), 1 << (skill % 32))
        for offset in (10532, 10540, 10560):
            g.put(a + offset, 0)
        g.put(a + 10308, art)
        write(g, a + 5078, "hhh", 100, 100, 100)
        write(g, a + 12820, "HBBHHh", 0, k, 0, 0, 17, 40)
        write(g, body + 56, "hB", power, k)
        lion.settle_body(g, g.collision, body, a)
        g.reactions.clear()
        assert g.run(0x2EE508, a) == 1
        assert g.half(a + 5078) == {0: 60, 0x40: 80, 0x80: 90}[art]
        return bool(g.reactions)

    def seed():
        write(g, g.gauge, "III3B", 220000, 220000, 3, 0, 0, 15)

    def check(k, immune, skill=0, art=0):
        seed()
        reacted = attack(k, skill, art)
        assert reacted == (not immune), (k, skill, art, g.reactions)
        tick(g)
        expected = (220000, 220000, 3) if immune else (132000, 132000, 2)
        assert state(g) == expected, (k, skill, art, state(g), expected)

    for k in gouhou.ROARS:
        check(k, False)
        check(k, k <= 41, skill=11)
        check(k, True, skill=10)
        check(k, True, skill=276)
    for k in gouhou.WIND:
        check(k, False)
        check(k, k <= 5, skill=13)
        check(k, k <= 6, skill=12)
        check(k, k <= 6, skill=274)
    for k in gouhou.TREMORS:
        check(k, False)
        check(k, True, skill=14)
    menu.set_gouhou(g)
    for k in gouhou.ROARS + gouhou.WIND + gouhou.TREMORS:
        check(k, True)
    menu.set_gouhou(g, False)
    for k in (1, 2, 3, 4, 5, 6, 15, 16, 21, 22, 31, 34, 35, 36, 48, 49, 56, 60, 61, 62, 72, 73):
        check(k, True, art=0x80)
        check(k, False)
    for k in (7, 10, 18, 19, 37, 43):
        check(k, False, art=0x80)
    check(7, True, skill=12, art=0x80)
    check(2, False, art=0x40)
    check(2, False)
    # E491 removes the status, not the ordinary hit reaction or its demotion.
    menu.set_immunity(g)
    for k in (21, 22, 48, 56, 60, 61, 62):
        check(k, False)
        assert not any(g.get(a + offset) for offset in (10532, 10540, 10560))
    menu.set_immunity(g, False)
    # The read-only E529 query must not double-spend the single-use earplug.
    stock = [249]
    g.cpu.hook_del(g.traps.pop(0x19C21C))
    g.stub(0x19C21C, lambda bag, item, *_: stock.count(item))
    g.stub(0x19B7FC, lambda bag, item, *_: stock.remove(item))
    g.put(g.get(a) + 948, g.get(g.get(a) + 520))
    menu.set_gouhou(g)
    check(43, True)
    assert stock == [249]
    menu.set_gouhou(g, False)
    check(43, True)
    assert not stock
    check(43, False)

    # Even when Fortress Walls stops the normal reaction, reaching the
    # stun threshold forces an action at 2EF7D0. It still costs one stage.
    forced = g.alloc(4)
    g.stub(forced, lambda *args: g.reactions.append("forced"))
    g.put(g.get(a) + 760, forced)
    g.put(a + 10392, 49)
    check(2, True, art=0x80)
    g.put(a + 10392, 50)
    check(2, False, art=0x80)
    assert g.reactions == ["forced"]
    g.put(a + 10392, 0)

    # An immune contact must not clear an earlier, independent demotion.
    seed()
    assert attack(2) and not attack(43, skill=10)
    tick(g)
    assert state(g) == (132000, 132000, 2)
    print("E529: GU resistance thresholds, E401, E491, Fortress Walls, real HP and pending down passed")
