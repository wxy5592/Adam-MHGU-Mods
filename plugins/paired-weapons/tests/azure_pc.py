"""Independent PC effect.bin baseline for Azure, without using compiled GU assets."""
import argparse
from dataclasses import dataclass
from hashlib import sha256
from math import radians
from pathlib import Path
from struct import unpack_from as unpack
from typing import NamedTuple

SELECTORS = (0, 1, 2, 3, 6, 7, 15, 16, 19, 20, 27, 28, 23, 24)
EFFECT = "16906745b8fc12172806a4c6877fac2ac11b0440a8c3fc8410dfe79277480d6b"
BANK = "4456ef10b9c6db29284e465a8338a12f50ebdde9d7627a235127fad3f7dc6e4a"


def member(data, i):
    offset, size = unpack("<II", data, 4 + 8*i)
    assert i < word(data, 0) and offset + size <= len(data)
    return data[offset:offset+size]


def short(data, offset):
    return unpack("<H", data, offset)[0]


def word(data, offset):
    return unpack("<I", data, offset)[0]


def vec(data, offset):
    return unpack("<3f", data, offset)


def jkr(data):
    # This effect.bin only needs Huffman-over-LZ. Keep the PC data in memory.
    magic, version, kind, offset, size = unpack("<4sHHII", data)
    assert (magic, version, kind) == (b"JKR\x1a", 0x108, 4)
    root = short(data, offset)
    tree = unpack(f"<{2*(root-255)}H", data, offset + 2)

    def bits(stream):
        for value in stream:
            for i in range(7, -1, -1):
                yield (value >> i) & 1

    payload = bits(data[offset + 2 + 4*(root-255):])

    def symbols():
        while True:
            node = root
            while node >= 256:
                node = tree[(node-256)*2 + next(payload)]
            yield node

    chars = symbols()
    flags = bits(chars)
    output = bytearray()
    while len(output) < size:
        if not next(flags):
            output.append(next(chars))
            continue
        if not next(flags):
            length = 3 + 2 * next(flags) + next(flags)
            distance = next(chars) + 1
        else:
            hi = next(chars)
            distance = ((hi & 31) << 8) + next(chars) + 1
            if hi >> 5:
                length = (hi >> 5) + 2
            elif not next(flags):
                length = 10 + sum(next(flags) << i for i in range(3, -1, -1))
            else:
                code = next(chars)
                if code == 255:
                    output.extend(next(chars) for _ in range(distance + 26))
                    continue
                length = code + 26
        for _ in range(length):
            output.append(output[-distance])
    assert len(output) == size
    return bytes(output)


def sample(keys, age):
    t0, a = keys[0]
    for t1, b in keys[1:]:
        if age <= t1:
            weight = (age - t0) / (t1 - t0)
            return tuple(x + (y - x) * weight for x, y in zip(a, b))
        t0, a = t1, b
    return a


class Sample(NamedTuple):
    rgba: tuple
    uv: tuple
    scale: tuple
    rotation: tuple


@dataclass(frozen=True)
class Layer:
    selector: int
    emitter: int
    definition: int
    mesh: int
    life: int
    position: tuple
    spread: tuple
    rotation_range: tuple
    scale_range: tuple
    blend: int
    color: tuple
    scale: tuple
    rotation: tuple
    uv_speed: tuple

    def sample(self, age):
        """Local age in 60 Hz bank frames. Center of the random ranges.

        Compare native Frontier ticks at even ages. Odd ages interpolate
        between ticks for the GU model draw. UV is an offset, zero for mode 0.
        """
        assert 0 <= age <= self.life
        return Sample(tuple(int(v) for v in sample(self.color, age)),
                      tuple(age * speed for speed in self.uv_speed),
                      sample(self.scale, age), sample(self.rotation, age))


def tables_for(path):
    """Read PC PAC[18], find 3013 by name and resolve the 14 five-layer routes."""
    raw = Path(path).read_bytes()
    if sha256(raw).hexdigest() != EFFECT:
        raise ValueError("expected the reference MHF-Z PC effect.bin")
    banks = jkr(member(raw, 18))
    directory = member(banks, 0)
    slot, = [i for i in range(short(directory, 2))
             if unpack("<HH", directory, 4 + 4*i) == (1, 3013)]
    bank = member(banks, slot + 1)
    assert slot == 9 and sha256(bank).hexdigest() == BANK
    assert unpack("<7H", bank) == (4, 81, 45, 33, 16, 25, 0)
    # 81F46CE6: six consecutive fixed-size arrays after the 28-byte header.
    offset = 28
    tables = []
    for n, stride in zip(unpack("<6H", bank, 2), (112, 24, 16, 16, 56, 140)):
        tables.append([bank[offset+i*stride:offset+(i+1)*stride] for i in range(n)])
        offset += n*stride
    return tables


def load_layers(path):
    return parse_layers(tables_for(path))


def parse_layers(tables):
    emitters, vectors, colors, _, definitions, _ = tables
    output = []
    for selector in SELECTORS:
        matched = [(i, row) for i, row in enumerate(emitters) if short(row, 80) == selector]
        assert [short(r, 78) for _, r in matched] == [0, 0, 40]
        assert short(matched[-1][1], 76) == 0xffff
        start = len(output)
        for i, row in matched[:-1]:
            assert word(row, 84) == 6 and short(row, 88) == 1
            rate, = unpack("<f", row, 92)
            assert rate == (0.0 if short(row, 76) == 0 else 2.0)
            rate = int(rate) or 1
            for j, definition in enumerate(definitions):
                if short(definition, 4) != short(row, 76):
                    continue
                assert word(definition, 0) == 0x24
                assert all(short(definition, k) == 0 for k in (10, 14, 16, 34, 36))
                base = vec(row, 48)
                rot = vec(row, 24)
                sid, rid = short(definition, 18), short(definition, 38)
                scale = tuple((word(k, 12)*rate, tuple(a*b for a, b in zip(base, vec(k, 0))))
                              for k in vectors if k[18] == sid) or ((0, base),)
                rotation = tuple((word(k, 12)*rate, tuple(a+radians(b) for a, b in zip(rot, vec(k, 0))))
                                 for k in vectors if k[18] == rid) or ((0, rot),)
                color = tuple((word(k, 0)*rate, tuple(k[8:12])) for k in colors
                              if k[6] == short(definition, 32))
                assert color and color[0][0] == 0
                # 81F4BAA4: modes 2 and 3 use signed U and V periods.
                mode = definition[22]
                assert mode in (0, 2, 3)
                uv = tuple(0.5/(period*rate) if mode == axis else 0.0
                           for axis, period in enumerate(unpack("<ii", definition, 24), start=2))
                output.append(Layer(selector, i, j, short(definition, 8),
                                    short(definition, 12)*rate, vec(row, 0), vec(row, 12),
                                    vec(row, 36), vec(row, 60), definition[21],
                                    color, scale, rotation, uv))
        assert len(output) == start + 5
    return output


def check(layers):
    assert len(layers) == 70
    for i, layer in enumerate(layers):
        slot = i % 5
        group = 2 if layer.selector in (23, 24) else 1 if layer.selector in (6, 7) else 0
        meshes = ((363, 365, 364, 366, 370), (363, 368, 367, 369, 370), (363, 444, 443, 445, 370))
        assert layer.mesh == meshes[group][slot]
        assert layer.life == (60, 64, 64, 64, 64)[slot]
        assert layer.uv_speed == ((0, 1/240), (0, 0), (0, 1/120), (-1/160, 0), (-1/480, 0))[slot]
        assert layer.blend == (1, 2, 1, 1, 1)[slot]
        assert layer.sample(layer.life).rgba[3] == 0
        if slot >= 2:
            assert [layer.sample(t).rgba[3] for t in (0, 8, 16, 48, 56, 64)] == [0, 127, 255, 255, 127, 0]
        if slot == 4:
            assert layer.sample(64).rotation[2] - layer.sample(0).rotation[2] == radians(180)
    print("PC 3013: verified 14 selectors, 70 layers, signed UV, local rotation and RGBA timing")


def check_vita(layers, elf, tables):
    """Feed PC 3013 rows to the original Vita colour, vector and UV routines."""
    import struct
    import sys
    from math import dist
    from unicorn import arm_const as arm
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "great-sword-extreme/tests"))
    from verify_assets import Machine, MEM
    m = Machine(elf, True)
    m.put(0x823D43DC, 0x823D43E0)
    state, obj, entry, ckeys, vkeys = (MEM + n * 0x1000 for n in range(1, 6))
    emitters, vectors, colors, _, definitions, _ = tables
    checked = 0
    for layer in layers:
        source = definitions[layer.definition]
        row = emitters[layer.emitter]
        m.c.mem_write(entry, source)
        m.put(obj + 164, entry)
        m.put(obj + 156, word(row, 92))
        m.c.mem_write(obj + 144, bytes(8))
        records = [k for k in colors if k[6] == short(source, 32)]
        m.c.mem_write(ckeys, b"".join(records))
        # 81F4DD32 retires at life, evaluates all curves, then increments by two.
        for age in range(0, layer.life, 2):
            expected = layer.sample(age)
            m.c.reg_write(arm.UC_ARM_REG_S0, word(row, 92))
            packed = m.call(0x81F46AB6, ckeys, len(records), word(records[-1], 0), age)
            rgba = tuple((packed >> shift) & 255 for shift in (16, 8, 0, 24))
            assert max(abs(a-b) for a, b in zip(expected.rgba, rgba)) <= 1, (age, layer, rgba)
            m.put(state + 8, age)
            m.call(0x81F4BAA4, state, obj)
            uv = unpack("<ff", m.c.mem_read(obj + 144, 8))
            assert dist(expected.uv, uv) < 0.000001, (age, layer, uv)
            for offset in (18, 38):
                key = short(source, offset)
                if not key:
                    continue
                records_v = [k for k in vectors if k[18] == key]
                m.c.mem_write(vkeys, b"".join(records_v))
                m.c.reg_write(arm.UC_ARM_REG_S0, word(row, 92))
                m.call(0x81F4784A, vkeys, len(records_v), word(records_v[-1], 12), age)
                actual = [unpack("<f", struct.pack("<I", m.c.reg_read(arm.UC_ARM_REG_S0+i)))[0]
                          for i in range(3)]
                if offset == 18:
                    scaled = [a*b for a, b in zip(actual, vec(row, 48))]
                    assert dist(scaled, expected.scale) < 0.00001, (age, layer, scaled)
                else:
                    angles = [a+radians(b) for a, b in zip(vec(row, 24), actual)]
                    assert dist(angles, expected.rotation) < 0.00001, (age, layer, angles)
            checked += 1
    print(f"Vita 81F46AB6/81F4BAA4/81F4784A: {checked} native ticks agree with PC 3013")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("effect", type=Path)
    parser.add_argument("--vita", type=Path)
    args = parser.parse_args()
    tables = tables_for(args.effect)
    layers = parse_layers(tables)
    check(layers)
    if args.vita:
        check_vita(layers, args.vita, tables)
