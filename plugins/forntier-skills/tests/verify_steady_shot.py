"""T196. Compare PC/Vita parents, then run GU's real reload and recoil code."""
from pathlib import Path
import struct
import sys
from unicorn import arm_const as arm

sys.path.insert(0, str(Path(__file__).resolve().parent))

from verify_skills import start
from verify_levels import select
from verify_overview import PATH, record
from lion import write
import garou
import menu


def frontier(elf, dat):
    from frontier_resistance import setup
    from verify_lion_frontier import DATA
    vm, data, put, run, effects = setup(elf, dat, (0x81902A2C, 0x8181A892, 0x81741BF8, 0x8182B4AA))

    def ptr(off):
        return struct.unpack_from("<I", data, off)[0]

    row = struct.unpack_from("<H" + "hH"*8, data, ptr(0xEC) + 35*34)
    assert row[0] == 196 and row[7:13] == (10, 483, 15, 484, 20, 485)
    for i, child in enumerate((52, 53, 482)):
        parent = 483 + i
        put(0x101000 + parent*4, 207 + 2*i)
        put(0x101000 + parent*4 + 2140, 2)
        assert run(0x8102B1AE, 0x101000, parent, 0x105000, 16) == 2
        assert struct.unpack("<2H", vm.mem_read(0x105000, 4)) == (child, 186)

    actor = 0x102000
    for offset in (128, 160, 164, 252):
        put(DATA + offset, DATA + ptr(offset))
    vm.mem_write(actor+1025, b"\x07")
    put(0x82C3B320, 0x106000)
    put(actor+2870, 0)
    vm.mem_write(DATA+ptr(128)+28, bytes(5))
    for rank, effect in enumerate((0, 52, 53, 482)):
        effects.clear()
        if rank:
            effects.update((effect, 186))
        for index in range(53):
            burden = data[ptr(160) + index*4] - rank*2
            assert run(0x81847002, actor, index, 0) == (burden > 8) + (burden > 10)
        for item in (*range(103, 134), 1886, 13608):
            index = data[ptr(252)+item*36+8]
            vm.mem_write(actor+2584, struct.pack("<HH", item, 50))
            vm.mem_write(DATA+ptr(164)+index, b"\x04")
            run(0x818405C4, actor)
            assert vm.mem_read(actor+29, 1)[0] == 4 + int(rank > 0 and index not in (32, 52))
    print("Vita E483–485: six type-1 rows, 212 recoil and 132 chamber comparisons passed")


def setup(sdk, reverse=False):
    g = start(sdk, reverse=reverse)
    garou.setup(g)
    menu.set_lion(g, False)
    g.put(g.eq + 396, g.skills)
    g.src, g.out = g.alloc(1152), g.alloc(1152)
    g.put(g.eq + 400, g.src)
    g.put(g.eq + 1060, g.out)
    for i in (1, 3, 13, 21, 32, 33, 35, 65, 73):
        write(g, g.src + i*12 + 4, "BB", 1, 3)
    return g


def weapon(g, kind):
    write(g, g.eq + 1236, "B", kind)
    g.put(g.eq + 332, kind)
    write(g, g.eq + 362, "hhh", 0, 3, 9)


def set_rank(g, rank, slot=0):
    select(g, "稳射", f"稳射+{rank}" if rank else "关", slot)


def guns(g):
    a, eq = g.actor, g.eq
    g.put(a+11128, 1)
    write(g, a+11138, "4B", 3, 3, 3, 3)
    for kind in (6, 4):
        weapon(g, kind)
        for rank in (1, 2, 3, 0):
            set_rank(g, rank)
            cap = 3 + bool(rank)
            assert g.half(a+11140) & 255 == cap
            assert g.half(a+11138) == 0x303
            for native, amount in ((0, 0), (102, 3), (103, 2), (104, 1), (268, 2), (286, 2)):
                garou.skill(g, native, bool(native))
                for load in (0, 137, 308):
                    garou.skill(g, load, bool(load))
                    for base in (1, 7, 11):
                        write(g, eq+366, "h", base)
                        g.run(0xE7164, eq+4, a, 0, 0)
                        expected = max(0, base - max(rank*2, amount))
                        assert g.half(eq+858) == expected, (kind, rank, native, base, g.half(eq+858))
                        for i in (0, 1, 3, 13, 21, 32, 33, 35, 65, 73):
                            actual = g.cpu.mem_read(g.out+i*12+5, 1)[0]
                            assert actual == (3+bool(load or rank) if i else 0), (rank, i, actual)
                    garou.skill(g, load, False)
                garou.skill(g, native, False)
            # Equipment query outside E7164 and a separate hunter are unmodified.
            assert not g.run(0xE0DA0, eq+4, 137)
            other = g.lion_remote_eq
            g.put(other+400, g.src)
            g.put(other+1060, g.out)
            write(g, other+362, "hhh", 0, 3, 9)
            g.run(0xE7164, other+4, g.remote, 0, 0)
            assert g.half(other+858) == 9 and g.cpu.mem_read(g.out+17, 1)[0] == 3
            g.run(0xE7164, eq+4, a, 0, 0)
            if rank == 3:
                write(g, a+11138, "BB", 4, 4)
    print("LBG/HBG: 432 native recoil/load combinations, unsupported, internal and remote rows passed")


def shells(g):
    a, eq = g.actor, g.eq
    weapon(g, 9)
    write(g, eq+362, "hhh", 0, 1, 5)
    write(g, a+11138, "BBBB", 3, 3, 5, 77)
    for rank in (1, 2, 3, 0):
        set_rank(g, rank)
        for family, stock in enumerate((5, 2, 3)):
            for native in (0, 137, 308):
                garou.skill(g, native, bool(native))
                write(g, eq+362, "hhh", family, 1, stock)
                g.run(0xE1FE4, eq+4, a, 0, 0, 0)
                assert g.half(eq+858) == stock + bool(rank or native)
                garou.skill(g, native, False)
        # Simulate the existing imported controller, which queries 104 for
        # the hop window, and 102/103/268/286 for short recoil motions.
        assert any(g.run(0x2864C4, a, n) for n in (102, 103, 104)) == bool(rank)
        assert any(g.run(0x2864C4, a, n) for n in (102, 103, 268, 286)) == (rank >= 2)
        assert not g.run(0x2864C4, g.remote, 137)
    weapon(g, 10)
    for rank in (1, 2, 3, 0):
        set_rank(g, rank)
        for base in (2, 3, 4):
            for native in (0, 137, 308):
                garou.skill(g, native, bool(native))
                write(g, eq+364, "h", base)
                g.run(0xE602C, eq+4)
                assert g.half(eq+856) == min(4, base+bool(rank or native))
                garou.skill(g, native, False)
    print("Gunlance: three types, hop and recoil. Bow: one new charge, four-charge limit passed")


def charge_blade(g):
    a = g.actor
    weapon(g, 14)
    assert struct.unpack("<4I", g.cpu.mem_read(0x16288F8, 16)) == (3, 5, 5, 10)
    for rank in (1, 2, 3, 0):
        set_rank(g, rank)
        for native in (0, 137, 308):
            garou.skill(g, native, bool(native))
            for actor in (a, g.remote):
                active = actor == a and (rank or native)
                expected = (5, 10) if active else (3, 5)
                # Retain GU skill checks, data lookup and 2AD4F4. Bypass
                # only the input/animation setup and follow-up presentation.
                for tier, site in enumerate((0x11D7048, 0x11D6E90)):
                    for cap in (5, 10):
                        write(g, actor+11138, "BBB", 0, 0, cap)
                        g.cpu.reg_write(arm.UC_ARM_REG_R4, actor)
                        g.run(site, until=0x11D70C0)
                        assert g.half(actor+11138) == min(expected[tier], cap)*257
                for tier, (site, end) in enumerate(((0x11DCB78, 0x11DCBF0), (0x11DCBAC, 0x11DCC24))):
                    g.cpu.reg_write(arm.UC_ARM_REG_R4, actor)
                    g.run(site, until=end)
                    assert g.cpu.mem_read(actor+6, 1)[0] == expected[tier]
            garou.skill(g, native, False)
    print("CB: 11D6DCC and 11DC944, both tiers, native/compound and actual capacity clamp passed")


def fallback(sdk):
    from adapt import registry
    files = {PATH.format(0): record(0, 1 << 41)}
    for site in (None, 0xE0DA0, 0x2864C4, 0x17260C):
        g = start(sdk, dict(files), missing=site)
        weapon(g, 6)
        a, eq = g.actor, g.eq
        src, out = g.alloc(1152), g.alloc(1152)
        g.put(eq+400, src)
        g.put(eq+1060, out)
        write(g, src+16, "BBxxBBB", 3, 3, 3, 70, 1)
        for key in (None, 16, 17, 18, 0x106):
            if key:
                registry(key)(g, None, None)
            g.run(0xE7164, eq+4, a, 0, 0)
            active = site is None and key is None
            assert g.half(eq+858) == (3 if active else 9)
            assert g.cpu.mem_read(out+16, 7) == bytes([3, 3+active, 0, 0, 3, 70, 1])
        assert g.files == files
    print("Rapid profile retained, 3 missing sites, WPN carriers and wide custom ID passed")


def saves(sdk):
    old = (1 << 39) | (1 << 398) | (1 << 404) | (1 << 406) | (1 << 981)
    files = {PATH.format(i): record(i, old) for i in range(3)}
    g = start(sdk, dict(files), reverse=True)
    weapon(g, 6)
    for slot in range(3):
        rank = slot+1
        set_rank(g, rank, slot)
        files[PATH.format(slot)] = record(slot, old | (1 << 41) | ((3-rank) << 396))
        assert g.files == files
    g = g.reboot(dict(files))
    weapon(g, 14)
    for slot in range(3):
        menu.preference(g, "稳射", "技能等级", f"稳射+{slot+1}", slot=slot)
    assert g.files == files
    print("FSK1 rank bits 396–397, bit 41, adjacent records, reverse load and slot isolation passed")


if __name__ == "__main__":
    sdk = Path(sys.argv[1])
    if len(sys.argv) == 4:
        frontier(Path(sys.argv[2]), Path(sys.argv[3]))
    g = setup(sdk)
    guns(g)
    shells(g)
    charge_blade(g)
    saves(sdk)
    fallback(sdk)
