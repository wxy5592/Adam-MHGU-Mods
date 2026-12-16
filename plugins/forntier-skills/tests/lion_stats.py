"""Run GU 1.4's hunter stats, action snapshots and native 0x1040 packet in ARM."""
import struct

from unicorn import arm_const as arm

import menu

sites = {0xE3FF8}

# Base 240 / -10, fire 37, poison 22. Use explicit values to check truncation.
EXPECTED = [
    (240, -10, 37, 22),
    (310,   0, 38, 23),
    (340,  15, 40, 24),
    (420,  30, 44, 26),
]


def _base(g, eq, attack=240, affinity=-10, first=37, second=22):
    g.cpu.mem_write(eq + 336, struct.pack("<7h", attack, affinity, 0, 1, 6, first, second))


def prepare(g):
    """Build a normal local and a separate received cEquip; leave GU calculations intact."""
    if hasattr(g, "lion_remote_eq"):
        return
    g.lion_remote_eq = g.alloc(1500)
    g.put(g.remote + 5060, g.lion_remote_eq)
    g.put(g.get(0x1885B58) + 32, g.remote)  # real 27724C slot 1
    for actor, eq in ((g.actor, g.eq), (g.remote, g.lion_remote_eq)):
        _base(g, eq)
        g.put(actor + 13104, 0x3F800000)  # 116816C, neutral great sword multiplier
        g.cpu.mem_write(actor + 5078, struct.pack("<hh", 100, 100))
    # The attack packet carries amounts. Equipment sync has already supplied
    # the receiving hunter's fire / poison types before the first action.
    g.run(0xE1FE4, g.lion_remote_eq + 4, g.remote, 0, 0, 0)


def _panel(g, eq):
    raw, affinity, first, second, element, status = struct.unpack("<6h", g.cpu.mem_read(eq + 830, 12))
    assert (first, second) == (1, 6)
    return raw, affinity, element, status


def _snapshot(g, actor):
    eq = g.get(actor + 5060)
    actual = struct.unpack("<4h", g.cpu.mem_read(eq + 800, 8))
    assert g.run(0x27C708, actor, 0) == actual[0]
    assert g.run(0x2AD190, actor, 0) == actual[1] & 0xFFFFFFFF
    # Real weapon attribute selection. Supply a known success and a known
    # failure from GU's 3x10 status table instead of changing the RNG.
    table = bytes(g.cpu.mem_read(0x1629CD0, 30))
    hit = g.alloc(16)
    for slot, proc, flags, amount in ((0, 0, 16, actual[2]), (1, 1, 2, actual[3]), (1, 0, 0, 0)):
        g.run(0x2ACFB8, actor, hit, hit + 8, slot, 1, *divmod(table.index(proc), 10))
        if slot == 1 and getattr(g, "forced_status", False) and actor == g.actor:
            flags, amount = 2, actual[3]
        assert (g.get(hit), g.half(hit + 8)) == (flags, amount)
    return actual


def _refresh(g):
    g.run(g.symbols["lion_refresh"], g.actor)
    result = _snapshot(g, g.actor)
    assert _panel(g, g.eq) == result
    return result


def verify(g, set_level):
    prepare(g)
    saved = bytes(g.cpu.mem_read(g.eq + 336, 14))
    for stage in (0, 1, 2, 3, 2, 1, 0):
        set_level(g, stage)
        for _ in range(2):
            assert _refresh(g) == EXPECTED[stage]
            assert bytes(g.cpu.mem_read(g.eq + 336, 14)) == saved
        if stage:
            assert all(g.get(g.eq + i) == 1 for i in (948, 952, 964, 968))

    # Truncation after the Vita single-precision product, including its
    # rounding just below 63 and 105 for nominal factor 1.05.
    _base(g, g.eq, first=60, second=100)
    set_level(g, 1)
    assert _refresh(g) == (310, 0, 62, 104)
    _base(g, g.eq)
    set_level(g, 3)
    # The local character's buffs cannot enter the remote actor's calculation.
    other = g.lion_remote_eq
    for actor in (g.remote, 0):
        g.run(0xE1FE4, other + 4, actor, 0, 0, 0)
        assert _panel(g, other) == EXPECTED[0]
    # paired-weapons recomputes the offhand on a temporary cEquip in this order.
    copy = g.alloc(1500)
    g.cpu.mem_write(copy, bytes(g.cpu.mem_read(g.eq, 1500)))
    _base(g, copy, 180, -40, 30, 40)
    for _ in range(2):
        g.run(0xE23C8, copy + 4, g.actor, 0, 0)
        g.run(0xE2DB4, copy + 4, g.actor, 0)
        assert g.run(0xE3FF8, copy + 4, g.actor) == (-40 & 0xFFFFFFFF)
        assert _panel(g, copy) == (360, 0, 36, 48)
    # Real Attack Up L / Critical Eye +2 / Element Atk Up / Status Atk +2.
    skills = g.alloc(1032)
    g.put(g.eq + 396, skills)
    for skill in (29, 141, 76, 78):
        word = skills + 988 + 4 * (skill // 32)
        g.put(word, g.get(word) | (1 << (skill % 32)))
    assert _refresh(g) == (440, 50, 48, 32)
    g.put(g.eq + 396, 0)
    _base(g, g.eq, 1550, 90, 121, 128)
    assert _refresh(g) == (1600, 100, 127, 128)
    _base(g, g.eq)
    assert _refresh(g) == EXPECTED[3]
    menu.set_lion(g, False)
    assert _snapshot(g, g.actor) == _panel(g, g.eq) == EXPECTED[0]
    menu.set_lion(g)
    assert _refresh(g) == EXPECTED[0]
    print("GU stats, both attack channels, repeated refresh, offhand, caps and disable passed")
    _ammunition(g, set_level)


def _ammunition(g, set_level):
    """Run GU projectile calculations. Observe +80 at the saved 176AD0 entry."""
    actor, eq = g.actor, g.eq
    projectile, setup = g.alloc(5900), g.alloc(128)
    hit = projectile + 5032
    manager, target, point = g.collision, g.enemy, g.alloc(16)
    saved = {p: bytes(g.cpu.mem_read(p, n)) for p, n in (
        (actor + 12, 4), (actor + 9478, 6), (actor + 11128, 4), (eq + 1236, 4),
        (eq + 856, 2), (0x1853F30, 16))}

    def write(p, fmt, *values):
        g.cpu.mem_write(p, struct.pack("<" + fmt, *values))

    g.put(actor + 12, 1)
    g.put(projectile + 4972, setup)
    g.put(projectile + 5540, 0x3F800000)
    g.put(projectile + 5544, 0x3F800000)
    # GU E19B8's static default ammo entry, normally initialized by cxa_guard.
    g.run(0xE105C, 0x1853F30)
    g.put(0x1853F3C, 1)
    seen = []

    def accept(m, contact, enemy, position):
        assert (m, contact, enemy, position) == (manager, hit, target, point)
        seen.append((g.half(hit + 56), g.get(hit + 72), g.half(hit + 80)))
        g.put(hit + 176, target)
        write(hit + 180, "B", 1)
        return 2

    def check(before, boosted, points=None):
        assert g.half(hit + 80) == before
        raw, flags = g.half(hit + 56), g.get(hit + 72)
        write(hit + 180, "B", 0)
        g.put(g.gauge, 0)
        assert g.run(0x176AD0, manager, hit, target, point, 0, 0, 0, 0) == 2
        assert seen.pop() == (raw, flags, boosted), (raw, flags, before, boosted)
        assert g.half(hit + 80) == before  # a second target must see the same base
        if points is not None:
            assert g.get(g.gauge) == points, (points, g.get(g.gauge))

    def shot(family, index, flags, raw=10, amount=37):
        g.cpu.mem_write(hit, bytes(184))
        g.put(hit + 12, projectile)
        write(hit + 16, "B", 2)
        write(hit + 56, "HB", raw, 1)
        g.put(hit + 72, flags)
        write(hit + 80, "H", amount)
        write(hit + 109, "B", 1)
        g.put(hit + 112, actor)
        write(setup + 4, "III", family, index, actor)
        assert g.run(0x4A1B6C, projectile) == actor

    resume = g.trampolines[0x176AD0]
    assert resume not in g.traps
    g.stub(resume, accept)
    try:
        for weapon, gain in ((4, 4), (6, 3)):
            write(eq + 1236, "B", weapon)
            set_level(g, 3)
            for index, flags in ((15, 16), (50, 16), (22, 2), (24, 4), (26, 1),
                                 (38, 0x20000), (44, 0x20000), (71, 2)):
                shot(42, index, flags)
                g.put(actor + 11128, index)
                g.run(0x4718CC if index == 71 else 0x470E70, projectile)
                if index in (15, 50):
                    check(35, 42, 1500)
                    check(35, 42, 1500)
                else:
                    check(37, 44, 1500)
            for index in (13, 14):
                shot(42, index, 16, 200)
                check(37, 37, 1000 * gain if index == 14 else 1500)
            shot(42, 14, 16, 6)
            check(37, 37, 1500)  # the floor follows the ×5, as in 8114AFBE
            for index in (26, 27):
                shot(42, index, 1, raw=0, amount=25)
                g.run(0x470E70, projectile)
                assert g.half(hit + 56) == 0
                check(25, 30, 1500)
            shot(42, 26, 1, raw=0, amount=0)
            check(0, 0, 0)
            shot(42, 0, 0, raw=0)
            check(37, 37, 0)
            shot(42, 28, 0x800000)
            check(37, 37)
            shot(42, 15, 16, amount=380)
            check(380, 400)
            g.put(setup + 12, g.remote)
            check(380, 380)
            g.put(hit + 112, g.remote)
            check(380, 380, 0)

        write(eq + 1236, "B", 10)
        set_level(g, 3)
        g.run(g.symbols["lion_refresh"], actor)
        assert g.half(eq + 804) == 44
        g.put(setup + 16, 0x202)
        g.put(setup + 32, 1 << 16)
        for bottle, flags, before, after in (
                (12, 16, 44, 44), (5, 2, 19, 22), (6, 4, 16, 19), (7, 1, 16, 19),
                (8, 0x800000, 16, 16), (9, 0x20000, 16, 19), (10, 0x2000, 13, 13)):
            shot(52, 0, 0)
            g.put(setup + 28, bottle)
            g.run(0x4792FC, projectile)  # Calls 11B7AF4 and 2ACFB8.
            assert g.get(hit + 72) == flags
            check(before, after)
        shot(53, 0, 2)
        g.put(setup + 44, 5)
        check(37, 44)
        write(hit + 16, "B", 0)
        g.put(hit + 12, actor)
        g.put(actor + 11128, 5)
        check(37, 44)
        g.put(actor + 11128, 12)
        check(37, 37)

        write(eq + 1236, "B", 9)
        set_level(g, 3)
        write(eq + 856, "H", 9)
        for index, boosted in ((0, 44), (8, 44), (9, 37), (23, 37), (41, 44)):
            shot(48, index, 16, 36)
            check(37, boosted, 480)
        shot(48, 0, 16, amount=380)
        check(380, 456)
        # Recreate the SDK's imported type 38 launcher with GU's real
        # 168960 and 2B76CC. Exclude Wyvern Fire and the second weapon wave.
        row, shape = g.alloc(56), g.alloc(256)
        write(row, "14I", 0, 36, 2 | (50 << 16), 1, 0, 0, 16, 0, 255 << 24, 255,
              0x3F800000, 0x3F800000, 0, 0)
        g.run(0x168960, hit, 0, actor, row, shape, 0, 15, 1)
        g.put(hit + 48, 0x02000000)
        g.run(0x2B76CC, actor, hit, row, 0)
        write(hit + 80, "H", 20)
        for state in (34, 48, 59, 74, 96, 108):
            write(actor + 9478, "H2xH", 16, 0x8000 + state)
            check(20, 24 if state == 34 else 20, 480)
        write(actor + 9478, "H2xH", 16, 0x8022)
        write(hit + 56, "H", 1)
        check(20, 20, 13)
        write(hit + 56, "H", 36)
        set_level(g, 1)
        check(20, 20)  # 81E474FA truncates 1.05f * 100 before multiplication.
        set_level(g, 2)
        check(20, 22)
        set_level(g, 0)
        check(20, 20)
    finally:
        g.cpu.hook_del(g.traps.pop(resume))
        for address, data in saved.items():
            g.cpu.mem_write(address, data)
    print("GU 470E70 shots, 4792FC bow, native/imported shells and 176AD0 restoration passed")


def _transport(g):
    packets = []
    net = g.alloc(64)

    def capture(owner, _, payload, size):
        assert owner == net and size == 16
        assert g.get(g.cpu.reg_read(arm.UC_ARM_REG_SP)) == 0x1040
        packets.append(bytes(g.cpu.mem_read(payload, 24)))

    g.stub(g.originals.get(0x9FC3D8, 0x9FC3D8), capture)

    def send(peer, expected):
        g.run(0x203ADC, net, g.actor)
        assert len(packets) == 1
        data = peer.alloc(24)
        peer.cpu.mem_write(data, packets.pop())
        before = _snapshot(peer, peer.actor)
        for _ in range(2):
            peer.run(0x203C68, 0, data, 1)
            assert _snapshot(peer, peer.remote) == expected
            assert _snapshot(peer, peer.actor) == before
    return send


def verify_sync(g, peer, set_level):
    """Two independent GU instances. Only the actual transport is replaced."""
    for client in (g, peer):
        prepare(client)
        _refresh(client)
    forward, backward = _transport(g), _transport(peer)
    for a, b in ((3, 0), (0, 1), (1, 2), (3, 3), (0, 0)):
        for client, stage in ((g, a), (peer, b)):
            menu.set_lion(client, bool(stage))
            if stage:
                set_level(client, stage)
            assert _refresh(client) == EXPECTED[stage]
        forward(peer, EXPECTED[a])
        backward(g, EXPECTED[b])
    menu.set_lion(g)
    _base(g, g.eq, 1550, 90, 121, 115)
    set_level(g, 3)
    assert _refresh(g) == (1600, 100, 127, 127)
    forward(peer, (1600, 100, 127, 127))
    print("Two GU clients: native 203ADC -> 203C68, unilateral and simultaneous buffs passed")
