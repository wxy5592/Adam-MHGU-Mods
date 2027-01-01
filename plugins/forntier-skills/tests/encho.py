"""GU 1.4 T189 in the packaged ARM plugin. No save files leave Unicorn."""
import struct
import sys
from pathlib import Path
from unicorn import arm_const as arm, UC_HOOK_CODE

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_skills import start, KATSU
from verify_levels import select
from verify_style import api_for
from lion import tick, write
import lion_stats as stats
import katsu, garou, menu, batsunou

sites = KATSU | {0xE0DA0, 0x2864C4}
NAME = "红焰的威光"


def choose(g, n, slot=0):
    select(g, NAME, f"{NAME}+{n}" if n else "关", slot)


def service(g, a):
    return g.run(g.get(api_for(g, b"adam::FlameV1", b"FLM1")), a)


def panels(g):
    a = g.actor
    temp = g.alloc(1500)
    for n in (0, 1, 2, 1, 0):
        choose(g, n)
        assert service(g, a) == n and not service(g, g.remote)
        resist = (0, 20, 30)[n]
        fire = (37, 40, 44)[n]
        for hp in (41, 40, 1, 41):
            write(g, a + 5078, "h", hp)
            raw = (360 if hp <= 40 and n == 2 else 240) + (100 if n else 0)
            for _ in range(2):
                assert stats._refresh(g) == (raw, -10, fire, 22)
                assert g.half(g.eq + 844) == resist
                assert g.get(g.eq + 976) == int(n > 0)
            if n:
                assert g.half(g.eq + 842) == (61 if hp <= 40 else 1)
        # Recalculate the second hand independently and keep the other type.
        g.cpu.mem_write(temp, bytes(g.cpu.mem_read(g.eq, 1500)))
        write(g, temp + 342, "4h", 2, 1, 47, 30)
        for actor, expected in ((a, 30 + n*3), (g.remote, 30), (0, 30)):
            g.run(0xE2DB4, temp + 4, actor, 0)
            assert (g.half(temp + 838), g.half(temp + 840)) == (47, expected)
        for native, expected in [(61, 46), (62, max(fire, 42)), (63, fire if n else 27)]:
            garou.skill(g, native, True)
            assert stats._refresh(g)[2] == expected, (n, native, stats._panel(g, g.eq))
            garou.skill(g, native, False)
        garou.skill(g, 45, True)
        stats._refresh(g)
        assert g.half(g.eq + 844) == max(20, resist)
        garou.skill(g, 45, False)
        if n:
            for base in (0, 121):
                stats._base(g, g.eq, first=base)
                g.run(g.symbols["lion_refresh"], a)
                assert g.half(g.eq + 838) == (127 if base else 0)
            stats._base(g, g.eq)
    choose(g, 1)
    katsu.boost(g, False)
    assert stats._refresh(g)[0] == 270
    select(g, "喝", "赤魂")
    assert stats._refresh(g)[0] == 270
    select(g, "喝", "青魂")
    katsu.boost(g, True)
    katsu.check(g, 100, 200)
    select(g, "喝", "关")
    write(g, a + 5078, "h", 40)
    menu.set_futai(g)
    for n in (1, 2):
        choose(g, n)
        for weapon in (0, 4, 6, 16, 17, 18):
            write(g, g.eq + 1236, "B", weapon)
            assert stats._refresh(g)[0] == (541 if weapon in (4, 6) else 610)
            assert g.half(g.eq + 842) == 61
    menu.set_futai(g, False)
    write(g, g.eq + 1236, "B", 0)
    write(g, a + 5078, "h", 100)
    print("T189 panels, off-hand, native skills, low health, E501/E180, E458/E459, Z024 passed")


def heat(g):
    a = g.actor
    climate = 0
    g.put(0x18977A0, g.alloc(1100))
    g.stub(0x500818, lambda *_: climate)
    for n in (0, 1, 2):
        choose(g, n)
        for climate in (0, 1, 2, 3, 1):
            assert batsunou.sample(g, a)[1] == (60 if n == 2 and climate in (1, 2) else 120)
        for site in (0x2A6BDC, 0x2A38B0, 0x2A55A0):
            assert g.run(g.symbols["skills_lookup"], a, 16, site) == int(n > 0 and site == 0x2A6BDC)
        for short in (0, 1):
            for native in (0, 1):
                garou.skill(g, 17, native)
                g.cpu.reg_write(arm.UC_ARM_REG_R4, a)
                g.cpu.reg_write(arm.UC_ARM_REG_R5, a + 10376)
                g.cpu.reg_write(arm.UC_ARM_REG_R6, short)
                g.run(0x2A5688, until=0x2A56C0)
                value, = struct.unpack("<f", g.cpu.mem_read(a + 10376, 4))
                assert value == (22 if short else 32)*(1., 1.5, 3.)[n]/(native + 1)
                garou.skill(g, 17, False)
    select(g, "拔纳术", "拔纳术+2")
    g.run(0x2A2560, a, 0)
    assert batsunou.sample(g, a)[1] == 30
    g.run(0x2A2560, a, 1)
    assert batsunou.sample(g, a)[1] == 60
    climate = 0
    assert batsunou.sample(g, a)[1] == 120
    select(g, "拔纳术", "关")
    print("T189 E136/E296, conditional E027/E028, all thermal floor intervals passed")


def bombs(g):
    p = g.alloc(6000)
    for n in (0, 1, 2):
        choose(g, n)
        assert g.run(g.symbols["skills_lookup"], g.actor, 178, 0x1947D0) == int(n > 0)
        for native in (0, 178, 305, 295):
            if native:
                garou.skill(g, native, True)
            for site in (0x45FEA0, 0x46034C, 0x460B80, 0x467D54):
                for raw in (100, 180):
                    write(g, p + 5088, "h", raw)
                    g.cpu.reg_write(arm.UC_ARM_REG_R4, p)
                    g.cpu.reg_write(arm.UC_ARM_REG_R9 if site == 0x46034C else arm.UC_ARM_REG_R5, g.actor)
                    g.run(site - 12, until=site + 0x58)
                    # GU truncates the single-precision product 180 * 1.30f.
                    expected = min(255, raw*3//2) if n else ({100:130, 180:233}[raw] if native else raw)
                    assert g.half(p + 5088) == expected, (hex(site), native, raw, g.half(p + 5088))
            if native:
                garou.skill(g, native, False)
    print("T189 bomb craft, four GU explosion paths, native composites and 255 cap passed")


def shots(g):
    a = g.actor
    p, setup = g.alloc(6100), g.alloc(128)
    c = p + 5032
    g.put(p + 4972, setup)
    g.put(c + 12, p)
    write(g, c + 16, "B", 2)
    write(g, c + 109, "B", 1)
    g.put(c + 112, a)
    saved = g.get(a+12), g.get(g.get(a)+508)
    g.put(a+12, 1)
    cb = g.alloc(4)
    g.stub(cb, lambda *_: 2)
    g.put(g.get(a)+508, cb)

    def shell_row(_, index, *_args):
        value = {8: 1.10, 9: 1.20}.get(index, 1.)
        g.cpu.reg_write(arm.UC_ARM_REG_S0, struct.unpack("<I", struct.pack("<f", value))[0])

    g.stub(0x4A2ED0, shell_row)
    seen = []
    g.stub(g.skill_resume, lambda *_: seen.append((g.half(c+56), g.half(c+80))) or 2)

    def shot(w, row, kind, flags=16, owner=a):
        write(g, g.eq + 1236, "B", w)
        write(g, setup + 4, "III", 48 if w == 9 else 42, row, owner)
        write(g, c + 56, "HB", 40, kind)
        g.put(c + 72, flags)
        write(g, c + 80, "H", 30)
        for _ in range(2):
            assert g.run(g.skill_contact, g.collision, c, g.enemy, 0, 0, 0, 0, 0) == 2
            assert (g.half(c+56), g.half(c+80)) == (40, 30)
        second = seen.pop()
        assert seen.pop() == second
        return second

    for n in (1, 2, 0):
        choose(g, n)
        for row in (0, 8, 15, 20, 24, 29, 33, 41):
            assert shot(9, row, 2) == ((40,30), (48,33), (52,36))[n]
        for row in (9, 14, 21, 23, 30, 32):
            assert shot(9, row, 2) == ((40,30), (52,30), (56,30))[n]
        for w in (4, 6):
            for row in (9, 10, 11, 79):
                assert shot(w, row, 2) == ((40,30), (60,48), (60,51))[n]
                assert shot(w, row, 1) == (40, 30)
            for row in (15, 50, 55, 56):
                assert shot(w, row, 1) == (40, 30+3*n)
                assert shot(w, row, 1, 32) == (40,30)
            assert shot(w, 14, 2) == shot(w, 9, 2, owner=g.remote) == (40,30)
        for site in (0x462E8C, 0x466D68, 0x466DDC, 0x11E0230):
            assert g.run(g.symbols["skills_lookup"], a, 175, site) == int(n > 0)
        assert g.run(g.symbols["skills_lookup"], a, 175, 0x11B099C) == 0
        # The standard GU projectile snapshots the artillery skills once.
        # Do not double-count armor 175/176/287 on the explosion.
        for native in (175, 176, 287):
            garou.skill(g, native, True)
            for row in (0, 9):
                write(g, g.eq+1236, "B", 9)
                write(g, setup+4, "III", 48, row, a)
                write(g, c+56, "H", 40)
                assert g.run(0x4A1B6C, p) == a
                g.run(0x47631C, p)
                assert g.half(c+56) == (40 if n else 44 if native == 176 else 48)
            write(g, g.eq+1236, "B", 4)
            for row in (9, 10, 11, 30, 63, 64, 68, 79):
                write(g, setup + 4, "III", 42, row, a)
                g.put(p + 5608, 0)
                g.cpu.reg_write(arm.UC_ARM_REG_R4, p)
                g.cpu.reg_write(arm.UC_ARM_REG_R5, a)
                g.cpu.reg_write(arm.UC_ARM_REG_R6, p + 5608)
                g.run(0x46FED0, until=0x46FF24)
                expected = 0x20000 if native == 176 else 0x40000
                if n:
                    expected = 0x40000 if row in (30, 63, 64) else 0
                assert g.get(p + 5608) == expected, (n, native, row, g.get(p + 5608))
            garou.skill(g, native, False)
        g.put(p + 5608, 0)
        if n:
            g.put(p + 5612, 1)
            assert shot(4, 15, 1) == (40, 30)
            g.put(p + 5612, 0)
    print("T189 native shells, Wyvern Fire, crag, elemental shots, ownership and restoration passed")
    g.put(a+12, saved[0])
    g.put(g.get(a)+508, saved[1])
    g.cpu.hook_del(g.traps.pop(0x4A2ED0))
    g.cpu.hook_del(g.traps.pop(g.skill_resume))


def blast(g, actor, active=True):
    # Use 176AD0's real continuation at 9D8B4, channel 15. Only the
    # preceding hit test, part choice and status-lock predicate are supplied.
    enemy = g.enemy
    state = g.get(enemy+5160)
    c, tune, row, kinds, lock = [g.alloc(n) for n in (184, 300, 24, 4, 4)]
    g.put(c + 12, actor)
    g.put(c + 48, 0x20)
    write(g, c + 56, "HB", 20, 1)
    g.put(c + 72, 0x20000)
    write(g, c + 80, "H", 10)
    write(g, c + 109, "B", 1)
    g.put(enemy + 30188, tune)
    g.put(tune + 108, kinds)
    g.put(tune + 184, row)
    write(g, kinds, "3B", 0, 126, 255)
    write(g, row + 12, "h", 124)
    g.put(g.get(enemy) + 924, lock)
    locked = 0
    g.stub(lock, lambda *_: locked)
    second = g.alloc(48000)
    g.cpu.mem_write(second, bytes(g.cpu.mem_read(enemy, 48000)))
    secondary = g.alloc(25000)
    g.cpu.mem_write(secondary, bytes(g.cpu.mem_read(state, 25000)))
    g.put(second + 5160, secondary)

    def deliver(cpu, *_):
        target = cpu.reg_read(arm.UC_ARM_REG_R2)
        g.put(c + 176, target)
        write(g, c + 180, "B", 1)
        write(g, cpu.reg_read(arm.UC_ARM_REG_SP), "2I", g.half(c + 80), 0)
        for i, v in enumerate((target, 3, 15, 0)):
            cpu.reg_write(arm.UC_ARM_REG_R0+i, v)
        cpu.reg_write(arm.UC_ARM_REG_PC, 0x9D8B4)

    resume = g.skill_resume
    trap = g.cpu.hook_add(UC_HOOK_CODE, deliver, begin=resume, end=resume)

    def contact(target, expected, prior=0, current=90):
        s = g.get(target + 5160)
        write(g, s+1166, "h", 8)
        write(g, s+1198, "h", 3)
        write(g, s+1232, "h", prior)
        write(g, s+23976, "hh", 100, current)
        g.run(g.skill_contact, g.collision, c, target, 0, 0, 0, 0, 0)
        actual = g.half(s+1166), g.half(s+1198), g.half(s+1232)
        assert actual == (8+expected, 3+expected, 10+prior), (expected, actual)

    extra = 24 if active else 0
    try:
        contact(enemy, 0, current=89)
        contact(enemy, extra)
        contact(second, extra)
        assert g.run(0xAAB9C, second, 10) == 1
        g.run(0xAAC54, second, until=0xAACF8)
        assert (g.half(secondary+1166), g.half(secondary+1198)) == (132+extra, 127+extra)
        contact(enemy, 0, 10)  # threshold already crossed in this pass
        locked = 1
        contact(enemy, 0)
        assert g.run(0xAAB9C, enemy, 10) == 0
        locked = 0
        for addr, value in ((enemy+29728, 0), (state+880, 0), (state+23756, 1),
                            (enemy+29664, 14), (c+72, 2)):
            old = g.get(addr) if addr % 4 == 0 else g.cpu.mem_read(addr, 1)[0]
            write(g, addr, "I" if addr % 4 == 0 else "B", value)
            contact(enemy, 0)
            write(g, addr, "I" if addr % 4 == 0 else "B", old)
        contact(enemy, extra)
    finally:
        g.cpu.hook_del(trap)
    print("T189 blast threshold, locked/dead targets, two targets, native queue and ownership passed")


def verify(g):
    katsu.prepare(g)
    panels(g)
    heat(g)
    bombs(g)
    shots(g)
    choose(g, 2)
    garou.skill(g, 178, True)
    blast(g, g.actor)
    choose(g, 0)
    choose(g, 1, 1)
    choose(g, 2, 2)
    cold = g.reboot(g.files)
    for slot, setting in enumerate(("关", NAME+"+1", NAME+"+2")):
        menu.preference(cold, NAME, "技能等级", setting, slot=slot)
    print("T189 rank persistence in three independent FSK1 slots passed")


def verify_peers(g, other):
    for vm in (g, other):
        katsu.prepare(vm)
    send = stats._transport(g)
    strike = katsu.direct(other)
    for rank in (1, 2, 0, 2):
        choose(g, rank)
        send(other, stats._snapshot(g, g.actor))
        assert service(other, other.remote) == rank
        assert service(other, other.actor) == 0
    select(g, "喝", "青魂")
    send(other, stats._snapshot(g, g.actor))
    blast(other, other.remote)
    assert strike()
    katsu.check(other, 100, 200)
    tick(other, 180)
    assert not service(other, other.remote)
    blast(other, other.remote, False)
    katsu.check(other, 100, 200)
    print("T189 FLM1 send, receive, disable, peer timeout and simultaneous gifts passed")


def unavailable(sdk):
    g = katsu.prepare(start(sdk, missing=0xE0DA0))
    choose(g, 2)
    assert service(g, g.actor) == 0 and stats._refresh(g) == (240, -10, 37, 22)
    assert any("E473 disabled" in msg for _, msg in g.logs)
    select(g, "喝", "赤魂")
    katsu.check(g, 100)
    print("T189 missing equipment lookup disables the row, direct E458 still works")


if __name__ == "__main__":
    sdk = Path(sys.argv[1])
    verify(start(sdk))
    verify_peers(start(sdk), start(sdk, reverse=True))
    unavailable(sdk)
