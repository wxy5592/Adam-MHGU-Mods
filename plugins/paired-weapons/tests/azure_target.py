"""Probe GU 1.4 model-particle target binding with the 05/07 renderer.

Enter A956D8's real BL at A95D0C with a controlled draw packet. Use the
packaged Azure EFL, MOD and MRL. Vary only input alpha, starting category
and whether the Frontier wrapper runs. This deliberately tests both 254
and 255 even if the packaged colour keys no longer reach 255.

The fixture provides a camera, distinct synthetic targets for queues 12/17,
shader descriptors, model/material resources and allocator. We intercept
8814C0, final graphics work and fog. This measures target rebind requests,
not GPU output or which category preceded a draw on a live console.
"""
import argparse
from pathlib import Path
import struct
import sys
from unicorn import arm_const as arm

sys.path.insert(0, str(Path(__file__).resolve().parent))
from azure_material import DIR, NX, word
from verify_menu import PLUGIN, start
from verify_native_fx import emit_model_layer, model_renderer


def graphics(g):
    for addr in (0x13EFD7C, 0x13EFDAC, 0x13EFDC4):
        g.stub(addr, lambda dest, n, *_: g.cpu.mem_write(dest, bytes(n)) or dest)
    for addr in (0x13EFE30, 0x13EFDD0):
        g.stub(addr, lambda dst, src, n, _: g.cpu.mem_write(dst, bytes(g.cpu.mem_read(src, n))) or dst)
    g.stub(0x86A438, lambda *_: 16)
    for addr in (0x8826FC, 0x882760, 0x87A0B8, 0x886CBC, 0xBD3C2C, 0xB124C4):
        g.stub(addr, lambda *_: 0)

    ctx = g.alloc(0x308E8)
    descriptors, defs, meta, default = (g.alloc(n) for n in (24000, 24000, 64, 256))
    g.put(meta + 24, 64)
    g.put(meta + 36, default)
    g.cpu.mem_write(descriptors, struct.pack("<I", meta) * 6000)
    g.cpu.mem_write(defs, b"".join(struct.pack("<II", i, 0) for i in range(3000)))
    g.put(ctx + 8, descriptors)
    g.put(ctx + 12, defs)
    g.put(ctx + 16, defs)
    g.put(ctx + 3524, default)
    g.put(ctx + 360, 0x10000)  # Main scene, 87B918 defaults
    g.put(ctx + 380, 0x3F800000)
    g.put(ctx + 12752, 0x5F9)
    g.put(defs + 8 * 0x5F9, 0x62F3B)  # FDissolve default
    g.put(0x2126AD0, g.alloc(2048))
    g.put(0x2126998, g.alloc(2048))
    blend = g.alloc(352)
    g.put(0x21268B4, blend)
    g.run(0xC7A3CC, blend + 104)
    for i in range(34):
        state = g.get(blend + 108 + 4 * i)
        g.put(ctx + 8 * (state & 4095) + 516, state)
    for index in (441, 443):
        g.put(ctx + 8 * index + 516, index)

    targets = g.alloc(1024)
    g.put(ctx + 480, targets)
    surfaces = {}
    for category in (12, 17):
        resource, ptr, surfaces[category] = (g.alloc(n) for n in (600, 16, 64))
        g.put(targets + 16 * category + 24, resource)
        g.put(resource + 516, ptr)
        g.put(ptr, surfaces[category])
    calls = []
    g.stub(0x8814C0, lambda context, surface, *_: calls.append((context, surface)))
    return ctx, surfaces, calls


def wave_layers(args):
    for reverse in (False, True):
        g = start(args, combo=True, reverse=reverse)
        load, _, draw = model_renderer(g, NX, depth_scene=True)
        for i in range(4):
            layer = (NX / f"effect/frontier_vac/e{i}.efl").read_bytes()
            packets = draw(emit_model_layer(g, load, layer, 5))
            assert len(packets) == 1 and packets[0].alpha == 254, (i, packets)
    print("07 + 05 both orders: all four SnS wave layers submit once with alpha 254")


def probe(args):
    args.plugin = PLUGIN
    wave_layers(args)
    g = start(args, combo=True)
    assert 0xC90380 in g.hooks
    ctx, surfaces, calls = graphics(g)
    # GU reuses the opacity constant buffer across consecutive equal alphas.
    # Keep prior allocations alive, just as the frame allocator does.
    uniforms, table = g.alloc(0x80000), g.alloc(4096)
    g.put(ctx + 20, uniforms)
    g.put(ctx + 24, uniforms + 0x80000)
    g.put(ctx + 60, table)
    matrix = g.alloc(64)
    for offset in (0, 20, 40, 60):
        g.put(matrix + offset, 0x3F800000)
    g.put(matrix + 56, 0xC2480000)
    g.stub(0x885804, lambda *_: matrix)
    model, vt, get_mat, mesh_row = (g.alloc(n) for n in (256, 128, 4, 48))
    g.put(model, vt)
    g.put(vt + 64, get_mat)
    g.put(model + 116, mesh_row)
    mat, mat_vt, get_color, base_color = (g.alloc(n) for n in (224, 128, 4, 256))
    g.stub(get_mat, lambda *_: mat)
    g.put(mat, mat_vt)
    g.put(mat_vt + 40, get_color)
    g.put(mat_vt + 60, 0xCCEE58)  # MaterialStd -> B102F0 -> 87FF38
    g.stub(get_color, lambda out, *_: g.cpu.mem_write(out, material_data[:16]))
    g.stub(0xB0E4F0, lambda *_: g.put(ctx + 4772, base_color))
    g.stub(0xB0FFD4, lambda obj, key, *_: next(
        (value for slot, (kind, value) in attrs.items()
         if kind == 0 and slot & 65535 == key & 65535), 0))
    effect, uv, node, color, gen = (g.alloc(n) for n in (640, 48, 512, 16, 320))
    g.put(effect + 112, model)
    g.put(effect + 140, 1)
    draws = 0
    layers = [DIR / f"e{i}.efl" for i in range(70) if i % 5 >= 2]
    layers.extend(NX / f"effect/frontier_vac/e{i}.efl" for i in range(4))
    for i, layer in enumerate(layers):
        efl = layer.read_bytes()[48:]
        offset = word(efl, 4) >> 8
        params = efl[offset:]
        assert params[136:139] == b"FZF" and params[139] & 0x40
        assert params[3] == 0 and word(params, 140) == 0
        ptr = g.alloc(len(params))
        g.cpu.mem_write(ptr, params)
        g.put(gen + 52, ptr)
        g.put(effect + 604, word(params, 316) & 15)
        g.put(node + 24, params[3] << 5)
        mesh = params[80:116].split(b"\0")[0].decode().replace("\\", "/")
        mod = (NX / (mesh + ".mod")).read_bytes()
        draw = word(mod, 48)
        g.cpu.mem_write(mesh_row, mod[draw:draw+48])
        mrl = (NX / (mesh + ".mrl")).read_bytes()
        row = word(mrl, 24)
        assert word(mrl, row) == 0x5FB0EBE4
        # B458EC maps row+28 bits 24..28 to runtime material bits 26..30.
        flags = word(mrl, row + 28)
        assert (flags >> 24) & 31 == 17
        g.put(mat + 20, ((flags >> 24) & 31) << 26)
        g.put(mat + 24, (flags >> 1) & 0x40000000)
        g.put(mat + 48, word(mrl, row + 12))
        block = word(mrl, row + 52)
        attrs = {word(mrl, p+8): (word(mrl, p) & 15, word(mrl, p+4))
                 for p in range(block, block + 12 * (word(mrl, row+24) & 4095), 12)}
        at = block + attrs[0x6C801214][1]
        material_data = mrl[at:at+128]
        g.cpu.mem_write(base_color, material_data)
        keys = set()
        for wrapped, alpha, previous, rebind in (
            (True, 254, 12, True), (True, 255, 12, False),
            (False, 255, 12, True), (False, 254, 12, True),
            (True, 254, 17, False), (True, 255, 17, False),
        ):
            calls.clear()
            g.put(ctx + 64, 0)
            g.put(ctx + 84, 0)
            g.put(ctx + 356, previous)
            g.put(color, 0x00FF6030 | alpha << 24)
            g.cpu.reg_write(arm.UC_ARM_REG_S0, 0)
            packet = (effect, ctx, 0, matrix, color, 256, node + 24, 0, uv, 0)
            if wrapped:
                # A956D8 has generator at sp+0x44 when it calls C90380.
                g.run(0xA95D0C, *packet, *([0] * 11), gen, until=0xA95D10)
            else:
                g.run(g.originals[0xC90380], *packet)
            case = (i, mesh, wrapped, alpha, previous)
            assert calls == ([(ctx, surfaces[17])] if rebind else []), (case, calls)
            assert g.get(ctx + 64) == 1 and g.get(table) >> 27 == 17, case
            assert g.get(ctx + 280) == 0x805701F3 and g.get(ctx + 284) == 443, case
            opacity, = struct.unpack("<f", g.cpu.mem_read(g.get(ctx + 3524) + 16, 4))
            assert abs(opacity - alpha / 255) < 1e-6, case
            keys.add(g.get(table))
            draws += 1
        assert len(keys) == 1, (i, keys)
    print(f"Azure and SnS wave {draws} draws: from queue 12, 8814C0 calls at 254/255 = "
          "1/0 wrapped, 1/1 native. From queue 17 = 0/0 wrapped. "
          "All queue 17, DSZTest, BSBlendAddAlpha.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("skills", type=Path)
    probe(parser.parse_args())
