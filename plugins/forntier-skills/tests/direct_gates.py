"""Direct-test replay for the two condition gates and four buildup skills."""
from verify_skills import start
from verify_levels import select
from verify_skill_hud import check, client
from verify_style import api_for
from direct_menu import direct
from lion import tick, write
import adapt
import evasion
import gap
import garou
import kenshin
import lion_stats
import menu
import moushin
import peer_fx
import thunder
import vampire


def hunger(sdk):
    g = client(sdk)
    peer = garou.setup(start(sdk, reverse=True))
    send = lion_stats._transport(g)
    a = g.actor
    select(g, "饿狼", "饿狼+1")
    garou.capacity(g, 600, 590, juice=10, melody=15)
    check(g)
    direct(g, "饿狼", True)
    for rank in (1, 2):
        select(g, "饿狼", f"饿狼+{rank}")
        garou.capacity(g, 600, 590, juice=10, melody=15)
        assert lion_stats._snapshot(g, a)[1] == 40
        check(g, 3)
        g.put(g.eq + 396, g.skills)
        assert g.run(0x2A69DC, a) == rank
        g.put(g.eq + 396, 0)
        garou.roll(g, 100, 1.35 if rank == 2 else 1.25)
    send(peer, (240, 40, 37, 22))
    garou.roll(peer, 100, 1.35, peer.remote)
    assert peer.run(0x2A69DC, peer.remote) == 0
    assert lion_stats._snapshot(peer, peer.actor)[1] == -10
    direct(g, "饿狼", False)
    tick(g)
    check(g)
    send(peer, (240, -10, 37, 22))
    garou.roll(peer, 100, 1.25, peer.remote)
    garou.capacity(g, 150, 150)
    check(g, 3)
    print("Direct E251/E252: ranks, stamina, dash effects, HUD and peer snapshot passed")


def timers(sdk):
    g = start(sdk)
    shoot = gap.setup(g)
    gap.weapon(g, 10)
    charged = g.get(api_for(g, b"adam::RangedGapV1", b"RGP1"))
    thunder.watch(g)
    gap.choose(g)
    direct(g, "缠雷", True)
    direct(g, "空隙", True)
    tick(g)
    a = g.actor
    assert thunder.state(g) == (250000, 2400)
    assert gap.gauge(g)[0] == 32000 and g.run(charged)
    assert g.run(0x2864C4, a, 166) == 1 and g.run(0x2864C4, g.remote, 166) == 0
    gap.charge(g, (48, 96, 144))
    assert shoot(0, 18) == (150, 160)
    assert shoot(0, 19) == (150, 150)
    assert gap.gauge(g)[0] == 32000
    tick(g, 58)
    assert g.rise == [(a, 1), (a, 0)]
    assert g.arcs == [(a, 1, 1), (a, 1, 0)]
    for _ in range(41):
        tick(g, 120)
    assert thunder.state(g)[1] > 0 and g.run(charged)
    assert g.rise.count((a, 1)) == g.arcs.count((a, 1, 1)) == 1
    moushin.reenter(g, moushin.quest_scene(g))
    assert not g.run(charged) and g.run(0x2864C4, a, 166) == 0
    tick(g)
    assert g.rise.count((a, 1)) == g.arcs.count((a, 1, 1)) == 2
    direct(g, "缠雷", False)
    tick(g)
    assert thunder.state(g) == (0, 0) and g.run(0x2864C4, a, 166) == 1
    gap.weapon(g, 0)
    assert not g.run(charged) and g.run(0x2864C4, a, 166) == 0
    gap.weapon(g, 6)
    assert g.run(charged)
    direct(g, "空隙", False)
    tick(g)
    assert gap.gauge(g)[0] == 0 and not g.run(charged)
    assert g.run(0x2864C4, a, 166) == 0
    print("Direct E494/E523: shared E457, real bow bands, clock, pulses and restrictions passed")


def life_steal(sdk):
    g = vampire.setup(start(sdk))
    select(g, "吸血", "吸血+1")
    menu.preference(g, "吸血", "吸血强化", vampire.Z[1], vampire.Z[0])
    direct(g, "吸血", True)
    tick(g)
    assert g.half(g.eq + 830) == 320 and not g.healed
    assert not g.hit(100, 60) and g.hit(100, 59) == 3
    assert not g.hit(actor=g.remote)
    hp = g.actor + 5078
    g.stub(g.trampolines[0x2F0F04], lambda a, d, *_: write(g, hp, "h", 100 - d))
    g.run(0x2F0F04, g.actor, 10, g.alloc(8))
    assert g.half(hp) == 90 and lion_stats._refresh(g)[0] == 320
    select(g, "吸血", "吸血+2")
    tick(g)
    assert g.half(g.eq + 830) == 320 and g.hit(100, 79) == 5 and not g.hit(100, 80)
    direct(g, "吸血", False)
    assert g.half(g.eq + 830) == 240 and g.hit() == 5
    tick(g)
    assert g.half(g.eq + 830) == 247
    print("Direct E460/E461: +80, normal hit roll, actual loss and return to +7 passed")


def sharpness(sdk):
    g = client(sdk, True)
    kenshin.setup(g)
    a = g.actor
    g.put(a + 10100, 150)
    write(g, a + 12826, "H", 17)
    select(g, "巧流", "开")
    packets = peer_fx.capture(g).pending
    direct(g, "巧流", True)
    tick(g)
    assert g.get(a + 10100) == 155 and g.get(g.icons) == 1 << 24
    assert [kenshin.wear(g, -1) for _ in range(6)] == [0] * 6
    assert kenshin.wear(g, -2, 1) == -2
    for _ in range(4):
        tick(g, 30)
    assert g.get(a + 10100) == 153
    # One restoration pulse and no spatial counterattack burst on activation.
    assert [p[12] & 3 for p in packets if p[12] & 3] == [1]
    evasion.dodge(g)
    assert g.get(a + 10100) == 158
    direct(g, "巧流", False)
    tick(g)
    assert g.get(g.icons) == 0 and kenshin.wear(g, -1) == -1
    menu.preference(g, "巧流", "巧流强化", "巧流强化", "关")
    direct(g, "巧流", True)
    tick(g)
    assert g.get(a + 10100) == 162 and kenshin.wear(g, -1) == -1
    print("Direct E480: one recovery, Z021, fixed cost, shield and natural dodge passed")


def verify(sdk):
    hunger(sdk)
    timers(sdk)
    life_steal(sdk)
    sharpness(sdk)

    def enable(g, *_):
        direct(g, "适应击", True)

    adapt.strike(start(sdk), 1, 0, (45, 9), [1, 0], hp=99, prepare=enable)
    adapt.strike(start(sdk), 2, 1, (56, 11), [1, 0], hp=1, prepare=enable)
    adapt.strike(start(sdk), 2, 1, (31, 6), [1], hp=99)
    print("Direct E462/E463: low HP, rank/boost and normal threshold passed")
