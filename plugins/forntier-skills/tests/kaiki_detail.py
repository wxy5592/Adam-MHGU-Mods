"""Run the GU pause equipment page and read the actual numeric widgets."""
from unicorn import UC_HOOK_CODE, arm_const as arm
import kaiki
import kenshin
import lion
import menu
from lion import write


def verify(g, weapon=11, direction=None):
    lion.prepare(g)
    kenshin.setup(g)
    a, eq = g.actor, g.eq
    write(g, eq + 1236, "B", weapon)
    g.put(eq + 332, weapon)
    g.put(eq + 1292, a)
    if direction is not None:
        _, obj, vt = kaiki.equip_dual(g, direction=direction)
    else:
        obj, vt = g.alloc(256), g.alloc(256)
        g.put(obj, vt)
        g.stub(0x13F03C, lambda *_: obj)
        g.put(0x1856B18, g.alloc(512))
    category = next(i for i in range(7, 22) if g.run(0xDAEA4, i) == weapon)
    g.put(eq + 28, category | (3 << 16))
    panel, child, owner = g.alloc(300), g.alloc(300), g.alloc(640)
    g.put(panel + 76, owner + 396)
    write(g, owner + 409, "BB", 0, 2)
    if direction is not None:
        g.put(panel + 12, child)
        g.put(child + 8, panel)
    for ui in (panel, child):
        g.put(ui, 0x176E344)
        g.put(ui + 36, g.alloc(688))
        g.put(ui + 84, 9)
        g.put(ui + 24, 1)

    # Keep the native 674880 stack, 26E600 owner, 26FC24 recalculation,
    # 57F468 / 57F9BC page selection and 586574 numeric display.
    g.stub(0x65CB48, lambda *_: panel)
    g.stub(0x26E354, lambda dst, *_: g.put(dst, 0x1747BB4) or dst)
    g.stub(0xE175C, lambda dst, src, *_: g.cpu.mem_write(dst, bytes(g.cpu.mem_read(src, 1232))) or dst)
    g.stub(0x13EFDD0, lambda dst, src, size, *_: g.cpu.mem_write(dst, bytes(g.cpu.mem_read(src, size))) or dst)
    for pc in (0x552988, 0x26E580, 0x26E50C, 0xE1964, 0xDEE34, 0xE1BBC, 0xE1E7C,
               0x4D0720, 0x55BC4C, 0x56E808, 0x56E530, 0x546AFC, 0x560E90, 0x56E6FC,
               0x545CE8, 0x545C78, 0x57E698, 0x545D60, 0x56EA08, 0x560E5C, 0x56E6A8,
               0x57E94C, 0xDB070, 0x54533C, 0x58565C, 0x585910, 0x5859F4, 0x550570,
               0x585E98, 0x586398, 0x586AE0, 0x586A34, 0x586CE0, 0x586E28):
        g.stub(pc, lambda *_: 0)
    if weapon == 13:  # No Kinsect record in the synthetic loadout.
        g.stub(0x13F518, lambda *_: 0)
        g.stub(0xE63D4, lambda *_: 0)
    g.stub(0xDAF18, lambda *_: 1)
    g.stub(g.originals.get(0x553B5C, 0x553B5C), lambda *_: 0)
    g.stub(0x13C208, lambda *_: obj)
    for off, val in [(36, 7), (124, 0), (128, 0), (184, 0), (28, 0), (24, category)]:
        cb = g.alloc(4)
        g.put(vt + off, cb)
        g.stub(cb, lambda *_, n=val: n)
    shown, original, views = [], [], []
    g.stub(0x56FDE0, lambda ui, group, part, n: shown.append((ui, part, n)))
    g.stub(g.originals.get(0xDB984, 0xDB984), lambda row, i, *_: (kinds if row == eq + 24 else (6, 0))[i])
    g.stub(g.originals.get(0xDBA5C, 0xDBA5C), lambda row, i, *_: (base if row == eq + 24 else (22, 0))[i])

    def lanes(e):
        return (g.half(e + 838), g.half(e + 840), g.get(e + 964), g.get(e + 968))

    def observe(cpu, pc, *_):
        if pc == 0xE3FF8:
            e = cpu.reg_read(arm.UC_ARM_REG_R0) - 4
            if e != eq and cpu.reg_read(arm.UC_ARM_REG_R1) == a:
                original.append(lanes(e))
        elif cpu.reg_read(arm.UC_ARM_REG_R0) == panel:
            e = g.get(panel + 184)
            views.append((lanes(e), g.half(e + 830), g.half(e + 832)))
    for addr in (0xE3FF8, 0x586574):
        g.cpu.hook_add(UC_HOOK_CODE, observe, begin=addr, end=addr)

    for enabled, kinds, base, native, live in [
        (False, (6, 0), (22, 0), False, (22, 0)),
        (True, (6, 0), (22, 0), False, (9, 0)),
        (True, (7, 0), (40, 0), False, (17, 0)),
        (True, (6, 0), (40, 0), True, (20, 0)),
        (True, (3, 8), (30, 22), False, (30, 9)),
        (True, (9, 7), (22, 40), False, (9, 17)),
        (False, (7, 0), (40, 0), False, (40, 0)),
    ]:
        write(g, eq + 342, "4h", *kinds, *base)
        g.put(g.skills + 988 + 4 * (78 // 32), 1 << (78 % 32) if native else 0)
        menu.set_kaiki(g, enabled)
        g.run(g.symbols["lion_refresh"], a)
        assert lanes(eq)[:2] == live, (kinds, lanes(eq), live)
        expected = (49, 0) if native else base
        snapshot = bytes(g.cpu.mem_read(eq, 1376))
        original.clear()
        views.clear()
        shown.clear()
        g.run(0x674880, owner)
        assert original[0][:2] == expected, (kinds, original)
        assert views == [(original[0], g.half(eq + 830), g.half(eq + 832))], (kinds, views, original)
        assert sorted(n for ui, _, n in shown if ui == panel) == sorted(n for n in expected if n), shown
        if direction is not None:
            assert [n for ui, _, n in shown if ui == child] == [27 if native else 22], shown
        assert snapshot == bytes(g.cpu.mem_read(eq, 1376))
        assert (g.half(eq + 804), g.half(eq + 806)) == live
        if enabled and base == (22, 0):
            assert g.half(eq + 830) == 245
