"""Replay E529's packaged NRO, GU PEL handle resolver and native scene submission."""
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parents[1]
NX = ROOT / "dist/Adam-2-边境技能/romfs/nativeNX"
COMBAT_NX = ROOT / "dist/Adam-1-战斗组件/romfs/nativeNX"


def particle_list(g):
    # Supply the native resource loader's parsed PEL object. GU 3268D8,
    # 3267D0 and 326C78 perform lookup, binding and release themselves.
    data = (NX / "effect/frontier_lion/particles.pel").read_bytes()
    assert struct.unpack_from("<4s3I", data) == (b"PEL\0", 15, 0, 70)
    obj, rows = g.alloc(176), g.alloc(4 * 70)
    g.put(obj + 124, 70)
    g.put(obj + 136, rows)
    pos = 16
    for index in range(70):
        length = data[pos]
        name = data[pos + 1:pos + length + 1].decode().replace("\\", "/")
        pos += length + 1
        assert name.startswith("effect/frontier_lion/") and (NX / (name + ".efl")).is_file()
        assert data[pos] == 0
        row = g.alloc(192)
        g.cpu.mem_write(row + 32, data[pos + 1:pos + 161])
        g.put(rows + index * 4, row)
        pos += 161
    assert data[pos:] == bytes(4)
    return obj


def verify(g):
    from verify_style import DRAW_MODEL, SUBMIT_MODEL
    from verify_weapon_styles import verify_effects

    emit = g.symbols["lion_emit"]
    assert DRAW_MODEL in g.hooks and SUBMIT_MODEL in g.hooks
    routes = list(struct.iter_unpack("<HH", (ROOT / "target/skills-fx/routes.bin").read_bytes()))
    assert routes == [(0, 41), (41, 15), (56, 8), (64, 6)]
    actor = g.actor
    scene = g.alloc(96)
    g.put(0x188CA48, scene)
    parent = actor + 0xFD0  # GU 6BE88, actual hunter vtable +304
    for hunter in (actor, g.remote):
        g.put(hunter + 1172, g.alloc(13 * 160))
        g.put(hunter + 1176, g.alloc(256))
        g.cpu.mem_write(g.get(hunter + 1176), bytes(range(13)) + b"\xff" * 243)

    pel = particle_list(g)
    requests, units = [], []

    def load(_, kind, path, flags):
        assert (kind, g.string(path), flags) == (0x1889FDC, r"effect\frontier_lion\particles", 1)
        requests.append(path)
        return pel

    resources, vt, loader = g.alloc(16), g.alloc(64), g.alloc(4)
    g.put(resources, vt)
    g.put(vt + 48, loader)
    g.put(0x2126A64, resources)
    g.stub(loader, load)
    g.stub(0x887648, lambda *_: 0)
    g.stub(0x887660, lambda *_: 0)
    g.stub(0x3288C4, g.alloc)
    g.stub(0x328900, lambda unit, *_: g.put(unit, 0x17529CC))
    g.stub(0xC067EC, lambda _, layer, unit, _arg: units.append(unit))
    g.run(emit, actor, 1, 1)  # no particle scene
    manager = g.alloc(128)
    g.put(0x188A0D4, manager)
    g.put(0x2126F48, g.alloc(16))
    g.put(manager + 92, 16)
    for offset, size in ((96, 64), (100, 128), (104, 64), (108, 8)):
        g.put(manager + offset, g.alloc(size))
    g.put(g.get(manager + 108) + 4, 0xFFFFFFFF)
    g.run(emit, actor, 0, 1)
    g.run(emit, actor, 4, 0)
    g.run(emit, g.remote, 3, 0)
    joints = g.get(actor + 1172)
    g.put(actor + 1172, 0)
    g.run(emit, actor, 2, 0)
    g.put(actor + 1172, joints)
    g.cpu.mem_write(scene + 77, b"\1")
    g.run(emit, actor, 2, 0)
    g.cpu.mem_write(scene + 77, b"\0")
    assert not requests and not units
    g.run(emit, actor, 1, 1)
    assert len(requests) == 1 and not units  # pending resource
    g.put(pel + 80, 1)
    for level, rise, route, joints in (
        (1, 1, 1, (-1,)), (2, 1, 1, (-1,)), (3, 1, 0, (-1,)),
        (1, 0, 3, (8,)), (2, 0, 3, (8, 12)), (3, 0, 2, (0,)),
    ):
        units.clear()
        g.run(emit, actor, level, rise)
        first, count = routes[route]
        expected = [(i, j & 0xFFFF, parent) for j in joints for i in range(first, first + count)]
        actual = [(g.get(u + 68), g.half(u + 128 + 66), g.get(u + 128 + 192)) for u in units]
        assert actual == expected, (level, rise, actual)
    assert len(requests) == 1
    print("E529 GU PEL: 70 layers, six emissions, live roots/wrists, area and pending-resource gates passed")
    verify_effects(g, NX, "lion")


def verify_sustained(g):
    """Keep the native collision clock, local event dispatch and PEL submission together."""
    import lion
    import menu
    from reflect_fx import scene_queue

    lion.prepare(g)
    g.cpu.hook_del(g.traps.pop(g.symbols["lion_emit"]))
    menu.mode(g, "默认开", "强制全关")
    actor = g.actor
    g.put(actor + 1172, g.alloc(13 * 160))
    g.put(actor + 1176, g.alloc(256))
    g.cpu.mem_write(g.get(actor + 1176), bytes(range(13)) + b"\xff" * 243)
    pel = particle_list(g)
    g.put(pel + 80, 1)
    units = []

    def load(_, kind, path, flags):
        assert g.string(path) == r"effect\frontier_lion\particles"
        return pel

    _, manager = scene_queue(g, units, load)
    g.put(0x188A0D4, manager)
    g.put(0x2126F48, g.alloc(16))

    def advance(frames, layers=(), joints=()):
        units.clear()
        lion.tick(g, frames)
        actual = [(g.get(u + 68), g.half(u + 194), g.get(u + 320)) for u in units]
        assert actual == [(i, j & 0xffff, actor + 0xfd0) for j in joints for i in layers], actual

    for stage, joints in ((1, (8,)), (2, (8, 12)), (3, (0,))):
        # Only force the pending promotion. The plugin advances its own timer.
        lion.write(g, g.gauge + 12, "B", 1)
        advance(2, range(41) if stage == 3 else range(41, 56), (-1,))
        assert lion.state(g)[2] == stage
        layers = range(56, 64) if stage == 3 else range(64, 70)
        advance(36)
        advance(2, layers, joints)
        advance(28)
        advance(2, layers, joints)
        advance(30, layers, joints)
    menu.set_lion(g, False)
    advance(30)
    print("Local E529: rise, 38/30 frame renewal, wrists, torso and shutdown with peer FX off passed")


def load_orders(sdk, gunlance):
    """Allow either content NRO to supply the shared model renderer."""
    from itertools import permutations
    import verify_skills as replay
    from verify_weapon_styles import verify_effects
    from verify_style import MANAGER, SUBMIT_MODEL, boot, hunters, select_character

    binaries = ((sdk, 0x9000000), (replay.PLUGIN, replay.BASE), (gunlance, 0x9300000))
    owners = set()
    for order in permutations(binaries):
        g = boot(replay.ELF, None, order=())
        g.inline_hooks |= replay.SITES
        g.grid_hooks |= replay.SITES
        g.symbols = dict(replay.symbols())
        replay.adam.load(g)
        replay.load_registration(g)
        g.put(0x188C76C, MANAGER)
        install, submits = g.hook, []

        def hook(ret, addr, detour, saved):
            if addr == SUBMIT_MODEL:
                submits.append(detour)
            return install(ret, addr, detour, saved)

        g.hook = hook
        for path, base in order:
            exports = g.load(path, base, {"mhgu_sdk_runtime_wait_for_host": lambda *_: 0})
            for callback in ("forge_onLoad", "forge_onInit", "forge_onUpdate"):
                if callback in exports:
                    g.run(exports[callback], MANAGER)
        assert submits == [g.hooks[SUBMIT_MODEL]], (order, submits)
        owners.add(submits[0] & 0xFFF00000)
        select_character(g, 0)
        g.actor, g.eq, g.remote = hunters(g)
        verify(g)
        verify_effects(g, COMBAT_NX, "reflect")
    assert owners == {replay.BASE, 0x9300000}, "check that the style and SDK versions match"
    print("SDK, E518/E529 and gunlance: one shared renderer in all six load orders")


if __name__ == "__main__":
    import argparse
    import sys
    sys.path.insert(0, str(ROOT / "tests"))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("gunlance", type=Path, help="matching gunlance_extreme.nro")
    args = parser.parse_args()
    load_orders(args.sdk, args.gunlance)
