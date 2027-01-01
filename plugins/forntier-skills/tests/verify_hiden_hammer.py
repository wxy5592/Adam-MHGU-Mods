"""T133. Vita windows, GU native hammer styles, panel and F51D isolation."""
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).parent))
from verify_hiden_great import Machine, MEM, api, particles, setup as base_setup
from lion import tick, write
import garou
import peer_fx
import reflect_fx


def source(elf):
    m = Machine(elf, True)
    actor = MEM + 0x10000
    m.c.mem_write(actor + 3, b"\x02")
    m.trap(0x8114690C, lambda _, key, *_args: int(key == skill))
    m.trap(0x8182C996, lambda *_: rank)
    m.trap(0x8182E032, lambda *_: style)
    for skill, step in [(0, 30), (302, 24), (303, 27), (304, 36), (-1, 20)]:
        if skill == -1:
            m.trap(0x8183E754, lambda *_: 20)
        assert m.call(0x8183E754, actor) == step
        for style, cap in [(2, 3), (3, 4)]:
            for rank, state in [(3, 7), (4, 7), (4, 42), (4, 43)]:
                m.c.mem_write(actor + 20, bytes([state, 1]))
                for t in range(1, 5 * step + 1):
                    m.put(actor + 2852, t)
                    ok = rank == 4 and 2 <= t // step <= cap and state != 42
                    expected = ok and (state == 43 or t % step <= 6)
                    assert m.call(0x811E1008, actor) == expected, (style, state, step, t)
    for table, values in [(0x82C86A48, (0, 0, -3, -6, -9, 0)),
                          (0x82C86A54, (8, 3, 10, 10, 10, 5))]:
        assert struct.unpack("<6h", m.c.mem_read(table, 12)) == values
    print("Vita 811E1008: rank, style caps, states 42/43, Focus, 20-tick sweep and FX clocks passed")


def setup(sdk, reverse=False):
    g = base_setup(sdk, reverse)
    for eq in (g.eq, g.lion_remote_eq):
        write(g, eq + 1236, "B", 2)
    a = g.actor
    g.style = 0
    g.adept = 0
    g.interval = 40
    for offset, fn in [(360, lambda *_: g.style), (1228, lambda *_: g.adept)]:
        target = g.alloc(4)
        g.put(g.get(a) + offset, target)
        g.stub(target, fn)
    g.stub(0x282850, lambda *_: g.interval)
    write(g, a + 10057, "B", 1)
    return g


def attack(g, remote=False):
    eq, actor = (g.lion_remote_eq, g.remote) if remote else (g.eq, g.actor)
    write(g, eq + 830, "h", 103)
    g.run(0xE3FF8, eq + 4, actor)
    return g.half(eq + 830)


def action(g, slot, timer, group=16):
    write(g, g.actor + 9478, "H2xH", group, slot)
    write(g, g.actor + 11124, "f", timer)
    tick(g)


def native(g):
    change = api(g)[1]
    for level, raw in [(0, 103), (1, 82), (2, 103), (3, 113), (4, 159)]:
        assert change(2, level)
        action(g, 7, 118)
        action(g, 16, 120)
        assert attack(g) == raw, (level, attack(g))
        assert attack(g, True) == 103
    # Exercise 1174DE4 with the retail six style tables and both columns.
    tested = set()
    for g.style, g.adept, flags in ([(i, 0, 0) for i in range(6)]
                                    + [(3, 1, 0), (5, 0, 8), (5, 0, 16)]):
        for remap in [0, 2]:
            g.put(g.actor + 13096, flags | remap)
            step = g.run(0x1175564, g.actor)
            assert step == (40 if g.style in (1, 5) or g.adept else 60), step
            for moving in [0, 1]:
                release = g.run(0x1174DE4, g.actor, 1 if g.style == 5 else 2, moving)
                tested.add(release)
                action(g, 17 if moving else 7, step * 2 - 1)
                action(g, release, step * 2)
                assert attack(g) == 159, (g.style, flags, release, step, attack(g))
    g.style = 0
    g.put(g.actor + 13096, 0)
    for skill, step in [(152, 48), (153, 72), (0, 60)]:
        if skill:
            garou.skill(g, skill, True)
        assert g.run(0x1175564, g.actor) == step
        for n in range(1, 5):
            for offset in [-1, 0, 12, 13]:
                t = n * step + offset
                action(g, 7, t - 2)
                assert attack(g) == 123
                action(g, 16, t)
                expected = 159 if n in (2, 3) and offset in (0, 12) else 123
                assert attack(g) == expected, (n, step, t)
        if skill:
            garou.skill(g, skill, False)
    for group, slot in [(1, 128), (1, 384), (4, 22), (4, 64), (16, 70), (16, 84)]:
        action(g, slot, 118, group)
        action(g, 16, 120)
        assert attack(g) == 159
    for finisher in (19, 20, 21):
        action(g, 17, 118)
        action(g, 18, 120)
        action(g, finisher, 0)
        assert attack(g) == 159
        action(g, 6, 120)
        assert attack(g) == 123
    action(g, 7, 120)
    action(g, 16, 120, 32)
    action(g, 16, 120)
    assert attack(g) == 123
    action(g, 7, 118)
    action(g, 16, 120)
    write(g, g.actor + 4180, "B", 8)
    tick(g)
    assert attack(g) == 123
    assert change(2, 0) and attack(g) == 103
    print("GU native styles, stage caps, two truncations, stale timers and finisher isolation passed", sorted(tested))


def snapshot(g):
    # Simulate only the resident controller's actor-specific HMS1 query.
    dti, name, api_ptr, query = (g.alloc(n) for n in (40, 40, 4, 4))
    g.cpu.mem_write(name, b"frontier::HammerSnapshotV1\0")
    g.cpu.mem_write(dti + 32, b"HMS1")
    g.put(dti + 36, api_ptr)
    g.put(api_ptr, query)
    g.hammer_view = 0
    g.stub(query, lambda actor, *_: g.hammer_view if actor == g.actor else 0)
    g.run(0x7AEDCC, dti, name, 0, 0, 0, 0, 0)


def travel(g):
    import thunder
    from verify_style import api_for
    snapshot(g)
    thunder.watch(g)
    query = g.get(api_for(g, b"adam::HammerTravelV1", b"HMT1"))
    g.hammer_view = 5 | 512
    action(g, 4 | 0x8000, 0)
    assert g.run(query, g.actor) == 0
    thunder.activate(g)
    for slot in (4, 49):
        action(g, slot | 0x8000, 0)
        g.hammer_view = slot + 1
        assert g.run(query, g.actor) == 0
        g.hammer_view |= 512
        assert g.run(query, g.actor) == 0x3F000000  # Common drawn-movement bonus 0.5.
        assert g.run(query, g.remote) == 0
    action(g, 12 | 0x8000, 0)
    assert g.run(query, g.actor) == 0
    print("PASS w02 HMT1: E494, standing, moving, stale action and peer")


def extreme(g):
    change = api(g)[1]
    snapshot(g)

    def visit(slot, instant=False, source=None):
        src = {144: 43, 131: 31}.get(slot, slot) if source is None else source
        g.hammer_view = (src + 1) | (int(instant) << 8)
        action(g, slot | 0x8000, 120)

    for level, base in ((3, 113), (4, 123)):
        assert change(2, level)
        for charge, release in ((4, 20), (12, 46), (49, 54), (42, 144)):
            visit(charge)
            assert attack(g) == base
            visit(release, True)
            assert attack(g) == (159 if level == 4 else base)
            assert attack(g, True) == 103
            tick(g)
            assert attack(g) == (159 if level == 4 else base)
            visit(1)
            assert attack(g) == base
    visit(4)
    visit(20, True)
    for slot in (21, 22, 131):
        visit(slot, True)
        assert attack(g) == 159
    write(g, g.actor + 4180, "B", 8)
    tick(g)
    assert attack(g) == 123
    visit(49)
    visit(54, True, source=53)
    assert attack(g) == 123
    visit(4)
    visit(20, False)
    assert attack(g) == 123
    visit(4)
    visit(20, True)
    assert change(2, 0) and attack(g) == 103
    assert change(2, 4)
    tick(g)
    assert attack(g) == 123
    print("PASS w02 HMS1: release, follow-ups, alias, stale slot, area, toggle and owner")


def assets():
    folder = reflect_fx.NX / "effect/frontier_hiden"
    for index, (mesh, delay, length) in enumerate(
        [(74, 0, 8), (81, 0, 3), (38, 3, 10), (38, 6, 10), (38, 9, 10), (59, 0, 5)], 6
    ):
        data = (folder / f"e{index}.efl").read_bytes()
        model, life, _, joint = struct.unpack_from("<4I", data, 52)
        assert struct.unpack_from("<f", data, 12)[0] == 30.
        assert struct.unpack_from("<I", data, 48 + joint + 100)[0] == delay
        assert struct.unpack_from("<I", data, 52 + (life >> 8))[0] == length
        offset = 128 + (model >> 8)
        assert data[offset:].split(b"\0")[0] == fr"effect\frontier_hiden\m{mesh}".encode()
        assert (folder / f"m{mesh}.mod").read_bytes()[:4] == b"MOD\0"
        assert (folder / f"m{mesh}.mrl").read_bytes()[:4] == b"MRL\0"
    for atlas in (3, 5):
        assert (folder / f"t{atlas}.tex").read_bytes()[:4] == b"TEX\0"
    print("PC legacy models, material, texture, delay and duration in GU overlay passed")


def visuals(sdk):
    g, dest = setup(sdk), setup(sdk, True)
    assert api(g)[1](2, 4)
    units, remote = particles(g, g.actor), particles(dest, dest.remote)
    for client, actor in [(g, g.actor), (dest, dest.remote)]:
        matrix = client.run(0xC1628, actor, 0)
        write(client, matrix, "16f", 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 20, 30, 40, 1)
    take = peer_fx.capture(g)
    action(g, 7, 120)
    assert not units
    action(g, 16, 120)
    tick(g)
    assert [g.get(u + 68) for u in units] == list(range(6, 12))
    assert all(struct.unpack("<3f", g.cpu.mem_read(u + 304, 12)) == (20., 60., 40.) for u in units)
    pkt = take(1)
    ptr = dest.alloc(24)
    for _ in range(2):
        dest.cpu.mem_write(ptr, pkt)
        dest.run(0x203C68, 0, ptr, 1)
    assert [dest.get(u + 68) for u in remote] == list(range(6, 12))
    assert attack(dest) == 103
    print("Legacy 13:35, GU joint zero, world +30, six layers and F51D duplicate suppression passed")


if __name__ == "__main__":
    sdk, vita = map(Path, sys.argv[1:])
    source(vita)
    assets()
    native(setup(sdk))
    extreme(setup(sdk))
    travel(setup(sdk))
    visuals(sdk)
