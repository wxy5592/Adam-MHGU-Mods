"""61/1 振り抜き. Distinguish the Frontier wind-up and swing from GU vertical III."""
import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from azure_lance import arguments, quest_entries, scene
from azure_source import Machine, MEM, load_dat
from sigil_sonic import sdt


def source(args):
    data = load_dat(args.dat)
    table, = struct.unpack_from("<I", data, 0x72C)
    assert data[table + 52*32:table + 53*32] == struct.pack("<4f4I", 1.3, 1.2, 0., 0., 139, 0, 0, 0)
    rows = sdt(args.dat)
    start, = struct.unpack_from("<I", rows, 8)
    m = Machine(args.vita, True)
    assert m.c.mem_read(0x82585A86 + 24*8, 8) == struct.pack("<4H", 52, 61, 1, 0)
    bank, actor, hit, ctx = (MEM + i*65536 for i in range(1, 5))
    m.put(0x82BB48C0, bank)
    header, = struct.unpack_from("<I", data, 16)
    m.put(bank + 16, bank + 2048)
    m.c.mem_write(bank + 2048, data[header:header + 0x294])
    m.put(bank + 0x72C, bank + 4096)
    m.c.mem_write(bank + 4096, data[table:table + 256*32])
    m.put(0x823D43DC, 0x823D43E0)
    m.put(ctx + 996, 1)
    m.trap(0x81817886, lambda *_: 0)
    m.trap(0x81818BF8, lambda *_: ctx)
    m.trap(0x816D6482, lambda a, kind, param, _: int((a, kind, param) == (actor, 61, 1)))
    m.trap(0x8182DFB6, lambda *_: 0)
    m.trap(0x8182B54E, lambda *_: 1)
    m.trap(0x8182B4AA, lambda *_: 1)
    m.trap(0x817C5C40, lambda *_: 0)
    events = []
    m.trap(0x8183E574, lambda _, clip, blend, frame: events.append(("clip", clip, frame)))
    m.trap(0x81DBC114, lambda _, row, *_args: events.append(("hit", row)))
    m.trap(0x8182D1D8, lambda _, group, act, mode: events.append(("act", group, act, mode)))
    for state, ticks, expected in (
            (9, 1, [("clip", 1411, 0), ("hit", 32)]),
            (19, 2, [("clip", 1413, 0), ("clip", 1411, 32), ("hit", 32)]),
            (24, 2, [("clip", 1423, 0), ("act", 1, 31, 4)]),
            (31, 1, [("clip", 1424, 0), ("hit", 139)])):
        events.clear()
        m.c.mem_write(actor + 5, b"\0")
        m.c.mem_write(actor + 20, bytes([state]))
        for _ in range(ticks):
            m.call(0x811E2C3E, actor)
        assert events == expected, (state, events)
    for row, initial, final in ((32, (32, 8, 100, 80), (100, 80)),
                                (139, (54, 10, 100, 50), (130, 60))):
        pos = start + row*40
        delay, duration, power = struct.unpack_from("<3H", rows, pos)
        ko = rows[pos + 33]
        assert (delay, duration, power, ko) == initial
        m.put(hit + 4, row << 16)
        m.put(hit + 108, power)
        m.c.mem_write(hit + 137, bytes([ko]))
        m.put(hit + 344, 0)
        assert m.call(0x816D82B4, actor, hit) == int(row == 139)
        assert m.c.mem_read(hit + 108, 2) == struct.pack("<H", final[0])
        assert m.c.mem_read(hit + 137, 1) == bytes([final[1]])
        assert m.c.mem_read(hit + 344, 4) == struct.pack("<I", int(row == 139) << 19)
    print("Vita 61/1: 1423 -> 1424 / SDT 139 gets 130/60. 1413 -> 1411 / SDT 32 stays 100/80.")


def check(args):
    source(args)
    s = scene(args, 2)
    g = s.g
    # GU 11705F0 -> 2A8D10. +20 points to the 2B7240 hit and flag pair.
    assert (g.get(0x18247E8), g.get(0x18247E8 + 20)) == (5113, 0)
    assert (g.get(0x1824848), g.get(0x1824848 + 8), g.get(g.get(0x1824848 + 20))) == (5111, 32, 3)
    assert (g.get(0x1824800), g.get(g.get(0x1824800 + 20))) == (5111, 27)
    lmt = next(zlib.decompress(raw) for name, kind, raw in quest_entries("w02.arc")
               if kind == 0x76820D81 and name.endswith(b"w02"))
    for clip, length in ((5111, 159), (5113, 29), (5123, 0), (5124, 0)):
        ptr, = struct.unpack_from("<I", lmt, 8 + 4*(clip - 5000))
        assert (struct.unpack_from("<I", lmt, ptr + 8)[0] if ptr else 0) == length
    count, = struct.unpack_from("<I", s.hdp, 8)
    assert count == 112
    for row in range(count):
        offset = 16 + 56*row
        delay, duration, power = struct.unpack_from("<3H", s.hdp, offset)
        assert (delay, duration) != (54, 10)
        if row in (3, 27):
            assert (delay, duration, power, s.hdp[offset + 34]) == (34, 10, 90, 50)
            g.run(0x2B7240, s.actor, 0, row, 0)
            assert g.half(s.hit + 56) == 90
    print("GU w02: 5113 -> 5111+32 / HDP 3 and 5111 / HDP 27 preserved. 5123/5124 unpopulated.")


if __name__ == "__main__":
    check(arguments())
