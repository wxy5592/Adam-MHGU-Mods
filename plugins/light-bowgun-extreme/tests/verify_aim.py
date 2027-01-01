"""Simple reticle after a confirmed shot or movement, with the GU 1.4 ELF.

Keep real 2E9D54 -> 2AB670 -> 283090 and 61E20C -> 61E5D4 -> 119621C
-> 5511A4 -> 18A48. Supply a fixed camera, actor lookup, scene events and
draw sink. The launcher and rounds use verify_fire's normal providers.
"""
import argparse
from pathlib import Path
import sys
from unicorn import arm_const as arm, UC_HOOK_CODE

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_j as j


def setup(sdk):
    t = j.Controller(sdk)
    g, a = t.g, t.actor

    def replace(pc, fn=None):
        if pc in g.traps:
            g.cpu.hook_del(g.traps.pop(pc))
        if fn:
            g.stub(pc, fn)

    # Restore the common action path previously substituted in verify_j.
    for addr in (0x2A2444, 0x2E9D54, 0x282F58, 0x282FD8, 0x283238):
        replace(addr)
    for addr in (0x27D5C4, 0x5584A0, 0x27FE18, 0x2A702C, 0x283060,
                 0x2A98AC, 0x2A80E8, 0x2864D4, 0x2AC690, 0x27C8F8, 0xE6890,
                 0x2827B4, 0x227B3C, 0x2F722C, 0x2C7E28, 0x53A454,
                 0x54533C, 0x56E61C, 0x56E538, 0x61E95C, 0x552F00, 0x2F1900):
        replace(addr, lambda *_: 0)
    for offset in (752, 756, 792, 796, 808, 812, 1992, 432, 628, 1356, 1780,
                   1792, 1796, 1732, 1744, 1748, 1736, 1740, 1724, 1120, 1812):
        replace(g.get(0x174C694 + offset), lambda *_: 0)
    replace(0x27E608, lambda *_: int(g.half(t.input + 34) >= 48))
    replace(0x27F678, lambda *_: 0)
    replace(0x27F5D0, lambda *_: -g.half(t.input + 32) & 65535)
    g.put(a + 1188, 1)
    t.put(a + 5080, "h", 150)
    t.put(a + 11994, "HH", 0, 0)
    t.put(a + 12000, "III", 0, 0, 0)
    t.put(a + 5280, "I", 0)
    options = g.alloc(128)
    g.put(0x188CA48, options)
    t.changes = []
    g.cpu.hook_add(UC_HOOK_CODE, lambda cpu, *_: t.changes.append(cpu.reg_read(arm.UC_ARM_REG_R3)),
                   begin=0x2AB670, end=0x2AB670)

    def select(pitch, mode=2, scope=0, simple=True, **kw):
        g.exit_controller(t.update, a)
        t.select(**kw)
        t.put(options + 103, "B", mode - 1)
        t.put(a + 10006, "B", scope)
        g.put(a + 5140, int(simple) << 28)
        g.put(a + 5144, int(mode == 2) << 31)
        g.put(a + 9488, 0)
        t.put(a + 5304, "f", pitch)
        t.put(a + 1206, "B", 0)
        t.changes.clear()
        return t.aim()

    viewport, view, methods, hud, render = (g.alloc(n) for n in (512, 256, 128, 256, 256))
    g.put(viewport + 84, view)
    g.put(view, methods)
    g.put(hud + 36, g.alloc(20))
    for offset, matrix in (
        (76, (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, -1, 0, 0, 0, 0, 1)),
        (80, (.6, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, -1, 0, 0, 0, 0)),
    ):
        fn = g.alloc(4)
        g.put(methods + offset, fn)
        g.stub(fn, lambda m, *_, mat=matrix: t.put(m, "16f", *mat))
    frames = []
    replace(0x545BCC, lambda _, group, xy, *__: frames.append((group, t.get(xy, "ffff"))))

    def sight(w=1728, h=1080, hidden=False):
        t.put(viewport + 104, "4I", 0, 0, w, h)
        frames.clear()
        old = g.get(0x184D750), g.get(0x212668C)
        g.put(0x184D750, viewport)
        g.put(0x212668C, render)
        replace(0x276278, lambda *_: a)
        try:
            g.run(0x61E20C, hud)
        finally:
            replace(0x276278)
            g.put(0x184D750, old[0])
            g.put(0x212668C, old[1])
        if hidden:
            assert frames == []
            return
        assert len(frames) == 1 and frames[0][0] == 2
        return frames[0][1][:2]

    return t, select, sight


def run(sdk, baseline):
    t, select, sight = setup(sdk)
    a, g = t.actor, t.g
    for index, (recoil, first) in enumerate(((8, 24), (9, 50), (11, 80))):
        for pitch in (40., 0., -30.):
            lock = select(pitch, recoil=recoil, loaded=4)
            t.put(a + 9482, "H", 100 + index)
            before = sight()
            assert t.tick() == j.PASS
            t.frame(4)
            t.check(lock, 1.)
            assert sight() == before
            assert t.tick() == 0
            for w, h in ((1280, 720), (1728, 1080), (3456, 2160), (1920, 1080)):
                now = sight(w, h)
                if baseline and pitch:
                    assert (now[1] - before[1]) * pitch > 0
                else:
                    assert all(abs(x - y) < .001 for x, y in zip(before, now))
            if not index and pitch == 40.:
                print(f"Simple type 2 Y at 1728x1080: {before[1]:.2f} -> {sight()[1]:.2f}")
            for n in range(2):
                if n and not baseline:
                    # A newer cursor direction must survive a locked follow-up.
                    t.put(a + 5304, "f", -10.)
                    before = sight()
                t.tick(first, 16)
                t.check(lock, 1.3)
                if not baseline:
                    assert sight() == before
            assert t.changes == [int(not baseline)] * 3
            assert t.counters() == (1, 6)
    for mode, scoped, simple in ((1, 0, True), (2, 1, True), (2, 0, False)):
        lock = select(40., mode, scoped, simple)
        assert t.tick() == j.PASS
        t.frame(4)
        t.check(lock, 1.)
        assert t.tick() == 0
        assert t.changes == [0] and t.get(a + 10006, "B") == (scoped,)
    select(40.)
    t.action(1, 0)
    t.put(a + 5, "B", 1)
    before = sight()
    for angle in (0, 1, 0, 1):
        t.tick(angle=angle)
    t.state(66)
    sight(hidden=True)
    t.tick(30, angle=1)
    t.tick(35)
    t.state(67)
    assert t.changes == [int(not baseline)] * 2
    if baseline:
        assert sight()[1] > before[1]
    else:
        assert sight() == before
    print("PASS", "old drop reproduced" if baseline else "sight retained",
          "shot, three recoils, locked chains, moving, brake, type 1, scope, no aim, four viewports")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("sdk", type=Path)
    parser.add_argument("--baseline", type=Path, help="Reproduce the drop on an older NRO")
    args = parser.parse_args()
    if args.baseline:
        j.NRO = args.baseline
    run(args.sdk, bool(args.baseline))
