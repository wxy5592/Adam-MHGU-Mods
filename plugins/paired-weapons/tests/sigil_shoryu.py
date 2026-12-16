"""82/1 昇龍弓. Run the six timed melee hits, SDT lookup and additive Vita bonus."""
from pathlib import Path
import struct
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
from azure_lance import arguments, scene, quest_entries
from azure_source import Machine, MEM, load_dat
from sigil_sonic import sdt


def source(args):
    data, rows = load_dat(args.dat), sdt(args.dat)
    table, = struct.unpack_from("<I", data, 0x72C)
    _, family, count, _, start, _, _, values, size = struct.unpack_from("<4H5I", rows)
    assert (family, count, size) == (0, 271, 8)
    assert struct.unpack_from("<4f4i", rows, values) == (0, 0, 0, 0, 5, 5, 5, 10)
    m = Machine(args.vita, True)
    bank, actor, ctx, root = (MEM + i*65536 for i in range(1, 5))
    m.put(0x82BB48C0, bank)
    m.put(0x823D43DC, 0x823D43E0)
    header, = struct.unpack_from("<I", data, 16)
    m.put(bank + 16, bank + 2048)
    m.c.mem_write(bank + 2048, data[header:header + 0x294])
    m.put(bank + 0x72C, bank + 4096)
    m.c.mem_write(bank + 4096, data[table:table + 256*32])
    m.put(0x82C37C28, 1)
    m.put(0x82BB48D0, root)
    m.c.mem_write(root, rows[:28])
    m.put(root + 8, root + 4096)
    m.put(root + 20, root + 512)
    m.c.mem_write(root + 4096, rows[start:start + count*40])
    m.c.mem_write(root + 512, rows[values:values + size*32])
    for i, row in enumerate((174, 175, 120, 212, 121)):
        assert m.c.mem_read(0x82585A86 + (42+i)*8, 8) == struct.pack("<4H", 110+i, 82, 1, 0)
        assert struct.unpack_from("<4f4I", data, table + (110+i)*32) == (1., 1., 0., 0., row, 0, 0, 0)

    # Feed a game clock to 817330BA through 8120E0F2. Run the real 81DBC2E2
    # record constructor, only substituting the allocator and input/pose callbacks.
    clips, issued = [], []

    def allocate(pool, *_):
        assert pool == 0
        hit = MEM + 0x50000 + 512*len(issued)
        issued.append((tick, hit))
        return hit

    m.trap(0x81DBAD70, allocate)
    for fn in (0x81815D60, 0x81816422, 0x81815F30, 0x81818BF8, 0x8182DFB6, 0x81817886):
        m.trap(fn, lambda *_: 0)
    m.trap(0x8183E574, lambda _, clip, blend, frame: clips.append((clip, blend, frame)))
    m.c.mem_write(actor + 3, b"\x0a")
    m.c.mem_write(actor + 20, b"\x18")
    m.c.mem_write(actor + 1734, b"\x04")
    m.put(actor + 468, 1)
    m.call(0x8120E0F2, actor)
    assert clips == [(1421, 2, 0)]
    m.c.mem_write(actor + 1734, b"\x00")
    for tick in range(65):
        m.c.mem_write(actor + 476, struct.pack("<4f", tick, 1, 0, 80))
        m.call(0x8120E0F2, actor)
    assert [(tick, *struct.unpack("<2H2xB", m.c.mem_read(hit + 4, 7))) for tick, hit in issued] == [
        (42, 0, 174, 4), (46, 0, 175, 4), (52, 0, 120, 4),
        (54, 0, 120, 4), (56, 0, 212, 4), (58, 0, 121, 4)]
    m.put(ctx + 996, 1)
    m.trap(0x81818BF8, lambda *_: ctx)
    m.trap(0x816D6482, lambda a, kind, param, _: int(enabled and (a, kind, param) == (actor, 82, 1)))
    for (_, hit), base, boosted in zip(issued, (12, 12, 10, 10, 10, 31), (17, 17, 15, 15, 15, 41)):
        row, = struct.unpack("<H", m.c.mem_read(hit + 6, 2))
        assert struct.unpack_from("<H", rows, start + 40*row + 4) == (base,)
        for enabled, owner, source_id, present in ((1, 0, 0, 1), (0, 0, 0, 1), (1, 1, 0, 1),
                                                    (1, 0, 1, 1), (1, 0, 0, 0)):
            m.put(hit + 4, row << 16 | source_id)
            m.put(hit + 108, base)
            m.put(hit + 344, 0)
            m.c.mem_write(actor + 16, bytes([owner]))
            assert m.call(0x81EC6C8C, hit, 0) == 1
            if not present:
                m.put(hit + 372, 0)
            m.call(0x816D82B4, actor, hit)
            assert m.c.mem_read(hit + 108, 2) == struct.pack("<H", base)
            m.call(0x816D8690, hit)
            on = enabled and not owner and not source_id and present
            assert m.c.mem_read(hit + 108, 2) == struct.pack("<H", boosted if on else base)
            flags, = struct.unpack("<I", m.c.mem_read(hit + 344, 4))
            assert bool(flags & 0x10000000) == on
    print("Vita 82/1: motion 1421, six timed hits, coating snapshot and 30 SDT flag/power cases passed.")


def check(args):
    source(args)
    s = scene(args, 10)
    g = s.g
    assert struct.unpack_from("<I", s.hdp, 8) == (4,)
    lmt = next(zlib.decompress(raw) for name, kind, raw in quest_entries("w10.arc")
               if kind == 0x76820D81 and name.endswith(b"w10"))
    assert struct.unpack_from("<I", lmt, 8 + 121*4) == (0,)
    for row, (delay, duration, power, flags, calls) in enumerate((
            (26, 6, 10, 0, (0x11B4138, 0x11B425C)),
            (28, 6, 24, 0, (0x11B4390,)),
            (0, 20, 24, 3, (0x11B56E4, 0x11B57BC)),
            (13, 10, 30, 0, (0x11B6D38, 0x11B6E8C)))):
        for pc in calls:
            assert g.get(pc) == 0xEB000000 | ((0x2B7240 - pc - 8) >> 2 & 0xFFFFFF)
            arg = pc - (12 if g.get(pc - 4) != (0xE3A03000 | flags) else 8)
            assert g.get(arg) == 0xE3A02000 | row and g.get(arg + 4) == 0xE3A03000 | flags
        assert struct.unpack_from("<3H", s.hdp, 16 + row*56) == (delay, duration, power)
        g.run(0x2B7240, s.actor, 0, row, flags)
        # The fresh native bow hunter fixture also applies a 1.3 factor at issue.
        assert g.half(s.hit + 56) == (13, 31, 31, 39)[row]
    print("GU w10: all four native HDPs preserved. No six-hit action at LMT slot 121.")


if __name__ == "__main__":
    check(arguments())
