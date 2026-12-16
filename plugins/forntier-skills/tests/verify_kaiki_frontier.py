"""Replay E522 from the PC tables and actual Vita Thumb blocks.

The skill queries, unrelated modifiers and the surrounding collision frame
are fixtures. The numerical branches and physical row update are native.
"""
from argparse import ArgumentParser
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from frontier_resistance import setup, arm, DATA, STOP


def main(elf, dat):
    vm, d, put, _, effects = setup(elf, dat, (0x8122A468, 0x8182B5C6, 0x8164DDE2,
                                             0x816BCF6E, 0x816D6A40))

    def u(off):
        return struct.unpack_from("<I", d, off)[0]

    row = struct.unpack_from("<17h", d, u(236) + 68 * 34)
    assert row == (220, -25, 0, -15, 0, -10, 0) + (15, 522) * 5
    for i, child in enumerate((495, 474, 71), 368):
        assert struct.unpack_from("<7I", d, u(1428) + 28*i) == (522, 1, child, 0, 0, 0, 0)
    assert [i for i in range(14) if d[u(1628)+i*228+1] == 2] == [1, 5, 10]
    assert u(1836)+32*79 == 0xE74160
    assert d[0xE74160:0xE74168] == struct.pack("<2f", .38, .42)
    # The PC directory has an extra word before this block.
    assert u(2480) == 0xC7A120
    put(DATA+2476, DATA+u(2480))
    for i in range(11):
        off = u(2480)+4*i
        put(DATA+off, DATA+u(off))
    for off in (16, 1836):
        put(DATA+off, DATA+u(off))
    hunter, monster, contact, frame, zone = 0x101000, 0x104000, 0x107000, 0x108000, 0x109000

    def reg(k, v):
        vm.reg_write(getattr(arm, 'UC_ARM_REG_'+k), v)

    def segment(start, end):
        reg('SP', STOP-256)
        vm.ctl_flush_tb()
        vm.emu_start(start | 1, end, count=1000)
        assert vm.reg_read(arm.UC_ARM_REG_PC) == end

    put(0x82C3B320, 0x10A000)
    effects.update([71, 474])
    for n, boosted, status, raw in [(1,1,1,1), (5,5,1,1), (10,11,4,2), (22,24,9,5),
                                     (30,33,12,7), (34,38,14,9), (40,45,17,11), (60,67,25,16)]:
        reg('S0', 0x3F800000)
        reg('R8', hunter)
        reg('R6', n)
        segment(0x8192E242, 0x8192E24A)
        assert vm.reg_read(arm.UC_ARM_REG_R0) == boosted
        segment(0x8192E24A, 0x8192E28E)
        assert vm.reg_read(arm.UC_ARM_REG_R0) == status
        reg('R4', 0)
        segment(0x8182FA72, 0x8182FAA4)
        assert vm.reg_read(arm.UC_ARM_REG_R4) == raw

    effects.add(495)
    put(frame+0x138, hunter)
    put(frame+0x13C, monster)
    put(frame+0x174, 1)
    put(contact, 1)
    put(contact+4, 1)
    put(contact+140, 9)

    def hit(w, flag, timer, state, extra=0):
        put(hunter, 1 | (w << 24))
        put(contact+124, flag)
        put(contact+348, extra)
        put(monster+0x890, timer)
        put(monster+0x828, state)
        reg('R7', hunter)
        reg('R10', contact)
        reg('R11', frame)
        segment(0x816FB22C, 0x816FB358)
        return vm.reg_read(arm.UC_ARM_REG_R8)

    poison = (20,1,13,13,12,1,10,11,15,10,1,10,11,12)
    paralysis = (10,1,10,7,7,1,2,7,7,9,1,6,7,6)
    for w in range(14):
        if w in (1, 5, 10):
            continue
        assert hit(w, 2, 10, 0) == (9+poison[w])*3//2
        assert hit(w, 4, 0, 4) == (9+paralysis[w])*6
        assert hit(w, 2, 0, 4) == hit(w, 4, 10, 0) == hit(w, 0x1000000, 10, 4) == 0
        assert hit(w, 2, 10, 0, 0x200000) == 13
        assert hit(w, 4, 0, 4, 0x200000) == 54
    effects.clear()
    assert hit(0, 2, 10, 0) == 0
    effects.add(495)
    for state, flag in [(2,1), (2,2), (0,1)]:
        vm.mem_write(zone, struct.pack('<5H', 0,30,45,70,15))
        put(monster+0x828, state)
        put(contact+124, flag)
        for k, v in [('R5',monster), ('R6',hunter), ('R9',zone), ('R10',0), ('R11',contact)]:
            reg(k,v)
        segment(0x816F838A, 0x816F83D0)
        delta = 10 if (state,flag) == (2,1) else 0
        assert struct.unpack('<5H', vm.mem_read(zone,10)) == (0,30+delta,45+delta,70+delta,15)
    print("E522 PC/Vita: 15 points, three children, status and raw, 11 melee rows and sleep passed")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("elf", type=Path)
    parser.add_argument("dat", type=Path)
    args = parser.parse_args()
    main(args.elf, args.dat)
