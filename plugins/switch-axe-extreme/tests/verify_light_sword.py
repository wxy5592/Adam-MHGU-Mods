"""Compare all 28 Adam Switch Axe glow layers against native Frontier and GU ARM draws."""
import argparse
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from math import ceil, dist, hypot
from pathlib import Path
import struct
import sys
import zlib

from unicorn import arm_const as arm

PLUGINS = Path(__file__).resolve().parents[2]
ASSETS = PLUGINS / "switch-axe-extreme/target/assets/effects"
sys.path[:0] = [str(PLUGINS / p / "tests") for p in (
    "switch-axe-extreme", "paired-weapons", "forntier-skills")]
import verify_skills
from azure_pc import EFFECT, jkr, member, short, word
from azure_emitter_frontier import machine
from verify_assets import MEM
from verify_native_fx import check_fade, model_renderer
from verify_phial import original_pulses

PREFIX = b"effect\\frontier_sa\\"
EFL = 0x6D5AE854


def members(path):
    raw = path.read_bytes()
    magic, version, count, reserved = struct.unpack_from("<4sHHI", raw)
    assert (magic, version, reserved) == (b"ARC\0", 17, 0), path
    seen = set()
    for name, kind, length, size, pos in struct.iter_unpack("<64s4I", raw[12:12 + 80 * count]):
        key = name.rstrip(b"\0"), kind
        assert key not in seen and pos + length <= len(raw), key
        seen.add(key)
        data = zlib.decompress(raw[pos:pos + length])
        assert len(data) == size & 0x1fffffff, key
        yield key, size, data


@dataclass
class Layer:
    bank: int
    mesh: int
    delay: int
    life: int
    blend: int
    soft: float
    scroll: bool
    samples: dict


def source_layers(vita, bank, data):
    """81F482A4 assigns each definition its parent row's rate, including m284's 0.7."""
    tables = []
    pos = 28
    for count, stride in zip(struct.unpack_from("<6H", data, 2), (112, 24, 16, 16, 56, 140)):
        tables.append([data[pos+i*stride:pos+(i+1)*stride] for i in range(count)])
        pos += count * stride
    emitters, vectors, colors, _, definitions, _ = tables
    state, obj, entry, track, scale = (MEM + i * 0x1000 for i in range(1, 6))
    for row in emitters:
        if short(row, 80) != 8 or short(row, 76) == 0xFFFF:
            continue
        assert not word(row, 84) & 1 and short(row, 88) == 1
        rate, = struct.unpack_from("<f", row, 92)
        for definition in definitions:
            if short(definition, 4) != short(row, 76):
                continue
            mesh = short(definition, 8)
            keys = [key for key in colors if key[6] == short(definition, 32)]
            assert keys and word(keys[0], 0) == 0
            if mesh == 284:
                assert abs(rate - .7) < 1e-6
                sizes = [v for v in vectors if v[18] == short(definition, 18)]
                vita.c.mem_write(scale, b"".join(sizes))
            vita.c.mem_write(track, b"".join(keys))
            vita.c.mem_write(entry, definition)
            vita.put(obj + 164, entry)
            vita.put(obj + 156, word(row, 92))
            vita.c.mem_write(obj + 144, bytes(8))
            life = ceil(short(definition, 12) * (rate or 1.))
            delay = short(row, 78)
            samples = {}
            for age in range(0, life, 2):
                vita.c.reg_write(arm.UC_ARM_REG_S0, word(row, 92))
                argb = vita.call(0x81F46AB6, track, len(keys), word(keys[-1], 0), age)
                rgba = tuple(argb >> shift & 255 for shift in (16, 8, 0, 24))
                vita.put(state + 8, age)
                vita.call(0x81F4BAA4, state, obj)
                uv = struct.unpack("<2f", vita.c.mem_read(obj + 144, 8))
                size = None
                if mesh == 284:
                    vita.c.reg_write(arm.UC_ARM_REG_S0, word(row, 92))
                    vita.call(0x81F4784A, scale, len(sizes), word(sizes[-1], 12), age)
                    size = struct.unpack("<3f", struct.pack("<3I", *(
                        vita.c.reg_read(arm.UC_ARM_REG_S0 + axis) for axis in range(3))))
                samples[delay + age] = rgba, uv, size
            soft, = struct.unpack_from("<f", definition, 40)
            blend = {0: 1, 1: 0, 2: 6}[definition[21]]  # 81F4E4C2 -> B007FC
            yield Layer(bank, mesh, delay, life, blend, soft, bool(definition[22]), samples)


def reference(args):
    raw = args.effect.read_bytes()
    assert sha256(raw).hexdigest() == EFFECT
    bundle = jkr(member(raw, 18))
    directory = member(bundle, 0)
    selectors = list(struct.iter_unpack("<HH", (ASSETS / "selectors.bin").read_bytes()))
    routes = list(struct.iter_unpack("<HH", (ASSETS / "routes.bin").read_bytes()))
    # Footfalls and the cartridge are appended after the bank selectors.
    assert len(selectors) <= len(routes)
    vita = machine(args.vita)
    vita.put(0x823D43DC, 0x823D43E0)
    pulses = original_pulses(args.vita)
    layers = {}
    for bank in range(4016, 4020):
        assert pulses[bank] == (5, 10, 15, 20)
        slot, = [i for i in range(short(directory, 2))
                 if struct.unpack_from("<HH", directory, 4 + 4*i) == (1, bank)]
        data = member(bundle, slot + 1)
        assert data == (ASSETS / f"{bank}.bank").read_bytes(), bank
        route, = [i for i, key in enumerate(selectors) if key == (bank, 8)]
        first, count = routes[route]
        assert count == 7
        layers.update(zip(range(first, first + count), source_layers(vita, bank, data), strict=True))
        print(f"{bank}:8 route {route}, e{first}..e{first + count - 1}")
    assert len(layers) == 28
    assert Counter(x.blend for x in layers.values()) == {0: 16, 1: 11, 6: 1}
    assert sum(x.mesh == 284 for x in layers.values()) == 4
    return layers


def assets(args, layers):
    files = {key: data for key, _, data in members(args.arc)}
    pel = files[PREFIX + b"particles", 0x5A525C16]
    assert pel[:4] == b"PEL\0"
    pos = 16
    wanted = {}
    for index in range(word(pel, 12)):
        length = pel[pos]
        name = pel[pos+1:pos+1+length]
        pos += length + 2
        if index in layers:
            assert short(pel, pos + 48) == index and name == PREFIX + b"e%d" % index
            wanted[name, EFL] = index
        pos += 160
    assert len(wanted) == 28
    if args.before:
        old = {key: data for key, _, data in members(args.before)}
        assert files.keys() == old.keys()
        for key in files.keys() - wanted.keys():
            assert files[key] == old[key], key
        print(len(files) - len(wanted), "unchanged non-glow ARC entries")
    return files, {index: files[key] for key, index in wanted.items()}


class Models:
    """Supply the ARC's model lookup to the GU EFL loader without extracting it."""
    def __init__(self, files, path):
        self.files, self.path = files, path

    def __truediv__(self, name):
        assert name.endswith(".mod")
        key = name[:-4].replace("/", "\\").encode()
        assert self.files[key, 0x58A15856][:4] == b"MOD\0"
        assert self.files[key, 0x2749C8A8][:4] == b"MRL\0"
        return self.path


def check_clock(args, models, layers, efls, step):
    g = verify_skills.start(args.sdk)
    assert {0xA956D8, 0xA9958C, 0xC90380} <= set(g.hooks)
    load, _, draw = model_renderer(g, models, depth_scene=True)
    clock, point, targets, depth = (g.alloc(n) for n in (128, 16, 704, 64))
    g.put(0x2126764, clock)
    g.put(clock + 56, 0x3F800000 if step == 1 else 0x3F000000)
    g.put(draw.context + 480, targets)
    samples = draws = split = 0
    # 81F482A4 generates one transform per row. Try both GU list orders
    # with intentionally different random cursors for neighbouring EFLs.
    groups = {}
    for index in (layers if step == 1 else reversed(layers)):
        layer = layers[index]
        raw = efls[index]
        m = 48 + (word(raw, 52) >> 8)
        case = (layer.bank, index, layer.mesh)
        assert raw[m+80:raw.index(0, m+80)] == PREFIX + b"m%d" % layer.mesh, case
        assert raw[m+136:m+139] == b"FZF" and raw[m+139] & 0x40, case
        assert not raw[m+119] & 0x3C and raw[m+3] == layer.blend, case
        assert struct.unpack_from("<f", raw, m+140)[0] == layer.soft, case
        assert bool(short(raw, m+308)) == layer.scroll, case
        curve = m + short(raw, m+66)
        for j in range(raw[curve]):
            t = curve + 8 + 12*j
            assert raw[t:t+4] == raw[t+4:t+8], (case, "random RGBA endpoints")
        unit, child = g.alloc(416), g.alloc(528)
        g.run(0x9B8DF8, child)
        g.put(child + 244, load(raw))
        assert g.run(0x9BDA64, child) == 1
        gen = g.get(child + 496)
        group = None
        for meshes in ((32, 34), (368, 26, 121)):
            if layer.mesh in meshes:
                group = layer.bank, meshes
                assert raw[m+116:m+120] == b"FZR\0", case
                assert struct.unpack_from("<HH", raw, m+124) == (meshes.index(layer.mesh), len(meshes))
                assert raw[m+139] & 0x11 == 1  # X mirror without a mesh window
                cursor = (index - min(i for i, l in layers.items() if l.bank == layer.bank))
                g.put(gen + 72, 3 + 7 * cursor)
                g.put(gen + 76, 7 + 17 * cursor)
        g.put(child + 280, g.get(child + 280) | 0x01000000)
        for offset in (28, 248, 256):
            g.put(child + offset, 0x3F800000)
        g.put(unit + 336, child)
        # Use GU's scene clock, including the birth frame and expiry boundary.
        end = layer.delay + layer.life
        birth_scale = None
        for tick in range(0, end + 2, step):
            g.run(0x32A45C, unit, point, 0)
            g.run(0x9B90F8, child)
            if tick == 0 and group:
                node = g.get(gen + 176)
                scales = struct.unpack("<3f", g.cpu.mem_read(node + 272, 12))
                assert len(set(scales)) > 1, case
                groups.setdefault(group, []).append((scales, g.half(node + 258) & 1))
            g.put(targets + 640, depth)
            live = draw(gen)
            g.put(targets + 640, 0)
            fallback = draw(gen)
            if not tick % 2:
                rgba, uv, size = layer.samples.get(tick, ((0, 0, 0, 0), None, None))
                assert len(live) == int(rgba[3] != 0), (case, tick, rgba, live)
                if live:
                    actual = (*live[0].rgb, live[0].alpha)
                    assert max(abs(a-b) for a, b in zip(actual, rgba)) <= 1, (
                        case, tick, "Vita", rgba, "GU", actual)
                    if layer.scroll:
                        assert dist(uv, live[0].uv) < 1e-5, (case, tick, uv, live[0].uv)
                    if size:
                        # Remove the fixed per-axis random factors at birth.
                        axes = (live[0].basis_x, live[0].basis_y, live[0].normal)
                        lengths = tuple(hypot(*axis) for axis in axes)
                        if tick == layer.delay:
                            birth_scale = tuple(n / abs(s) for n, s in zip(lengths, size))
                        expected = tuple(k * abs(s) for k, s in zip(birth_scale, size))
                        assert dist(lengths, expected) < .001, (case, tick, lengths, expected)
                    samples += 1
            if not live:
                assert not fallback
                continue
            packet, = live
            assert layer.delay <= tick < end and packet.blend == layer.blend, (case, tick)
            assert packet.volume == round(layer.soft * 4993) and not packet.flags & 0x18
            if layer.soft:
                check_fade(packet, *fallback)
                assert all(p.volume == 0 and not p.flags & 0x18 for p in fallback)
                split += 1
            else:
                assert fallback == live
            draws += 1
    assert samples == 202 and len(groups) == 8
    for (bank, meshes), seeds in groups.items():
        assert len(seeds) == len(meshes) and len(set(seeds)) == 1, (bank, meshes, seeds)
        assert groups[bank, (32, 34)][0] != groups[bank, (368, 26, 121)][0]
    print(f"{60 // step} Hz: 28 layers, 8 shared birth groups, {samples} even-frame RGBA matches, "
          f"{draws} depth-map draws, {split} soft-particle fallback pairs")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to enable validation")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arc", type=Path, help="Packaged Adam sa.arc")
    parser.add_argument("sdk", type=Path, help="Standard 0-mhgu-sdk NRO")
    parser.add_argument("vita", type=Path, help="MHF-Z Vita ELF")
    parser.add_argument("effect", type=Path, help="MHF-Z PC dat/effect.bin")
    parser.add_argument("--before", type=Path, help="Check all other ARC entries against this archive")
    args = parser.parse_args()
    layers = reference(args)
    files, efls = assets(args, layers)
    for step in (1, 2):
        check_clock(args, Models(files, args.arc), layers, efls, step)
