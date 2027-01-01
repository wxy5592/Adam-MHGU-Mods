"""Replay the packaged reflection code and GU 1.4 part-damage buffers."""
import struct

import menu
from gu_replay import STACK
from unicorn import arm_const as arm

sites = {0x17C11C, 0x176AD0}


def verify_dispatch(g):
    """Unrelated hunter contacts must retain all eight ARM arguments."""
    from unicorn import UC_HOOK_CODE
    contact, enemy, point, body = (g.alloc(n) for n in (184, 48000, 16, 44))
    position = struct.pack("<4f", 15., 21., -84., 0.)
    g.cpu.mem_write(point, position)
    g.cpu.mem_write(contact + 58, bytes([66]))
    g.cpu.mem_write(contact + 65, bytes([1]))
    g.cpu.mem_write(contact + 109, bytes([1]))
    g.put(contact + 12, g.actor)
    g.put(g.actor + 5068, 1)
    actual = []

    def observe(cpu, *_):
        sp = cpu.reg_read(arm.UC_ARM_REG_SP)
        args = [cpu.reg_read(reg) for reg in (arm.UC_ARM_REG_R0, arm.UC_ARM_REG_R1,
                                              arm.UC_ARM_REG_R2, arm.UC_ARM_REG_R3)]
        actual.append(args + [g.get(sp + off) for off in range(0, 16, 4)])

    # HXR1 leaves 176AD0 unpatched and returns that address as continuation.
    resume = g.trampolines.get(0x176AD0, 0x176AD0)
    assert bytes(g.cpu.mem_read(resume, 8)) == struct.pack("<II", 0xE92D4FF0, 0xE24DD004)
    g.cpu.hook_add(UC_HOOK_CODE, observe, begin=resume, end=resume)
    args = [g.alloc(10600), contact, enemy, point, g.alloc(16), g.alloc(16), body, g.alloc(4)]
    assert g.run(0x170968, *args) == 2
    assert actual == [args] and g.cpu.reg_read(arm.UC_ARM_REG_SP) == STACK
    assert g.get(contact + 172) == body and g.get(contact + 176) == enemy
    assert bytes(g.cpu.mem_read(contact + 32, 12)) == position[:12]


def verify(g, *, routed=True, peer_replay=None, both=False, guard_scene=None):
    actor, eq = g.actor, g.eq
    collision, roster = g.alloc(10600), g.alloc(100)
    old = {addr: bytes(g.cpu.mem_read(addr, size)) for addr, size in (
        (actor, 14000), (eq, 1500), (0x1857830, 4), (0x1851FE0, 4),
        (0x2126764, 4), (0x1624B4C, 28), (0x1886DD8 + 16, 4), (0x188CA48, 4))}
    old_traps = set(g.traps)
    credit = []

    def write(addr, fmt, *values):
        g.cpu.mem_write(addr, struct.pack("<" + fmt, *values))

    def virtual(vt, offset, fn):
        code = g.alloc(4)
        g.put(vt + offset, code)
        g.stub(code, fn)

    def monster(slot, first, parts):
        a, s, vt = g.alloc(48000), g.alloc(25000), g.alloc(1200)
        g.put(roster + 28 + 4 * slot, a)
        g.put(a, vt)
        g.put(a + 5160, s)
        virtual(vt, 1012, lambda *_: 0)
        virtual(vt, 880, lambda _, key, *_a: int(key == 9))
        g.put(vt + 1036, 0x9D8B4)
        for offset, value in ((46585, 1), (30290, 1), (4180, 7), (29728, 1)):
            write(a + offset, "B", value)
        write(s + 416, "B", 1)
        write(s + 438, "H", slot)
        g.put(s + 880, 3000)
        write(s + 904, "f", 1.)
        g.put(s + 1280, first)
        # Let GU 710B0 query the resource, 710F0 find impact break type
        # zero, and BAB60 resolve the current hitzone independently of part.
        resource, table, rows = g.alloc(8), g.alloc(80), g.alloc(44 * (len(parts) + 1))
        g.put(a + 30156, resource)
        g.put(resource, table)
        virtual(table, 64, lambda *_: rows)
        tune, kinds = g.alloc(296), g.alloc(4)
        g.put(a + 30188, tune)
        g.put(tune + 108, kinds)
        write(kinds, "3B", 0, 1, 255)
        for i, part in enumerate(parts):
            zone = g.alloc(16)
            write(zone, "3B", 99, 50, 97)
            g.put(s + 1048 + 4 * i, zone)
            write(rows + 44 * i, "H4xBxBxHH", 1, i, part, 0, i)
        write(rows + 44 * len(parts), "H", 0xFFFF)
        return a, s, rows

    def shape(index, start, radius=10, kind=1, end=(0, 0, 0)):
        write(collision + 28 + 32 * index, "B3x7f", kind, radius, *start, *end)

    def reflect(radius=300., owner=actor):
        bits, = struct.unpack("<I", struct.pack("<f", radius))
        g.run(g.symbols["frontier_reflect"], owner, bits)

    def flush():
        # The real 17C11C returns the manager when no camera shake is active.
        assert g.run(0x17C11C, collision) == collision
        assert g.cpu.reg_read(arm.UC_ARM_REG_SP) == STACK

    def clear():
        credit.clear()
        for status in (s1, s2):
            g.cpu.mem_write(status + 1160, bytes(76))
            g.put(status + 1092, 0)

    tracing = any("[FS4] damage trace" in line for _, line in g.logs)

    def settle(damage=102, part=3):
        # Real 97DDC ignores DTT parts without a stagger threshold. Supply a
        # normal active part and run through HP deduction, before the reaction.
        vt, tune = g.get(a1), g.get(a1 + 30188)
        g.put(a1, 0x1734D44)
        write(a1 + 5164, "f", 1.)
        parts = g.alloc(80)
        g.put(tune + 104, parts)
        write(parts + 10 * part, "H", 500)
        write(s1 + 958 + 12 * part, "H", 500)
        write(s1 + 23856, "h", -1)
        g.put(s1 + 884, 3000)
        assert g.get(s1 + 880) == 3000
        g.run(0x97DDC, a1, until=0x9A828)
        assert g.get(s1 + 880) == 3000 - damage and g.half(s1 + 958 + 12 * part) == 500 - damage
        g.put(a1, vt)
        flush()
        if tracing and damage == 102:
            assert any("before=3000 after=2898 drop=102 buffered=102 prior=0" in line
                       for _, line in g.logs)
        print(f"GU 97DDC reduced HP 3000 -> {3000-damage} and stagger 500 -> {500-damage}")

    def check(expected, part=3, hp=None, enemy=None, *, apply=False, sharpness=120, deduct=False):
        enemy = a1 if enemy is None else enemy
        s = s1 if enemy == a1 else s2
        hp = sum(expected) if hp is None else hp
        if apply:
            # The full collision pass must clear old damage via 17260C
            # *before* 17C11C dispatches the reflection.
            g.put(a1 + 5128, 0x40000000)
            write(s1 + 1166, "H", 31337)
            context = g.alloc(56)
            g.put(0x188CA48, context)
            g.put(context + 28, 5)
            for helper in (0x276748, 0x258FFC, 0x16ABAC):
                g.stub(helper, lambda *_: 0)
            g.stub(0x13EFD7C, lambda p, n, *_: g.cpu.mem_write(p, bytes(n)))
            g.run(0x16AB18, collision)
        else:
            flush()
        assert credit == [(enemy, 0, 2, damage) for damage in expected], credit
        for status in s1, s2:
            expected_parts = [hp if status == s and i == part else 0 for i in range(8)]
            assert [g.half(status + 1160 + i * 2) for i in range(8)] == expected_parts
            assert [g.half(status + 1176 + i * 2) for i in range(8)] == expected_parts
            assert not any(g.cpu.mem_read(status + 1192, 44))  # no cut, status, KO or exhaust
        assert g.get(actor + 10100) == sharpness
        if apply or deduct:
            settle(hp,part)
        clear()

    try:
        g.put(0x1857830, collision)
        g.put(0x1851FE0, roster)
        vt = g.alloc(2240)
        g.cpu.mem_write(vt, bytes(g.cpu.mem_read(g.get(actor), 2240)))
        g.put(actor, vt)
        virtual(vt, 508, lambda *_: g.get(actor + 5104))
        g.put(actor + 5104, 4)
        g.put(actor + 10100, 120)
        g.put(actor + 10104, 240)
        write(actor + 5078, "h", 100)
        write(actor + 4177, "B", 2)
        write(actor + 4180, "B", 7)
        write(eq + 1236, "B", 3)
        write(eq + 800, "4h", 250, 100, 100, 100)
        g.put(actor + 4076, 0)
        joints, remap = g.alloc(320), g.alloc(256)
        g.put(actor + 1172, joints)
        g.put(actor + 1176, remap)
        write(remap + 6, "B", 1)
        write(joints + 160 + 16 + 48, "3f", 40, 80, 10)
        # Real C1628 resolves joint 6 at (40,80,10). Facing +Z places
        # the center at (40,80,270), independent of the root translation.
        g.put(collision + 8220, 4)
        a1, s1, rows = monster(0, 1, [4, 3])
        a2, s2, _ = monster(1, 3, [2])
        shape(1, (40, 80, 195))
        shape(2, (40, 80, 310))
        shape(3, (40, 80, 320))
        g.stub(0x9DD40, lambda *args: credit.append(args))
        # GU clears attack links between passes, retaining the evaluated
        # body shapes until 16ABAC rebuilds them.
        clock = g.alloc(108)
        g.put(0x2126764, clock)
        g.put(collision + 8224, actor + 12320)
        assert g.get(0x173EC34 + 40) == 0x16AAD0
        assert g.get(0x173EC34 + 28) == 0x16AB18
        g.run(0x16AAD0, collision)
        assert not g.get(collision + 8224) and g.get(collision + 8220) == 4
        # Full GU path from a zero-damage roar to one selected part. Supply
        # an in-place guard without recoil. Keep both real inline trampolines.
        virtual(vt, 1412, lambda *_: 0)
        virtual(vt, 1416, lambda *_: 12)
        virtual(vt, 1420, lambda *_: 1)
        g.put(actor + 5068, 1)
        write(actor + 5088, "f", 900.)
        g.put(actor + 12768, 1)
        g.put(actor + 9488, 16)
        write(eq + 1241, "B", 0)
        write(actor + 12820, "HBBHHh", 0, 37, 0, 0, 1, 0)
        g.stub(0x2A609C, lambda *_: 0)
        on_guard = g.symbols["skills_on_guard"]
        assert not menu.enabled(g)
        if guard_scene is not None:
            return guard_scene(collision, check)
        assert g.run(0x2EE508, actor) == 1
        check([])
        menu.set_enabled(g, True)
        if both:
            # Open the lance's timed window with the real pre-collision hook.
            # Keep this scene's own weapon snapshot, targets and roster.
            import lion
            menu.set_gouhou(g)
            menu.set_lion(g)
            quest = g.alloc(200)
            g.put(0x188AD90, quest)
            g.put(quest + 164, g.alloc(4096))
            write(actor + 4, "B", 1)
            write(actor + 9478, "H2xH", 32, 0)
            write(clock + 104, "f", 2.)
            spy = lion.watch_gauge(g)
            resume = g.trampolines[0x17260C]
            g.stub(resume, lambda mgr, *_: mgr)
            g.run(0x17260C, collision)
            g.cpu.hook_del(g.traps.pop(resume))
            g.cpu.hook_del(spy)
            assert lion.state(g) == (0, 0, 0)
        assert g.run(0x2EE508, actor) == 1
        assert g.cpu.reg_read(arm.UC_ARM_REG_SP) == STACK
        # Already selected at guard success. A new body layout before
        # submission must neither retarget the strike nor revive it twice.
        shape(2, (40, 80, 2100))
        g.put(collision + 8220, 0)
        check([102])
        if both:
            assert lion.state(g) == (0, 16000, 0)
            menu.set_lion(g, False)
            menu.set_gouhou(g, False)
            print("E401 + E518 + E529: one roar, one reflection, one timed block, zero attack credit")
        if tracing:
            for _ in range(3):
                flush()
        g.put(collision + 8220, 4)
        shape(2, (40, 80, 310))
        # Lance 32:0 enters guard, then 2C515C tests held action bit 27.
        # Keep GU's guard flag, input test and recoil. Stub animations,
        # later action changes and external feedback.
        g.put(actor, 0x174B4F0)
        g.put(0x1886DD8 + 16, 0x1886BB8)
        g.stub(0x19148, lambda *_: 0)
        write(actor + 9478, "H2xH", 32, 0)
        g.stub(0x2C62B4, lambda *_: 0)
        g.stub(0x2AB670, lambda *_: 0)
        g.stub(0x950BCC, lambda *_: 0)
        g.put(actor + 4, 0)
        g.put(actor + 9488, 0)
        g.run(0x282DA8, actor, until=0x2C50F8)
        g.put(actor + 9512, 0)
        g.put(actor + 5140, 1 << 27)
        g.run(0x282DA8, actor)
        assert not (g.get(actor + 9472) & 1) and g.get(actor + 9488) & 16
        for kind, damage in ((1, 25), (37, 0), (38, 0), (42, 0), (43, 0)):
            write(actor + 12820, "HBBHHh", 0, kind, 12, 0, 1, damage)
            assert g.run(0x2EE508, actor) == 1
            check([102], apply=kind == 1)
        # Keep the same local lance and hit a monster simulated by another
        # player. Its buffers must be visible inside 170968, not submitted
        # before or after that call. GU must leave the replica's HP alone.
        write(s1 + 424, "B", 8)
        write(a1 + 29732, "B", 1)
        write(a1 + 29728, "B", 0)
        write(s1 + 904, "f", .7)
        write(actor + 12820, "HBBHHh", 0, 1, 12, 0, 1, 25)
        assert g.run(0x2EE508, actor) == 1
        if peer_replay:
            peer_replay(g, a1, s1, flush, credit)
        else:
            flush()
        assert credit == ([(a1, 0, 2, 102)] if routed else [])
        for off in (1166, 1182):
            assert g.half(s1 + off) == (71 if routed else 0)
        assert g.run(0x97DDC, a1) == 0
        assert g.get(s1 + 880) == 2898 and g.get(a1 + 29728) == 0
        clear()
        check([])
        # A zero-damage roar still reflects. Ownership transfers in either
        # direction between the guard and the next collision pass.
        write(s1 + 904, "f", 1.)
        write(actor + 12820, "HBBHHh", 0, 37, 0, 0, 1, 0)
        for owned in (1, 0):
            assert g.run(0x2EE508, actor) == 1
            write(a1 + 29728, "B", owned)
            check([102] if owned or routed else [])
            check([])
        reflect(owner=g.remote)
        check([])
        write(s1 + 438, "H", 0xFFFF)
        reflect()
        check([])
        write(s1 + 438, "H", 0)
        write(a1 + 29728, "B", 1)
        write(s1 + 424, "B", 0)
        print("Lance, roar, remote replica HP, control transfers and one-shot settlement passed")
        g.put(actor, vt)
        g.run(on_guard, actor)
        menu.set_enabled(g, False)
        check([])  # switching off cancels an unsubmitted impact
        g.run(on_guard, actor)
        check([])
        menu.set_enabled(g, True)
        check([])  # switching back on cannot replay it
        # Execute the real 16DC6C, 9D6F8 and 9D8B4. Attribute the 102
        # pre-defense damage once, with the monster's defense applied once.
        write(s1 + 904, "f", .7)
        reflect()
        assert not credit and not g.get(s1 + 1092)
        check([102], hp=71)
        check([])  # one-shot queue
        if tracing:
            # Clearing the buffer without running monster AI must NOT look
            # like a successful 71 HP hit. Don't confuse recycled spawns.
            flush()
            flush()
            assert any("drop=0 buffered=71" in line for _, line in g.logs)
            reflect()
            check([102], hp=71)
            write(s1 + 23744, "B", 1)
            flush()
            assert "result=unavailable" in g.logs[-1][1]
            write(s1 + 23744, "B", 0)
            assert any("guard weapon=3" in line and "enabled=true" in line for _, line in g.logs)
        write(s1 + 904, "f", 1.)
        reflect()
        reflect()
        g.put(s1 + 1092, 1)
        write(s1 + 1166, "H", 9)
        write(s1 + 1182, "H", 9)
        check([102, 102], hp=213)  # two successes coexist with normal damage
        for grade, damage in enumerate((42, 63, 85, 89, 102, 112, 118)):
            g.put(actor + 5104, grade)
            reflect()
            check([damage])
        g.put(actor + 5104, 4)
        write(0x1624B4C + 16, "f", 1.4)
        reflect()
        check([119])
        write(0x1624B4C + 16, "f", 1.2)
        write(s1 + 23988, "f", 100.)  # GU hardened-state subtraction
        reflect()
        check([71])
        g.put(s1 + 23988, 0)
        write(eq + 800, "4h", 200, -100, 0, 0)
        reflect()
        check([81])
        write(eq + 800, "h", 250)
        # Choose by surface distance, including capsule midpoints and
        # cylinder end caps. In a tie, keep the earliest native row.
        shape(3, (40, 80, 420), 145)
        reflect()
        check([102], 2, enemy=a2)
        shape(3, (60, -500, 270), 10, 2, (60, 500, 270))
        reflect()
        check([102], 2, enemy=a2)
        shape(3, (40, 110, 270), 100, 3, (40, 500, 270))
        reflect()
        check([102])
        write(rows + 44 + 10, "H", 0x100)
        reflect()
        check([102], 2, enemy=a2)
        write(rows + 44 + 10, "HH", 0, 9)
        reflect()
        check([102], 2, enemy=a2)
        write(rows + 44 + 12, "H", 1)
        g.put(s2 + 880, 0)
        shape(1, (40, 80, -200))
        shape(2, (40, 80, 580))
        reflect()
        check([102])
        reflect(299.9)
        check([])
        shape(2, (590, 80, 10))
        reflect()
        check([])
        g.put(actor + 4076, 0x4000)
        reflect()
        check([102])
        for kind in (4, 5, 6, 10, 15):
            write(eq + 1236, "B", kind)
            reflect()
            check([])
        for kind in (0, 1, 2, 3, 7, 8, 9, 11, 12, 13, 14, 16, 17):
            write(eq + 1236, "B", kind)
            reflect()
            check([102])
        write(eq + 1236, "B", 0)
        g.put(actor + 10104, 0)
        reflect()
        check([])
        g.put(actor + 10104, 240)
        reflect(owner=g.remote)
        check([])
        for addr, value in ((s1 + 23744, 8), (s1 + 1452, 1),
                            (a1 + 4180, 9), (actor + 4180, 9), (s1 + 880, 0)):
            saved = g.get(addr)
            reflect()
            g.put(addr, value)
            check([])
            g.put(addr, saved)
        menu.set_enabled(g, False)
        print("GU skill toggle, geometry, ownership, hitzones, sharpness, damage and impact break passed")
    finally:
        for addr in set(g.traps) - old_traps:
            g.cpu.hook_del(g.traps.pop(addr))
        for addr, data in old.items():
            g.cpu.mem_write(addr, data)
