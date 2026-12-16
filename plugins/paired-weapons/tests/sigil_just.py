"""71 / 232. Compare the Frontier timing rows with GU w06's firing state.
This is a source and compatibility probe. It installs no replacement window.
"""
import argparse
from pathlib import Path
import struct
import sys

from unicorn import arm_const as arm
sys.path.insert(0, str(Path(__file__).resolve().parent))
from azure_source import Machine, MEM, REPO, load_dat


def bits(f):
    return struct.unpack("<I", struct.pack("<f", f))[0]


def source(vita, dat):
    m = Machine(vita, True)
    data = load_dat(dat)

    def word(off):
        return struct.unpack_from("<I", data, off)[0]

    bank, actor, ctx, tab, out = (MEM + 0x10000*i for i in range(1, 6))
    m.put(0x82BB48C0, bank)
    m.put(0x82C35D10, ctx)
    for j, (off, n) in enumerate(((0x10, 0x300), (0x72C, 138*32))):
        dest = MEM + 0x60000 + j*0x10000
        m.put(bank + off, dest)
        m.c.mem_write(dest, data[word(off):word(off)+n])

    def bands(i):
        return struct.unpack_from("<3i", data, word(0x72C) + i*32 + 16)

    assert bands(0) == (14, 18, 4) and bands(137) == (14, 22, 0)
    assert bands(2) == (16, 4, 16)
    count, = struct.unpack_from("<H", data, word(0x10)+596)
    assert count == 24
    m.put(bank+0x66C, tab)
    base, extended = struct.unpack_from("<II", data, word(0x66C))
    for j, ptr in enumerate((base, extended)):
        dest = tab + 0x1000 + j*0x1000
        m.put(tab + 4*j, dest)
        m.c.mem_write(dest, data[ptr:ptr+count*40])

    # All changes within the two 24-row tables must be accounted for.
    cases = ((1401, 50), (1405, 24), (1408, 80))
    for i in range(count):
        original = list(struct.unpack_from("<20H", data, base + 40*i))
        motion, start = cases[i//8]
        assert original[3] == motion
        if original[11] in (75, 79, 82, 83):
            assert (original[5], original[9]) == (start, start+16)
            original[9] += 8
        elif original[11] == 71 and original[4] == 0:
            assert original[5] == start+16
            original[5] += 8
        assert tuple(original) == struct.unpack_from("<20H", data, extended + 40*i)

    # Stub ownership, skill 523 and the current mode only. Run 817C434C,
    # 811D9E9C, 817C3E88 and 811DB9A8 inside the retail ELF.
    m.trap(0x816D699A, lambda x, k, y, _: int((x, k, y) == (actor, 71, 1) and on))
    m.trap(0x8114690C, lambda *_: 0)
    m.trap(0x8182C996, lambda *_: 4)
    m.trap(0x8182E6D2, lambda x, mask, en, _: flags.append((mask, en)))
    for on in (False, True):
        assert m.call(0x817C434C, actor) == int(on)
        for motion, start in cases:
            m.put(actor+812, motion)
            assert m.call(0x811D9E9C, out, actor) == 1
            assert struct.unpack("<H", m.c.mem_read(out, 2))[0] == start
            for frame in range(-1, 39):
                flags = []
                m.put(ctx+464, frame & 65535)
                value = m.call(0x811DB9A8, actor)
                assert flags[-1] == (0x1000000, value)
                assert value == int(16 <= frame < 20)
    print("Vita/PC 71: three +8 action ends, 14/18/4 -> 14/22/0, perfect [16,20) unchanged")


def native():
    m = Machine(REPO / "mhgu/main.elf")
    actor = MEM + 0x20000
    shots = []
    for pc in (0x27BCD0, 0x1194458, 0x950BCC, 0x282780, 0x281998, 0x282348, 0x2E9B7C):
        m.trap(pc, lambda *_: 0)
    m.trap(0x2FF984, lambda *_: 1)
    m.trap(0x1193FFC, lambda *regs: shots.append((regs, m.c.reg_read(arm.UC_ARM_REG_S0))))
    m.put(actor+1284, bits(120.))
    m.put(actor+5332, bits(1.))
    m.put(actor+9478, 16)
    # Enter after the animation request, freeze end-of-motion and record
    # launch arguments. The real 280E4C tests the animation tick.
    for act in (100, 101, 102, 107, 108, 109):
        m.put(actor+9482, act)
        for frame in range(1, 110):
            m.put(actor+4, 0x100)
            m.put(actor+5328, bits(frame-1))
            shots.clear()
            m.call(0x118D334, actor)
            assert len(shots) == int(frame >= 4), (act, frame, shots)
            if shots:
                assert shots[0][1] == bits(1.)
                m.call(0x118D334, actor)
                assert len(shots) == 1

    # Give the gun a rapid-fire round at +1112. Two projectiles remain
    # after the first launch. No input is pressed in any of these frames.
    vt = actor+0x5000
    m.put(actor, vt)
    m.put(vt+1112, vt+0x1000)
    m.trap(vt+0x1000, lambda *_: 1)
    for act, threshold in enumerate((26, 26, 34, 26), 103):
        m.put(actor+9482, act)
        for frame in range(1, 110):
            m.put(actor+4, 0x02000200)
            m.put(actor+5328, bits(frame-1))
            m.call(0x118D334, actor)
            stage, = struct.unpack("<I", m.c.mem_read(actor+4, 4))
            assert stage >> 24 == (1 if frame >= threshold else 2)
    print("GU 118D334/118E534: single shot at 4, automatic chain at 26/26/34/26, no upper window")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vita", type=Path)
    parser.add_argument("dat", type=Path)
    args = parser.parse_args()
    source(args.vita, args.dat)
    native()
