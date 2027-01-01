"""E530. GU 1.4 collision, movement, panel and peer particle routing."""
import math
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_hiden import api, start
from verify_style import api_for, MANAGER
from lion import tick, write
import garou
import menu
import peer_fx

ROOT = Path(__file__).resolve().parents[2] / "magnet-spike"
ELIGIBLE = {11, 12, 38, 39, 51, 53, 58, 61, 62, 66, 67, 68, 71, 72,
            106, 107, 108, 116, 117, 135, 136, 138, 146, 158}


def setup(sdk, reverse=False):
    g = garou.setup(start(sdk, reverse=reverse))
    menu.set_lion(g, False)
    exports = g.load(ROOT / "magnet_spike.nro", 0xA400000)
    for name in ("forge_onLoad", "forge_onInit"):
        g.run(exports[name], MANAGER)
    service = api_for(g, b"adam::MagnetStarV1", b"MGS1")
    g.boosts, g.fx = [], []
    g.stub(g.get(service), lambda actor, *_: g.boosts.append(actor))
    g.stub(g.get(service + 4), lambda actor, cue, *_: g.fx.append((actor, cue)))
    registry = api_for(g, b"mhgu::WeaponRegistryV9", b"WPN9")
    g.stub(g.get(registry + 4), lambda *_: 0x10010)
    write(g, g.eq + 1236, "B", 0)
    return g


def attack(g, raw=115):
    write(g, g.eq + 830, "h", raw)
    g.run(0xE3FF8, g.eq + 4, g.actor)
    return g.half(g.eq + 830)


def verify(sdk):
    g = setup(sdk)
    a, manager = g.actor, g.collision
    _, change, rank = api(g)
    assert change(16, 4) and rank(16) == 4
    tick(g)
    for actor, drawn, group, slot, wanted in [
        (a, 0, 2, 1, 1.1), (a, 1, 2, 30, 1.2), (a, 1, 16, 0x8028, 1.2),
        (a, 1, 16, 0x806a, 1.), (a, 0, 2, 3, 1.), (g.remote, 1, 2, 30, 1.),
    ]:
        write(g, actor + 9478, "H2xH", group, slot)
        write(g, actor + 10057, "B", drawn)
        value = g.run(g.symbols["skills_rate_factor"], actor)
        got = struct.unpack("<f", struct.pack("<I", value))[0]
        assert math.isclose(got, wanted, rel_tol=1.e-6), (drawn, group, slot, got)

    # GU monster hit list and hunter body capsule, same layout as E529.
    body = g.alloc(184)
    g.put(a + 12896, 0)
    write(g, manager + 28, "B3x7f", 2, 10, 0, 0, 0, 0, 30, 0)
    g.put(manager + 8224, body)
    write(g, body + 5, "BxBB", 1, 7, 1)
    write(g, body + 16, "B", 1)
    write(g, body + 52, "H2xHB", 77, 20, 1)
    write(g, body + 96, "f", 40)
    resource, vt, fn, group, rows = (g.alloc(n) for n in (8, 80, 4, 16, 4))
    g.put(body + 132, resource)
    g.put(resource, vt)
    g.put(vt + 68, fn)
    g.stub(fn, lambda *_: group)
    g.put(group + 4, 1)
    g.put(group + 8, rows)
    g.put(rows, 1)
    g.put(manager + 10288, 1)

    def evade(state, drawn=True, x=0, group=16):
        write(g, a + 10057, "B", drawn)
        write(g, a + 9478, "H2xH", group, 0x8000 + state)
        write(g, manager + 8240, "B3x7f", 1, 10, x, 0, 0, 0, 0, 0)
        for left in (4., 2., 0.):
            write(g, a + 11072, "f", left)
            tick(g)

    assert change(16, 3)
    evade(116)
    assert attack(g) == 126
    assert change(16, 4)
    evade(116, False)
    evade(116, x=200)
    evade(116, group=1)
    assert not g.fx and attack(g) == 138
    for state in range(165):
        g.fx.clear()
        evade(state)
        assert g.fx == ([(a, 40), (a, 41)] if state in ELIGIBLE else []), (state, g.fx)
        if state in ELIGIBLE:
            assert attack(g) == 141 and attack(g, 333) == 410
            write(g, a + 5078, "h", 0)
            tick(g)
            write(g, a + 5078, "h", 100)
        assert attack(g) == 138
    print("E530 movement, guard and evade exclusions, all 165 w13 states and truncation passed")

    assert change(16, 4) and rank(16) == 4
    take = peer_fx.capture(g)
    evade(158)
    assert g.boosts[-1] == a and attack(g) == 141
    g.fx.clear()
    tick(g, 29)
    assert not g.fx
    tick(g, 1)
    assert g.fx == [(a, 42)] and not take.pending
    tick(g, 28)
    tick(g, 2)
    assert g.fx == [(a, 42)] * 2
    dest = setup(sdk, True)
    ptr = dest.alloc(24)
    msg = take(1)
    for _ in range(2):
        dest.cpu.mem_write(ptr, msg)
        dest.run(0x203C68, 0, ptr, 1)
    assert dest.fx == [(dest.remote, 42)] and not dest.boosts, dest.fx
    assert attack(dest) == 115
    evade(107)
    for _ in range(14):
        tick(g, 120)
    tick(g, 119)
    assert attack(g) == 141
    tick(g, 1)
    assert g.boosts[-1] == 0 and attack(g) == 138
    evade(116)
    assert attack(g) == 141
    assert change(16, 0) and attack(g) == 115 and g.boosts[-1] == 0
    from verify_levels import select
    assert change(16, 4)
    select(g, "巧击", "开")
    g.fx.clear()
    evade(116)
    assert g.fx == [(a, 40)], g.fx
    print("E530 with E502: local cue 41 suppressed")
    print("E530 refill, 30/60 Hz, refresh, 900 ticks, disabled and peer-only 42 passed")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
