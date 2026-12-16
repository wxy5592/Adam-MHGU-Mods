"""GU 1.4 E401: execute damage, reaction selection, mount queries and the packaged NRO."""
import struct

import menu
from lion import write

sites = {0x2F0F04, 0x2F1918}
ROARS = tuple(range(37, 48))
WIND = (4, 5, 6, 7)
TREMORS = (18, 19)


def setup(g):
    a = g.actor
    vt = g.alloc(2240)
    g.cpu.mem_write(vt, bytes(g.cpu.mem_read(g.get(a), 2240)))
    empty = g.alloc(4)
    g.stub(empty, lambda *_: 0)
    for offset in (360, 432, 436, 440, 520, 536, 624, 1340, 1404, 1436, 1704):
        g.put(vt + offset, empty)
    assert g.get(vt + 1264) == 0x2A451C
    for actor in (a, g.remote):
        g.put(actor, vt)
        g.put(actor + 5068, 1)
        g.put(actor + 12768, 1)
        write(g, actor + 28, "f", 1.)
    write(g, g.eq + 1241, "B", 0)
    # Keep 2EE508 -> 2F0F04 -> 2F0C9C -> 2A451C and native skill queries.
    # Omit unrelated quest state, RNG, palette, item inventory and status effects.
    for addr in (0x2A67F4, 0x2F0670, 0x27C6F8, 0x2F331C, 0x2F38F8, 0x1913D0,
                 0x3A5ED0, 0xDF814, 0xDD4C4, 0x2864D4, 0x2864E0, 0x27C8F8,
                 0x2F4EE0, 0x283060, 0x282F58, 0x19C21C):
        if addr not in g.traps:
            g.stub(addr, lambda *_: 0)
    g.stub(0x2A4780, lambda owner, damage, *_: damage)
    g.skills = g.alloc(1200)
    g.put(g.eq + 396, g.skills)
    g.reactions = []
    g.stub(0x2F22E8, lambda a, angle, land, air: g.reactions.append((land, air)))
    g.faints = []
    g.stub(0x2C17F8, lambda owner, *_: g.faints.append(owner))


def hit(g, kind, damage=0, owner=None):
    a = owner or g.actor
    write(g, a + 5078, "hhh", 100, 100, 100)
    write(g, a + 12820, "HBBHHh", 0, kind, 0, 0, 17, damage)
    g.reactions.clear()
    g.faints.clear()
    assert g.run(0x2EE508, a) == 1
    assert g.half(a + 5078) == max(0, 100 - damage), (kind, damage, g.half(a + 5078))
    assert g.faints == ([a] if damage >= 100 else [])
    return list(g.reactions)


def mount(g, protected):
    for flag in (0x10000002, 0x20000002):
        g.put(g.actor + 12936, flag)
        g.put(g.actor + 12932, 0)
        g.run(0x2F6830, g.actor, 200)
        assert struct.unpack("<f", g.cpu.mem_read(g.actor + 12932, 4))[0] == (2 if protected else 20)
        assert g.run(0x2F7CEC, g.actor) == (0 if protected else 1)
    g.put(g.actor + 12936, 0)


def verify(g):
    setup(g)
    controls = WIND + TREMORS + ROARS
    baseline = {k: hit(g, k) for k in controls}
    assert all(baseline.values()), baseline
    mount(g, False)
    # GU skill 12 only downgrades the strongest wind to type 6.
    g.put(g.skills + 988, 1 << 12)
    assert [g.run(0x2F2874, g.actor, k) for k in WIND] == [0, 0, 0, 6]
    g.put(g.skills + 988, 0)
    # Check the actual disposables path. Disposable 249 must remain in the
    # inventory when E401 wins, and GU should use it again when switched off.
    g.cpu.hook_del(g.traps.pop(0x19C21C))
    stock = [1]
    spent = []
    g.stub(0x19C21C, lambda bag, item, *_: stock[0] if item == 249 else 0)
    g.stub(0x19B7FC, lambda bag, item, count, _: spent.append((item, count)))
    g.put(g.get(g.actor) + 948, g.get(g.get(g.actor) + 520))
    with menu.window(g, 0) as (press, _, panel, text):
        menu.open_list(g, press, panel, text)
        menu.select_label(g, press, panel, text, "豪放")
        press(menu.A)
        press(menu.A)
        press(menu.LEFT)
        assert text[3, 2] == "豪放+3" and not g.run(0x2F1918, g.actor, 43, 1, 1)
        press(menu.A)
        assert g.run(0x2F1918, g.actor, 43, 0, 1) == 1 and not spent
        press(menu.B)
        assert menu.leave(press) == 2
    stock[0] = 0
    mount(g, True)
    for k in controls:
        assert hit(g, k, owner=g.remote) == baseline[k]
        for damage in (0, 23, 105):
            assert not hit(g, k, damage), k
    for k in (3, 8, 17, 20, 36, 48):
        write(g, g.actor + 12822, "B", k)
        assert g.run(0x2F0F04, g.actor, 0, g.actor + 13000) == 0
        assert g.run(0x2F1918, g.actor, k, 0, 1) == 0
    for flags in (0, 9):
        g.put(g.actor + 5068, flags)
        assert g.run(0x2F1918, g.actor, 43, 1, 1) == 0
    g.put(g.actor + 5068, 1)
    g.put(g.get(menu.SAVE) + 64, 1)
    assert hit(g, 43) == baseline[43]
    g.put(g.get(menu.SAVE) + 64, 0)
    assert not hit(g, 43)
    menu.set_gouhou(g, False)
    stock[0] = 1
    assert g.run(0x2F1918, g.actor, 43, 0, 1) == 1
    assert spent == [(249, 0xFFFFFFFF)]
    stock[0] = 0
    for k in controls:
        assert hit(g, k, 23) == baseline[k]
    mount(g, False)
    print("E401: 17 reactions, HP, faint, mounting, remote, toggles and slots passed")


def verify_peers(left, right):
    # A personal passive has no custom network messages. Deliver the same
    # reaction to each local hunter and to the peer representation on both VMs.
    setup(left)
    setup(right)
    for pair in ((True, False), (False, True), (True, True), (False, False)):
        for g, on in zip((left, right), pair):
            menu.set_gouhou(g, on)
        for g, on in zip((left, right), pair):
            for k in (7, 18, 43):
                assert bool(hit(g, k, 23)) == (not on)
                assert hit(g, k, 23, g.remote)
    print("E401: two independent GU instances, all four toggle combinations passed")


def unavailable(g):
    setup(g)
    menu.set_gouhou(g)
    assert hit(g, 7) and hit(g, 18) and hit(g, 43)
