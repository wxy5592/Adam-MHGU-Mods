"""T139. Check Frontier thresholds, two GU arc return sites and coating."""
from pathlib import Path
import struct
import sys
import zlib

from unicorn import arm_const as arm

sys.path.insert(0, str(Path(__file__).parent))
from verify_hiden import api, start
from verify_assets import Machine, MEM
from verify_style import quest_entries
from verify_hiden_great import load_dat
from lion import prepare, write
import kenshin


def source(vita, dat):
    data = load_dat(dat)
    p = struct.unpack_from("<I", data, 1836)[0] + 4 * 32
    assert p == 0xE73800 and data[p:p+32] == struct.pack("<4f4i", .1, 1.3, 1.4, 0., 2, 1, 0, 0)
    # F137–140 = power, poison, paralysis and sleep. F1579 = fixed explosion,
    # F2212 = impact. These are the Frontier runtime bottle IDs.
    assert [data[0xBAD8E4 + 36 * (i - 137) + 8] for i in (137, 138, 139, 140, 1579, 2212)] == [1, 2, 3, 4, 5, 7]
    m = Machine(vita, True)
    actor, cfg, shot = MEM + 0x10000, MEM + 0x20000, MEM + 0x30000
    m.c.mem_write(cfg, data[p:p+32])
    m.put(0x82C3B320, MEM + 0x40000)
    m.put(0x82BB48C0, MEM + 0x50000)
    m.put(shot + 172, actor)
    m.c.mem_write(actor + 20, bytes((5, 1)))
    m.trap(0x817C3E88, lambda i, *_: cfg if i == 4 else 0)
    m.trap(0x8182C996, lambda a, w, *_: rank if (a, w) == (actor, 10) else 0)
    for fn in (0x817C45EC, 0x8172B7D8, 0x816BB474):
        m.trap(fn, lambda *_: 1)
    m.trap(0x816BC64C, lambda *_: 0)
    flags = []
    m.trap(0x8182D3DE, lambda obj, mask, *_: flags.append(-mask))
    m.trap(0x8182D3CC, lambda obj, mask, *_: flags.append(mask))

    def run(pc, end):
        m.c.emu_start(pc | 1, end, count=150)
        assert m.c.reg_read(arm.UC_ARM_REG_PC) == end

    for rank in range(5):
        for charge in range(4):
            m.put(actor + 2856, charge)
            assert m.call(0x81208B88, actor) == (3 if charge >= (1 if rank == 4 else 2) else 1)
        flags.clear()
        m.c.reg_write(arm.UC_ARM_REG_R7, actor)
        m.c.reg_write(arm.UC_ARM_REG_R8, shot)
        run(0x81E3197C, 0x81E3199A)
        assert flags == ([-17, 0x2000] if rank >= 2 else [])
        # Direct arrow and arc, after the nonzero/non-5 bottle branch.
        for pc, end, owner in ((0x81E30552, 0x81E305BA, arm.UC_ARM_REG_R8),
                               (0x81E9495C, 0x81E949B4, arm.UC_ARM_REG_R10)):
            m.c.reg_write(arm.UC_ARM_REG_R0, actor)
            m.c.reg_write(arm.UC_ARM_REG_R5, cfg)
            m.c.reg_write(owner, shot)
            m.c.reg_write(arm.UC_ARM_REG_S16, 0x3F800000)
            run(pc, end)
            value, = struct.unpack("<f", struct.pack("<I", m.c.reg_read(arm.UC_ARM_REG_S16)))
            assert abs(value - (1.4 if rank == 4 else 1.3)) < 1e-6
    print("Vita ranks 0–4, PC bottle IDs and row 4, arc input, flags and two raw multipliers passed")


def styles():
    for style in range(6):
        rows = list(quest_entries(f"w10_m{style}.arc"))
        raw, = (zlib.decompress(b) for _, k, b in rows if k == 0x4B4C2BD3)
        p = 601
        found = []
        for i in range(52):
            tag, _, size = struct.unpack_from("<HHI", raw, p)
            assert tag == 5
            if b"plcmd_w10_0x0010_017a" in raw[p:p+4+size]:
                found.append(2000 + i)
            p += 4 + size
        assert found == ([2003, 2004, 2010] if style in (0, 1, 4) else [])
        if found:
            cmd, = (zlib.decompress(b) for n, _, b in rows if n.endswith(b"w10_0x0010_017a"))
            assert struct.unpack_from("<I", cmd, len(cmd) - 28)[0] == 14
    print("Six GU w10 archives and ordinary arc command 17 (flag 14) passed")


def gu(sdk, reverse):
    g = prepare(start(sdk, reverse=reverse))
    kenshin.setup(g)
    _, change, rank = api(g)
    a, eq = g.actor, g.eq
    assert g.get(0x174E9E0 + 2024) == 0x11B88CC
    vt = g.get(a)
    g.put(vt + 2024, 0x11B88CC)
    limit = g.alloc(4)
    g.put(vt + 348, limit)
    g.stub(limit, lambda actor, key, *_: 4 if key == 28 else 0)
    g.stub(0x27BCD0, lambda *_: 1)
    write(g, eq + 1236, "B", 10)
    g.put(a + 12, 1)
    g.put(g.remote, vt)
    g.put(g.remote + 12, 2)
    write(g, g.lion_remote_eq + 1236, "B", 10)
    p, setup = g.alloc(5900), g.alloc(128)
    h = p + 5032
    g.put(p + 4972, setup)
    write(g, p + 5540, "ff", 1., 1.)
    g.run(0xE105C, 0x1853F30)
    g.put(0x1853F3C, 1)
    g.stub(0x4783C4, lambda *_: setup)
    # Neutral 1.0 arc parameter. Keep the GU charge and bottle tables live.
    g.stub(0x282870, lambda *_: g.cpu.reg_write(arm.UC_ARM_REG_S0, 0x3F800000))

    def child(actor, bottle, charge):
        g.cpu.mem_write(h, bytes(184))
        write(g, h + 56, "HB", 100, 1)
        write(g, setup + 4, "III", 53, 0, actor)
        write(g, setup + 40, "fIBBB", 1., bottle, charge, 1, 0)
        for i, v in ((4, p), (5, h), (7, p + 4972), (8, 1)):
            g.cpu.reg_write(arm.UC_ARM_REG_R0 + i, v)
        g.run(0x47BEEC, until=0x47BF2C)
        return g.half(h + 56), g.half(h + 80)

    def arc(actor, charge, expect):
        write(g, actor + 11124, "f", charge * 60.)
        assert g.run(0x11B88CC, actor) == charge
        for begin, end in [(0x11B21CC, 0x11B21F0), (0x11B2574, 0x11B25A4)]:
            g.put(actor + 5156, 0)
            g.cpu.reg_write(arm.UC_ARM_REG_R4, actor)
            g.run(begin, until=end)
            assert bool(g.get(actor + 5156) & (1 << 14)) == bool(charge)
        if not charge:
            return
        g.cpu.reg_write(arm.UC_ARM_REG_R4, actor)
        g.cpu.reg_write(arm.UC_ARM_REG_R7, 0)
        g.run(0x11B4E38, until=0x11B4F30)
        assert g.get(setup + 8) == (15 if expect >= 2 else 16)
        assert g.get(setup + 16) & 0xFFFF == expect << 8 | 1
        assert g.run(0x11B88CC, actor) == charge

    def shot(actor, bottle, kind=0):
        g.cpu.mem_write(h, bytes(184))
        g.put(h + 12, p)
        write(g, h + 16, "B", 2)
        g.put(h + 48, 0x200001)
        write(g, h + 56, "HB", 100, 1)
        write(g, h + 109, "B", 1)
        g.put(h + 112, actor)
        write(g, setup + 4, "III", 52, 0, actor)
        g.put(setup + 16, 0x100 | kind)
        g.put(setup + 32, 1 << 16)
        write(g, setup + 24, "fI", 1., bottle)
        g.run(0x4792FC, p)
        return g.half(h + 56), g.get(h + 72), g.half(h + 80)

    for value in (0, 1, 2, 3, 4, 0):
        assert change(10, value) and rank(10) == value
        full = value == 4
        for charge in range(4):
            arc(a, charge, 2 if charge == 1 and full else charge)
        # Compare the same charge on both sides. A higher charge still uses
        # its own native ailment row, independent of the 0.10 raw bonus.
        assert child(a, 1, 2)[0] == (240 if full else 225)
        assert child(a, 5, 1) == (110 if full else 100, 4)
        assert child(a, 5, 2) == (165 if full else 150, 6)
        for b in range(13):
            power, flags, status = shot(a, b)
            bonus = full and b in (0, 1, 5, 6, 7)
            assert power == {0: 130, 1: 150}.get(b, 100) + 10 * bonus, (value, b, power)
            if b in (5, 6, 7):
                assert (flags, status) == ({5: 2, 6: 4, 7: 1}[b], 13)
        if full:
            arc(g.remote, 1, 1)
            assert shot(g.remote, 1)[0] == 150
            assert shot(a, 1, 4)[0] == 100
            write(g, eq + 1236, "B", 6)
            assert shot(a, 1)[0] == 150
            write(g, eq + 1236, "B", 10)
    print("GU input modes, raw power, coating/status split, rank, remote and weapon isolation passed", reverse)


if __name__ == "__main__":
    sdk, vita, dat = map(Path, sys.argv[1:])
    source(vita, dat)
    styles()
    for reverse in (False, True):
        gu(sdk, reverse)
    for failure in ("missing", "rejected"):
        for site in (0x11B4E48, 0x11B4EC4, 0x11B7C24):
            g = start(sdk, **{failure: site})
            write(g, g.eq + 1236, "B", 10)
            read, change, rank = api(g)
            assert change(10, 4) and read(10) == 4 and not rank(10)
            assert change(10, 3) and rank(10) == 3
    print("Missing or rejected arc and coating hooks leave Expert and Master active")
