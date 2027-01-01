"""Exercise the test package via the live menu and GU's collision and panel code."""
from verify_skills import start
from verify_levels import select
from direct_menu import direct
from lion import tick, write
import evasion
import garou
import lion_stats as stats
import makunashi
import menu
import moushin
import shifuku
import zetsurin


def lion_stage(sdk):
    g = garou.setup(start(sdk))  # E529 selected, still at stage zero.
    direct(g, "狮子奋迅", True)
    tick(g, 1)
    assert stats._snapshot(g, g.actor) == stats.EXPECTED[3]
    assert g.cues == [(g.actor, 3, 1)]
    # Enough time near a large monster to exhaust even a capped gauge.
    makunashi.elapse(g, 4100)
    assert stats._snapshot(g, g.actor) == stats.EXPECTED[3]
    assert len(g.cues) > 1 and sum(rise for _, _, rise in g.cues) == 1
    scene = moushin.quest_scene(g)
    moushin.reenter(g, scene)
    assert stats._refresh(g) == stats.EXPECTED[0]
    tick(g)
    assert stats._snapshot(g, g.actor) == stats.EXPECTED[3]
    assert sum(rise for _, _, rise in g.cues) == 2
    direct(g, "狮子奋迅", False)
    assert stats._snapshot(g, g.actor) == stats.EXPECTED[0]
    tick(g)
    assert stats._snapshot(g, g.actor) == stats.EXPECTED[0]
    print("E529 direct stage 3, periodic cues, same-address reentry and removal passed")


def drawn(sdk):
    g = moushin.setup(start(sdk))
    zetsurin.setup(g)
    menu.set_moushin(g)
    direct(g, "猛进", True)
    tick(g, 1)
    assert g.half(g.eq + 800) == g.raw + 200
    assert zetsurin.costs(g) == (0.,) * 4
    moushin.gp(g)
    makunashi.elapse(g, 1900)
    assert moushin.state(g)[:2] == (200000, 3)
    assert sum(rise for _, _, rise in g.rises) == 1
    moushin.boost(g, False)
    tick(g)
    assert g.half(g.eq + 800) == g.raw + 130
    assert zetsurin.cost(g) == 112.5
    write(g, g.actor + 10057, "B", 0)
    tick(g)
    assert g.half(g.eq + 800) == g.raw and zetsurin.costs(g) == zetsurin.BASE
    write(g, g.actor + 10057, "B", 1)
    tick(g)
    assert g.half(g.eq + 800) == g.raw + 130
    moushin.boost(g, True)
    tick(g)
    assert g.half(g.eq + 800) == g.raw + 200
    direct(g, "猛进", False)
    assert g.half(g.eq + 800) == g.raw and zetsurin.costs(g) == zetsurin.BASE
    moushin.gp(g)
    tick(g)
    assert moushin.state(g)[:2] == (10000, 1)
    print("E516 direct stage 2/3, draw, stamina, duration and normal GP passed")


def stacked_fx(sdk, step):
    """E514 + E516, drawn at both caps, without a guard contact."""
    g = start(sdk, reverse=step == 2)
    units, sounds, m, s = moushin.local_banks(g, with_guard=True)
    write(g, g.eq + 1236, "B", 8)  # Switch Axe
    base = stats._refresh(g)[0]
    select(g, "雌伏", "开")
    direct(g, "雌伏", True)
    direct(g, "猛进", True)
    for frame in range(0, 241, step):
        units.clear()
        tick(g, step)
        actual = [(g.get(u + 52), g.get(u + 68)) for u in units]
        expected = [(s, i) for i in (82, 83)] if frame % 60 == 0 else []
        if frame % 40 == 0:
            expected.extend((m, i) for i in range(21 if frame == 0 else 30, 35))
        assert actual == expected, (step, frame, actual, expected)
    assert sounds == [4185] and moushin.state(g)[:2] == (200000, 3)
    assert g.half(g.eq + 800) == base + 225 + 200
    write(g, g.actor + 10057, "B", 0)
    units.clear()
    for _ in range(60 // step):
        tick(g, step)
    assert [(g.get(u + 52), g.get(u + 68)) for u in units] == [(s, 82), (s, 83)]
    print(f"E514+E516 at {60 // step} Hz: no synthetic guard, 60/40 frames, sheathe passed")


def evade(sdk):
    g = evasion.prepare(start(sdk, reverse=True))
    select(g, "巧击", "开")
    direct(g, "巧击", True)
    tick(g, 1)
    assert g.half(g.eq + 830) == 460
    evasion.dodge(g)
    makunashi.elapse(g, 1600)
    assert g.half(g.eq + 830) == 460 and g.get(g.actor + 10100) == 150
    for old, new, attack in (("巧击强化+1", "巧击强化+2", 460), ("巧击强化+2", "关", 340)):
        menu.preference(g, "巧击", "巧击强化", old, new)
        tick(g)
        assert g.half(g.eq + 830) == attack
    direct(g, "巧击", False)
    assert g.half(g.eq + 830) == 240
    evasion.dodge(g)
    assert g.half(g.eq + 830) == 340
    print("E502 direct +100/+220, both Z003 ranks, duration and normal dodge passed")


def guard(sdk):
    g = shifuku.setup(sdk)
    a = g.actor
    select(g, "雌伏", "开")
    direct(g, "雌伏", True)
    tick(g, 1)
    assert shifuku.attack(g) == 465 and g.get(a + 10100) == 150
    shifuku.guard(g)
    assert shifuku.attack(g) == 465 and g.get(a + 10100) == 155
    g.stub(g.trampolines[0x2F0F04], lambda *_: 9)
    assert g.run(0x2F0F04, a, 5, 0) == 9
    write(g, a + 9478, "H2xH", 64, 4)
    tick(g, 60)
    assert shifuku.attack(g) == 465
    write(g, a + 9478, "H2xH", 2, 1)
    menu.preference(g, "雌伏", "雌伏强化", "雌伏强化", "关")
    tick(g)
    shifuku.guard(g)
    assert shifuku.attack(g) == 465 and g.get(a + 10100) == 155
    write(g, g.eq + 1236, "B", 2)
    tick(g)
    assert shifuku.attack(g) == 240
    write(g, g.eq + 1236, "B", 0)
    tick(g)
    assert shifuku.attack(g) == 465
    direct(g, "雌伏", False)
    assert shifuku.attack(g) == 240
    shifuku.guard(g)
    assert shifuku.attack(g) == 270
    print("E514 direct cap, real guard recovery, launch, weapon restriction and removal passed")


def critical(sdk):
    g = makunashi.setup(start(sdk))
    peer = makunashi.setup(start(sdk, reverse=True))
    send = stats._transport(g)
    makunashi.enable(g)
    direct(g, "幕无", True)
    tick(g, 1)
    makunashi.check(g, 3)
    g.strike(1)
    makunashi.elapse(g, 2800)
    makunashi.check(g, 3)
    send(peer, (240, 50, 37, 22))
    garou.roll(peer, 100, 1.45, peer.remote)
    garou.roll(peer, 100, 1.25)
    makunashi.boost(g, False)
    tick(g)
    makunashi.check(g, 2)
    menu.set_lion(g)
    direct(g, "狮子奋迅", True)
    tick(g)
    send(peer, (420, 80, 44, 26))
    garou.roll(peer, 100, 1.40, peer.remote)
    direct(g, "幕无", False)
    send(peer, stats.EXPECTED[3])
    garou.roll(peer, 100, 1.25, peer.remote)
    menu.set_lion(g, False)
    tick(g)
    makunashi.check(g, 0)
    print("E520 direct stage 2/3, duration, E529 stacking and two-client snapshots passed")


def verify(sdk):
    lion_stage(sdk)
    drawn(sdk)
    for step in (1, 2):
        stacked_fx(sdk, step)
    evade(sdk)
    guard(sdk)
    critical(sdk)
