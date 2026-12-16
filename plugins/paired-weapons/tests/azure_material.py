"""Verify 3013 atlases against PC and run GU draws through standard SDK + 05 + 07.

Use the real 0x32A45C / 0x9B90F8 scene clock. Only stop at the final
C90380 model submission, after the shared Frontier model hooks have run.
"""
import argparse
import math
from pathlib import Path
import struct
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_menu import PLUGIN, start
from verify_native_fx import model_renderer

NX = (PLUGIN.parents[4] / "Adam-2-武器纹章/romfs/nativeNX")
DIR = NX / "effect/frontier_azure"


def word(data, at):
    return struct.unpack_from("<I", data, at)[0]


def member(data, index):
    assert index < word(data, 0)
    offset, length = struct.unpack_from("<II", data, 4 + index * 8)
    assert offset + length <= len(data)
    return data[offset:offset + length]


def atlases(path):
    # These two supplied PC PNGs use 8-bit indexed colour, no row filters.
    # Compare the original palette and alpha at every GU tiled TEX coordinate.
    bank = member(path.read_bytes(), 1)
    for atlas in (4, 10):
        png = member(bank, atlas)
        assert png[:8] == b"\x89PNG\r\n\x1a\n"
        chunks = {}
        cursor = 8
        while cursor < len(png):
            size, key = struct.unpack_from(">I4s", png, cursor)
            chunks[key] = chunks.get(key, b"") + png[cursor+8:cursor+8+size]
            cursor += size + 12
        assert struct.unpack(">IIBBBBB", chunks[b"IHDR"]) == (128, 128, 8, 3, 0, 0, 0)
        palette = list(struct.iter_unpack("BBB", chunks[b"PLTE"]))
        alpha = chunks[b"tRNS"].ljust(256, b"\xff")
        pixels = zlib.decompress(chunks[b"IDAT"])
        assert len(pixels) == 129 * 128 and not any(pixels[::129])
        tex = (DIR / f"t{atlas}.tex").read_bytes()
        assert tex[:4] == b"TEX\0" and len(tex) == 24 + 128*128*4 and tex[13] == 7
        for y in range(128):
            row = 24 + y//8*512 + y%8//2*64 + y%2*16
            for x in range(128):
                offset = row + x//16*8192 + x%16//8*256 + x%8//4*32 + x%4*4
                i = pixels[129*y + x+1]
                assert tex[offset:offset+4] == bytes((*palette[i], alpha[i])), (atlas, x, y)
    print("Azure PC t4/t10: all 32,768 wrapped colour and alpha texels match")


def resources():
    seen = set()
    layers = []
    for i in range(70):
        slot = i % 5
        data = (DIR / f"e{i}.efl").read_bytes()
        model = 48 + (word(data, 52) >> 8)
        mesh = data[model+80:model+116].split(b"\0")[0].decode().replace("\\", "/")
        assert mesh.startswith("effect/frontier_azure/m")
        seen.add(mesh)
        mat = (NX / (mesh + ".mrl")).read_bytes()
        entry = word(mat, 20) + 12
        texture = mat[entry:entry+64].split(b"\0")[0].decode().replace("\\", "/")
        assert texture == "effect/frontier_azure/" + ("t4" if slot < 3 else "t10")
        material = word(mat, 24)
        stream = word(mat, material + 52)
        commands = range(stream, stream + 12*(word(mat, material + 24) & 4095), 12)
        samplers = [word(mat, a+4) for a in commands
                    if word(mat, a) & 15 == 2 and word(mat, a+8) == 0xCAA79222]
        assert samplers == [0x7100317E], (mesh, samplers)  # SSWrapLinear
        assert data[model+136:model+139] == b"FZF" and data[model+139] & 0x40
        assert word(data, model+140) == 0  # raw 3013 never requests soft-depth fading
        layers.append(data)
    assert len(seen) == 11
    return layers


def draw_layers(args, layers, reverse):
    g = start(args, combo=True, reverse=reverse)
    for pc in (0xA956D8, 0xA9958C, 0xC90380):
        assert pc in g.hooks, hex(pc)
    load, camera, draw = model_renderer(g, NX, depth_scene=True)
    clock, unit, point, targets, depth = (g.alloc(n) for n in (128, 416, 16, 680, 64))
    g.put(0x2126764, clock)
    g.put(clock + 56, 0x3F800000)
    g.cpu.mem_write(point, struct.pack("<4f", 100., 120., 50., 0.))
    g.cpu.mem_write(camera + 48, struct.pack("<4f", 100., 120., 1050., 1.))
    g.put(draw.context + 480, targets)
    # Exercise all 14 routes once, then the three mesh families in reverse load order.
    for i, efl in enumerate(layers):
        if reverse and i // 5 not in (2, 4, 12):
            continue
        slot = i % 5
        child = g.alloc(528)
        g.run(0x9B8DF8, child)
        g.put(child + 244, load(efl))
        assert g.run(0x9BDA64, child) == 1
        gen = g.get(child + 496)
        g.put(child + 280, g.get(child + 280) | 0x01000000)
        for off in (28, 248, 256):
            g.put(child + off, 0x3F800000)
        g.put(unit + 336, child)
        for age in range(86):
            g.run(0x32A45C, unit, point, 0)
            g.run(0x9B90F8, child)
            draws = draw(gen)
            if age in (16, 41, 42, 43, 52, 63, 64, 84):
                g.put(targets + 640, depth)
                assert draws == draw(gen), (i, age, "depth changed submission")
                g.put(targets + 640, 0)
            if age >= 2:
                assert 1 <= len(draws) <= 2, (i, age, draws)
            for packet in draws:
                assert packet.volume == 0 and packet.flags & 0x18 == 0
                assert packet.blend == (6 if slot == 1 else 0)
                assert packet.alpha <= 254 and packet.category == 0, (i, age, packet)
                assert all(math.isfinite(v) for v in packet.position)
                # 05's shared C90380 wrapper applies 7/10 to additive RGB,
                # without scaling alpha or the reverse-subtract tint.
                if slot == 1:
                    assert packet.rgb == (255, 255, 0)
                else:
                    assert packet.rgb[2] == 179, (i, age, packet)
                    u, v = ((0, 1/240), None, (0, 1/120), (-1/160, 0), (-1/480, 0))[slot]
                    ages = range(age % 42, min(age+1, 60 if slot == 0 else 64), 42)
                    assert any(math.dist(packet.uv, (u*t, v*t)) < 1e-5 for t in ages), (i, age, packet)
            if slot >= 2 and age >= 16:
                assert sum(d.alpha for d in draws) >= 254, (i, age, draws)
    print(f"Azure SDK/05/07: RGB gain, UV, overlapping draws and depth targets passed (reverse={reverse})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("sdk", "skills", "effect_bin"):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    args.plugin = PLUGIN
    atlases(args.effect_bin)
    layers = resources()
    for reverse in (False, True):
        draw_layers(args, layers, reverse)
