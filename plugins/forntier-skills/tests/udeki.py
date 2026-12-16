"""E519 on GU 1.4. Real rate calculation, item dispatch and health settlement."""
from math import isclose
import struct
from unicorn import arm_const as arm

import gouhou
import immunity
import menu
from lion import write

sites = {0x29BF34, 0x2F0C9C, 0x2864C4}


def rate(g, action, base=1., scale=1., actor=None):
    a = actor or g.actor
    write(g, a + 9478, "H2xH", *action)
    write(g, a + 5296, "2f", base, base)
    g.cpu.reg_write(arm.UC_ARM_REG_R4, a)
    g.cpu.reg_write(arm.UC_ARM_REG_S16, struct.unpack("<I", struct.pack("<f", scale))[0])
    g.run(0x29BF34, until=0x29BF64)
    get = lambda off: struct.unpack("<f", g.cpu.mem_read(a + off, 4))[0]
    assert get(1292) == get(1612) and isclose(get(5296), base, rel_tol=1e-6)
    return round(get(1292), 5)


def food(g, kind, actor=None):
    a = actor or g.actor
    write(g, a + 5296, "f", 1.)
    g.run(0x2A21D8, a, kind)
    return round(struct.unpack("<f", g.cpu.mem_read(a + 5296, 4))[0], 3)


def damage(g, hp=50, cap=300., amount=90, route=2, actor=None):
    a = actor or g.actor
    write(g, a + 5078, "hhh", hp, 150, hp)
    write(g, a + 5088, "ff", 0., cap)
    result = g.alloc(4)
    g.faints.clear()
    ret = g.run(0x2F0C9C, a, -amount, result, route)
    after = g.half(a + 5078)
    assert ret == int(after == 0), (hp, amount, ret, after)
    if route != 5:
        assert g.faints == ([a] if ret else [])
    if g.get(result):
        assert after == g.half(a + 5082) == 1
    return after, g.get(result)


def verify(g):
    gouhou.setup(g)
    a = g.actor
    assert food(g, 0) == rate(g, (2, 1)) == 1
    assert damage(g) == (0, 0)
    menu.set_udeki(g)
    assert [food(g, k) for k in (0, 1, 2)] == [1.7, 1.8, 1.]
    assert not g.run(0x2864C4, a, 227)  # no forged menu/equipment results
    g.put(g.skills + 988 + 4 * (227 // 32), 1 << (227 % 32))
    assert food(g, 0) == 1.7
    g.put(g.skills + 988 + 4 * (227 // 32), 0)
    for weapon in (0, 1, 3, 7, 11, 13, 14, 16, 17):
        write(g, g.eq + 1236, "B", weapon)
        for slot in (1, 2, 3, 22, 161, 162):
            assert rate(g, (1, slot)) == 1.333
        assert rate(g, (1, 2), 1.3) == 1.333
        assert rate(g, (1, 1), 1.6) == 1.6
        assert rate(g, (1, 1), scale=0.) == 0
        assert rate(g, (2, 1)) == 1.265
        for slot in (2, 13, 14, 15):
            assert rate(g, (2, slot), scale=.5) == .575
        for action in ((2, 0), (2, 3), (1, 0), (1, 4), (16, 800), (4, 14), (16, 0x8001)):
            assert rate(g, action) == 1
    write(g, g.eq + 1236, "B", 0)
    assert damage(g, hp=49) == damage(g, cap=299.) == (0, 0)
    assert damage(g, amount=49) == (1, 0)
    assert damage(g, amount=50) == damage(g, amount=999) == (1, 1)
    assert damage(g, hp=1, amount=1) == (0, 0)
    for route in (0, 1, 2, 3, 4, 5):
        # GU itself keeps 1 HP in modes 3/4 without the guts activation flag.
        expected = {1: (0, 0), 3: (1, 0), 4: (1, 0)}.get(route, (1, 1))
        assert damage(g, route=route) == expected, route
    for off in (10412, 10464, 10392, 10404):
        g.put(a + off, 1)
        assert damage(g) == ((0, 0) if off in (10412, 10464) else (1, 1))
        g.put(a + off, 0)
    for slot in (30, 31, 32, 113, 114):
        write(g, a + 9478, "H2xH", 64, slot)
        assert damage(g) == (0, 0)
    write(g, a + 9478, "H2xH", 2, 1)
    # Same hit applies paralysis only after damage. Existing native guts stays available.
    write(g, a + 12836, "h", 10)
    g.put(g.skills + 988 + 24, 1)
    assert damage(g, hp=80) == (1, 1)
    assert g.get(a + 10356) == g.get(a + 10360) == 0
    g.put(g.skills + 988 + 24, 0)
    write(g, a + 12836, "h", 0)
    # Through the full unguarded path with a nonzero recoverable-health ratio.
    write(g, a + 5078, "hhhh", 70, 150, 70, 50)
    g.run(0x2F0F04, a, 95, g.alloc(4))
    assert g.half(a + 5078) == g.half(a + 5082) == 1
    g.put(a + 5068, 5)
    assert rate(g, (2, 1)) == food(g, 0) == 1.
    g.put(a + 5068, 1)
    menu.set_udeki(g, False)
    assert food(g, 1) == rate(g, (1, 2)) == 1
    assert damage(g) == (0, 0)
    print("E519 item, movement, handling, lethal hit, paralysis, stamina, red HP and toggle passed")


def unavailable(g):
    gouhou.setup(g)
    menu.set_udeki(g)
    assert any("E519 disabled" in msg for _, msg in g.logs)
    assert food(g, 0) == rate(g, (2, 1)) == 1
    assert damage(g) == (0, 0)


def verify_status(g):
    """The current hit is settled before the ailment, then test the next hit."""
    immunity.setup(g)
    menu.set_udeki(g)
    a = g.actor
    write(g, a + 5092, "f", 300.)
    for protected in (False, True):
        menu.set_immunity(g, protected)
        for pending, active in ((12836, 10412), (12850, 10464)):
            g.cpu.mem_write(a + 10380, bytes(380))
            g.cpu.mem_write(a + 12830, bytes(60))
            write(g, a + 5078, "hhhh", 70, 150, 70, 50)
            write(g, a + pending, "h", 10)
            assert g.run(0x2F0F04, a, 90, g.alloc(4)) == 0
            assert g.half(a + 5078) == 1
            assert g.half(a + active) == (0 if protected else 10)
            assert damage(g) == ((1, 1) if protected else (0, 0))
    print("E519 and E491: first hit, paralysis/blast application and second hit passed")


def verify_peers(g, peer):
    for client in (g, peer):
        gouhou.setup(client)
    for left, right in ((True, False), (False, True), (True, True), (False, False)):
        for client, on in ((g, left), (peer, right)):
            menu.set_udeki(client, on)
            assert rate(client, (2, 2)) == (1.15 if on else 1.)
            assert food(client, 0) == (1.7 if on else 1.)
            assert damage(client) == ((1, 1) if on else (0, 0))
            assert rate(client, (2, 2), actor=client.remote) == 1.
            assert food(client, 0, client.remote) == 1.
    print("E519 independent local settings and remote exclusion passed")
