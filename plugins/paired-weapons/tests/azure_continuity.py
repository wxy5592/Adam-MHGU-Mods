"""Compare the 07 five-layer draw to PC tracks and live Vita particle samples.

No 05 plugin is loaded here. The packaged Great Sword NRO supplies the shared
Frontier model renderer, as it does when the 07 bundle runs without skills.
"""
import argparse
import math
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from azure_pc import load_layers
from verify_menu import MANAGER, PLUGIN, start
from verify_native_fx import model_renderer
from verify_style import character_save, SAVE as STYLE, select_character

NX = (PLUGIN.parents[4] / "Adam-2-武器纹章/romfs/nativeNX")


def engine(args, step):
    args.plugin = PLUGIN
    g = start(args, {STYLE: character_save({0: 10})})
    ex = g.load(PLUGIN.parents[4] / "Adam-1-边境武器配套/romfs/nativeNX/plugins/great_sword_extreme.nro", 0x9800000)
    for fn in ("forge_onLoad", "forge_onInit"):
        if fn in ex:
            g.run(ex[fn], MANAGER)
    select_character(g, 0)
    assert {0xA956D8, 0xC90380, 0xA9958C, 0xA9A280} <= set(g.hooks)
    load, camera, draw = model_renderer(g, NX, depth_scene=True)
    clock, point = g.alloc(128), g.alloc(16)
    g.put(0x2126764, clock)
    # 0x32A45C reads the reciprocal scene interval in 60 Hz units.
    g.put(clock + 56, 0x3f800000 if step == 1 else 0x3f000000)
    g.cpu.mem_write(camera + 48, struct.pack("<4f", 100., 120., 1050., 1.))
    return g, load, draw, point


def create(g, load, i, source):
    raw = (NX / f"effect/frontier_azure/e{i}.efl").read_bytes()
    model = 48 + (struct.unpack_from("<I", raw, 52)[0] >> 8)
    path = raw[model+80:model+116].split(b"\0")[0]
    assert path == rf"effect\frontier_azure\m{source.mesh}".encode()
    assert bool(struct.unpack_from("<H", raw, model+308)[0]) == any(source.uv_speed)
    unit, child = g.alloc(416), g.alloc(528)
    g.run(0x9B8DF8, child)
    g.put(child + 244, load(raw))
    assert g.run(0x9BDA64, child) == 1
    gen = g.get(child + 496)
    g.put(child + 280, g.get(child + 280) | 0x01000000)
    for off in (28, 248, 256):
        g.put(child + off, 0x3f800000)
    g.put(unit + 336, child)
    # Independent cursors would mirror adjacent meshes on different ticks.
    g.put(gen + 76, 5 + i*25)
    return unit, child, gen


def compare(packet, layer, age, position, mirrors, trace):
    src = layer.sample(age)
    rgba, uv = src.rgba, src.uv
    sx, sy, sz = src.scale
    if trace is not None and not age % 2:
        native = trace[age][layer.mesh]
        assert native["alive"]
        assert abs(native["scale"][1] - sy) < 1e-5, (layer.selector, layer.mesh, age, native["scale"], sy)
        rgba, uv = native["rgba"], native["uv"][:2]
        assert max(abs(a-b) for a, b in zip(rgba, src.rgba)) <= 1
        assert math.dist(uv, src.uv) < 1e-5
    # The renderer applies Frontier HD's RGB gain only to additive layers.
    rgb = tuple((c*7+5)//10 for c in rgba[:3]) if packet.blend == 0 else rgba[:3]
    assert max(abs(a-b) for a, b in zip((*packet.rgb, packet.alpha), (*rgb, rgba[3]))) <= 1, (
        layer.mesh, age, packet, rgba)
    # Keep the independent PC/Vita comparison above. GU uses an A=254
    # plateau for the additive coating only. Full alpha takes a different
    # route before the material has bound the translucent render target.
    if rgba[3] == 255:
        assert packet.alpha == 254 and packet.category == 0
    if any(layer.uv_speed):
        assert math.dist(uv, packet.uv) < 1e-5, (layer.mesh, age, uv, packet.uv)
    for i in range(3):
        delta = packet.position[i] - position[i] - layer.position[i]
        assert abs(delta) <= layer.spread[i] + 0.001, (layer.mesh, age, packet.position, position)
    # The meshes extend along local Y, rotated onto weapon +Z. The long
    # and extra-long SnS routes share meshes and differ only on this axis.
    assert math.dist(packet.basis_y, (0, 0, sy)) < 0.001, (
        layer.selector, layer.mesh, age, packet.basis_y, sy)
    assert abs(math.hypot(*packet.normal) - sz) < 0.001
    if layer.mesh == 363:
        assert abs(math.hypot(*packet.basis_x) - sx) <= layer.scale_range[0] + 0.001
        return
    angle = src.rotation[2]
    c, s = math.cos(angle), math.sin(angle)
    assert math.dist((sz*s, -sz*c, 0), packet.normal) < 0.001, (age, packet, src)
    mirror = 1 if packet.basis_x[0]*c + packet.basis_x[1]*s >= 0 else -1
    assert math.dist((mirror*sx*c, mirror*sx*s, 0), packet.basis_x) < 0.001
    mirrors.setdefault(age, []).append(mirror)


def replay(args):
    layers = load_layers(args.effect)
    traces = {}
    if args.vita:
        from azure_emitter_frontier import machine, replay as native, tables_for
        m, tables = machine(args.vita), tables_for(args.effect)
        for layer in layers[::5]:
            traces[layer.selector] = native(m, tables, layer.selector)
    for step in (1, 2):
        check_clock(args, layers, traces, step)


def check_clock(args, layers, traces, step):
    g, load, draw, point = engine(args, step)
    signs = set()
    for first in range(0, 70, 5):
        group = layers[first:first+5]
        trace = traces.get(group[0].selector)
        runtime = [create(g, load, first+i, src) for i, src in enumerate(group)]
        # Test both render-list traversal orders, including the 42/84/126 seams.
        order = range(4, -1, -1) if first // 5 % 2 else range(5)
        for tick in range(0, 129, step):
            position = (100. + (35. if 35 <= tick < 62 else 0.), 120., 50.)
            g.cpu.mem_write(point, struct.pack("<4f", *position, 0.))
            mirrors = {}
            for slot in order:
                layer = group[slot]
                unit, child, gen = runtime[slot]
                g.run(0x32A45C, unit, point, 0)
                g.run(0x9B90F8, child)
                packets = draw(gen)
                # The first draw is age zero. The next burst begins while
                # the old one is still attached. Zero-alpha draws are omitted.
                ages = [tick - birth for birth in range(0, tick+1, 42)
                        if tick - birth < layer.life and layer.sample(tick-birth).rgba[3]]
                assert len(packets) == len(ages), (first, tick, slot, packets, ages)
                for age, packet in zip(ages, packets):
                    compare(packet, layer, age, position, mirrors, trace)
                if slot >= 2 and tick >= 16:
                    assert all(p.alpha < 255 and p.category == 0 for p in packets)
                    assert sum(p.alpha for p in packets) >= 254
                    if step == 2:
                        # The weaker of the two handoffs occurs at ages 52/10
                        # and 54/12. GU truncates 254 * 12/16 to 190.
                        assert max(p.alpha for p in packets) >= 190
            for age, bits in mirrors.items():
                assert len(set(bits)) == 1, (first, tick, age, bits)
                signs.update(bits)
    assert signs == {-1, 1}
    print(f"Azure SDK + 07 + GS at {60//step} Hz: 14 routes, axial length, source tracks, shared mirror, joint and overlap passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("effect", type=Path)
    parser.add_argument("--vita", type=Path)
    replay(parser.parse_args())
