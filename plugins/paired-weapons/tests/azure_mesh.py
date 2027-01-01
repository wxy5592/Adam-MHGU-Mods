"""Check Azure MOD streams directly against the PC effect.bin FMOD."""
import argparse
import math
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from azure_pc import jkr, member, vec, word
from azure_material import DIR


def children(block):
    offset = 12
    for _ in range(word(block, 4)):
        size = word(block, offset + 8)
        assert 12 <= size <= len(block) - offset
        yield word(block, offset), block[offset:offset + size]
        offset += size


def indices(faces):
    for kind, group in children(faces):
        assert kind in (0x30000, 0x40000)
        at = 12
        for _ in range(word(group, 4)):
            packed = word(group, at)
            count = packed & 0x7fffffff
            strip = struct.unpack_from(f"<{count}I", group, at + 4)
            at += 4 + 4 * count
            if count >= 3:
                if packed >> 31:
                    yield strip[0]  # duplicate first index to reverse winding
                yield from strip
                yield 0xffff


def verify(path, bank):
    idx = int(path.stem[1:])
    obj = dict(children(bank[idx]))
    model = path.read_bytes()
    count, length = struct.unpack_from("<II", model, 12)
    vb, ib = struct.unpack_from("<II", model, 52)
    assert model[:6] == b"MOD\0\xd4\0" and ib - vb == 24 * count
    assert word(model, word(model, 48) + 20) == 0x207d603b
    assert tuple(indices(obj[5])) == struct.unpack_from(f"<{length}H", model, ib), idx
    assert word(obj[0xf0000], 16) == 0  # FMOD uses vertex RGBA
    pos, normals, uv, colors = [obj[k << 16] for k in (7, 8, 10, 11)]
    assert all(word(block, 4) == count for block in (pos, normals, uv, colors))
    v_values, errors, angles = [], [], []
    for i in range(count):
        at = vb + 24 * i
        assert model[at:at+12] == pos[12+12*i:24+12*i], (idx, i, "xyz")
        source = struct.unpack_from("<2f", uv, 12+8*i)
        assert model[at+16:at+20] == struct.pack("<2e", *source), (idx, i, "uv")
        v_values.append(source[1])
        errors.append(abs(struct.unpack_from("<e", model, at+18)[0] - source[1]))
        rgba = struct.unpack_from("<4f", colors, 12+16*i)
        # Undo the particle shader's x / (1.001 - x) only on RGB.
        encoded = bytes([int(255 * 1.001 * c / (255 + c) + .5) for c in rgba[:3]]
                        + [int(rgba[3] + .5)])
        assert model[at+20:at+24] == encoded, (idx, i, "rgba")
        normal = vec(normals, 12+12*i)
        packed = word(model, at+12)
        unpacked = [((packed >> shift) & 1023) / 511.5 - 1 for shift in (0, 10, 20)]
        dot = sum(a*b for a, b in zip(unpacked, normal))
        cosine = dot / (math.hypot(*unpacked) * math.hypot(*normal))
        assert cosine > math.cos(math.radians(.1)), (idx, i, "normal", cosine)
        angles.append(math.degrees(math.acos(min(cosine, 1.))))
    print(f"{path.stem}: {count} vertices, V {min(v_values):.6f}..{max(v_values):.6f}, "
          f"max V error {max(errors):.6f}, max normal error {max(angles):.4f} degrees")
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("effect_bin", type=Path)
    args = parser.parse_args()
    fmod = jkr(member(member(args.effect_bin.read_bytes(), 0), 0))
    main = dict(children(fmod))[2]
    objects = [obj for kind, obj in children(main) if kind == 4]
    files = sorted(DIR.glob("m*.mod"))
    assert {int(p.stem[1:]) for p in files} == {*range(363, 371), 443, 444, 445}
    total = sum(verify(path, objects) for path in files)
    print(f"Azure PC: all {len(files)} meshes, {total} vertices and strip winding match")
