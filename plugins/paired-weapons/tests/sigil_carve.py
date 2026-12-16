"""Exercise GU's live carve selector (41) and balloon gesture (32)."""

import struct
from unicorn import arm_const


def check(g, actor, eq, frame, toggle, write):
    # 2D4544 passes mode == 3 for a carve (QuestDialog 81 on failure).
    # itemData_eng/chS.gmd row pair 45: Raw Meat / 生肉.
    manager, point, info = g.alloc(160), g.alloc(160), g.alloc(64)
    inventory, message = g.alloc(4), g.alloc(4)
    old_manager = g.get(0x1889EC0)
    old_kind = bytes(g.cpu.mem_read(eq + 1236, 1))
    old_node = g.half(actor + 12974)
    vt = g.get(actor)
    old_virt = g.get(vt + 868), g.get(vt + 940)
    received, errors, stubs = [], [], []

    def stub(pc, fn):
        assert pc not in g.traps, hex(pc)
        g.stub(pc, fn)
        stubs.append(pc)

    def acquire(kind, carve, item, amount, expected):
        write(eq + 1236, "B", kind)
        frame()
        # The native node has one use left and a preselected drop.
        write(point + 78, "HHHB", 1, 2, item, amount)
        received.clear()
        assert g.run(0x2E07C4, actor, carve, 0) == 1
        assert received == [(actor, item, 3, expected)], (kind, item, amount, received)
        assert g.half(point + 78) == 0
        assert g.run(0x2E07C4, actor, carve, 0) == 0
        assert len(received) == 1 and errors[-1] == (81 if carve else 80)

    try:
        g.put(0x1889EC0, manager)
        g.put(manager + 92, point)
        write(point + 76, "H", 9)
        write(actor + 12974, "H", 9)
        g.put(vt + 868, inventory)
        g.put(vt + 940, message)
        stub(inventory, lambda *args: received.append(args))
        stub(message, lambda _, __, code, ___: errors.append(code))
        stub(0x276278, lambda *_: actor)
        stub(0x194228, lambda *_: info)
        for pc in (0x1943BC, 0x3A864C, 0x4EF090):
            stub(pc, lambda *_: 0)
        acquire(1, 1, 45, 1, 1)
        toggle(97, 1)
        acquire(1, 1, 45, 1, 2)
        acquire(1, 1, 45, 3, 2)
        acquire(1, 1, 46, 1, 1)
        acquire(1, 0, 45, 1, 1)
        acquire(7, 1, 45, 1, 1)
        toggle(97, 0)
        acquire(1, 1, 45, 1, 1)
        table = g.alloc(16)
        g.put(point+56,table)
        rng = []
        stub(0x3F8344, lambda *_: rng.pop(0))
        for p in (*range(1,7),15,45,90,91):
            for j in range(8):
                toggle(576+8+j,(p>>j)&1)
            for chance,roll,carve,w,again in (
                (30,8+p,0,1,True),(30,9+p,0,1,False),(29,0,0,1,False),
                (30,0,1,1,False),(30,0,0,7,False),(100,0,0,1,True)):
                if roll>=100:
                    continue  # no failing roll when p reaches 91
                write(eq+1236,"B",w)
                write(point+78,"HHHB",1,2,0,0)
                write(table,"BBHBBHB",chance,1,45,100-chance,2,46,255)
                rng[:]=[0]+([roll] if chance>=30 and not carve and w==1 else [])+([99] if again else [])
                received.clear()
                assert g.run(0x2E07C4,actor,carve,0)==1
                expected=(46,2) if again and chance<100 else (45,1)
                assert received==[(actor,expected[0],3,expected[1])] and not rng,(p,chance,roll,received,rng)
                assert g.half(point+78)==0
        for j in range(8):
            toggle(576+8+j,0)
        g.put(point+56,0)
        print("GU 33: 1..91, weight 29/30, proc boundaries, one node, one reroll, weapon and carve gates passed")
        print("07 GU carve: fixed two raw meat, gather exclusion, single node use, weapon change, toggle passed")
    finally:
        for pc in stubs:
            g.cpu.hook_del(g.traps.pop(pc))
        g.put(vt + 868, old_virt[0])
        g.put(vt + 940, old_virt[1])
        g.put(0x1889EC0, old_manager)
        write(actor + 12974, "H", old_node)
        g.cpu.mem_write(eq + 1236, old_kind)
    balloon(g, actor, eq, frame, toggle, write)


def balloon(g, actor, eq, frame, toggle, write):
    # StartMenuMsg 443 + 4 = wave, action index 5 maps to slot 0.
    assert g.half(0x16289D2 + 2 * 5) == 0
    old_manager = g.get(0x18977A0)
    manager, obj = g.alloc(880), g.alloc(5040)
    saved = [(p, bytes(g.cpu.mem_read(p, n))) for p, n in (
        (actor + 4, 4), (actor + 64, 12), (actor + 4076, 4), (actor + 9478, 6),
        (actor + 9512, 4), (actor + 10057, 3), (actor + 10504, 4), (eq + 1236, 1))]
    stubs = []

    def wave(on, prior, yaw, before, after, present=True, local=True, kind=1):
        write(actor + 9478, "H2xH", 2, 0)
        frame()
        nonlocal is_local
        toggle(417, on)
        write(eq + 1236, "B", kind)
        write(actor + 9478, "H2xH", 0x800, 0)
        write(actor + 5, "B", 1)
        write(actor + 10057, "BBB", 0x12 if prior else 2, 4, 8)
        write(actor + 10504, "f", before)
        frame()
        write(actor + 64, "3f", 0., 0., 0.)
        write(actor + 4076, "I", yaw)
        g.put(manager + 856, obj if present else 0)
        g.put(obj + 4, 0)
        g.put(obj + 4984, 77)
        is_local = local
        g.run(0x2B8EBC, actor, 0)
        assert struct.unpack("<f", g.cpu.mem_read(actor + 10504, 4)) == (after,)
        replied = int(bool(local and present and not yaw and (not prior or (on and kind == 1))))
        assert g.get(obj + 4) == replied and g.get(obj + 4984) == (0 if replied else 77)
        assert g.cpu.mem_read(actor + 10057, 3) == bytes([0x12 if prior or replied else 2, 4, 8])
        if replied:
            g.put(obj+4984,77)
            g.run(0x2B8EBC,actor,0)
            assert g.get(obj+4984)==77

    is_local = True
    try:
        g.put(0x18977A0, manager)
        write(obj + 64, "3f", 0., 0., 100.)
        # At +Z, the external atan2f is zero. GU itself computes the
        # facing window, writes the balloon's response, and sets the timer.
        for pc, fn in ((0x27BCD0, lambda *_: int(is_local)), (0x53AA84, lambda *_: 0),
                       (0x13EFD70, lambda *_: g.cpu.reg_write(arm_const.UC_ARM_REG_S0, 0))):
            assert pc not in g.traps
            g.stub(pc, fn)
            stubs.append(pc)
        wave(0, False, 0, 0., 600.)
        wave(0, True, 0, 40., 40.)
        wave(1, True, 0, 40., 600.)
        wave(1, True, 0, 750., 750.)
        wave(1, True, 0x8000, 0., 0.)
        wave(1, True, 0, 0., 0., present=False)
        wave(1, True, 0, 0., 0., local=False)
        wave(1, True, 0, 0., 0., kind=7)
        wave(0, True, 0, 0., 0.)
        print("07 GU balloon: repeat wave, facing, absence, remote, long timer, weapon and toggle passed")
    finally:
        for pc in stubs:
            g.cpu.hook_del(g.traps.pop(pc))
        g.put(0x18977A0, old_manager)
        for p, old in saved:
            g.cpu.mem_write(p, old)


def frontier(elf):
    """Replay the original 32, 41, 43 branches with ordinary socket records."""
    from verify_assets import Machine, MEM
    m = Machine(elf, thumb=True)
    actor, stack = 0x83A28E70, MEM + 0x20000
    m.put(0x82C3B320, MEM + 0x10000)
    m.put(0x82C3B324, 0)
    m.trap(0x816D5C58, lambda *_: 3)
    m.trap(0x81902A2C, lambda *_: 0)
    m.trap(0x818E3AD0, lambda *_: present)
    m.trap(0x818E3AE4, lambda *_: 0)
    m.trap(0x8171A03E, lambda *_: 0)

    def branch(pc, end):
        c = m.c
        c.reg_write(arm_const.UC_ARM_REG_R4, actor)
        c.reg_write(arm_const.UC_ARM_REG_R6, actor)
        c.reg_write(arm_const.UC_ARM_REG_SP, stack)
        c.emu_start(pc | 1, end, count=4000)
        assert c.reg_read(arm_const.UC_ARM_REG_PC) == end

    for kind in (0, 32, 41, 43):
        record = struct.pack("<8H", 0, 0, kind, 0, 0, 1, 0, 0)
        m.c.mem_write(actor + 2336, record * 3)
        for item, amount in ((40, 1), (40, 3), (41, 1)):
            m.c.mem_write(stack + 8, struct.pack("<HH", item, amount))
            m.c.reg_write(arm_const.UC_ARM_REG_R1, item)
            branch(0x817D73FA, 0x817D7440)
            expected = 2 if kind == 41 and item == 40 else amount
            assert m.c.mem_read(stack + 10, 2) == struct.pack("<H", expected)
        for present, yaw in ((0, 0x4000), (1, 0x4000), (1, 0x5800), (1, 0x5801)):
            m.put(actor + 0xA4, yaw)
            m.put(actor + 0xC8A, 0)
            m.put(actor + 0xC60, 0)
            branch(0x817EBBF2, 0x817EB79A)
            found = present and yaw <= 0x5800
            assert m.c.mem_read(actor + 0xC60, 2) == struct.pack("<H", 300 if found else 0)
            assert m.c.mem_read(actor + 0xC8A, 1)[0] == (found and kind != 32)
        m.put(actor + 0x418, 2)
        branch(0x8152D486, 0x8152D2D6)
        assert m.c.mem_read(actor + 0x418, 4) == struct.pack("<I", 0x10002 if kind == 43 else 2)
    from unicorn import UC_HOOK_CODE
    m.trap(0x8239DF90, lambda a,b,*_:a//b)
    m.trap(0x818FE0BE, lambda *_:roll)
    item=MEM+0x33000
    m.c.mem_write(item,struct.pack("<HH",30,45))
    m.put(stack+8,actor)
    m.put(stack+4,0)
    def stop(c,*_):
        c.emu_stop()
    for end in (0x8183FEB0,0x81840056):
        m.c.hook_add(UC_HOOK_CODE,stop,begin=end,end=end)
    for p in range(1,7):
        for weight,roll,repeat in ((29,0,False),(30,8+p,True),(30,9+p,False)):
            m.c.mem_write(actor+2336,struct.pack("<8H",33,0,0,p,0,0,0,0)+bytes(32))
            for i,n in ((5,item),(6,weight*100),(7,100),(9,65535),(10,0),(11,0)):
                m.c.reg_write(arm_const.UC_ARM_REG_R0+i,n)
            m.c.reg_write(arm_const.UC_ARM_REG_SP,stack)
            m.c.emu_start(0x8183ff35,0x81840110,count=7000)
            assert m.c.reg_read(arm_const.UC_ARM_REG_PC)==(0x8183feb0 if repeat else 0x81840056)
            assert m.c.reg_read(arm_const.UC_ARM_REG_R10)==int(repeat)
    print("Vita 33: actual socket addition, 30% threshold and 9+p chance passed")
    print("Vita 32, 41, 43: original socket matching, facing bounds, meat count and horn flag passed")


if __name__ == "__main__":
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "great-sword-extreme/tests"))
    frontier(Path(sys.argv[1]))
