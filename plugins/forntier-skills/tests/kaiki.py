"""GU E522. Replay the release NRO in ARM, with simulated characters."""
import struct

import kenshin
import lion
import lion_stats as stats
import menu
from lion import write

sites = {0xE3FF8, 0x176AD0, 0x2ACFB8, 0x2B76CC, 0x16DC80, 0x177554, 0x9D89C, 0x1770AC, 0x1786A4}
NORMAL = (240, -10, 37, 22)
ACTIVE = (245, -10, 37, 9)


def prepare(g):
    stats.prepare(g)
    g.put(g.actor + 5068, 1)
    write(g, g.actor + 4, "B", 1)
    assert stats._refresh(g) == NORMAL


def switch(g, on):
    menu.set_kaiki(g, on)
    g.forced_status = on
    expected = ACTIVE if on else NORMAL
    assert stats._panel(g, g.eq) == expected, stats._panel(g, g.eq)
    assert stats._refresh(g) == expected


def verify(g):
    lion.prepare(g)
    prepare(g)
    switch(g, True)
    for value, attack, buildup in [(1,1,1),(10,2,4),(30,7,12),(34,9,14),(40,11,17),(60,16,25)]:
        stats._base(g, g.eq, second=value)
        assert stats._refresh(g) == (240 + attack, -10, 37, buildup)
    stats._base(g, g.eq)
    lion.set_level(g, 3)
    assert stats._refresh(g) == (427, 30, 44, 11)
    lion.set_level(g, 0)
    assert stats._refresh(g) == ACTIVE
    # All 30 GU pattern positions and all four status flags.
    scratch = g.alloc(16)
    for typ, flag in [(6, 2), (7, 4), (8, 1), (9, 0x20000)]:
        write(g, g.eq + 836, 'h', typ)
        for i in range(30):
            g.run(0x2ACFB8, g.actor, scratch, scratch + 8, 1, 1, *divmod(i, 10))
            assert (g.get(scratch), g.half(scratch+8)) == (flag, 9)
    write(g, g.eq + 836, 'h', 6)
    switch(g, False)
    # E071 and E529 multiply before the only truncation for independent ammo.
    switch(g, True)
    write(g, g.eq + 1236, "B", 4)
    lion.set_level(g, 3)
    proj, setup, hit = g.alloc(5200), g.alloc(64), g.alloc(184)
    g.put(proj+4972,setup)
    g.put(setup+4,42)
    write(g,setup+8,"B",22)
    g.put(setup+12,g.actor)
    g.put(hit+12,proj)
    write(g,hit+16,"B",2)
    write(g,hit+109,"B",1)
    g.put(hit+112,g.actor)
    g.put(hit+72,2)
    write(g,hit+80,"H",22)
    seen=[]
    g.stub(g.trampolines[0x176AD0],lambda *_: seen.append(g.half(hit+80)) or 0)
    g.run(0x176AD0,g.collision,hit,g.enemy,0,0,0,0,0)
    assert seen == [11] and g.half(hit+80)==22, seen
    print("E522 stats, refresh, 120 status rolls, E529 and independent ammo passed")


def equip_dual(g, ranks=(7, 7), direction=0x40):
    """Pair two synthetic DB records with the real equipment menu."""
    from verify_skills import ROOT, symbols
    elf = ROOT.parent / "paired-weapons/target/armv7a-none-eabi/release/libpaired_weapons.so"
    sym = dict(symbols(elf, 0x9400000))
    def item(i):
        return struct.pack("<4IiiI7H2x4I",11,i,0,3+i,200,0,ranks[i],40,80,120,240,300,400,450,
                           7-i,0,22,0)
    first, lookup, save = g.alloc(64),g.alloc(4),g.alloc(90000)
    g.cpu.mem_write(first,item(0))
    g.stub(lookup,lambda i,out,*_: g.cpu.mem_write(out,item(i)) or 1)
    def press(k,i=0):
        return g.run(sym["paired_menu"],42,first,k,i,lookup)
    assert [press(k) for k in (0,direction,0x2000)]==[1,1,3] and press(0x2000,1)==0
    g.put(0x1856FE8,save)
    g.put(0x1856B18,g.alloc(256))
    category=next(i for i in range(7,22) if g.run(0xDAEA4,i)==11)
    for i in range(2):
        g.put(save+32+44*i,category|((3+i)<<16))
    g.stub(0xE100C,lambda *_:0)
    weapon,vt=[g.alloc(256) for _ in range(2)]
    g.put(weapon,vt)
    g.stub(0x13F03C,lambda *_:weapon)
    for offset,output in [(216,weapon),(132,3)]:
        cb=g.alloc(4)
        g.put(vt+offset,cb)
        g.stub(cb,lambda *_,out=output:out)
    g.run(sym["paired_start"],g.actor,11)
    return sym, weapon, vt


def dual(g, h, zone):
    """Enter the actual paired contact with two synthetic DB records."""
    from verify_style import api_for
    actor, eq = g.actor, g.eq
    sym, _, _ = equip_dual(g)
    # Force identical grades and raw; the real E3FF8 hook also scales the private copy.
    write(g,eq+834,"hh",7,0)
    write(g,eq+800,"4h",205,0,9,0)
    g.put(actor+5104,3)
    g.put(actor+9506,2)
    g.run(sym["paired_contact"],actor,11,h,1)
    api=api_for(g,b"paired::StatusV1",b"PST1")
    out=g.alloc(8)
    assert g.run(g.get(api),actor,h,out)
    values=struct.unpack("<3H",g.cpu.mem_read(out,6))
    assert values==(0,6,6),values
    # GU carries poison, so paralysis pursuit has to use the service.
    assert g.get(h+72)==2
    g.expected_status=6
    g.release_pair=lambda:g.run(sym["paired_contact"],actor,11,h,0)


def tonfa(g, hit, zone):
    """50 impact here, 20 in the other zone. Short form maps 50 to 20."""
    from verify_style import api_for
    try:
        registry = api_for(g,b"mhgu::WeaponRegistryV9",b"WPN9")
    except AssertionError:
        registry = api_for(g,b"mhgu::WeaponRegistryV8",b"WPN8")
    g.stub(g.get(registry+4),lambda *_:0x10011)
    boxes, other = g.alloc(132), g.alloc(16)
    status = g.get(g.enemy + 5160)
    g.stub(0x710B0,lambda *_:boxes)
    g.stub(0x7E11C,lambda *_:0)
    write(g,other,"BB",50,20)
    for i,row in enumerate((zone,other)):
        write(g,boxes+44*i+6,"B",i)
        write(g,g.collision+28+32*i,"B",1)
        g.put(status+1048+4*i,row)
    write(g,boxes+88,"H",65535)
    g.put(hit+136,0)


def projectile(weapon, index, buildup, scale, family=None, remote=False):
    """Construct the contact just before GU's real 170968. Read the native
    multiplier after 178660 returns, not the value requested by the skill."""
    from unicorn import UC_HOOK_CODE, arm_const as arm
    def before(g, h, zone):
        p, setup = g.alloc(6100), g.alloc(128)
        g.put(p+4972, setup)
        typ = family or (52 if weapon == 10 else 42)
        g.put(p, {42:0x1760820, 52:0x1761870, 53:0x1761A08}[typ])
        g.put(setup+4, typ)
        g.put(setup+12, g.remote if remote else g.actor)
        g.put(setup+{42:8, 52:28, 53:44}[typ], index)
        g.put(h+12, p)
        write(g, h+16, "B", 2)
        g.put(h+112, g.actor)
        g.put(h+48, 0x200001)
        write(g, h+80, "H", 22)
        g.expected_status = 22
        cb = g.alloc(4)
        g.put(g.get(g.actor)+740, cb)
        g.stub(cb, lambda *_: 0)
        def observe(cpu, *_):
            raw = struct.unpack("<f", struct.pack("<I",cpu.reg_read(arm.UC_ARM_REG_S16)))[0]
            assert abs(raw-scale)<1e-5 and g.half(h+80)==buildup, (raw, g.half(h+80))
            assert g.half(g.eq+800)==200 and g.cpu.mem_read(zone+2,1)==b'2'
        g.cpu.hook_add(UC_HOOK_CODE, observe, begin=0x176E28, end=0x176E28)
    return before


def bow_bottles(g):
    """Run the real 4792FC coating calculation before the contact wrapper."""
    lion.prepare(g)
    kenshin.setup(g)
    a = g.actor
    write(g, g.eq+1236, "B", 10)
    g.put(a+12, 1)
    p, setup = g.alloc(5900), g.alloc(128)
    h = p+5032
    g.put(p+4972, setup)
    write(g, p+5540, "ff", 1., 1.)
    g.run(0xE105C, 0x1853F30)
    g.put(0x1853F3C, 1)
    g.put(setup+16, 0x202)
    g.put(setup+32, 1<<16)
    seen = []
    g.stub(g.trampolines[0x176AD0], lambda *_: seen.append(g.half(h+80)) or 0)
    for on in (False, True, False):
        menu.set_kaiki(g, on)
        for bottle, flag, base, converted in [(5,2,19,7), (6,4,16,6), (7,1,16,6),
                                              (8,0x800000,16,16), (9,0x20000,16,6)]:
            g.cpu.mem_write(h, bytes(184))
            g.put(h+12, p)
            write(g, h+16, "B", 2)
            g.put(h+48, 0x200001)
            write(g, h+56, "HB", 10, 1)
            write(g, h+109, "B", 1)
            g.put(h+112, a)
            write(g, setup+4, "III", 52, 0, a)
            g.put(setup+28, bottle)
            g.run(0x4792FC, p)
            assert (g.get(h+72),g.half(h+80)) == (flag,base)
            for _ in range(2):
                g.run(0x176AD0,g.collision,h,g.enemy,0,0,0,0,0)
                assert seen.pop() == (converted if on else base) and g.half(h+80) == base
    print("GU bow coatings, toggle and multi-target restoration passed")


def ranged(sdk):
    from verify_skills import start
    bow_bottles(start(sdk))
    for w, base, sleep, plain in [(10,51,61,50), (4,75,91,74), (6,66,79,65)]:
        poison, para, snooze, blast = (5,6,7,9) if w==10 else (22,24,26,38)
        for item, flag, active, total in [
            (poison,2,2,base+15), (para,4,4,base+60), (snooze,1,1,sleep),
            (blast,0x20000,6,base), (poison,2,0,base), (para,4,2,base),
        ]:
            kenshin.settlement(start(sdk),case=(True,w,flag,active,(total,)),
                               before=projectile(w,item,9,2.05))
        for enabled, item, flag, remote in [(False,poison,2,False), (True,poison,2,True),
                                            (True,12 if w==10 else 0,0,False),
                                            (True,8 if w==10 else 28,0x800000,False)]:
            kenshin.settlement(start(sdk),case=(enabled,w,flag,2,(plain,)),
                               before=projectile(w,item,22,2.,remote=remote))
    kenshin.settlement(start(sdk),case=(True,10,2,2,(66,)),before=projectile(10,5,9,2.05,53))
    print("E522 ranged attack, buildup, native HP/stagger, mismatches, normal and exhaust passed")


def equip_phial(g, kind):
    # No innate attribute. Let E1FE4 populate the independent slots 27/28.
    write(g, g.eq + 1236, "B", 8)
    g.put(g.eq + 332, 8)
    write(g, g.eq + 342, "4h", 0, 0, 0, 0)
    write(g, g.eq + 362, "2h", kind, 22)
    g.run(0xE1FE4, g.eq + 4, g.actor, 0, 0, 0)
    assert [g.run(0x27C708, g.actor, i) for i in (27, 28)] == [kind, 22]


def phial_rolls(g, on):
    from collections import Counter
    lion.prepare(g)
    prepare(g)
    switch(g, on)
    a, row = g.actor, g.alloc(64)

    def rolls(flags, hand=0, hit_type=1):
        h = a + 12320 + hand * 184
        result = Counter()
        for i in range(30):
            write(g, a + 9506, "HB", *divmod(i, 10))
            g.put(h + 12, a)
            write(g, h + 56, "hB", 50, hit_type)
            write(g, h + 109, "B", 1)
            g.run(0x2B76CC, a, h, row, flags)
            result[g.get(h + 72), g.half(h + 80)] += 1
        return result

    none = {(0, 0): 30}
    for kind, bits in ((5, 2), (2, 4)):
        equip_phial(g, kind)
        expected = {(bits, 22): 30} if on else {(bits, 22): 10, (0, 0): 20}
        assert rolls(15) == rolls(15, 1) == expected
        assert rolls(7) == rolls(0x2000F) == none
        for hit_type in (29, 66):
            assert rolls(15, hit_type=hit_type) == {(bits, 22): 10, (0, 0): 20}
        assert rolls(0x1000F) == {(bits, 22): 30}
        assert g.half(g.eq + 830) == 240
    for kind, expected in [(0, none), (1, none), (3, {(128, 22): 30}),
                           (4, {(0x800000, 0): 10, (0, 0): 20})]:
        equip_phial(g, kind)
        assert rolls(15) == expected


def phial_attack(kind, flags=15, enabled=True, stage=0):
    """Build a sword contact from an HDP row and an actual failed GU roll."""
    from unicorn import UC_HOOK_CODE, arm_const as arm

    def before(g, h, zone):
        a = g.actor
        if stage:
            lion.set_level(g, stage)
        equip_phial(g, kind)
        write(g, g.eq + 800, "h", 200)
        i = bytes(g.cpu.mem_read(0x1629CD0, 30)).index(0)
        write(g, a + 9506, "HB", *divmod(i, 10))
        row = g.alloc(64)
        write(g, row, "10H", 12, 6, 50, 0, 1, 10, 1, 0, 3, 0)
        g.stub(0x2A8A88, lambda *_: row)
        g.stub(0x2E9B7C, lambda *_: 0)
        g.put(a + 12700, g.alloc(256))
        g.run(0x2B72D4, a, a, a, 0, h, 1, 0, flags)
        g.put(h + 64, 0x101)
        write(g, h + 144, "h", 0)
        write(g, h + 148, "ff", 1., 1.)
        applied = enabled and flags == 15
        g.expected_status = 22 if applied else 0
        assert g.get(h + 72) == ({5: 2, 2: 4}[kind] if applied else 0)
        g.phial_samples = []

        def observe(cpu, *_):
            scale = struct.unpack("<f", struct.pack("<I", cpu.reg_read(arm.UC_ARM_REG_S16)))[0]
            g.phial_samples.append((g.half(h + 80), round(scale * 100)))
        g.cpu.hook_add(UC_HOOK_CODE, observe, begin=0x176DDC, end=0x176DDC)
    return before


def phial_matrix(sdk, paired):
    from verify_skills import start
    for enabled in (False, True):
        phial_rolls(start(sdk), enabled)
    for kind, active, amounts in [(5, 2, (56, 6)), (2, 4, (122, 11)), (5, 0, (26, 5))]:
        for reverse in (False, True):
            g = start(sdk, paired=paired if reverse else None, reverse=reverse)
            kenshin.settlement(g, case=(True, 8, 0, active, amounts), before=phial_attack(kind))
            assert g.phial_samples == [(9, 205), (1, 205)], g.phial_samples
            assert (g.half(g.eq + 800), g.half(g.eq + 856)) == (200, 22)
    for enabled, flags in [(False, 15), (True, 7), (True, 0x2000F)]:
        g = start(sdk)
        kenshin.settlement(g, case=(enabled, 8, 0, 2, (26, 5)), before=phial_attack(5, flags, enabled))
        assert g.phial_samples == [(0, 200), (0, 200)]
    g = start(sdk)
    kenshin.settlement(g, case=(True, 8, 0, 2, (60, 8)), before=phial_attack(5, stage=3))
    assert g.phial_samples == [(11, 207), (2, 207)]
    # The same channel and amount on a later strike do not prove phial origin.
    for change in ("axe", "serial", "off"):
        def reuse(g, h, zone):
            phial_attack(5)(g, h, zone)
            if change == "axe":
                g.run(0x2B76CC, g.actor, h, g.alloc(64), 7)
                g.put(h + 72, 2)
                write(g, h + 80, "H", 22)
                write(g, h + 144, "h", 0)
            elif change == "serial":
                write(g, h + 52, "H", g.half(h + 52) + 1)
            else:
                menu.set_kaiki(g, False)
                write(g, g.eq + 800, "h", 200)
        g = start(sdk)
        kenshin.settlement(g, case=(True, 8, 0, 0, (26, 5)), before=reuse)
        assert g.phial_samples == [(22, 200), (4, 200)]
    print("E522 switch axe: both slots, 30 rolls, six phials, GU sword and axe, follow-up and restore passed")


def matrix(sdk, paired):
    from verify_skills import start
    import kaiki_detail
    for weapon in (11, 0, 1, 2, 3, 4, 6, 7, 8, 9, 10, 12, 13, 14):
        kaiki_detail.verify(start(sdk), weapon)
    if paired:
        kaiki_detail.verify(start(sdk, paired=paired))
        for direction in (0x10, 0x40):
            kaiki_detail.verify(start(sdk, paired=paired), direction=direction)
    print("E522 pause details: GU values/colors, live buildup, raw, affinity and both status lanes passed")
    phial_matrix(sdk, paired)
    ranged(sdk)
    for case in [(False,0,2,2,(26,5)),(True,0,2,0,(26,5)),(True,0,2,2,(69,6)),
                 (True,0,4,4,(140,11)),(True,0,1,1,(31,6)),(True,0,4,2,(26,5)),
                 (True,0,0x20000,6,(26,5)),(True,11,2,2,(54,6))]:
        kenshin.settlement(start(sdk),case=case)
    for weapon, amounts in [(1,(57,6)), (2,(59,6)), (3,(59,6)), (4,(25,)), (6,(25,)),
                            (7,(56,6)), (8,(56,6)), (9,(54,6)), (10,(25,)), (12,(62,6)),
                            (13,(54,6)), (14,(69,6))]:
        kenshin.settlement(start(sdk), case=(True,weapon,2,2,amounts))
    if sdk:
        from verify_style import api_for
        for key, first in [(0x10010,57), (0x10011,54), (0x10012,56)]:
            g = start(sdk)
            registry = api_for(g,b"mhgu::WeaponRegistryV9",b"WPN9")
            g.stub(g.get(registry+4),lambda *_:key)
            kenshin.settlement(g,case=(True,0,2,2,(first,6)))
    for pc in (0x2ACFB8, 0x2B76CC, 0x16DC80, 0x177554, 0x1786A4):
        g=start(sdk,rejected=pc)
        prepare(g)
        menu.set_kaiki(g)
        assert stats._refresh(g)==NORMAL
    left,right=start(sdk),start(sdk,reverse=True)
    for g in (left,right):
        prepare(g)
    forward,backward=stats._transport(left),stats._transport(right)
    for a,b in [(True,False),(False,True),(True,True),(False,False)]:
        switch(left,a)
        switch(right,b)
        forward(right,ACTIVE if a else NORMAL)
        backward(left,ACTIVE if b else NORMAL)
    if paired:
        for reverse in (False,True):
            g=start(sdk,reverse=reverse,paired=paired)
            kenshin.settlement(g,case=(True,11,2,2,(54,6)))
            g=start(sdk,reverse=reverse,paired=paired)
            kenshin.settlement(g,case=(True,11,2,4,(74,11)),before=dual)
            g.release_pair()
            g=start(sdk,reverse=reverse,paired=paired)
            kenshin.settlement(g,case=(True,0,1,1,(15,3)),before=tonfa)
    print("E522 / E525 damage, sleep row, missing sources and two-way stat packets passed")


def affinity_cases():
    # GU 17885C decides the result. Keep the contact and the roll fixed.
    def configure(affinity, boost):
        def before(g, h, zone):
            menu.set_kenshin(g, False)
            kenshin.write(g, h + 80, "H", 8)
            g.expected_status = 8
            g.put(h + 48, 0x20020)
            kenshin.write(g, h + 144, "hH", affinity, 12)
            g.stub(0x27C90C, lambda *_: 0)  # No dual-affinity equipment.
            if boost:
                g.put(g.skills + 988 + 4 * (150 // 32), 1 << (150 % 32))
        return before

    for status, extra, totals, mains in ((4, 66, (86, 92, 96, 79), (28, 35, 39, 20)),
                                         (2, 27, (53, 59, 63, 46), (26, 32, 36, 19))):
        for i, (affinity, crit) in enumerate(((0, 0), (100, 2), (100, 2), (-100, 1))):
            case = (True, 11, status, status, (totals[i],))
            yield case, configure(affinity, i == 2), (mains[i], extra), crit
