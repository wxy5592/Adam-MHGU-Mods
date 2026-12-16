"""Replay PC effect 3013 through the original Vita weapon, emitter and particle code.

No GU data or generated tables are inputs. The host supplies a synthetic weapon
joint, deterministic RNG, empty task slots and a two-bank-frame scheduler step.
No GPU commands are submitted. Child age zero is the first update after init.
"""
import argparse
from hashlib import sha256
from math import dist, pi
from pathlib import Path
import struct
import sys

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(Path(__file__).resolve().parent), str(REPO / "plugins/great-sword-extreme/tests")]
from azure_pc import BANK, SELECTORS, tables_for
from verify_assets import MEM, Machine

VITA = "a9983efc46ef75bdc0d66e57913da7374d32224f5112ef64580849e4e0cd3be9"
ROUTES = {base + i: (weapon, reach)
          for weapon, base in ((4, 0), (3, 4), (0, 13), (7, 17), (6, 25), (2, 21))
          for i, reach in enumerate((1, 0, 3, 4))}


def source_trace(elf, effect, selector):
    """Return the first generation as trace[age][mesh], every two bank frames.

    argb is a packed int, rgba is a tuple of four bytes. uv, angle (local
    radians), parent_angle, position, scale and mirror are float tuples. The
    last sample per mesh (60 or 64) is alive=False with stale native registers.
    """
    return replay(machine(elf), tables_for(effect), selector)


def machine(elf):
    elf = Path(elf)
    if sha256(elf.read_bytes()).hexdigest() != VITA:
        raise ValueError("expected the reference MHF-Z Vita ELF")
    return Machine(elf, thumb=True)


def replay(m, tables, selector):
    obj, work, pac, src, actor, vt, pool, owner, local, world, stubs = (
        MEM + n * 0x10000 for n in range(1, 12))
    m.c.mem_write(obj, bytes(0xB0000))
    m.put(0x823D43DC, 0x823D43E0)
    m.put(0x82C3B320, world)

    def read(p, fmt):
        return struct.unpack("<" + fmt, m.c.mem_read(p, struct.calcsize("<" + fmt)))

    def word(p):
        return read(p, "I")[0]

    def write(p, fmt, *values):
        m.c.mem_write(p, struct.pack("<" + fmt, *values))

    # Keep all six PC tables byte-identical. Rebuild only the native pointers.
    bank = struct.pack("<7H14x", 4, *map(len, tables)) + b"".join(map(b"".join, tables))
    assert sha256(bank).hexdigest() == BANK
    m.c.mem_write(src, bank)
    m.put(pac + 4, src)
    p = src + 28
    for offset, rows in zip((28, 8, 12, 16, 20, 24), tables):
        m.put(pac + offset, p)
        p += sum(map(len, rows))

    # Original category selection. Stub joint inputs and capture the request.
    weapon, reach = ROUTES[selector]
    m.put(actor + 172, owner)
    m.put(actor + 28, local)
    write(owner + 3, "B", weapon)
    m.put(local + 88, reach)
    requests = []
    m.trap(0x81EC5CE0, lambda *_: 0)
    m.trap(0x8190C9FE, lambda out, *_: write(out, "16f", 1, 0, 0, 0, 0, 1, 0, 0,
                                            0, 0, 1, 0, 42, 44, 46, 1))
    m.trap(0x81E9805E, lambda out, *_: write(out, "3f", 0, 0, 0))
    m.trap(0x81EC5B28, lambda *_: 0)
    m.trap(0x81EC6168, lambda *args: requests.append(args))
    m.call(0x81E98734, actor)
    assert requests == [(actor, 3013, selector, 35)]
    assert read(actor + 56, "3f") == (42, 44, 46)

    # Parent position advances on every update. Rotate 90 degrees at the
    # second birth so that stale transforms on the older children are visible.
    m.put(actor + 304, vt)
    for offset, callback in (
        (0, lambda _, out, *_args: write(out, "3f", tick, 0, 0)),
        (8, lambda _, out, *_args: write(out, "3i", 0, yaw, 0)),
        (12, lambda *_: 0),
        (16, lambda _, out, *_args: write(out, "3f", 1, 1, 1)),
    ):
        m.put(vt + offset, stubs + offset + 1)
        m.trap(stubs + offset, callback)

    m.put(obj + 24, work)
    write(work + 24, "3f", 1, 1, 1)
    write(work + 48, "II", pac, selector)
    m.put(work + 72, actor)
    m.put(work + 84, 35)
    children = []

    def allocate(*_):
        child = pool + len(children) * 0x400
        children.append((tick, child))
        m.put(child + 24, child + 0x100)
        return child

    m.trap(0x81F818E2, allocate)
    # Supply opposite RNG parities for the two emitter rows, swap on each
    # generation. The actual random-range and mirror math runs in the ELF.
    m.trap(0x818FE0BE, lambda *_: 1 + ((len(children) % 5 + tick // 42) & 1))
    m.trap(0x81DBBF30, lambda *_: 0)
    m.trap(0x81DBACBE, lambda *_: 0)
    m.trap(0x818E2BDC, lambda *_: 0)
    m.trap(0x81919CAE, lambda *_: 0xFFFFFFFF)

    trace = {}
    births = []
    crossover = []
    for tick in range(0, 128, 2):
        yaw = 16384 if tick >= 42 else 0
        previous = len(children)
        m.call(0x81F482A4, obj)
        if len(children) != previous:
            births.append(tick)
            assert len(children) == previous + 5
            for _, child in children[previous:]:
                assert word(child + 36) == 0x81F4E47B
                m.call(0x81F4E47A, child)  # init via 81F4E06E
                assert read(child + 4, "B") == (1,)

        peaks = [0, 0, 0]
        for index, (birth, child) in enumerate(children):
            age, layer = tick - birth, index % 5
            life = 60 if layer == 0 else 64
            if age > life:
                continue
            m.call(0x81F4E47A, child)  # update via 81F4DD32
            w = word(child + 24)
            alive = read(child + 4, "B") == (1,)
            assert alive == (age < life), (selector, age, layer)
            mesh, argb = read(w + 136, "II")
            mirror = read(w + 36, "3f")
            parent = read(w + 96, "3f")
            if alive:
                if layer >= 2:
                    peaks[layer - 2] = max(peaks[layer - 2], argb >> 24)
                assert word(w + 272) == actor
                sign = -1 if (index // 5 + (layer != 0)) % 2 == 0 else 1
                assert mirror == (sign, 1, 1), (selector, tick, layer, mirror)
                assert dist(parent, (0, pi * yaw / 32768, 0)) < 1e-5
                x, y, z = read(w + 84, "3f")
                if yaw:
                    x, z = z, -x
                assert dist(read(child + 40, "3f"), (tick + x, y, z)) < 2e-5
            if birth == 0:
                trace.setdefault(age, {})[mesh] = dict(
                    argb=argb, rgba=tuple(argb >> n & 255 for n in (16, 8, 0, 24)),
                    uv=read(w + 144, "2f"), angle=read(w + 72, "3f"),
                    parent_angle=parent, position=read(child + 40, "3f"),
                    scale=read(w + 108, "3f"), mirror=mirror, alive=alive)
        if tick >= 16:
            crossover.append(peaks)
    # For each of the three flame meshes, one of the live generations
    # always carries alpha >= 191 after the initial fade-in. This is vertex
    # alpha only, not a lower bound on rendered pixel luminance.
    assert list(map(min, zip(*crossover))) == [191, 191, 191]
    assert births == [0, 42, 84, 126]
    assert [len(frame) for frame in trace.values()] == [5] * 31 + [4, 4]
    assert trace[42][370]["rgba"][3] == 255
    # Changing the parent's generation invalidates both old and young tasks.
    m.put(actor + 408, 1)
    m.call(0x81F482A4, obj)
    assert read(obj + 4, "B") == (1,)
    for _, child in children:
        if read(child + 4, "B") == (1,):
            m.call(0x81F4E47A, child)
            assert read(child + 4, "B") == (2,)
    return trace


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("elf", type=Path)
    parser.add_argument("effect", type=Path)
    args = parser.parse_args()
    emulator = machine(args.elf)
    tables = tables_for(args.effect)
    for route in SELECTORS:
        replay(emulator, tables, route)
    print("3013 Vita replay: 14 routes, births 0/42/84/126, lifetimes 60/64, "
          "shared X mirror, live joint transforms and parent invalidation OK")
