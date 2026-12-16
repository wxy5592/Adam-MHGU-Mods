"""Vita 67/1 + PC row 49 and the actual GU lance charge contact."""
from pathlib import Path
import struct
import sys
from unicorn import arm_const as arm

sys.path.insert(0, str(Path(__file__).resolve().parent))
from azure_lance import arguments, scene, near
from azure_source import Machine, MEM, load_dat


def source(args):
    data = load_dat(args.dat)
    ptr = lambda at: struct.unpack_from("<I", data, at)[0]
    params = ptr(0x72C)
    assert data[params + 49*32:params + 50*32] == struct.pack("<4f4I", 1.25, 1., .2, .5, 17, 8, 0, 0)
    assert data[ptr(1628) + 3*228 + 188:ptr(1628) + 3*228 + 190] == b"\x05\x03"
    m = Machine(args.vita, thumb=True)
    assert m.c.mem_read(0x82585B2E, 8) == struct.pack("<4H", 49, 67, 1, 0)
    assert m.c.mem_read(0x82792574, 40) == struct.pack("<HHII7f", 126, 0, 0, 0, 100, *([0]*6))
    bank, actor, hit, ctx, shape = (MEM + i*65536 for i in range(1, 6))
    m.put(0x82BB48C0, bank)
    m.put(bank + 16, bank + 2048)
    m.c.mem_write(bank + 2048, data[ptr(16):ptr(16) + 0x294])
    m.put(bank + 0x72C, bank + 4096)
    m.c.mem_write(bank + 4096, data[params:params + 256*32])
    m.put(0x823D43DC, 0x823D43E0)
    m.put(ctx + 996, 1)
    m.c.mem_write(actor + 3, b"\x03")
    m.put(hit + 172, actor)
    for addr in (0x8190089C, 0x8182B166, 0x8114690C, 0x81817886, 0x817330BA):
        m.trap(addr, lambda *_: 0)
    m.trap(0x81818BF8, lambda *_: ctx)
    m.trap(0x816D6482, lambda a, kind, param, _: int((a, kind, param) == (actor, 67, 1)))
    for row in (16, 17, 18):
        m.put(hit + 4, row << 16)
        m.put(hit + 108, 16)
        m.put(hit + 344, 0)
        active = row == 17
        assert m.call(0x816D82B4, actor, hit) == active
        assert m.c.mem_read(hit + 108, 2) == struct.pack("<H", 20 if active else 16)
        assert m.c.mem_read(hit + 344, 4) == struct.pack("<I", int(active) << 19)
        assert m.call(0x81DBC534, actor, hit) == active
    for clip, factor in ((1401, .2), (1402, .5)):
        m.put(actor + 812, clip)
        m.call(0x81DBDC4A, hit)
        assert struct.pack("<I", m.c.reg_read(arm.UC_ARM_REG_S0)) == struct.pack("<f", factor)
    sounds, particles = [], []

    def emit(desc, *_):
        info = struct.unpack("<12I", m.c.mem_read(desc, 48))
        assert info[:7] == (actor, 0, 3013, 8, 14, 16, 14)
        offset, direction = (struct.unpack("<3f", m.c.mem_read(p, 12)) for p in info[7:9])
        near(offset, tuple(1.4*x for x in direction))
        near(offset, (141.6328125, 31.047966, 239.533249))
        particles.append(tick)

    m.trap(0x816D815C, lambda a, index, code, _: shape if (a, index, code) == (actor, 5, 0) else 0)
    p = ptr(ptr(0xD8) + 5*32)
    m.c.mem_write(shape, data[p:p+40])
    m.trap(0x816D84FE, lambda _, w, cue, pos: sounds.append((tick, w, cue, pos)))
    m.trap(0x81E6FD80, emit)
    for tick in range(21):
        m.call(0x811E57E8, actor)
    assert sounds == [(i, 3, 22, actor + 172) for i in (0, 10, 20)]
    assert particles == [0, 9, 18]
    print("Vita drill: HDP gate, power, flash, aftershock ratios, sound and 3013:8 clocks passed")


def check(args):
    source(args)
    s = scene(args, 3)
    g, a, hit = s.g, s.actor, s.hit
    s.write(a + 5, "B", 3)
    # Both GU 1178504 and 1178AEC call 2B7240(actor, 0, 7, 5).
    for pc in (0x1178704, 0x1178990, 0x1178A4C, 0x1178BF0, 0x1178E04, 0x1178EC4):
        assert [g.get(pc - k) for k in (12, 8, 4)] == [0xe3a01000, 0xe3a02007, 0xe3a03005]
        assert g.get(pc) == 0xeb000000 | ((0x2B7240 - pc - 8) >> 2 & 0xffffff)
    g.run(0x2B7240, a, 0, 7, 5)
    assert g.half(hit + 56) == 16 and g.get(hit + 48) == 0x2002728
    print("GU drill: original w03/7 MV16 and flags passed")
    if not args.live:
        return

    m, t = s.collision, s.monster
    # As in verify_sigils only the displacement after the actual travel hook is skipped.
    s.write(0x281f08, "II", 0xecbd8b04, 0xe8bd88f0)
    s.write(a + 28, "f", 2.)
    s.write(t + 4180, "B", 7)
    assert g.run(s.setter, 532, 1)

    def frame():
        g.put(m + 8224, 0)
        g.run(0x281ef8, a)
        return g.get(m + 8224)

    def submit(row=7, flags=5):
        g.run(0x2B7240, a, 0, row, flags)
        return g.half(hit + 56)

    def expand(contact):
        g.put(m + 10288, 0)
        count = g.run(0x1696FC, contact)
        assert count == g.get(m + 10288) == 1, (count, g.get(m + 10288))
        return struct.unpack("<B3x7f", g.cpu.mem_read(m + 0x2030, 32))

    def collide(contact, center, damage, target=t):
        s.write(m + 28, "B3x4f", 1, 2., *center)
        s.credit.clear()
        g.put(s.status + 880, 1000)
        g.run(0x16C0C0, m, contact, target)
        assert s.credit == ([(0, 0, damage)] if damage else []), (hex(contact), damage, s.credit)
        if damage:
            g.run(0x97DDC, t)
            assert g.get(s.status + 880) == 1000 - damage
            g.run(0x9D67C, t)
        assert g.half(s.eq + 800) == 100

    for slot in (3, 4, 47, 49, 50, 68, 69, 70, *range(106, 112), 48, 0x8003):
        s.write(a + 9482, "H", slot)
        phase = 2 if slot in (50, 68, 69, 70) else 3
        s.write(a + 5, "B", phase - 1)
        assert submit() == 16
        s.write(a + 5, "B", phase)
        assert submit() == (16 if slot in (48, 0x8003) else 20), slot
        assert submit(flags=0) == 16
        assert submit(8) == struct.unpack_from("<H", s.hdp, 16+8*56+4)[0]
    point = (50.58, 11., 85.55)
    s.write(a + 9482, "H", 3)
    assert submit() == 20
    expand(hit)
    collide(hit, (0., 500., 0.), 0)
    assert not any(frame() for _ in range(12))
    print("07 drill: 14 charge states, startup, other HDP/flags, custom actions and whiff passed")

    for cancel, damage in ((False, 10), (True, 4)):
        s.write(a + 9482, "H", 3)
        assert submit() == 20
        expand(hit)
        collide(hit, point, 20)
        impact = struct.unpack("<3f", g.cpu.mem_read(hit + 32, 12))
        if cancel:
            s.write(a + 9482, "H", 5)
        assert not any(frame() for _ in range(4))
        child = frame()
        assert child and g.get(child + 44) == 0 and g.get(child + 12) == a
        assert g.get(child + 48) == 0x0A800428 and g.half(child + 156) == 0
        assert g.half(child + 52) != g.half(hit + 52)
        assert g.run(0x169878, child, t) and not g.run(0x169878, child, a)
        near(expand(child)[:5], (1, 100, *impact))
        collide(child, impact, 0, a)
        collide(child, (impact[0]+103., *impact[1:]), 0)
        assert frame() == child
        near(expand(child)[:5], (1, 100, *impact))
        collide(child, (impact[0]+101., *impact[1:]), damage)
        collide(child, impact, 0)
        assert not frame() and not g.get(child+132)
        assert g.half(hit+56) == 20 and g.get(hit+48) == 0x02002728

    s.write(a + 9482, "H", 3)
    for abort in ("expire", "area", "toggle"):
        assert submit() == 20
        expand(hit)
        collide(hit, point, 20)
        for tick in range(1, 11):
            child = frame()
            assert bool(child) == (tick >= 5)
            if child and abort != "expire":
                break
        if abort == "area":
            s.write(a + 4180, "B", 8)
        if abort == "toggle":
            assert g.run(s.setter, 532, 0)
        assert not frame() and not g.get(child + 132)
        s.write(a + 4180, "B", 7)
    assert submit() == 16
    print("07 drill: one delayed sphere, original target, 20 + 10/4 HP, no extra sharpness/art, cleanup passed")
    from verify_menu import PLUGIN
    import reflect_fx
    reflect_fx.NX = (PLUGIN.parents[4] / "Adam-2-武器纹章/romfs/nativeNX")
    dx = reflect_fx.load_pel(g, "frontier_drill", 4)
    sx = reflect_fx.load_pel(g, "frontier_sigil", 2)
    sound = g.alloc(160)
    for obj in (dx, sx, sound):
        g.put(obj + 80, 1)
    audio = reflect_fx.NX / "sound/se/pl/frontier_drill"
    srqr = (audio / "blade.srqr").read_bytes()
    assert srqr[:4] == b"SRQR" and struct.unpack_from("<H", srqr, 52)[0] == 4118
    assert rb"sound\se\pl\frontier_drill\w07" in (audio / "blade.sbkr").read_bytes()
    assert (audio / "w07.adpcm").stat().st_size == 45944

    def load(_, kind, path, flags):
        return {
            r"effect\frontier_sigil\particles": sx,
            r"effect\frontier_drill\particles": dx,
            r"sound\se\pl\frontier_drill\blade": sound,
        }[g.string(path)]

    for addr in (0x887648, 0x887660):
        g.cpu.hook_del(g.traps.pop(addr))
    units, cues = [], []
    _, manager = reflect_fx.scene_queue(g, units, load)
    g.put(0x188A0D4, manager)
    g.put(0x2126F48, g.alloc(16))
    g.put(0x2126554, g.alloc(16))
    g.put(0x1896F5C, g.alloc(128))
    parent = g.alloc(128)
    g.stub(g.get(g.get(a) + 304), lambda *_: parent)
    g.stub(0xB68280, lambda bank, cue, *_: int(bank == sound and cue == 4118))
    g.stub(0x4EEAA4, lambda _, group, bank, cue:
           cues.append((tick, group, cue, g.get(g.cpu.reg_read(arm.UC_ARM_REG_SP)))) or 1)
    assert g.run(s.setter, 532, 1)
    s.write(a + 1204, "H", 5102)
    for tick in range(21):
        if tick in (0, 6, 12, 18):
            assert submit() == 20
        if tick in (8, 17):
            s.tier(1 if tick == 8 else 3)
        assert not frame()
        drill = [u for u in units if g.get(u+52) == dx]
        assert len(drill) == (1+tick//9)*4, (tick, units)
        if tick % 9 == 0:
            reach = (280, 340, 485)[tick // 9]
            assert [g.get(u+68) for u in drill[-4:]] == [0, 1, 2, 3]
            for u in drill[-4:]:
                assert g.get(u+320) == parent and g.half(u+194) == 8
                near(struct.unpack("<3f", g.cpu.mem_read(u+144, 12)),
                     tuple(reach*x for x in (.5058315, .11088559, .8554759)))
    assert len([u for u in units if g.get(u+52) == sx]) == 2
    assert cues == [(i, 7, 4118, a) for i in (0, 10, 20)], cues
    s.write(a+9482, "H", 5)
    for _ in range(15):
        assert not frame()
    assert len(units) == 14 and len(cues) == 3
    print("07 drill: PEL selectors, wrist and three reaches, single flash, sound queue and exit passed")


if __name__ == "__main__":
    check(arguments())
