"""Replay sigil 74 against the supplied Vita ELF and the PC attack-cost table."""
import argparse
from ctypes import c_int32
from pathlib import Path
import struct
import sys
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT.parents[1] / "tools"), str(ROOT.parent / "great-sword-extreme/tests")]
from mhfz_dat import load_dat
from verify_assets import Machine, MEM


def check(elf, source):
    data = load_dat(source)
    params, = struct.unpack_from("<I", data, 1628)
    m = Machine(elf, True)
    actor, base, db, work, table = (MEM + n * 0x10000 for n in range(1, 6))
    m.put(0x82BB48C0, base)
    m.put(0x82C3B320, work)
    m.put(0x82C3B324, 0)
    m.put(base + 124, db)
    m.put(base + 1628, table)
    m.c.mem_write(table, bytes(data[params:params + 228 * 14]))
    m.put(actor + 1024, 6 << 8)  # melee equipment class, row zero
    m.trap(0x81843026, lambda *_: weapon)
    m.trap(0x816D5C58, lambda *_: 3)
    m.trap(0x823D20A0, lambda value, *_: abs(c_int32(value).value))
    order = list(m.c.mem_read(0x82585A80, 5))
    assert order == [2, 1, 0, 3, 4]
    # 81E98734 picks the selector by the resulting length code.
    for weapon, sigil, first in ((4, 1, 0), (3, 2, 4), (0, 3, 13),
                                 (7, 4, 17), (6, 5, 25), (2, 6, 21)):
        bank, = struct.unpack("<I", m.c.mem_read(0x82C7D008 + 4 * weapon, 4))
        effects = list(struct.iter_unpack("<HH", m.c.mem_read(bank, 20)))
        assert [effects[i] for i in order] == [(0, 0)] + [(3013, first + i) for i in range(4)]
        m.c.mem_write(actor + 3, bytes([weapon]))
        for start in range(8):
            m.put(db + 28, start)
            for count in range(4):
                # Nonmatching sigils must contribute neither reach nor cost.
                rows = b"".join(struct.pack("<8H", 74, 0, 0, sigil if i < count else 9, 0, 0, 0, 0)
                                for i in range(3))
                m.c.mem_write(actor + 2336, rows)
                length = m.call(0x816D8016, actor + 1024, actor + 2336)
                attack = m.call(0x816D81D4, actor, 100, 0, 0)
                expected = order[min(4, order.index(start) + count)] if start in order else start
                assert (length, attack) == (expected, 75 if start != expected else 100), (
                    weapon, start, count, length, attack)
    print("Vita 816D8016/816D81D4: six selector tables and 192 length/cost cases passed")


def check_assets(folder):
    routes = list(struct.iter_unpack("<HH", (folder / "routes.bin").read_bytes()))
    assert routes == [(i * 5, 5) for i in range(14)]
    data = (folder / "geometry.arc").read_bytes()
    magic, version, count = struct.unpack_from("<4sHH", data)
    assert (magic, version) == (b"ARC\0", 17)
    layers = {}
    for i in range(count):
        path, kind, packed, size, start = struct.unpack_from("<64s4I", data, 12 + 80 * i)
        name = path.rstrip(b"\0").decode().replace("\\", "/")
        assert name.startswith("effect/frontier_azure/")
        raw = zlib.decompress(data[start:start + packed])
        assert len(raw) == size & 0x1FFFFFFF
        if kind == 0x6D5AE854:
            assert raw[:4] == b"EFL\0" and struct.unpack_from("<f", raw, 12) == (60.,)
            life, = struct.unpack_from("<I", raw, 56)
            joint, = struct.unpack_from("<I", raw, 64)
            duration, = struct.unpack_from("<I", raw, 48 + (life >> 8) + 4)
            assert struct.unpack_from("<I", raw, 48 + joint + 100) == (0,)
            layers[int(name.rsplit("/e", 1)[1])] = duration
    assert layers == {i: (60, 64, 64, 64, 64)[i % 5] for i in range(70)}
    print("Six Azure weapons: fourteen 3013 routes, 70 layers, zero delay and native 60/64-frame lifetimes passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("elf", type=Path)
    parser.add_argument("mhfdat", type=Path)
    parser.add_argument("--assets", type=Path, default=ROOT / "target/azure")
    args = parser.parse_args()
    check(args.elf, args.mhfdat)
    check_assets(args.assets)
