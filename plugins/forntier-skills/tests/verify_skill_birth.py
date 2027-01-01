"""Check Moushin and Shifuku emitter groups against PC effect.bin and GU ARM draws."""
import argparse
from hashlib import sha256
from math import dist, hypot
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_skills as replay
from verify_native_fx import model_renderer

sys.path.insert(0, str(replay.ROOT.parent / "paired-weapons/tests"))
from azure_pc import EFFECT, jkr, member, short, word

# PC bank, selector, first GU EFL. Derive the sibling meshes and count from
# the original row, independently of the converter and its FZR markers.
ROUTES = {
    "moushin": [(3017, 21, 0), (3017, 19, 6), (3017, 22, 9),
                (3017, 20, 17), (3017, 32, 21), (3017, 31, 30)],
    "shifuku": [(3017, 17, 0), (3017, 18, 7), (3017, 29, 40),
                (3017, 30, 48), (3013, 12, 82)],
}


def pc_groups(effect):
    raw = effect.read_bytes()
    assert sha256(raw).hexdigest() == EFFECT
    banks = jkr(member(raw, 18))
    directory = member(banks, 0)
    for tag, routes in ROUTES.items():
        for bank, selector, first in routes:
            slot, = [i for i in range(short(directory, 2))
                     if struct.unpack_from("<HH", directory, 4 + 4*i) == (1, bank)]
            data = member(banks, slot + 1)
            rows, vectors, colors, integers, count = struct.unpack_from("<5H", data, 2)
            start = 28 + 112*rows + 24*vectors + 16*(colors + integers)
            defs = [data[start+i*56:start+(i+1)*56] for i in range(count)]
            groups = []
            for i in range(rows):
                row = data[28+i*112:28+(i+1)*112]
                if short(row, 80) != selector or word(row, 84) & 1:
                    continue
                siblings = [d for d in defs if short(d, 4) == short(row, 76)]
                if len(siblings) > 1:
                    assert short(row, 88) == 1 and all(short(d, 10) == 0 for d in siblings)
                    assert word(row, 84) == (4 if bank == 3017 else 0)
                    groups.append((short(row, 78), siblings))
            (delay, siblings), = groups
            yield tag, first, delay, bank == 3017, siblings


def birth(g, load, draw, point, raw, index, delay, step):
    unit, child = g.alloc(416), g.alloc(528)
    g.run(0x9B8DF8, child)
    g.put(child + 244, load(raw))
    assert g.run(0x9BDA64, child) == 1
    gen = g.get(child + 496)
    # Make adjacent GU generators disagree unless A9958C shares the cursors.
    g.put(gen + 72, 3 + 7*index)
    g.put(gen + 76, 7 + 17*index)
    g.put(child + 280, g.get(child + 280) | 0x01000000)
    for offset in (28, 248, 256):
        g.put(child + offset, 0x3F800000)
    g.put(unit + 336, child)
    for tick in range(0, delay + 3, step):
        g.run(0x32A45C, unit, point, 0)
        g.run(0x9B90F8, child)
        node = g.get(gen + 176)
        assert bool(node) == (tick >= delay), (index, tick, delay)
    packet, = draw(gen)  # age two, including layers that start transparent
    seed = bytes(g.cpu.mem_read(node + 272, 12)), g.half(node + 258) & 1
    return seed, packet


def check(sdk, groups, step):
    g = replay.start(sdk, reverse=step == 2)
    assert {0xA9958C, 0xA956D8, 0xC90380} <= set(g.hooks)
    nx = replay.REGISTRATION.parents[1]
    load, _, draw = model_renderer(g, nx, depth_scene=True)
    clock, point, targets = g.alloc(128), g.alloc(16), g.alloc(704)
    g.put(0x2126764, clock)
    g.put(clock + 56, 0x3F800000 if step == 1 else 0x3F000000)
    g.put(draw.context + 480, targets)
    g.put(targets + 640, g.alloc(64))
    for reverse in (False, True):
        ids = set()
        for tag, first, delay, flip, defs in groups:
            seeds, angles, mirrors = [], [], []
            indices = range(len(defs))
            for i in reversed(indices) if reverse else indices:
                index = first + i
                raw = (nx / f"effect/frontier_{tag}/e{index}.efl").read_bytes()
                m = 48 + (word(raw, 52) >> 8)
                case = tag, index, step, reverse
                mesh = short(defs[i], 8)
                assert raw[m+80:raw.index(0, m+80)] == rf"effect\frontier_{tag}\m{mesh}".encode(), case
                assert raw[m+116:m+120] == b"FZR\0" and raw[m+139] & 0x13 == int(flip), case
                group, ordinal, count = struct.unpack_from("<IHH", raw, m+120)
                assert (ordinal, count) == (i, len(defs)), case
                ids.add(group)
                seed, p = birth(g, load, draw, point, raw, index, delay, step)
                seeds.append((group, seed))
                # Handedness includes the actual renderer's mirror choice.
                x, y, z = p.basis_x, p.basis_y, p.normal
                det = sum(z[j] * (x[j-2]*y[j-1] - x[j-1]*y[j-2]) for j in range(3))
                assert abs(det) > 1e-9, case
                mirrors.append(det < 0)
                assert mirrors[-1] == bool(flip and seed[1]), case
                # m38 has an extra authored local turn. Compare only the
                # fixed orientations after normalizing out per-mesh scale.
                if not short(defs[i], 38):
                    axis = y if flip else z
                    angles.append(tuple(v / hypot(*axis) for v in axis))
            assert len(set(seeds)) == len(set(mirrors)) == 1, (tag, first, seeds)
            assert len(angles) >= 2 and all(dist(a, angles[0]) < 1e-4 for a in angles), (tag, first)
        assert len(ids) == len(groups)
    print(f"{60 // step} Hz: 11 PC emitter groups, 44 GU layers, forward and reverse births passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("--effect", type=Path, default=replay.ROOT.parents[2] / "MHF/dat/effect.bin")
    parser.add_argument("--direct", action="store_true")
    args = parser.parse_args()
    if args.direct:
        from verify_direct import use_test_package
        use_test_package()
    groups = list(pc_groups(args.effect))
    assert len(groups) == 11 and sum(len(group[-1]) for group in groups) == 44
    for step in (1, 2):
        check(args.sdk, groups, step)
