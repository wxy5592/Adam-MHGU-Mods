"""Check the converted Guanzorumu switch axe using GU 1.4's ARM motion sampler."""
import argparse
import math
import os
import struct
import sys
import zlib
from pathlib import Path
from unicorn.arm_const import UC_ARM_REG_S0

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'plugins/zin-weapons/tests'))
sys.path.insert(0, str(ROOT / 'plugins/mhgu-sdk-runtime/tests'))
from gu_replay import Game
from preview import archive, meshes, render, word, MOD, MRL, TEX


def load_bank(g, data):
    """Use GU's rMotionList loader with a memory stream and a test allocator."""
    bank, stream, vt = (g.alloc(n) for n in (176, 100, 92))
    g.put(bank, vt)
    g.put(stream, vt)
    for offset, callback in (
        (60, lambda *_: 0),
        (52, lambda _, dest, count, __: g.cpu.mem_write(dest, data[:count])),
        (76, lambda *_: len(data)),
    ):
        fn = g.alloc(4)
        g.put(vt + offset, fn)
        g.stub(fn, callback)
    assert g.run(0xB49E78, bank, stream) == 1
    g.put(bank + 80, 1)
    return bank


def playback(mod, banks, display):
    """Supply actor state and stub the wrist and renderer."""
    g = Game((ROOT / 'mhgu/main.elf').read_bytes())

    def floats(addr, *values):
        g.cpu.mem_write(addr, struct.pack(f'<{len(values)}f', *values))

    def bits(x):
        return struct.unpack('<I', struct.pack('<f', x))[0]

    heap = g.run(0x7AA47C, 0x2125210)
    alloc = g.alloc(4)
    g.put(g.get(heap) + 28, alloc)
    g.stub(alloc, lambda _, size, *_args: g.alloc(size))
    bank = [load_bank(g, data) for data in banks]
    actor, owner_vt, equip, part, model, joints = (g.alloc(n) for n in (16000, 1800, 1350, 5152, 544, 4*160))
    g.put(actor, owner_vt)
    g.put(actor + 5060, equip)
    g.put(actor + 9120, part)
    g.put(equip + 1236, 8)
    g.put(actor + 1188, 1)
    g.put(actor + 240, g.alloc(256))
    g.put(owner_vt + 860, 0x11A91E0)
    ready = g.alloc(4)
    g.stub(ready, lambda *_: 1)
    g.put(owner_vt + 136, ready)
    g.put(owner_vt + 376, ready)
    # Native weapon-part table and math support, as in the gunlance reload replay.
    vt = 0x1752088
    for pc in (0x887648, 0x887660, 0x13F614, 0x88F62C, 0x88F524, 0x93AFA4,
               0x3078B8, g.get(vt + 76), g.get(vt + 80)):
        g.stub(pc, lambda *_: 0)
    g.stub(0x13F0ED4, lambda lo, hi, *_: bits(lo + (hi << 32)))
    for pc, func in ((0x13EFDDC, math.sqrt), (0x13EFDE8, math.sin), (0x13EFDF4, math.cos)):
        def evaluate(*_, func=func):
            x, = struct.unpack("<f", struct.pack("<I", g.cpu.reg_read(UC_ARM_REG_S0)))
            g.cpu.reg_write(UC_ARM_REG_S0, bits(func(x)))
        g.stub(pc, evaluate)
    floats(0x191EA70, 0., 0., 0., 1.)
    floats(0x191E860, 1., 1., 1., 0.)
    bones = word(mod, 36)
    inv = bones + 4 * (24 + 64)
    mp = inv + 4 * 64
    # 288D10 -> 289670 -> 307F18. Bank 0 is the empty g00, bank 1 the PWL's g20.
    for offset, value in ((0, vt), (12, 1), (28, bits(1.)), (48, actor), (240, model),
                          (1168, 4), (1172, joints), (1176, g.alloc(256)), (1188, 4),
                          (3840, g.alloc(4*64)), (3844, bank[0]), (3848, bank[1]),
                          (4992, 200), (5072, 11), (5080, 257), (5104, 20)):
        g.put(part + offset, value)
    # 955C84 falls back to +108 local matrices for unkeyed channels.
    g.put(model + 104, 4)
    g.put(model + 108, g.alloc(4 * 64))
    g.put(model + 112, g.alloc(4 * 64))
    g.cpu.mem_write(g.get(model + 108), mod[inv-256:inv])
    g.cpu.mem_write(g.get(model + 112), mod[inv:mp])
    g.cpu.mem_write(g.get(part + 1176), mod[mp:mp+256])
    floats(part + 96, 1, 1, 1)
    for i in range(4):
        g.cpu.mem_write(joints + i*160 + 80, mod[bones+24*i+12:bones+24*i+24])
        floats(joints + i*160 + 96, 0, 0, 0, 1, 1, 1, 1, 0, 0, 0, 0, 1)
        g.put(g.get(part + 3840) + 64*i, 0xFFFFFFFF)
        layer = part + 320*i
        g.cpu.mem_write(layer + 1204, b'\xff\xff')
        g.put(layer + 1504, g.alloc(4*52))
        floats(layer + 1272, 1.)
    # 3090CC reads 24-byte in-memory display rows, with a vtable before each payload.
    assert len(display) == 128 and word(display, 4) == 6
    table, rows = g.alloc(112), g.alloc(6*24)
    g.put(part + 5084, table)
    g.put(table + 100, 6)
    g.put(table + 108, rows)
    for i in range(6):
        g.cpu.mem_write(rows + i*24 + 4, display[8+i*20:28+i*20])
    g.cpu.mem_write(part + 272, b'\xff'*64)
    g.stub(0x53A058, lambda *_: motion)
    g.stub(0x283060, lambda *_: 0)
    motion = 0

    def sample(slot, frame=0):
        nonlocal motion
        # Test fallback based on the active socket / 11A91E0, then explicit tracks.
        motion = 0 if slot in (0, 1, 20) else 5000 + slot
        g.put(part + 5076, 2 if slot == 0 else 1)
        g.put(actor + 13096, int(slot == 20))
        floats(actor + 1280, frame)
        g.run(0x3077F0, part)
        assert g.half(part + 1204) == 0xFFFF and g.half(part + 1524) == 256 + slot
        assert g.get(part + 272) & 1
        if slot in (0, 1, 20):
            assert g.get(part + 5088) == {0: 1, 1: 0x12, 20: 0x22}[slot]
        return [struct.unpack('<12f', g.cpu.mem_read(joints + 160*i + 96, 48)) for i in range(4)]

    return sample


def product(a, b):
    """Column-major composition, matching the matrices in MOD."""
    return tuple(sum(a[i + k * 4] * b[k + j * 4] for k in range(4))
                 for j in range(4) for i in range(4))


def transform(pose):
    x, y, z, w, sx, sy, sz, _, dx, dy, dz, _ = pose
    assert abs(x*x + y*y + z*z + w*w - 1) < .002
    assert all(.5 < s < 1.5 for s in (sx, sy, sz))
    return ((1-2*y*y-2*z*z)*sx, 2*(x*y+z*w)*sx, 2*(x*z-y*w)*sx, 0,
            2*(x*y-z*w)*sy, (1-2*x*x-2*z*z)*sy, 2*(y*z+x*w)*sy, 0,
            2*(x*z+y*w)*sz, 2*(y*z-x*w)*sz, (1-2*x*x-2*y*y)*sz, 0,
            dx, dy, dz, 1)


def verify(path, image, model):
    nx = Path(os.environ['MHGU_ROMFS']) / 'nativeNX'
    weapons = nx / 'arc/weapon/w08'
    pwl = archive(nx / 'loc/arc/resident.arc')[0x540D49C1, rb'weapon\w08\pwl\pl_w08']
    params = struct.unpack_from('<4I', pwl, 8 + 115*16)
    assert params == (20, 0, 0, 0)
    display = archive(nx / 'arc/player/com/com.arc')[0x233A2C4D, rb'weapon\w08\pwl\pl_w08_g00']
    banks = [archive(weapons / f'g{i:02}.arc')[0x76820D81, fr'weapon\w08\mot\wg08_{i:02}'.encode()]
             for i in (0, params[0])]
    assert len(banks[0]) == 8
    files = archive(path)
    stem = fr'weapon\adam\guan_axe\{model}'.encode()
    assert list(files) == [(TEX, stem + b'_BM000'), (TEX, stem + b'_spec'),
                           (MRL, stem), (MOD, stem)]
    mod = files[MOD, stem]
    count, albedo = (1136, 0x07E6F02E) if model == 'wi760' else (1137, 0x2BD2377E)
    assert zlib.crc32(files[TEX, stem + b'_BM000']) == albedo
    assert struct.unpack_from('<HHHI', mod, 6) == (4, 1, 1, count)
    assert word(mod, word(mod, 48) + 4) & 4095 == 0
    bones = word(mod, 36)
    assert [tuple(mod[bones+i*24:bones+i*24+2]) for i in range(4)] == [
        (0, 255), (1, 0), (2, 0), (3, 0)]
    inv = bones + 4 * (24 + 64)
    assert mod[inv+256:inv+512] == bytes(range(4)) + bytes([255])*252
    vb = word(mod, 52)
    # The PC source texture uses V directly. The generic weapon converter flips V.
    assert mod[vb+20:vb+24] == bytes.fromhex('6a362138')
    assert {joint for i in range(count) for joint in mod[vb+28*i+16:vb+28*i+20]} == set(range(4))
    bind = [struct.unpack_from('<16f', mod, inv + i*64) for i in range(4)]
    sample = playback(mod, banks, display)

    def skin(slot, frame=0):
        root, *children = map(transform, sample(slot, frame))
        matrices = [root] + [product(root, m) for m in children]
        return [product(m, b) for m, b in zip(matrices, bind)]

    poses = {slot: skin(slot) for slot in (0, 1, 20)}
    unposed, = meshes(files, model)
    views = []
    for slot in (20, 1, 0):
        pieces = list(meshes(files, model, poses[slot]))
        points = [v[0] for v in pieces[0][0]]
        if slot == 0:
            # Folding via g20 slot 0 must reproduce the complete source mesh.
            assert max(math.dist(p, v[0]) for p, v in zip(points, unposed[0])) < .03
        bounds = [(round(min(x), 2), round(max(x), 2)) for x in zip(*points)]
        # Both edges must meet above the grip in axe mode, or on the same side in sword mode.
        if slot == 1:
            assert bounds[0][1] > 100 and bounds[2][1] > 195
        if slot == 20:
            assert bounds[0][1] < 60 and bounds[2][1] > 200
        print(model, {0: 'stowed', 1: 'axe', 20: 'sword'}[slot], bounds)
        views.append((pieces, (0, 2, 1), .13, .10))
    total = 0
    for slot, start, finish in [(2, 0, 1), (3, 1, 0), (140, 1, 20), (141, 20, 1), (161, 1, 20)]:
        frames = word(banks[1], word(banks[1], 8 + slot*4) + 8)
        samples = [skin(slot, frame) for frame in range(frames)]
        for frame, target in [(0, start), (-1, finish)]:
            delta = max(math.dist(a, b) for a, b in zip(samples[frame], poses[target]))
            assert delta < .15, (slot, frame, delta)
        assert all(math.isfinite(x) for pose in samples for mat in pose for x in mat)
        total += frames
    assert total == 367
    print(f'GU g20 draw, sheathe and morph checks passed ({total} frames)')
    if image:
        render(image, views, cols=3, cw=490, ch=580, antialias=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--preview', type=Path)
    parser.add_argument('--model', choices=['wi759', 'wi760'], default='wi760')
    args = parser.parse_args()
    verify(args.archive, args.preview, args.model)
