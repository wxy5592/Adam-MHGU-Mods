"""79/4 cutting arc. Frontier family 86 and GU's ordinary vs alternate bow shells."""
from pathlib import Path
import math
import struct
import sys
from unicorn import arm_const as arm

sys.path.insert(0, str(Path(__file__).resolve().parent))
from azure_lance import arguments, scene, near
from azure_source import Machine, MEM, load_dat


def source(args):
    d = load_dat(args.dat)
    m = Machine(args.vita, True)
    bank, actor, hit, work, child, table, world = (MEM + 65536*i for i in range(1, 8))

    def read(addr, fmt):
        return struct.unpack("<" + fmt, m.c.mem_read(addr, struct.calcsize("<" + fmt)))

    def copy(dest, src, size, _):
        m.c.mem_write(dest, bytes(m.c.mem_read(src, size)))
        return dest

    m.put(0x823D43DC, 0x823D43E0)
    m.put(0x82BB48C0, bank)
    m.put(0x82C3B320, world)
    for key, pos, size in ((1632, table, 1536), (1404, table + 4096, 256)):
        ptr, = struct.unpack_from("<I", d, key)
        m.put(bank + key, pos)
        m.c.mem_write(pos, d[ptr:ptr + size])
    for number in range(5):
        m.put(actor + 2336, 79)
        m.c.mem_write(actor + 2342, struct.pack("<H", number))
        assert m.call(0x817C4152, actor) == (number - 1) & 0xFFFFFFFF
        assert m.call(0x817C419A, actor, 1, bank + 3200) == (number - 1 if number else 1)
        assert read(bank + 3200, "I") == (int(number != 0),)
    assert read(table + 920, "7h") == (130, 5, 32, 0, 120, 23, 30)
    assert read(table + 1242, "19h") == (7, *(50,)*4, *(120,)*4, *(100,)*4, 3, 1, 480, 1180, 3, 1)
    assert tuple(read(table + i, "6h")[0] for i in (970, 1018, 1066)) == (12, 24, 12)
    assert read(table + 4096 + 8, "H") == (0,)  # 817C4152 != native type -> no model override
    m.put(hit + 28, work)
    m.put(hit + 172, actor)
    m.put(hit + 4, 86 | 1 << 16)
    m.put(work, 3)
    m.put(work + 4, 0x3F800000)
    m.put(work + 36, 777)
    m.put(work + 40, 32 + (1 << 16))
    m.put(work + 456, 7)
    m.put(work + 492, 1)
    m.c.mem_write(actor + 3, b"\x0a")
    m.c.mem_write(hit + 56, struct.pack("<3f", 100., 1550., 200.))
    m.c.mem_write(hit + 84, struct.pack("<4f", -25, 0, 0, -5))
    emitted, effects, sounds = [], [], []

    def alloc(pool, *_):
        assert pool == 2
        p = child + len(emitted)*2048
        m.put(p + 28, p + 512)
        emitted.append((tick, p))
        return p

    m.trap(0x81DBAD70, alloc)
    m.trap(0x823D2000, lambda p, val, size, _: m.c.mem_write(p, bytes([val])*size))
    m.trap(0x823D2010, copy)
    m.trap(0x823D2150, copy)
    m.trap(0x8100C160, lambda *_: 0)  # yaw zero
    m.trap(0x81919CAE, lambda *_: 0xFFFFFFFF)  # no Vita renderer
    m.trap(0x8239DFAE, lambda x, y, *_: x % y)
    m.trap(0x8239DFBE, lambda x, y, *_: x % y)
    m.trap(0x8239DF90, lambda x, y, *_: x // y)
    for fn in (0x817074D6, 0x81705878, 0x81E968CE, 0x81818BF8):
        m.trap(fn, lambda *_: 0)  # open air for the falloff probe
    m.trap(0x8122A468, lambda *_: m.c.reg_write(arm.UC_ARM_REG_S0, 0x3F800000))
    m.trap(0x81F497FC, lambda fx, cue, *_: effects.append((fx, cue)))
    m.trap(0x818DD2DC, lambda a, cue, *_: sounds.append((a, cue)))
    # Run the retail permutation. The GU fixture uses the same snapshot 777.
    sp = MEM + 0x1B0000
    m.c.reg_write(arm.UC_ARM_REG_SP, sp)
    m.c.reg_write(arm.UC_ARM_REG_R11, work)
    m.c.reg_write(arm.UC_ARM_REG_R4, 0x82BB48C0)
    m.put(sp + 0x2C, 777)
    m.c.emu_start(0x81E95323, 0x81E95414, count=5000)
    assert m.c.reg_read(arm.UC_ARM_REG_PC) == 0x81E95414
    order = read(work + 460, "7H")
    assert order == (5, 3, 0, 1, 2, 4, 6)
    assert read(work + 476, "7H") == tuple(range(0, 21, 3))
    for tick in range(19):
        m.call(0x81E963D2, hit)
    assert [tick for tick, _ in emitted] == list(range(0, 21, 3))
    assert effects == [(4005, 3)] and sounds == [(actor, 0)]
    for i, (_, p) in enumerate(emitted):
        assert read(p + 4, "2H") == (86, 6)
        assert read(p + 108, "2H") == (12, 1)
        assert read(p + 144, "H") == (0x2008,) and read(p + 119, "B") == (2,)
        assert read(p + 84, "f") == (-30.,)
        info = p + 512
        assert read(p + 160, "I") == (info + 628,)
        assert read(info + 628, "HHII7f") == (126, 0, 0, 0, 50., 0., 0., 0., 0., 0., 0.)
        assert read(info + 708, "H6x2bH") == ((352, 2, 4, 0) if i % 2 == 0 else (352, 0, -1, 0))
        assert read(info + 524, "B3xI16xI") == (2, 3, 6)
        x1, _, z1, x2, _, z2 = read(info + 532, "3f8x3f")
        near((math.hypot(x1,z1),x1+x2,z1+z2), (50,0,0))
        x = 50*(3-order[i])/3
        near(read(info + 44, "3f"), (x, 0, i*120))
        for n in range(1, 33):
            m.call(0x81E961A8, p)
            k = 1 - 0.875**n
            near(read(p + 56, "3f"), (x*k, 1520-30*n-2.5*n*(n+1), i*120*k))
            assert read(p + 108, "H") == (12 if n <= 24 else max(1, (n-24 + 12*(31-n))//7),)
    # Real 86/6 flags route 52 to the shot column, also when cut and
    # impact differ. 816FDC88 uses level 3 independently of charge.
    p = emitted[0][1]
    frame, target = MEM + 0x90000, MEM + 0xA0000
    m.put(frame + 0x13C, target)
    m.put(frame + 0x138, actor)
    m.c.mem_write(frame + 0x5E, struct.pack("<3H", 20, 90, 30))
    for addr in (0x8114690C, 0x816C7DBA, 0x8122A608, 0x816D6482):
        m.trap(addr, lambda *_: 0)
    m.trap(0x816D6A40, lambda *_: 1)
    m.put(actor + 2200, 0x41200000)
    m.c.reg_write(arm.UC_ARM_REG_SP, sp)
    m.c.reg_write(arm.UC_ARM_REG_R11, frame)
    m.c.reg_write(arm.UC_ARM_REG_R10, p)
    m.c.emu_start(0x816FCB2D, 0x816FDC28, count=10000)
    assert m.c.reg_read(arm.UC_ARM_REG_S26) == 0x3E99999A
    m.c.emu_start(0x816FDC29, 0x816FDB48, count=10000)
    assert m.c.reg_read(arm.UC_ARM_REG_S24) == 0x41000000
    print("Vita 79/4: 7 independent 86/6 contacts, radius, 224 trajectory samples, model 352, audio, decay and 52 passed.")
    return order


def retail(s):
    g, a = s.g, s.actor
    shell, setup = g.alloc(6000), g.alloc(48)
    g.put(shell, 0x1761870)
    g.put(shell + 4972, setup)
    g.put(setup + 12, a)
    g.put(a + 12, 1)
    g.stub(0x47BB60, lambda n, align, *_: g.alloc(n))
    emitted = []
    g.stub(0x48C4F0, lambda mgr, p, *_: emitted.append((g.get(p + 4), g.get(p + 8))))
    g.stub(0x4A2ED0, lambda *_: g.cpu.reg_write(arm.UC_ARM_REG_S0, 0))
    g.stub(0x4A247C, lambda *_: 0)
    for k in range(4):
        s.write(s.eq + 854, 'H', k)
        for level in (1, 2, 3):
            g.cpu.reg_write(arm.UC_ARM_REG_R4, a)
            g.cpu.reg_write(arm.UC_ARM_REG_R6, setup)
            g.run(0x11B52A4, until=0x11B5300)
            row = g.cpu.mem_read(setup + 34, 1)[0]
            assert row == (35, 34, 36, 34)[k]
            subrow = g.cpu.mem_read(0x162B4A8 + row*5 + (level-1 if k == 2 else 0), 1)[0]
            g.put(setup + 8, subrow)
            s.write(setup + 16, 'BB', 5, level)
            s.write(shell + 5640, 'B', 1)
            emitted.clear()
            g.run(0x4796B8, shell, 0)
            g.run(0x4796B8, shell, 1)
            assert emitted == ([(53, (10, 7, 10 + level)[k])] if k < 3 else [])
            # 11B4E60 creates the ordinary release. Run through dispatch.
            if 0x2FF984 not in g.traps:
                g.stub(0x2FF984, lambda *_: 12)
                g.stub(g.get(0x174E9E0 + 0x7E8), lambda *_: level)
            for reg, val in ((4, a), (5, setup), (6, 16), (7, 0), (8, level)):
                g.cpu.reg_write(arm.UC_ARM_REG_R0 + reg, val)
            g.run(0x11B4E60, until=0x11B4F30)
            assert (g.get(setup + 4), g.get(setup + 8), g.half(setup + 16)) == (52, 15 if level > 1 else 16, 1 + level*256)
            g.put(shell + 12, 1)
            s.write(shell + 4116, 'f', -1.)
            emitted.clear()
            g.run(0x47B5A0, shell)
            assert emitted == ([(53, (1, 2, 0)[k])] if k < 3 else [])
    print("GU 79: 24 ordinary/alternate shot routes passed. Stock cache 3 emits no child on either path.")
    s.write(s.eq + 854, 'H', 0)
    return shell, setup, emitted


def resources(s):
    from verify_menu import PLUGIN
    import reflect_fx
    g = s.g
    reflect_fx.NX = (PLUGIN.parents[4] / "Adam-2-武器纹章/romfs/nativeNX")
    fx = reflect_fx.load_pel(g, "frontier_cut_arc", 8)
    files = reflect_fx.NX / "effect/frontier_cut_arc"
    assert (files / "m352.mod").stat().st_size == 5650
    assert rb"effect\frontier_cut_arc\m352" in (files / "e7.efl").read_bytes()
    audio = reflect_fx.NX / "sound/se/pl/frontier_cut_arc"
    assert (audio / "bow.srqr").read_bytes()[:4] == b"SRQR"
    for i in range(1, 4):
        assert (audio / f"w0{i}.adpcm").stat().st_size > 0
        assert rf"sound\se\pl\frontier_cut_arc\w0{i}".encode() in (audio / "bow.sbkr").read_bytes()
    sound = g.alloc(160)
    for obj in (fx, sound):
        g.put(obj + 80, 1)
    for addr in (0x887648, 0x887660):
        g.cpu.hook_del(g.traps.pop(addr))
    units, cues = [], []

    def load(_, kind, path, flags):
        return {r"effect\frontier_cut_arc\particles": fx,
                r"sound\se\pl\frontier_cut_arc\bow": sound}[g.string(path)]

    def queue(_, group, bank, cue):
        sp = g.cpu.reg_read(arm.UC_ARM_REG_SP)
        assert group == 7 and bank == sound and g.get(sp) == s.actor
        cues.append((cue-4096, struct.unpack("<3f", g.cpu.mem_read(g.get(sp+4), 12))))
        return 1

    _, mgr = reflect_fx.scene_queue(g, units, load)
    g.put(0x188A0D4, mgr)
    g.put(0x2126F48, g.alloc(16))
    g.put(0x2126554, g.alloc(16))
    g.put(0x1896F5C, g.alloc(128))
    g.stub(0xB68280, lambda bank, cue, *_: int(bank == sound and cue in (4096,4100,4104)))
    g.stub(0x4EEAA4, queue)
    return units, cues


def live(s, order, shell, setup, emitted):
    from collections import Counter
    from azure_lance import BASE, ROOT, symbols
    leave = dict(symbols(ROOT / "target/armv7a-none-eabi/release/libpaired_weapons.so", BASE))["pair_leave"]
    g, a, m, t = s.g, s.actor, s.collision, s.monster
    units, cues = resources(s)
    s.write(0x281F08, "II", 0xECBD8B04, 0xE8BD88F0)
    s.write(a + 28, "f", 2.)
    s.write(t + 4180, "B", 7)
    s.write(shell + 4180, "B", 7)
    s.write(shell + 64, "3f", 100., 200., 300.)
    s.write(shell + 5534, "H", 777)
    g.stub(0x282870, lambda *_: g.cpu.reg_write(arm.UC_ARM_REG_S0, 0x3F800000))
    g.stub(0xBAD1C, lambda *_: 0)
    cuts = []
    cb = g.alloc(4)
    g.stub(cb, lambda _, pt, kind, power: cuts.append((pt, kind, power)) or 0)
    g.put(g.get(t)+1036, cb)
    s.write(g.get(g.get(t+30188)+104)+2, "HBB", 1, 1, 1)
    zone = g.run(0xBAB60, t, 0)

    def dispatch(handled=True):
        s.write(shell + 5619, "B", 0)
        emitted.clear()
        g.run(0x47B5A0, shell)
        assert g.cpu.mem_read(shell + 5619, 1)[0] == int(handled)
        assert emitted == ([] if handled else [(53, 1)]), emitted

    def frame():
        g.put(m + 8224, 0)
        g.run(0x281EF8, a)
        hits = []
        nxt = g.get(m + 8224)
        while nxt:
            assert nxt not in hits and len(hits) < 14
            hits.append(nxt)
            nxt = g.get(nxt+44)
        return list(reversed(hits))

    def expand(h):
        g.put(m + 10288, 0)
        n = g.run(0x1696FC, h)
        assert n == g.get(m + 10288) == 1
        return struct.unpack("<B3x4f", g.cpu.mem_read(m+0x2030, 20))

    def collide(h, bullet, damage):
        s.write(zone, "3B", 20, 90, bullet)
        s.write(m+28, "B3x4f", 1, 2., *expand(h)[2:])
        s.credit.clear()
        cuts.clear()
        g.put(s.status+880, 1000)
        g.run(0x16C0C0, m, h, t)
        # 52 contributes to final HP. GU's typed break counter still uses
        # the physical component captured by 1774F8 before that addition.
        cut = g.half(h+56)*bullet//100
        assert s.credit == [(0, 0, damage)] and cuts == [(0, 1, cut)], (s.credit, cuts, damage, cut)
        assert g.cpu.mem_read(h + 6, 1) == b"\0"
        g.run(0x97DDC, t)
        assert g.get(s.status+880) == 1000-damage
        g.run(0x9D67C, t)

    # A stock bow with a valid shell and this actor takes the stock route.
    dispatch(False)
    assert g.run(s.setter, 340, 1)
    peer = g.alloc(14000)
    g.cpu.mem_write(peer, bytes(g.cpu.mem_read(a,14000)))
    g.put(setup+12, peer)
    dispatch(False)
    g.put(setup+12, a)
    s.write(shell + 4180, "B", 9)
    dispatch(False)
    s.write(shell + 4180, "B", 7)
    g.put(setup + 8, 14)
    dispatch(False)
    g.put(setup + 8, 15)
    assert not frame() and not units and not cues
    dispatch()
    assert not emitted
    g.run(0x47B5A0, shell)
    assert not emitted and len(cues) == 1
    hits = {}
    for tick in range(1, 45):
        current = frame()
        expected = [i for i in range(7) if 0 <= tick-3*i < 19]
        assert len(current) == len(expected), (tick, current, expected)
        for i,h in zip(expected,current):
            assert hits.setdefault(i,h) == h
            assert g.get(h+12) == a and g.get(h+132) == g.get(a+12700)
            assert g.get(h+48) == 0x0A000409 and g.half(h+56) == 20
            assert g.half(h+156) == 0 and g.cpu.mem_read(h+108, 1) == b"\0"
            n = tick - 3*i
            k = 1 - .875**n
            near(expand(h), (1,50,100+50*(3-order[i])/3*k,1720-30*n-2.5*n*(n+1),300+i*120*k))
        assert g.half(s.eq+854) == 0
    assert len({g.half(h+52) for h in hits.values()}) == 7
    assert all(not g.get(h+132) for h in hits.values())
    assert [c[0] for c in cues] == [0,4,4,4,4]
    near(cues[0][1], (100,1720,300))
    assert all(c[1][1] == 200. for c in cues[1:])
    count = Counter(g.get(u + 68) for u in units)
    assert count == {0:1,1:1,2:1,3:1,4:1,5:21,6:21,7:399}, count
    near(struct.unpack("<3f", g.cpu.mem_read(units[5]+304,12)), (100,1720,300))
    near(struct.unpack("<3f", g.cpu.mem_read(units[6]+304,12)), (100-50/12,1685,300))
    print("07 79/4: 7 native serials, 132 spheres, 399 arrow poses, 21 impacts and sound queue passed.")

    # Physical and breaking damage use the shot zone and cut type. 52 has
    # a separate fixed charge of 3, even when the launch used level 1.
    for level, base, neutral, bullet, damage in (
            (3,20,0,30,6), (3,20,0,75,15), (3,20,1,75,17), (1,12,1,100,14)):
        assert g.run(s.setter,535,neutral)
        s.write(setup+17,"B",level)
        g.put(setup+8,15 if level>1 else 16)
        dispatch()
        [h] = frame()
        assert g.half(h+56) == base
        g.put(a+11128, 6)
        collide(h,bullet,damage)
        assert not frame() and not g.get(h+132)
        g.put(a+11128, 0)
        g.run(leave,a)
        assert not frame()
    print("07 79/4: 6/15/17/14 HP, typed cutting buildup, 52 snapshots and hit retire passed.")

    # Allow two simultaneous volleys, then fail open without losing the third.
    dispatch()
    dispatch()
    dispatch(False)
    again = frame()
    assert len(set(again)) == 2
    g.put(m+10288,64)
    assert g.run(0x1696FC,again[0]) == 0 and g.get(m+10288) == 64
    g.run(leave,a)
    assert all(not g.get(h+132) for h in again) and not frame()
    for reason in ("area","toggle","loadout"):
        dispatch()
        [h] = frame()
        if reason == "area":
            s.write(a+4180, "B", 8)
        else:
            assert g.run(s.setter, 340 if reason=="toggle" else 337, reason=="loadout")
        assert not frame() and not g.get(h+132)
        s.write(a+4180, "B", 7)
        if reason == "loadout":
            assert g.half(s.eq+854) == 1
            assert g.run(s.setter,337,0)
            assert not frame() and g.half(s.eq+854) == 0
        if reason != "area":
            dispatch(False)
        assert g.run(s.setter, 340, 1)
    print("07 79/4: overlap, full pool, area, teardown, toggle, exclusivity and native fallback passed.")
    # Keep the actual GU query ABI while substituting terrain geometry.
    def terrain(*_):
        sp = g.cpu.reg_read(arm.UC_ARM_REG_SP)
        s.write(g.get(sp+4), "f", floor)
        s.write(g.get(sp+8)+20, "f", surface)
        return 1

    g.stub(0x18192C, terrain)
    g.put(0x21270E0, g.alloc(256))
    floor, surface = 10., 15.
    cues.clear()
    dispatch()
    for _ in range(44):
        frame()
    assert [c[0] for c in cues] == [0]+[8]*7
    near(cues[0][1], (100,1530,300))
    assert all(c[1][1] == floor for c in cues[1:])
    s.write(shell+4076, "H", 16384)
    dispatch()
    floor, surface = -4000., -200000.
    for n in range(1, 33):
        h = frame()[0]
        if n == 1:
            near(expand(h), (1,50,100,1495,300+50/12))
        assert g.half(h+56) == (12 if n <= 24 else max(1, (n-24+12*(31-n))//7))
    g.run(leave, a)
    assert not frame()
    print("07 79/4: remote native path, water cues, yaw, cliff falloff and release passed.")


def check(args):
    order = source(args)
    s = scene(args, 10)
    shot = retail(s)
    if args.live:
        live(s, order, *shot)


if __name__ == "__main__":
    check(arguments())
