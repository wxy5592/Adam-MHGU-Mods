"""FZ 52/53 neutral attack. Compare Vita/PC arithmetic and GU HP and stagger."""
import struct
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from unicorn import arm_const as arm
from azure_lance import arguments, symbols
from azure_source import Machine, MEM, load_dat
from verify_menu import BASE, ROOT, SITES, skills, active_sites
from unittest.mock import patch
from lion import write
import kenshin


def bits(n):
    return struct.unpack("<I", struct.pack("<f", n))[0]


def source(args):
    data = load_dat(args.dat)
    m = Machine(args.vita, True)
    bank, owner, frame, hit, arrow = (MEM + i * 0x10000 for i in range(1, 6))
    m.put(0x82BB48C0, bank)
    for off, offset, size, target in ((0x10, 0, 0x300, MEM+0x80000),
                                      (0x72C, 145*32, 96, MEM+0x60000),
                                      (0x660, 0, 0x340, MEM+0x70000)):
        base, = struct.unpack_from("<I", data, off)
        m.put(bank + off, target)
        m.c.mem_write(target+offset, data[base+offset:base+offset+size])
    # The slot scanner, weapon gate, innate attributes and active crystal
    # all execute in 816D6A40. Supply the weapon record and quest state.
    ctx, weapon, output = MEM+0x90000, MEM+0xA0000, MEM+0xB0000
    m.put(0x82C3B320, ctx)
    m.c.mem_write(ctx+9215, b"\x01")
    m.c.mem_write(0x831754F5, b"\x00")
    m.trap(0x81902A2C, lambda *_: 0)
    m.trap(0x816D5C58, lambda *_: 3)
    m.trap(0x81845638, lambda *_: kind)
    m.trap(0x8184593C, lambda *_: weapon)
    m.trap(0x8181A892, lambda *_: sword_crystal)

    def equip(key):
        for i in range(3):
            m.c.mem_write(owner+2336+i*16, struct.pack("<8H", key, 0, 0, 1, 0, 0, 0, 0))

    sword_crystal = 0
    for key, desired, fields in ((52, 10, (33, 52)), (53, 4, (15, 17))):
        equip(key)
        for kind in (10, 4, 0):
            assert m.call(0x816D6A40, owner, key, output) == int(kind == desired)
        kind = desired
        for field in fields:
            m.c.mem_write(weapon+field, b"\x01")
            assert not m.call(0x816D6A40, owner, key, output)
            m.c.mem_write(weapon+field, b"\x00")
    sword_crystal = 1
    assert not m.call(0x816D6A40, owner, 53, output)
    m.c.mem_write(owner+2577, b"\xff")
    assert m.call(0x816D6A40, owner, 53, output)
    sword_crystal = 0
    m.trap(0x816D6482, lambda *_: 0)  # no charge-level replacement sigil
    m.put(hit + 28, arrow)
    m.put(owner + 2200, bits(10.))
    m.c.reg_write(arm.UC_ARM_REG_SP, MEM+0x3FF000)
    m.c.reg_write(arm.UC_ARM_REG_R11, frame)
    m.c.reg_write(arm.UC_ARM_REG_R10, hit)

    def run(begin, end):
        m.c.emu_start(begin | 1, end, count=1000)
        assert m.c.reg_read(arm.UC_ARM_REG_PC) == end

    def strike(expected, ranged=False, mask=0):
        m.c.reg_write(arm.UC_ARM_REG_R9, owner)
        for reg, n in ((21, 1), (22, 10), (24, 0), (25, .5), (26, .5)):
            m.c.reg_write(arm.UC_ARM_REG_S0 + reg, bits(n))
        m.put(hit + 124, mask)
        if ranged:
            run(0x816FDC28, 0x816FDB48)
        else:
            run(0x816FDCD6, 0x816FDD5E)
        observed = m.c.reg_read(arm.UC_ARM_REG_S24)
        assert observed == bits(expected), (key, expected, hex(observed))
        m.c.reg_write(arm.UC_ARM_REG_R9, 33)
        m.c.reg_write(arm.UC_ARM_REG_R8, 4)
        m.c.reg_write(arm.UC_ARM_REG_S16, bits(1.99))
        run(0x816FB358, 0x816FB376)
        assert m.c.reg_read(arm.UC_ARM_REG_R9) == 38 + expected

    key = 0
    equip(key)
    strike(0)
    strike(0, True)
    key = 53
    equip(key)
    for grade, rate in enumerate((.25, .5, .75, 1., 1.0625, 1.125, 1.15, 1.2)):
        m.put(frame+0x14C, grade)
        m.call(0x816D8762, grade)
        assert m.c.reg_read(arm.UC_ARM_REG_S0) == bits(rate)
        m.c.reg_write(arm.UC_ARM_REG_R11, frame)
        m.c.reg_write(arm.UC_ARM_REG_R10, hit)
        strike(int(rate * 12.5))
    key, kind = 52, 10
    equip(key)
    strike(7)
    m.put(hit+4, 24)
    for level, rate in enumerate((.4, 1., 1.5, 1.85, 1., 1.)):
        m.c.mem_write(arrow+13, bytes([level]))
        strike(int(rate * 7.5), True)
    m.put(hit+4, 86)
    strike(13, True)
    for mask in (1, 2, 4, 0x1000000):
        strike(0, False, mask)
        strike(0, True, mask)
    print("Vita/PC: 8 sharpness grades, bow melee, charge rows, status exclusions, integer add passed")


def live(args):
    def boot(*params, **kwargs):
        g = original(*params, **kwargs)
        g.grid_hooks |= SITES
        g.inline_hooks |= SITES
        return g

    original = skills.boot
    setter = dict(symbols(ROOT / "target/armv7a-none-eabi/release/libpaired_weapons.so", BASE))["flavor_set"]

    def check(weapon, amounts, on=True, intrinsic=0, grade=3, bottle=0, level=0, family=0, remote=False,
              flags=0, reverse=False, switched=False, native=False):
        with patch.object(skills, "boot", boot):
            g = skills.start(args.sdk, paired=args.plugin, reverse=reverse)
        assert active_sites(g) <= set(g.hooks)
        for k in (535, 536):
            g.run(setter, k, int(on))

        def before(g, h, zone):
            write(g, h+80, 'H', 0)
            g.expected_status = 0
            write(g, g.eq+834, "H", intrinsic)
            if family:
                if switched:
                    g.put(g.actor+11128, 6)
                p, setup = g.alloc(6100), g.alloc(128)
                g.put(p+4972, setup)
                g.put(p, {52: 0x1761870, 53: 0x1761A08}[family])
                g.put(setup+4, family)
                g.put(setup+12, g.remote if remote else g.actor)
                g.put(setup+(28 if family == 52 else 44), bottle)
                write(g, setup+(17 if family == 52 else 48), "B", level)
                g.put(h+12, p)
                write(g, h+16, 'B', 2)
                g.put(h+112, g.actor)
                g.put(h+48, 0x200001)
                if native:
                    # Execute the retail owner/flag constructor and the arrow
                    # bit assignment. Simulate the HDP resource and managers.
                    bank, hdp, row, body = (g.alloc(n) for n in (200, 128, 56, 32))
                    g.put(g.actor+12, 1)
                    g.put(p+4996, bank)
                    g.put(bank+188, hdp)
                    g.put(bank+192, g.alloc(80))
                    write(g, row+4, "HB", 50, 1)
                    for obj, offset, target in ((bank, 64, body), (hdp, 68, row)):
                        vt, getter = g.alloc(80), g.alloc(4)
                        g.put(obj, vt)
                        g.put(vt+offset, getter)
                        g.stub(getter, lambda *_, result=target: result)
                    g.put(body+16, g.alloc(4))
                    for pc in (0x887648, 0x16B920):
                        g.stub(pc, lambda *_: 1)
                    g.run(0x4A2790, p, 0, 0, 0, 15, 1, 65535)
                    assert g.get(p+5080) == 0x02000000
                    if family == 52:
                        g.cpu.reg_write(arm.UC_ARM_REG_R5, p)
                        g.run(0x4788EC, until=0x478900)
                    else:
                        g.cpu.reg_write(arm.UC_ARM_REG_R4, p)
                        g.run(0x47BEBC, until=0x47BED4)
                    assert g.get(p+5080) == 0x02000001
                    assert g.get(p+5044) == p and g.get(p+5144) == g.actor
                    g.put(h+48, g.get(p+5080))
                cb = g.alloc(4)
                g.put(g.get(g.actor)+740, cb)
                g.stub(cb, lambda *_: 0)
            else:
                g.put(g.actor+11128, bottle)
                g.stub(g.get(g.get(g.actor)+508), lambda *_: grade)

        kenshin.settlement(g, case=(False, weapon, flags, 0, amounts), before=before)
        assert g.half(g.eq+800) == 200

    check(1, (26, 5), on=False)
    check(1, (28, 7))
    check(10, (26,))
    for family in (52, 53):
        check(10, (25,), family=family, level=3, on=False, native=True)
        for level, total in enumerate((25, 26, 27, 27)):
            check(10, (total,), family=family, level=level, native=True)
    check(10, (50,), family=52, on=False)
    check(10, (51,), family=52, level=1)
    check(10, (52,), family=53, level=2, reverse=True)
    check(10, (52,), family=52, level=3, switched=True)
    check(10, (50,), family=52, level=3, remote=True)
    check(10, (50,), family=52, level=3, intrinsic=1)
    check(10, (50,), family=52, level=4)
    check(10, (52,), family=52, level=3, bottle=8, flags=0x800000)
    for bottle in (5, 6, 7, 9):
        check(10, (50,), family=52, level=3, bottle=bottle)
        check(10, (25,), bottle=bottle)
    for intrinsic in (1, 6):
        check(1, (26, 5), intrinsic=intrinsic)
    for flag in (1, 2, 4, 0x10, 0x20000):
        check(1, (26, 5), flags=flag)
    baseline = ((8, 1), (13, 2), (17, 3), (26, 5), (30, 6), (33, 6), (34, 6))
    for grade, rate in enumerate((.25, .5, .75, 1., 1.0625, 1.125, 1.15)):
        check(1, baseline[grade], grade=grade, on=False)
        check(1, tuple(n + int(rate*2.5) for n in baseline[grade]), grade=grade)
    print("GU+05+07: HP, stagger, E525 follow-up, coating and charge, status, ownership and off passed")


if __name__ == "__main__":
    opts = arguments()
    source(opts)
    if opts.live:
        live(opts)
