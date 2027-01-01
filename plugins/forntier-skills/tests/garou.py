"""E252. Exercise GU 1.4's actual panel, evasion, native rolls and packets."""
import math
import struct

import kenshin
import lion
from lion import write, tick
import lion_stats
import menu
from verify_skills import GAROU as sites, start


def capacity(g, cap, current=0, juice=0, melody=0):
    write(g, g.actor + 5088, "2f", current, cap)
    write(g, g.actor + 10500, "f", juice)
    write(g, g.actor + 10768, "f", melody)
    tick(g)
    assert struct.unpack("<2f", g.cpu.mem_read(g.actor + 5088, 8)) == (current, cap)


def setup(g):
    lion.prepare(g)
    g.skills = g.alloc(1200)
    write(g, g.remote + 4, "B", 1)
    write(g, g.remote + 4180, "B", 7)
    g.put(g.remote + 5068, 1)
    lion_stats._refresh(g)
    g.zone = g.alloc(32)
    g.stub(0xBAB60, lambda *_: g.zone)
    g.stub(0x27C90C, lambda *_: 0)
    g.put(0x188A0D4, 0)
    g.put(0x2126F48, 0)
    capacity(g, 600)
    return g


def skill(g, index, on):
    word = g.skills + 988 + 4 * (index // 32)
    bit = 1 << (index % 32)
    g.put(word, (g.get(word) & ~bit) | (bit if on else 0))


def roll(g, value, expected, actor=None, seed=12, shot=False, kind=1):
    actor = actor or g.actor
    hit, target, part, out = [g.alloc(n) for n in (184, 48000, 64, 4)]
    write(g, hit + 12, "IB", actor, 2 if shot else 0)
    write(g, hit + 32, "3f", 3., 7., 11.)
    g.put(hit + 48, 0x20001 if shot else 0x20020)
    write(g, hit + 58, "B", kind)
    write(g, hit + 109, "B", 1)
    write(g, hit + 144, "hH", value, seed)
    write(g, out, "f", 1.)
    g.put(g.eq + 396, g.skills)
    result = g.run(0x17885C, 0, hit, target, part, actor, out)
    g.put(g.eq + 396, 0)
    mult, = struct.unpack("<f", g.cpu.mem_read(out, 4))
    assert math.isclose(mult, expected, abs_tol=1e-6), (mult, expected)
    assert g.cpu.mem_read(hit + 84, 1)[0] == (2 if expected > 1 else int(expected < 1))
    if expected != 1:
        assert result == (2 if expected > 1 else 1)


def verify(g):
    setup(g)
    a = g.actor

    def check(active, gear=0):
        expected = 40 if active else -10
        assert lion_stats._panel(g, g.eq)[1] == expected, lion_stats._panel(g, g.eq)
        assert lion_stats._snapshot(g, a)[1] == expected
        g.put(g.eq + 396, g.skills)
        assert g.run(0x2A69DC, a) == (2 if active else gear)
        assert g.run(0x2864C4, a, 163) == int(gear == 2)
        g.put(g.eq + 396, 0)
        assert g.half(g.eq + 338) == 0xfff6
        roll(g, 100, 1.35 if active else 1.25)

    capacity(g, 150, 150)
    check(False)
    menu.set_garou(g)
    check(True)
    for cap, current, juice, melody in [(151, 0, 0, 0), (150, 0, 0, 0),
                                       (150, 50, 1, 0), (150, 0, 0, 1),
                                       (150, 0, 0, 0), (300, 0, 0, 0),
                                       (0, 0, 0, 0), (150, 150, 0, 0)]:
        capacity(g, cap, current, juice, melody)
        check(cap == 150 and not juice and not melody)
    for index, level in ((164, 1), (163, 2)):
        skill(g, index, True)
        check(True, level)
        capacity(g, 300)
        check(False, level)
        skill(g, index, False)
        capacity(g, 150)
    for kind in (0, 4, 6, 10, 11, 16, 17, 18):
        write(g, g.eq + 1236, "B", kind)
        assert lion_stats._refresh(g)[1] == 40
        check(True)
    write(g, g.eq + 1236, "B", 0)
    roll(g, 100, 1.35, shot=True)
    roll(g, 100, 1.25, kind=66)
    roll(g, -100, .75)
    roll(g, 12, 1.)
    skill(g, 151, True)
    roll(g, -100, 2., seed=0)
    skill(g, 151, False)
    skill(g, 150, True)
    roll(g, 100, 1.50)
    menu.set_garou(g, False)
    roll(g, 100, 1.40)
    skill(g, 150, False)
    check(False)
    menu.set_garou(g)
    tick(g)
    write(g, a + 5078, "h", 0)
    tick(g)
    check(False)
    write(g, a + 5078, "h", 100)
    tick(g)
    check(True)
    g.put(a + 5068, 5)
    assert lion_stats._refresh(g)[1] == -10
    assert g.run(0x2A69DC, a) == 0
    g.put(a + 5068, 1)
    print("E252 stamina, Dash Juice/melody, evasion, weapon types, rolls, 1.50x, faint and Prowler passed")


def peers(g, peer):
    forward, backward = lion_stats._transport(g), lion_stats._transport(peer)
    for x, y in ((True, False), (False, True), (True, True), (False, False)):
        for client, on in ((g, x), (peer, y)):
            menu.set_garou(client, on)
            capacity(client, 150)
        for source, dest, send, on in ((g, peer, forward, x), (peer, g, backward, y)):
            expected = (240, 40 if on else -10, 37, 22)
            send(dest, expected)
            roll(dest, 100, 1.35 if on else 1.25, dest.remote)
            assert dest.run(0x2A69DC, dest.remote) == 0
    menu.set_shuren(g)
    menu.set_garou(g)
    forward(peer, (240, 40, 37, 22))
    roll(peer, 100, 1.35, peer.remote)
    tick(peer, 181)
    roll(peer, 100, 1.25, peer.remote)
    forward(peer, (240, 40, 37, 22))
    write(peer, peer.remote + 4180, "B", 8)
    tick(peer)
    write(peer, peer.remote + 4180, "B", 7)
    roll(peer, 100, 1.25, peer.remote)
    capacity(g, 150, juice=1.)
    forward(peer, (240, -10, 37, 22))
    roll(peer, 100, 1.25, peer.remote)
    print("E252 dual GU native packets, duplicate receive, simultaneous E528, timeout and exit passed")


def contact(g, h, zone):
    # Retain the fixed 200 attack input of kenshin.settlement. The exposed
    # equipment mock is only a skill bitmap, not a complete cEquip record.
    g.put(g.eq + 396, 0)
    write(g, g.actor + 5092, "f", 150.)
    menu.set_garou(g)
    g.put(g.eq + 396, g.skills)
    write(g, g.eq + 800, "h", 200)
    g.put(h + 48, 0x20020)
    write(g, h + 144, "hH", 100, 12)
    g.stub(0x27C90C, lambda *_: 0)
    g.put(0x188A0D4, 0)
    g.put(0x2126F48, 0)


def visual(g):
    menu.set_lion(g, False)  # Isolate E252 after the shared E529 fixture.
    from reflect_fx import load_pel, scene_queue
    units = []
    pel = load_pel(g, "frontier_garou", 2)
    loads = []

    def load(_, kind, path, flags):
        assert (kind, g.string(path)) == (0x1889FDC, r"effect\frontier_garou\particles")
        loads.append(flags)
        return pel

    scene, manager = scene_queue(g, units, load)
    g.put(0x188A0D4, manager)
    g.put(0x2126F48, g.alloc(16))
    capacity(g, 150)
    roll(g, 100, 1.25)
    menu.set_garou(g)
    capacity(g, 600)
    assert loads == [2] and not units  # Queue before activation and the first hit.
    capacity(g, 150)
    assert loads == [2] and not units
    roll(g, 100, 1.35)  # pending PEL
    g.put(pel + 80, 1)
    roll(g, 0, 1.)
    roll(g, -100, .75)
    roll(g, 100, 1.25, kind=66)
    write(g, scene + 77, "B", 8)
    roll(g, 100, 1.35)
    assert not units
    write(g, scene + 77, "B", 7)
    roll(g, 100, 1.35)
    assert loads == [2]
    assert [g.get(u + 68) for u in units] == [0, 1]
    for u in units:
        assert g.get(u + 52) == pel
        assert struct.unpack("<3f", g.cpu.mem_read(u + 128 + 176, 12)) == (3., 7., 11.)
    print("E252 positive-roll PEL: two layers at the contact, pending and area gates passed")


def matrix(sdk, paired, recomp):
    if sdk:
        fx = start(sdk)
        if "garou_impact" in fx.symbols:
            visual(setup(fx))
    peers(setup(start(sdk)), setup(start(sdk, reverse=True)))
    for reverse in (False, True):
        g = setup(start(sdk, paired=paired, reverse=reverse))
        menu.set_garou(g)
        capacity(g, 150)
        lion.set_level(g, 3)
        assert lion_stats._refresh(g) == (420, 80, 44, 26)
        lion_stats._base(g, g.eq, affinity=65)
        assert lion_stats._refresh(g)[1] == 100
        roll(g, 100, 1.35)
        if paired:
            copy = g.alloc(1500)
            g.cpu.mem_write(copy, bytes(g.cpu.mem_read(g.eq, 1500)))
            lion_stats._base(g, copy, 180, -40, 30, 40)
            for _ in range(2):
                g.run(0xE23C8, copy + 4, g.actor, 0, 0)
                g.run(0xE2DB4, copy + 4, g.actor, 0)
                g.run(0xE3FF8, copy + 4, g.actor)
                assert lion_stats._panel(g, copy) == (360, 50, 36, 48)
        g = start(sdk, paired=paired, reverse=reverse)
        kenshin.settlement(g, case=(False, 0, 0, 0, (35, 7)), before=contact)
    if recomp:
        kenshin.settlement(start(sdk, paired=paired), recomp.read_bytes(),
                           case=(False, 0, 0, 0, (35, 7)), before=contact)
    for failed in ("missing", "rejected"):
        g = setup(start(sdk, **{failed: 0x178AF4}))
        assert any("E252 disabled" in message for _, message in g.logs)
        menu.set_garou(g)
        capacity(g, 150)
        assert lion_stats._refresh(g)[1] == -10 and g.run(0x2A69DC, g.actor) == 0
        roll(g, 100, 1.25)
    print("E252 with E525/E529, both load orders, affinity cap and missing hook passed")
