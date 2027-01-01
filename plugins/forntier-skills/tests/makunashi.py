"""E520. Replay the packaged combat and menu NROs, GU 1.4 rolls and hunter snapshots."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_skills import start
from verify_makunashi_frontier import ROWS
import garou
import hit
from lion import tick, write
import lion_stats as stats
import menu
import moushin
import peer_fx
import reflect_fx

sites = {0x176AD0, 0x17260C, 0xE3FF8, 0x178AF4, 0x203C44, 0x203C68}
WEAPONS = {0: 0, 1: 4, 2: 2, 3: 3, 4: 1, 6: 5, 7: 7, 8: 12, 9: 9, 10: 10, 11: 6,
           12: 8, 13: 6, 14: 0, 16: 13, 17: 11, 18: 12}
RATES = (-10, 25, 40, 50)
MULT = (1.25, 1.35, 1.40, 1.45)


def enable(g, on=True):
    menu.choose(g, "幕无", on, 0, ("连续命中", "会心率", "三段"))


def boost(g, on):
    menu.preference(g, "幕无", "幕无强化", "关" if on else "幕无强化", "幕无强化" if on else "关")


def setup(g):
    garou.setup(g)
    menu.set_lion(g, False)
    write(g, g.eq + 1236, "B", 0)
    assert stats._refresh(g)[1] == -10
    contacts(g)
    return g


def contacts(g):
    h = g.alloc(184)
    calls = []

    def dispatch(_, contact, target, point):
        calls.append(g.half(contact + 56))
        if accept:
            g.put(contact + 176, target)
            write(g, contact + 180, "B", 1)
        return 42

    accept = True
    g.stub(g.skill_resume, dispatch)

    def strike(n, actor=g.actor, power=39, kind=1, shot=False, accepted=True, owner=1, foreign=0):
        nonlocal accept
        accept = accepted
        calls.clear()
        write(g, h + 12, "IB", 0 if shot else actor, 2 if shot else 0)
        g.put(h + 48, 0x01 if shot else 0x20)
        write(g, h + 56, "hB", power, kind)
        write(g, h + 109, "BB", owner, foreign)
        g.put(h + 112, actor)
        for _ in range(n):
            g.put(h + 176, 0)
            g.put(h + 180, 0)
            assert g.run(g.skill_contact, g.collision, h, g.enemy, 0, 0, 0, 0, 0) == 42
        return calls

    g.strike = strike


def panel(g, stage):
    actual = stats._panel(g, g.eq)[1]
    assert actual == RATES[stage], (actual, RATES[stage])
    assert g.half(g.eq + 802) == actual & 0xFFFF


def check(g, stage):
    panel(g, stage)
    actual = RATES[stage]
    assert stats._snapshot(g, g.actor)[1] == actual
    garou.roll(g, 100, MULT[stage])


def elapse(g, frames):
    while frames > 0:
        tick(g, min(120, frames))
        frames -= 120


def verify(g):
    setup(g)
    g.strike(5)
    tick(g)
    check(g, 0)
    enable(g)
    g.strike(1, actor=g.remote)
    g.strike(1, actor=g.remote, shot=True)
    g.strike(1, owner=2)
    g.strike(1, shot=True, foreign=1)
    g.strike(1, kind=66)
    g.strike(1, accepted=False)
    write(g, g.enemy + 4180, "B", 9)
    g.strike(1)
    write(g, g.enemy + 4180, "B", 7)
    g.strike(1, power=0)
    g.strike(1, shot=True)
    g.strike(1, kind=2)
    g.strike(1)
    tick(g)
    check(g, 0)
    g.strike(1)
    tick(g, 0)
    tick(g, 1)
    check(g, 0)
    tick(g, 1)
    check(g, 1)
    write(g, g.actor + 10057, "B", 0)
    elapse(g, 898)
    check(g, 1)
    g.strike(11)
    tick(g)
    check(g, 2)
    g.strike(12)
    tick(g)
    check(g, 3)
    elapse(g, 898)
    g.strike(1)
    elapse(g, 900)
    check(g, 3)
    tick(g)
    check(g, 2)
    g.strike(9)
    tick(g)
    check(g, 2)
    g.strike(1)
    tick(g)
    check(g, 3)
    for i in (2, 1, 0):
        elapse(g, 898 if i == 2 else 900)
        check(g, i + 1)
        tick(g)
        check(g, i)
    g.put(g.actor + 10104, 240)
    menu.set_kenshin(g)
    assert g.strike(2) == [39, 7, 39, 7]
    tick(g)
    check(g, 0)
    menu.set_kenshin(g, False)
    g.strike(1)
    tick(g)
    check(g, 1)
    boost(g, False)
    check(g, 0)
    g.strike(25)
    elapse(g, 900)
    check(g, 2)
    tick(g)
    check(g, 0)
    for boosted in (False, True):
        if boosted:
            boost(g, True)
        for w, row in WEAPONS.items():
            write(g, g.eq + 1236, "B", w)
            tick(g)
            cuts = ROWS[row][3:] if boosted else ROWS[row][1:3]
            prior = 0
            for stage, n in enumerate(cuts):
                g.strike(n - prior - 1, shot=w in (4, 6, 10))
                tick(g)
                panel(g, stage)
                g.strike(1, shot=w in (4, 6, 10))
                tick(g)
                panel(g, stage + 1)
                prior = n
            elapse(g, 2 * (ROWS[row][0] - 1))
            panel(g, len(cuts))
            tick(g)
            panel(g, 2 if boosted else 0)
    print("E520 GU: 17 weapon keys, Z025, accepted hits, sword follow-up, timeout and decay passed")
    write(g, g.eq + 1236, "B", 0)
    tick(g)
    g.strike(26)
    tick(g)
    check(g, 3)
    garou.roll(g, 100, 1.45, shot=True)
    garou.roll(g, 100, 1.25, kind=66)
    garou.roll(g, -100, .75)
    garou.roll(g, 12, 1.)
    garou.skill(g, 151, True)
    garou.roll(g, -100, 2., seed=0)
    garou.skill(g, 151, False)
    garou.skill(g, 150, True)
    garou.roll(g, 100, 1.60)
    menu.set_garou(g)
    garou.capacity(g, 150)
    garou.roll(g, 100, 1.70)
    menu.set_futai(g)
    assert stats._refresh(g)[1] == 100
    garou.roll(g, 100, 1.80)
    garou.skill(g, 150, False)
    garou.roll(g, 100, 1.80)
    menu.set_futai(g, False)
    menu.set_garou(g, False)
    check(g, 3)
    for off, fmt, value, restore in [(5078, "h", 0, 100), (5068, "B", 5, 1)]:
        write(g, g.actor + off, fmt, value)
        tick(g)
        g.strike(5)
        write(g, g.actor + off, fmt, restore)
        tick(g)
        assert stats._refresh(g)[1] == -10
        g.strike(5)
        tick(g)
        check(g, 1)
    enable(g, False)
    check(g, 0)
    enable(g)
    g.strike(5)
    tick(g)
    scene = moushin.quest_scene(g)
    moushin.reenter(g, scene)
    assert stats._refresh(g)[1] == -10
    print("E520 GU: native rolls, E252 + E501, 1.80x, cap, faint, Prowler and reentry passed")


def counter(g):
    setup(g)
    enable(g)
    write(g, g.eq + 1236, "B", 3)
    g.strike(9)
    tick(g)
    check(g, 0)

    def guard(collision, check_damage):
        menu.set_enabled(g)
        for count, expected in ((0, []), (4, [102])):
            g.put(collision + 8220, count)
            assert g.run(0x2EE508, g.actor) == 1
            check_damage(expected)
            write(g, g.get(0x2126764) + 104, "f", 2.)
            tick(g)
            if expected:
                assert stats._refresh(g)[1] == RATES[1]
            else:
                assert g.half(g.eq + 802) == 100

    # check() above rolls against Garou's synthetic target with no hitzone
    # table. Restore real BAB60 only once hit.verify supplies a real part.
    g.cpu.hook_del(g.traps.pop(0xBAB60))
    hit.verify(g, guard_scene=guard)
    print("E520 GU: guard counter miss and single confirmed reflection passed")


def peers(src, dest):
    import encho
    send = stats._transport(src)
    enable(src)
    for stage, hits in enumerate((5, 11, 10), 1):
        src.strike(hits)
        tick(src)
        send(dest, (240, RATES[stage], 37, 22))
        garou.roll(dest, 100, MULT[stage], dest.remote)
        garou.roll(dest, 100, 1.25)
    # A one-hop red/blue message carries no rank. It cannot end the lease.
    packet = dest.alloc(24)
    write(dest, packet + 10, "H", 0x4B53)
    dest.run(0x203C68, 0, packet, 1)
    garou.roll(dest, 100, 1.45, dest.remote)
    for actor, off, fmt, val, restore in ((dest.actor, 4180, "B", 8, 7),
                                          (dest.remote, 5078, "h", 0, 100)):
        write(dest, actor + off, fmt, val)
        garou.roll(dest, 100, 1.25, dest.remote)
        write(dest, actor + off, fmt, restore)
    tick(dest, 181)
    garou.roll(dest, 100, 1.25, dest.remote)
    for n, raw, fire in ((1, 340, 40), (2, 340, 44), (0, 240, 37)):
        encho.choose(src, n)
        send(dest, (raw, 50, fire, 22))
        assert encho.service(dest, dest.remote) == n
        garou.roll(dest, 100, 1.45, dest.remote)
    enable(dest)
    dest.strike(5)
    tick(dest)
    send(dest, (240, 50, 37, 22))
    check(dest, 1)
    garou.roll(dest, 100, 1.45, dest.remote)
    stats._transport(dest)(src, (240, 25, 37, 22))
    check(src, 3)
    garou.roll(src, 100, 1.35, src.remote)
    enable(dest, False)
    menu.set_garou(src)
    garou.capacity(src, 150)
    send(dest, (240, 100, 37, 22))
    garou.roll(dest, 100, 1.55, dest.remote)
    write(dest, dest.remote + 4180, "B", 8)
    tick(dest)
    write(dest, dest.remote + 4180, "B", 7)
    garou.roll(dest, 100, 1.25, dest.remote)
    enable(src, False)
    send(dest, (240, 40, 37, 22))
    garou.roll(dest, 100, 1.35, dest.remote)
    print("E520 GU: two clients, simultaneous ranks, T189, E252, relay, lease and area passed")


def persistence(g):
    menu.preference(g, "幕无", "技能开关", "关", "开")
    menu.preference(g, "幕无", "幕无强化", "幕无强化", "关")
    menu.preference(g, "幕无", "技能开关", "关", "开", slot=1)
    menu.preference(g, "幕无", "幕无强化", "幕无强化", "关", slot=2)
    cold = g.reboot(g.files)
    for slot, (base, setting) in enumerate((("开", "关"), ("开", "幕无强化"), ("关", "关"))):
        menu.preference(cold, "幕无", "技能开关", base, slot=slot)
        menu.preference(cold, "幕无", "幕无强化", setting, slot=slot)
    print("E520 GU: three independent FSK1 slots and boost persistence passed")


def relay(sdk):
    import katsu
    source = katsu.prepare(start(sdk))
    middle = katsu.prepare(start(sdk, reverse=True))
    write(middle, middle.eq + 1236, "B", 0)
    contacts(middle)
    katsu.select(source, "喝", "赤魂")
    stats._transport(source)(middle, stats._snapshot(source, source.actor))
    enable(middle)
    for control, n in ((0, 1), (1, 3), (0, 1)):
        write(middle, middle.enemy + 29728, "B", control)
        middle.strike(n)
        tick(middle)
    check(middle, 1)
    take = peer_fx.capture(middle, (0x4B53,))
    assert katsu.direct(middle)()
    take(1)
    print("E520 GU: monster control transfers and T182 relay output passed")


def local_fx(g):
    setup(g)
    a = g.actor
    g.put(a + 1172, g.alloc(20 * 160))
    g.put(a + 1176, g.alloc(256))
    g.cpu.mem_write(g.get(a + 1176), bytes(range(20)) + b"\xff" * 236)
    banks = {k: reflect_fx.load_pel(g, "frontier_" + k, n) for k, n in (("makunashi", 20), ("garou", 2))}
    units = []

    def load(_, kind, path, flags):
        assert kind == 0x1889FDC and flags == 2
        return banks[g.string(path).split("\\")[1].removeprefix("frontier_")]

    _, manager = reflect_fx.scene_queue(g, units, load)
    g.put(0x188A0D4, manager)
    g.put(0x2126F48, g.alloc(16))
    for bank in banks.values():
        g.put(bank + 80, 1)
    enable(g)
    g.strike(5)
    tick(g)
    for first, last, period, hits in [(0, 4, 32, 11), (4, 12, 42, 10), (12, 20, 32, 0)]:
        assert [g.get(u + 68) for u in units] == list(range(first, last))
        assert all(g.half(u + 194) == 8 and g.get(u + 52) == banks["makunashi"] for u in units)
        units.clear()
        tick(g, period - 2)
        assert not units
        g.strike(hits)
        tick(g)
    units.clear()
    garou.roll(g, 100, 1.45)
    assert [g.get(u + 68) for u in units if g.get(u + 52) == banks["garou"]] == [0, 1]
    print("E520 GU: 20 local layers at joint 8, shared timer and positive flash passed")


def peer_visual(src, dest):
    enable(src)
    take = peer_fx.capture(src, (0xF5C1, 0xF5C2, 0xF5C3, peer_fx.TAG))
    deliver = peer_fx.observer(dest)
    for i, (hits, first, last, period) in enumerate(((5, 0, 4, 32), (11, 4, 12, 42), (10, 12, 20, 32)), 1):
        src.strike(hits)
        tick(src)
        tick(src, 4)
        frame = take(0)
        assert int.from_bytes(frame[10:12], "little") == 0xF5C0 + i
        rows = deliver(frame, "makunashi")
        assert [row[0] for row in rows] == list(range(first, last))
        assert all(row[1] == 8 for row in rows)
        garou.roll(dest, 100, MULT[i], dest.remote)
        deliver.units.clear()
        tick(dest, period - 1)
        assert not deliver.units
        tick(dest, 1)
        assert [dest.get(u + 68) for u in deliver.units] == list(range(first, last))
    garou.roll(src, 100, 1.45)
    tick(src, 4)
    assert len(deliver(take(3), "garou")) == 2
    menu.preference(dest, "幕无", peer_fx.OPTION, "跟随默认", "关")
    garou.roll(src, 100, 1.45)
    tick(src, 4)
    deliver(take(3))
    garou.roll(dest, 100, 1.45, dest.remote)
    enable(src, False)
    tick(src, 4)
    deliver(take(0))
    garou.roll(dest, 100, 1.25, dest.remote)
    print("E520 GU: peer stages, pulses, flash, duplicate rejection and independent preference passed")


def matrix(sdk):
    persistence(start(sdk))
    counter(start(sdk))
    relay(sdk)
    for key in ("missing", "rejected"):
        g = start(sdk, **{key: 0x178AF4})
        assert any("E520 disabled" in msg for _, msg in g.logs)
    if sdk and "garou_impact" in g.symbols:
        local_fx(start(sdk))
        peer_visual(setup(start(sdk)), garou.setup(start(sdk, reverse=True)))
    peers(setup(start(sdk)), setup(start(sdk, reverse=True)))


if __name__ == "__main__":
    sdk = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    verify(start(sdk))
    matrix(sdk)
