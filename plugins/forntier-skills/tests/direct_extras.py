"""Conditional passives and per-consumption effects in the direct-test build."""
import ammo_save
import encho
import garou
import katsu
import kenshin
import lion
import lion_stats
import menu
import moushin
import udeki
from direct_menu import direct
from lion import tick, write
from verify_levels import select
from verify_skill_hud import check, client
from verify_skills import start


def heroics(sdk):
    g = client(sdk, gifts=True)
    a = g.actor
    write(g, a + 5078, "3h", 100, 100, 100)

    def stats(attack, defense, icon, hp=100):
        tick(g)
        check(g, icon)
        for _ in range(2):
            actual = lion_stats._refresh(g)[0], g.half(g.eq + 842)
            assert actual == (attack, defense), (actual, attack, defense)
        assert g.half(a + 5078) == hp

    direct(g, encho.NAME, True)
    stats(240, 1, 0)
    encho.choose(g, 1)
    stats(340, 31, 1)
    menu.set_futai(g)
    stats(440, 31, 1)  # E501's natural E180 cannot upgrade a forced E179.
    direct(g, "不退之构", True)
    stats(610, 31, 1)
    encho.choose(g, 2)
    stats(610, 31, 1)
    direct(g, "不退之构", False)
    stats(610, 31, 1)
    direct(g, encho.NAME, False)
    stats(440, 1, 0)
    write(g, a + 5078, "h", 40)
    stats(610, 61, 1, 40)
    write(g, a + 5078, "h", 100)
    encho.choose(g, 0)
    direct(g, "不退之构", True)
    stats(510, 31, 1)
    write(g, g.eq + 1236, "B", 6)
    stats(441, 31, 1)
    menu.set_futai(g, False)
    stats(240, 1, 0)
    print("E179/E180 local HP, HUD, overlapping roots, actual low HP and ranged multipliers passed")


def polish(sdk):
    g = start(sdk, reverse=True)
    lion.prepare(g)
    kenshin.setup(g)
    direct(g, "剑神", True)
    for level in (1, 2, 3, 2, 3):
        select(g, "剑神", f"剑神+{level}")
        g.put(g.actor + 10100, 100)
        tick(g, 60)
        assert g.get(g.actor + 10100) == 100
        assert kenshin.wear(g, -3, 1) == (0 if level == 3 else -3)
    direct(g, "剑神", False)
    assert kenshin.wear(g, -3, 1) == -3
    kenshin.grind(g)
    assert kenshin.wear(g, -3, 1) == 0
    print("E525 only, no virtual sharpening, removal and real grind passed")


def ammunition(sdk):
    g = ammo_save.setup(start(sdk))
    direct(g, ammo_save.NAME, True)
    ammo_save.fire(g, 99)
    menu.preference(g, ammo_save.NAME, "弹丸节约术强化", "弹丸节约术强化+1", "关")
    for rank in ammo_save.BASE[1:]:
        select(g, ammo_save.NAME, rank)
        for weapon, item in ((6, 101), (4, 166), (10, 208)):
            for _ in range(3):
                ammo_save.fire(g, 99, weapon=weapon, item=item, expected=True)
        ammo_save.fire(g, 99, actor=g.remote)
        ammo_save.fire(g, 99, weapon=10, item=206)
    direct(g, ammo_save.NAME, False)
    for _ in range(8):
        ammo_save.fire(g, 99)
    ammo_save.fire(g, 99, expected=True)
    print("E453/454 guaranteed savings, three ranged classes, remote and normal pity passed")


def purple(sdk):
    g = client(sdk, reverse=True, gifts=True)
    select(g, "喝", "赤魂")
    direct(g, "喝", True)
    tick(g)
    check(g)
    katsu.check(g, 100, 0)
    g.cpu.hook_del(g.traps.pop(0x27C8F8))
    g.stub(0x27C8F8, lambda *_: roll)
    h = g.alloc(184)
    write(g, h + 109, "B", 1)
    write(g, h + 56, "hB", 20, 1)
    write(g, h + 86, "B", 5)
    g.stub(g.skill_resume, lambda _, c, *args: g.cpu.mem_read(c + 86, 1)[0])
    for source, roll, expected in ((g.actor, 89, 6), (g.actor, 90, 5), (g.remote, 0, 5)):
        g.put(h + 12, source)
        assert g.run(g.skill_contact, g.collision, h, 0, 0, 0, 0, 0, 0) == expected
        assert g.cpu.mem_read(h + 86, 1)[0] == 5
    select(g, "喝", "青魂")
    tick(g)
    check(g)
    katsu.check(g, 0, 200)
    write(g, g.actor + 12826, "H", 17)
    for roll in range(8):
        assert udeki.damage(g, hp=80, amount=23) == (80 if roll == 0 else 57, 0)
    roll = 0
    direct(g, "喝", False)
    assert udeki.damage(g, hp=80, amount=23) == (57, 0)
    print("E458/459 purple combination without gifts, HUD, KO, remote and damage rolls passed")


def combined(sdk):
    # The four requested examples on one local hunter. No GP, incoming hit,
    # stamina change or dodge is supplied. Toggle only the middle two off.
    g = moushin.setup(start(sdk))
    for name in ("狮子奋迅", "巧击", "饿狼", "猛进"):
        select(g, name, menu.MAX.get(name, "开"))
        direct(g, name, True)
    for current in (900, 750):
        garou.capacity(g, 900, current, juice=10)
        assert lion_stats._snapshot(g, g.actor) == (840, 80, 44, 26)
    direct(g, "巧击", False)
    direct(g, "饿狼", False)
    tick(g)
    assert lion_stats._snapshot(g, g.actor) == (620, 30, 44, 26)
    select(g, "猛进", "关")
    tick(g)
    assert lion_stats._snapshot(g, g.actor) == lion_stats.EXPECTED[3]
    select(g, "狮子奋迅", "关")
    tick(g)
    assert lion_stats._snapshot(g, g.actor) == lion_stats.EXPECTED[0]
    print("Four skills on one hunter, independent removal and disabled bases passed")


def unavailable(sdk):
    for fault in ("missing", "rejected"):
        g = garou.setup(start(sdk, **{fault: 0x178AF4}))
        assert any("E252 disabled" in msg for _, msg in g.logs)
        menu.set_garou(g)
        direct(g, "饿狼", True)
        garou.capacity(g, 900)
        assert lion_stats._refresh(g)[1] == -10
        assert g.run(0x2A69DC, g.actor) == 0
    print("Missing and rejected E252 event cannot be bypassed by direct activation")


def verify(sdk):
    combined(sdk)
    unavailable(sdk)
    heroics(sdk)
    polish(sdk)
    ammunition(sdk)
    purple(sdk)
