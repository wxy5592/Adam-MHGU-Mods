"""Offline orthographic mesh viewer for the generated GU archives, using only Python 3.11."""
import argparse
import math
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "target" / "preview"
MOD, MRL, TEX = 0x58A15856, 0x2749C8A8, 0x241F5DEB


def word(blob, offset):
    return struct.unpack_from("<I", blob, offset)[0]


def archive(path):
    data = path.read_bytes()
    assert data[:6] == b"ARC\0\x11\0"
    resources = {}
    count, = struct.unpack_from("<H", data, 6)
    for i in range(count):
        name, kind, size, raw, start = struct.unpack_from("<64s4I", data, 12 + i * 80)
        blob = data[start:start + size]
        if blob.startswith(b"\x78") or size != raw & 0x1FFFFFFF:
            blob = zlib.decompress(blob)
        assert len(blob) == raw & 0x1FFFFFFF
        resources[kind, name.rstrip(b"\0")] = blob
    return resources


def texture(blob):
    # Reverse the Switch block-linear GOB layout of the top mip (RGBA8).
    assert blob[:4] == b"TEX\0" and blob[13] == 7
    meta = word(blob, 8)
    w, h = (meta >> 6) & 8191, meta >> 19
    base = 20 + 4 * (meta & 63) + word(blob, 20)
    gh = min(16, 1 << (((h + 7) // 8) - 1).bit_length())
    pixels = []
    for y in range(h):
        for x in range(0, 4 * w, 4):
            gob = (y // (8 * gh) * ((4 * w + 63) // 64) + x // 64) * gh + y // 8 % gh
            off = (base + gob * 512 + x % 64 // 32 * 256 + y % 8 // 2 * 64
                   + x % 32 // 16 * 32 + y % 2 * 16 + x % 16)
            pixels.append(struct.unpack_from("4B", blob, off))
    return w, h, pixels


def materials(blob, files, model):
    assert blob[:4] == b"MRL\0"
    paths, start = struct.unpack_from("<II", blob, 20)
    names = word(model, 44)
    result, cache = [], {}
    for i in range(word(blob, 8)):
        row = start + 60 * i
        name = model[names + 128*i:names + 128*(i+1)].rstrip(b"\0")
        assert word(blob, row + 4) == zlib.crc32(name) ^ 0xFFFFFFFF
        commands = word(blob, row + 52)
        for j in range(word(blob, row + 24) & 4095):
            cmd, index, slot = struct.unpack_from("<3I", blob, commands + 12 * j)
            if cmd & 15 == 3 and slot == 0xCD06F371:
                assert 1 <= index <= word(blob, 12)
                offset = paths + (index - 1) * 76 + 12
                key = blob[offset:offset + 64].rstrip(b"\0")
                if key not in cache:
                    cache[key] = texture(files[TEX, key])
                cutout = bool(word(blob, row + 28) & (1 << 24))
                result.append((*cache[key], cutout))
                break
        else:
            raise ValueError(f"No albedo binding for {name!r}")
    return result


def skin(vertex, lo, scale, pose):
    nx, ny, nz, w0, a, b, c, *bones, u, v, w1, w2 = vertex
    p = nx / 32767, ny / 32767, nz / 32767
    n = a / 127, b / 127, c / 127
    if pose is None:
        return tuple(t + scale * f for t, f in zip(lo, p)), n, u, v
    # The optional matrices are global pose * inverse bind * dequantization.
    w0 /= 32767
    xyz, normal = [0.] * 3, [0.] * 3
    for bone, weight in zip(bones, (w0, w1, w2, 1 - w0 - w1 - w2)):
        if weight <= 1e-7:
            continue
        m = pose[bone]
        for k in range(3):
            xyz[k] += weight * (m[k] * p[0] + m[k+4] * p[1] + m[k+8] * p[2] + m[k+12])
            normal[k] += weight * (m[k] * n[0] + m[k+4] * n[1] + m[k+8] * n[2])
    length = math.hypot(*normal) or 1.
    return xyz, tuple(x / length for x in normal), u, v


def meshes(files, stem, pose=None):
    path, = [p for kind, p in files if kind == MOD and p.split(b"\\")[-1].decode() == stem]
    model = files[MOD, path]
    assert model[:6] == b"MOD\0\xd4\0"
    bones, count = struct.unpack_from("<HH", model, 6)
    if pose is not None:
        assert len(pose) == bones
    textures = materials(files[MRL, path], files, model)
    draws, vb, ib = struct.unpack_from("<III", model, 48)
    lo = struct.unpack_from("<3f", model, 80)
    hi = struct.unpack_from("<3f", model, 96)
    scale = max(b-a for a, b in zip(lo, hi))
    for i in range(count):
        _, size, mat, flags, _, stream, layout, start, num = struct.unpack_from("<HH7I", model, draws + 48*i)
        assert layout == 0x14D40022 and flags >> 16 & 255 == 28
        verts = [skin(struct.unpack_from("<4H3b5x4B4e", model, vb + stream + j * 28), lo, scale, pose)
                 for j in range(size)]
        idx = struct.unpack_from(f"<{num}H", model, ib + start * 2)
        yield verts, idx, textures[mat >> 12 & 4095]


def camera(v, axes, yaw, pitch):
    x, y, z = (v[i] for i in axes)
    a, b = math.cos(yaw), math.sin(yaw)
    x, z = x * a + z * b, z * a - x * b
    a, b = math.cos(pitch), math.sin(pitch)
    return x, y * a - z * b, z * a + y * b


def triangle(rgb, zbuf, width, a, b, c, tex):
    px, py, pz, u0, v0, s0 = a
    x1, y1, z1, u1, v1, s1 = (v - u for u, v in zip(a, b))
    x2, y2, z2, u2, v2, s2 = (v - u for u, v in zip(a, c))
    det = x1 * y2 - y1 * x2
    if abs(det) < 1e-6:
        return
    tw, th, texels, cutout = tex
    left, right = math.ceil(min(px, b[0], c[0])), math.floor(max(px, b[0], c[0]))
    for y in range(math.ceil(min(py, b[1], c[1])), math.floor(max(py, b[1], c[1])) + 1):
        dy = y - py
        for x in range(left, right + 1):
            dx = x - px
            f = (dx * y2 - dy * x2) / det
            if f < 0 or f > 1:
                continue
            g = (dy * x1 - dx * y1) / det
            if g < 0 or f + g > 1:
                continue
            j = y * width + x
            z = pz + z1 * f + z2 * g
            if z <= zbuf[j]:
                continue
            # Linear filtering with wrap addressing, UVs measured at texel centers.
            tx = (u0 + u1 * f + u2 * g) * tw - .5
            ty = (v0 + v1 * f + v2 * g) * th - .5
            ix, iy = math.floor(tx), math.floor(ty)
            fx, fy = tx - ix, ty - iy
            ux, vx = ix % tw, (ix + 1) % tw
            uy, vy = (iy % th) * tw, ((iy + 1) % th) * tw
            c00, c10 = texels[uy + ux], texels[uy + vx]
            c01, c11 = texels[vy + ux], texels[vy + vx]
            w00, w10 = (1 - fx) * (1 - fy), fx * (1 - fy)
            w01, w11 = (1 - fx) * fy, fx * fy
            if cutout and c00[3]*w00 + c10[3]*w10 + c01[3]*w01 + c11[3]*w11 < 128:
                continue
            zbuf[j] = z
            s = s0 + s1 * f + s2 * g
            for k in range(3):
                val = c00[k]*w00 + c10[k]*w10 + c01[k]*w01 + c11[k]*w11
                rgb[3*j+k] = min(255, int(val * s))


def png(path, w, h, rgb):
    def block(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    rows = b"".join(b"\0" + rgb[i:i+w*3] for i in range(0, w*h*3, w*3))
    header = struct.pack(">2I5B", w, h, 8, 2, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + block(b"IHDR", header) + block(b"IDAT", zlib.compress(rows)) + block(b"IEND", b""))


def render(path, views, cols=2, cw=760, ch=530, antialias=False):
    if antialias:
        cw, ch = cw * 2, ch * 2
    width, height = cols*cw, (len(views) + cols - 1)//cols*ch
    rgb = bytearray(b"\x24\x2b\x33" * (width * height))
    depth = [-math.inf] * (width * height)
    for index, (pieces, axes, yaw, pitch) in enumerate(views):
        projected = []
        for verts, strip, tex in pieces:
            screen = []
            for pos, norm, u, v in verts:
                x, y, z = camera(pos, axes, yaw, pitch)
                nx, ny, nz = camera(norm, axes, yaw, pitch)
                light = .68 + .48 * abs(.38*nx + .55*ny - .74*nz)
                screen.append((x, -y, z, u, v, light))
            projected.append((screen, strip, tex))
        xs, ys = zip(*[p[:2] for verts, _, _ in projected for p in verts])
        scale = .9 * min(cw/(max(xs)-min(xs)), ch/(max(ys)-min(ys)))
        ox = (index % cols + .5)*cw - .5*(min(xs)+max(xs))*scale
        oy = (index // cols + .5)*ch - .5*(min(ys)+max(ys))*scale
        for verts, strip, tex in projected:
            p = [(ox + scale*x, oy + scale*y, *rest) for x, y, *rest in verts]
            for i, j, k in zip(strip, strip[1:], strip[2:]):
                if 65535 not in (i, j, k) and i != j and j != k and i != k:
                    triangle(rgb, depth, width, p[i], p[j], p[k], tex)
    if antialias:
        # Resolve four subpixel samples into one RGB pixel.
        stride = width * 3
        rgb = bytearray((rgb[i] + rgb[i+3] + rgb[i+stride] + rgb[i+stride+3] + 2) // 4
                        for row in range(0, stride * height, stride * 2)
                        for x in range(row, row + stride, 6) for i in (x, x+1, x+2))
        width, height = width // 2, height // 2
    png(path, width, height, rgb)
    print(path, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assets", type=Path, nargs="?", default=ROOT.parents[1] / "tools/mhfz2mhgu/target/zin-ridge")
    parser.add_argument("--publish", action="store_true", help="Render antialiased PNGs to dist/preview (needs both poses)")
    args = parser.parse_args()
    out = ROOT / "dist" / "preview" if args.publish else OUT
    out.mkdir(parents=True, exist_ok=True)
    ms, tf = (archive(args.assets / f"zin_{w}.arc") for w in ("ms", "tf"))
    mag = (0, 2, 1)
    cot = (0, 1, 2)
    zin = list(meshes(ms, "zin"))
    poses, detail = [], []
    for state in ("slash", "impact"):
        path = args.assets / (state + ".bin")
        if path.exists() or args.publish:
            pose = list(struct.iter_unpack("<16f", path.read_bytes()))
            posed = list(meshes(ms, "zin", pose))
            bounds = [(round(min(xs), 2), round(max(xs), 2))
                      for xs in zip(*(p for verts, _, _ in posed for p, *_ in verts))]
            print(f"{state} bounds (X, Y, Z) {bounds}", flush=True)
            poses.append((posed, mag, .15, .14))
            detail.append((state, posed))
    views = [(list(meshes(ms, "wk401")), mag, .17, .18), (zin, mag, .17, .18)]
    for name in ("wh656", "wi529"):
        views.append((list(meshes(tf, name)), cot, .31, .17))
    render(out / "weapons.png", views + poses, antialias=args.publish)
    render(out / "tonfa.png", [(list(meshes(tf, name + suffix)), cot, yaw, .22)
                               for name in ("wh656", "wi529") for suffix, yaw in (("", .45), ("_off", math.pi-.45))],
           antialias=args.publish)
    if args.publish:
        render(out / "forms.png", [(obj, mag, yaw, pitch) for _, obj in detail
                                   for yaw, pitch in ((0., 0.), (.57, .27))], antialias=True)
    else:
        for state, obj in [("zin", zin), *detail]:
            render(out / f"{state}.png", [(obj, mag, 0., 0.), (obj, mag, .57, .27)])


if __name__ == "__main__":
    main()
