"""Check E252, E516, E529 and E518 resources. With an SDK, also replay every packaged EFL."""
import argparse
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
STAGED = ROOT / "target/skills-fx"
BANKS = {
    "gap": ("gap.bin", [18, 12, 11, 16], [80, 40, 44, 50], 29, 4),
    "ammo_save": ("ammo_save.bin", [10], [60], 3, 2),
    "vampire": ("vampire.bin", [6, 6], [52, 52], 5, 3),
    "shifuku": ("shifuku.bin", [7, 33, 8, 34, 2], [76, 82, 76, 82, 30], 26, 4),
    "makunashi": ("makunashi.bin", [4, 8, 8], [40, 50, 50], 5, 2),
    "adapt": ("adapt.bin", [4], [28], 2, 1),
    "kougeki": ("kougeki.bin", [10, 6, 10, 6], [48, 42, 48, 42], 6, 5),
    "kouryu": ("kouryu.bin", [3, 9], [30, 30], 7, 3),
    "moushin": ("moushin.bin", [6, 3, 8, 4, 9, 5], [20, 30, 20, 30, 20, 30], 12, 5),
    "garou": ("garou.bin", [2], [4], 1, 1),
    "lion": ("routes.bin", [41, 15, 8, 6], [60, 40, 60, 56], 11, 6),
    "reflect": ("reflect.bin", [30, 1, 1, 1, 1, 20], [46, 12, 4, 4, 4, 44], 24, 6),
}


def word(data, offset):
    return struct.unpack_from("<I", data, offset)[0]


def name(data, offset, namespace):
    path = data[offset:data.index(b"\0", offset)].decode().replace("\\", "/")
    assert path.startswith(namespace + "/") and ".." not in path, path
    return path


def resources(tag):
    namespace = f"effect/frontier_{tag}"
    filename, counts, durations, num_models, num_textures = BANKS[tag]
    nx = STAGED / "romfs/nativeNX"
    routes = list(struct.iter_unpack("<HH", (STAGED / filename).read_bytes()))
    assert [size for _, size in routes] == counts, routes
    count = 0
    for first, size in routes:
        assert first == count and size > 0
        count += size

    directory = nx / namespace
    pel = (directory / "particles.pel").read_bytes()
    assert struct.unpack_from("<4sIII", pel) == (b"PEL\0", 15, 0, count)
    cursor = 16
    layers, models, textures = [], [], set()
    for layer in range(count):
        length = pel[cursor]
        path = name(pel, cursor + 1, namespace)
        assert len(path) == length and path == f"{namespace}/e{layer}"
        cursor += 2 + length  # length, path, empty script
        assert struct.unpack_from("<H", pel, cursor + 48)[0] == layer
        assert pel[cursor + 54] == 0 and word(pel, cursor + 72) == 1
        cursor += 160
        efl = (nx / f"{path}.efl").read_bytes()
        assert efl[:8] == b"EFL\0\x06\x03\x12\x20" and word(efl, 8) == len(efl) - 48
        fps = 30. if tag == "garou" or (tag == "reflect" and 30 <= layer < 34) else 60.
        assert struct.unpack_from("<f", efl, 12)[0] == fps
        assert struct.unpack_from("<HH", efl, 16) == (1, 1)
        model, life, _, joint = struct.unpack_from("<4I", efl, 52)
        assert model & 255 == 5 and life & 255 == 0x12
        assert 20 <= joint <= len(efl) - 48 - 112
        models.append(name(efl, 48 + (model >> 8) + 80, namespace))
        if tag == "lion":
            draw = 48 + (model >> 8) + 136
            assert efl[draw:draw + 3] == b"FZF"
            if layer in (0, 41):
                assert efl[draw + 4:draw + 8] == struct.pack("<f", .05)
            if layer >= 56:
                assert efl[draw + 4:draw + 8] == bytes(4), layer
                assert efl[draw + 3] & 0x40  # test depth without writing it
        if tag == "reflect" and 30 <= layer < 34:
            assert efl[48 + (model >> 8) + 3] == int(layer == 30)  # alpha vs additive
        frames = word(efl, 48 + (life >> 8) + 4)
        delay = word(efl, 48 + joint + 100)
        assert frames > 0
        layers.append((efl, delay, frames))
    assert pel[cursor:] == bytes(4)
    assert [max(delay + frames for _, delay, frames in layers[start:start + count])
            for start, count in routes] == durations
    if tag == "adapt":
        assert models == [f"{namespace}/m{i}" for i in (0, 156, 0, 156)]
        assert [(delay, life) for _, delay, life in layers] == [(0,24)]*2 + [(4,24)]*2
    if tag == "reflect":
        # Vita 81F4BF40 advances the mesh at the next two-frame tick.
        expected = [353, 88, 88, 59, 433, *range(98, 113, 2), 354, 354,
                    *range(98, 113), 76, 32, 33, 34,
                    353, 88, 88, *range(98, 113), 354, 354]
        assert models == [f"{namespace}/m{i}" for i in expected]
    if tag == "moushin":
        assert models[9:17] == models[21:29]
        assert models[29] == models[34] == f"{namespace}/m182"
        assert layers[29][1:] == (0, 20) and layers[34][1:] == (10, 20)
    if tag == "garou":
        assert models == [f"{namespace}/m0"] * 2
        assert all(bytes.fromhex("afdfffff") in efl for efl, _, _ in layers)
    for path in set(models):
        mod = (nx / f"{path}.mod").read_bytes()
        mrl = (nx / f"{path}.mrl").read_bytes()
        assert mod[:6] == b"MOD\0\xd4\0" and word(mod, 12) > 0
        assert mrl[:8] == b"MRL\0\x22\0\0\0"
        assert word(mrl, 8) == word(mrl, 12) == struct.unpack_from("<H", mod, 10)[0] > 0
        for i in range(word(mrl, 12)):
            entry = word(mrl, 20) + 76 * i
            assert word(mrl, entry) == 0x241F5DEB
            atlas = name(mrl, entry + 12, namespace)
            if tag == "reflect":
                mesh = int(path.rsplit("/m", 1)[1])
                ref = 196 if 98 <= mesh <= 112 else {76: 128, 433: 10}.get(mesh)
                assert atlas.endswith(f"_a{ref}") if ref else "_a" not in atlas
            textures.add(atlas)
    for path in textures:
        tex = (nx / f"{path}.tex").read_bytes()
        assert tex[:4] == b"TEX\0" and word(tex, 8) & 63 == 1 and tex[13] == 7
        assert len(tex) == 24 + word(tex, 16) > 24
        if tag == "reflect" and "_a" in path:
            base, ref = path.rsplit("_a", 1)
            original = bytearray((nx / f"{base}.tex").read_bytes())
            cutoff = int(ref)
            original[27::4] = bytes(a if a > cutoff else 0 for a in original[27::4])
            assert tex == original
    assert len(set(models)) == num_models and len(textures) == num_textures
    print(tag, counts, "layers,", num_models, "models,", num_textures, "atlases")
    return layers


def packaged(sdk, layers, tag):
    import verify_skills as replay

    nx = (replay.PLUGIN if tag == "reflect" else replay.REGISTRATION).parents[1]
    namespace = f"effect/frontier_{tag}"
    source = STAGED / "romfs/nativeNX" / namespace
    assert {p.name for p in source.iterdir()} == {p.name for p in (nx / namespace).iterdir()}
    for staged in source.iterdir():
        assert staged.read_bytes() == (nx / namespace / staged.name).read_bytes(), staged
    assert f"effect\\frontier_{tag}\\particles\0".encode() in replay.PLUGIN.read_bytes()
    for reverse in (False, True):
        g = replay.start(sdk, reverse=reverse)
        assert 0xA956D8 in g.hooks and 0xC90380 in g.hooks
        draw_layers(g, nx, layers, tag)
    print("Both SDK and frontier-skills load orders passed")


def draw_layers(g, nx, layers, tag):
    from verify_native_fx import model_renderer

    load, camera, draw = model_renderer(g, nx, depth_scene=True)
    clock, unit, point = (g.alloc(n) for n in (128, 416, 16))
    g.put(0x2126764, clock)
    g.put(clock + 56, 0x3F800000)
    g.cpu.mem_write(point, struct.pack("<4f", 100., 120., 50., 0.))
    g.cpu.mem_write(camera + 48, struct.pack("<4f", 100., 120., 1050., 1.))
    if tag == "lion" and 0xC90380 in g.hooks:
        targets, depth = g.alloc(680), g.alloc(64)
        g.put(draw.context + 480, targets)
    for index, (efl, delay, frames) in enumerate(layers):
        child = g.alloc(528)
        g.run(0x9B8DF8, child)
        g.put(child + 244, load(efl))
        assert g.run(0x9BDA64, child) == 1
        generator = g.get(child + 496)
        g.put(child + 280, g.get(child + 280) | 0x01000000)
        for offset in (28, 248, 256):
            g.put(child + offset, 0x3F800000)
        g.put(unit + 336, child)
        visible = []
        for age in range(delay + frames + 1):
            g.run(0x32A45C, unit, point, 0)
            g.run(0x9B90F8, child)
            draws = [p for p in draw(generator) if p.alpha and math.hypot(*p.basis_x) > .0001]
            if not draws:
                continue
            assert age >= delay - 1, (index, age, delay)
            visible.append(age)
            if tag == "moushin" and index in (9, 21):
                size = math.hypot(*draws[0].basis_x)
                if index == 9:
                    second_size = size
                else:
                    assert math.isclose(size / second_size, .7 / .25, rel_tol=1e-5)
            if tag == "moushin" and index in (29, 34) and 0xC90380 in g.hooks:
                # PC 3017:32/31, short definition 80. M182 starts at 0/10,
                # scrolls vertically and retains full alpha for all 20 frames.
                p, = draws
                assert p.rgb == (255, 90, 90) and p.alpha == 255, (index, age, p)
                assert math.dist(p.uv, (0., (age - delay) / 60.)) < 1e-6
                continue
            if tag == "lion" and index >= 56 and 0xC90380 in g.hooks:
                # Compare the first visible draw at the same age with and without
                # a depth target. Fallback must not push the aura behind the hunter.
                g.put(targets + 640, depth)
                with_depth = [p for p in draw(generator) if p.alpha and math.hypot(*p.basis_x) > .0001]
                g.put(targets + 640, 0)
                assert draws == with_depth and all(p.volume == 0 and p.flags & 0x18 == 0 for p in draws), index
                assert all(p.position[2] >= 49.99 for p in draws), (index, draws)
            if tag == "garou":
                assert math.isclose(math.hypot(*draws[0].basis_x), (5.25, 3.75, 2.25, .75)[age], abs_tol=1e-4)
                if 0xC90380 in g.hooks:
                    assert draws[0].position == (100., 120., 100.)
                continue
            if tag != "reflect":
                break
            if index == 30:
                assert math.dist(draws[0].uv, (0., (age + 1) / 96.)) < 1e-6
            elif 30 < index < 34:
                assert draws[0].uv == (.25, 0.)
                assert abs(math.hypot(*draws[0].basis_x) - (.5, 1., .6, .2)[age]) < 1e-5
                if 0xC90380 in g.hooks:
                    assert draws[0].position == (100., 120., 100.)
        assert visible, (index, delay, frames)
        if tag == "moushin" and index in (29, 34) and 0xC90380 in g.hooks:
            assert visible == list(range(delay, delay + frames)), (index, visible)
        if tag == "garou":
            assert visible == [0, 1, 2, 3]
        if tag == "reflect":
            if 5 <= index <= 12 or 15 <= index <= 29:
                start = 2 * (index - 5) if index <= 12 else 16 + 2 * (index - 15)
                assert visible == list(range(start, start + (1 if index == 12 else 2))), (index, visible)
            elif 37 <= index < 52:
                start = 2 * (index - 37)
                assert visible == [start, start + 1], (index, visible)
            elif 30 <= index < 34:
                assert visible == list(range(12 if index == 30 else 4))
    print(f"GU 1.4 ARM EFL loader, emission and model draw passed for {len(layers)} layers")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", nargs="?", type=Path, help="mhgu-sdk.nro for packaged ARM replay")
    parser.add_argument("--native", action="store_true", help="also draw staged layers on stock GU")
    args = parser.parse_args()
    if args.sdk:
        import verify_skills as replay
        import shuren
        shuren.motion_bank(replay.start(args.sdk))
        print("E528 native loader accepted all four packaged kick clips")
    for tag in BANKS:
        converted = resources(tag)
        if args.native:
            import verify_skills as replay
            draw_layers(replay.boot(replay.ELF, None, ()), STAGED / "romfs/nativeNX", converted, tag)
        if args.sdk:
            packaged(args.sdk, converted, tag)
