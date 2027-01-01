"""Drive the local cEquip cache through the actual 07 movement hook."""
import struct


def check(g, actor, eq, frame, toggle, write):
    def read():
        return struct.unpack("<3h", g.cpu.mem_read(eq+854, 6))

    def select(row, value=1):
        toggle(128+row, value)
        frame()

    write(eq+1236, "B", 9)
    # GU 4758C0 rejects slot 28 outside 0..4. Read both native shot
    # dispatchers through the w09 vtable and run the actual validation.
    from unicorn import arm_const as arm
    from pathlib import Path
    import os,zlib
    arc=(Path(os.environ["MHGU_ROMFS"])/"nativeNX/arc/shell/pl/w09.arc").read_bytes()
    count=0
    wyvern = []
    for i in range(struct.unpack_from("<H",arc,6)[0]):
        name,_,size,_,pos=struct.unpack_from("<64s4I",arc,12+80*i)
        if b"pl_w09_000_hit0" in name:
            data=zlib.decompress(arc[pos:pos+size])
            levels=struct.unpack_from("<5I",data,20)
            assert levels==tuple(range(levels[0],levels[0]+5))
            count+=1
        if b"pl_w09_000_hitdata" in name:
            data = zlib.decompress(arc[pos:pos+size])
            assert data[:4] == b"HDS\0"
            for row in range(15, 20):
                at = 16 + 56 * row
                wyvern.append((data[at+4], data[at+24]))
    assert count==42
    assert wyvern == [(25, 10), (30, 11), (35, 12), (40, 13), (45, 14)]
    original_vt=g.get(actor)
    setup=g.alloc(24)
    g.put(actor,0x174E110)
    try:
        for raw in range(5):
            write(eq+854, "3h", 0, raw, 5)
            for n in range(4):
                if n:
                    toggle(41+n,1)
                frame()
                expected=min(4,raw+n)
                assert read()==(0,expected,5),(read(),raw,n)
                for entry,end,reg in ((0x11B0544,0x11B0578,arm.UC_ARM_REG_R9),
                                      (0x11B086C,0x11B0898,arm.UC_ARM_REG_R8)):
                    g.run(entry,actor,0,0,0,until=end)
                    assert g.cpu.reg_read(reg)==expected
                g.put(setup+16,expected)
                g.cpu.reg_write(arm.UC_ARM_REG_R5,setup)
                g.run(0x4758E4,0,1,until=0x4758F8)
            toggle(44,0)
            frame()
            assert read()==(0,raw,5)
        for raw in (5,8,0xffffffff):
            g.put(setup+16,raw)
            g.cpu.reg_write(arm.UC_ARM_REG_R5,setup)
            g.run(0x4758E4,0,1,until=0x47600C)
    finally:
        g.put(actor,original_vt)
    print("GU 81: w09 normal and Wyvern Fire, FUP levels 0..4, cap and restore passed")
    for bonus in (0, 1):
        write(eq+854, "3h", 0, 4, 5+bonus)
        write(actor+11138, "3B", 5+bonus, 77, 5+bonus)
        select(186)
        assert read() == (1, 4, 2+bonus)
        assert g.cpu.mem_read(actor+11138, 3) == bytes((2+bonus, 77, 2+bonus))
        select(187)
        assert read() == (2, 4, 3+bonus)
        write(actor+11138, "B", 3+bonus)
        frame()
        assert g.cpu.mem_read(actor+11138, 3) == bytes((3+bonus, 77, 3+bonus))
        select(185)
        assert read() == (0, 4, 5+bonus)
        select(185, 0)
        assert g.cpu.mem_read(actor+11138, 3) == bytes((3+bonus, 77, 5+bonus))
    # Going back to the smaller native magazine never retains oversize loads.
    write(eq+854, "3h", 1, 3, 2)
    write(actor+11138, "3B", 1, 77, 2)
    select(185)
    write(actor+11138, "B", 5)
    frame()
    assert g.cpu.mem_read(actor+11138, 3) == bytes((5, 77, 5))
    select(185, 0)
    assert read() == (1, 3, 2)
    assert g.cpu.mem_read(actor+11138, 3) == bytes((2, 77, 2))

    # During a partial equipment refresh only the skill list is reliable.
    if 0x2864C4 in g.traps:
        g.cpu.hook_del(g.traps.pop(0x2864C4))
    g.stub(0x2864C4, lambda who, n, *_: int(who == actor and n == skill))
    for skill in (137, 308, 0):
        write(eq+854, "3h", 1, 3, 0)
        write(actor+11138, "3B", 2, 77, 2)
        select(185)
        size = 5 + bool(skill)
        assert read() == (0, 3, size)
        assert g.cpu.mem_read(actor+11138, 3) == bytes((2, 77, size))
        select(185, 0)
        assert read() == (1, 3, 0)
        assert g.cpu.mem_read(actor+11138, 3) == bytes((2, 77, 2))
    write(eq+1236, "B", 10)
    write(eq+854, "3h", 0, 4, 99)
    for row, value in enumerate((1, 0, 2), 209):
        select(row)
        assert read() == (value, 4, 99)
    select(212)
    assert read() == (0, 4, 99)
    select(211)
    assert read() == (2, 4, 99)
    select(211, 0)
    assert read() == (0, 4, 99)

    write(eq+1236, "B", 12)
    write(eq+854, "3h", 2, 8, 6)
    for row, value in enumerate((1, 2, 4, 6, 3, 5, 7), 188):
        select(row)
        assert read() == (value, 8, 6)
    select(198)
    select(206)
    assert read() == (7, 6, 3)
    select(198, 0)
    assert read() == (7, 8, 3)
    # A native refresh wins over stale snapshots.
    write(eq+854, "3h", 1, 4, 5)
    frame()
    assert read() == (7, 4, 3)
    select(206, 0)
    select(194, 0)
    assert read() == (1, 4, 5)
    print("07: shell family/capacity, bow arc and three independent notes passed")
    write(eq+1236, "B", 6)
    ptr = g.alloc(8+75*12)
    write(ptr, "II", 12, 75)
    table = ptr+8
    g.put(eq+1060, table)
    skill = 0
    expected = [(0,5,80,0),(1,5,80,0),(3,3,70,0),(6,3,80,1),(9,2,70,1),
                (15,5,70,0),(16,3,70,0),(17,3,70,0),(18,3,70,0)]
    for i, (ammo, count, power, recoil) in enumerate(expected):
        row = table + ammo*12
        write(row+4, "8B", 9, 4, 66, 77, 0, 0, 0, 88)
        select(133+i)
        assert g.run(0xe10f0, row)
        assert g.cpu.mem_read(row+4,8) == bytes((11,4,66,77,count,power,recoil,88))
    for skill in (135, 281, 299, 0):
        frame()
        for ammo, count, _, _ in expected:
            assert g.run(0xe1120, table+ammo*12) == count+bool(skill)
    for i, (ammo, _, _, _) in enumerate(expected):
        row = table + ammo*12
        select(151+i)
        assert not g.run(0xe10f0, row)
        assert g.cpu.mem_read(row+4,8) == bytes((9,4,66,77,0,0,0,88))
        select(151+i, 0)
        write(row+4, "8B", 11, 4, 66, 77, 4, 60, 1, 88)
        select(133+i)
        assert g.run(0xe1120, row) == 4
        select(151+i)
        assert not g.run(0xe10f0, row)
        select(151+i, 0)
        assert g.cpu.mem_read(row+4,8) == bytes((11,4,66,77,4,60,1,88))
    for flags, magazine in ((8,4),(9,0)):
        write(table+4, "2B", flags, magazine)
        select(133)
        assert g.cpu.mem_read(table+4,2) == bytes((flags,magazine))
        select(133, 0)
    # 48 upgrades a natural rapid round as well as a non-rapid round.
    from verify_style import api_for
    selected = g.get(api_for(g, b"mhgu::StyleRegistryV4", b"SRG4") + 4)
    style = 19
    g.stub(selected, lambda weapon, *_: style if weapon == 6 else 0)
    try:
        for i, (ammo, n, _, recoil) in enumerate(expected):
            row = table + ammo * 12
            for flags, magazine in ((8, 4), (9, 0), (9, 4), (11, 4)):
                base = bytes((flags, magazine, 66, 77, 4, 60, 1, 88))
                g.cpu.mem_write(row + 4, base)
                speed = (50, 45, 37, 37, 45, 35, 35, 35, 35)[i]
                for skill in (0, 135, 281, 299):
                    select(142 + i)
                    actual = bytes(g.cpu.mem_read(row + 4, 8))
                    assert actual == (bytes((11, 4, 66, 77, n, speed, recoil, 88))
                                      if flags & 1 and magazine else base), (ammo, actual)
                style = 0
                frame()
                assert bytes(g.cpu.mem_read(row + 4, 8)) == base
                style = 19
                frame()
                select(142 + i, 0)
                assert bytes(g.cpu.mem_read(row + 4, 8)) == base
        print("GU 48: all nine LBG profiles, natural rapid override, skill, style and ammo isolation passed")
    finally:
        g.cpu.hook_del(g.traps.pop(selected))
    skill = 0
    write(table+4, "2B", 9, 4)
    g.put(eq+400, table)
    select(133)
    assert not g.run(0xe10f0, table)
    select(133, 0)
    g.put(eq+400, 0)
    g.put(eq+1060, 0)
    write(eq+1236, "B", 1)
    print("07: nine GU rapid flags, burst profiles, cancellation, skills and capacity gates passed")
