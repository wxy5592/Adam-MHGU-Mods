"""Replay LS 239 draw controls on Vita and through GU's pad and SDK dispatch."""
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "dual-blades-extreme/tests"))
from verify_polish import use_sdk, Machine, MEM, network_scene, style, install_flavor

GAUGES = (14, 15, 49, 50, 74, 75, 99, 100)
PASS = 0xFFFFFFFF


def source(path):
    m = Machine(path, thumb=True)
    a = MEM + 0x30000
    moves, clips, cases = [], [], {}
    m.put(0x823D43DC, 0x823D43E0)
    # Extreme, unrestricted input; replace the physical button lookup,
    # spirit checks, outer transition, animation, and unrelated services.
    for pc in (0x8172C3D4, 0x8182B4AA, 0x8182B4FE, 0x817C5C40, 0x8172C2D4,
               0x8182DFB6, 0x8183EF12, 0x81FC8398):
        m.trap(pc, lambda *_: 0)
    m.trap(0x8182E032, lambda *_: 3)
    m.trap(0x8182B03C, lambda *_: 1)
    m.trap(0x817C45EC, lambda *_: 1)
    m.trap(0x8182D1D8, lambda owner, g, s, f: moves.append((g, s, f)))
    m.trap(0x8183E574, lambda owner, clip, *_: clips.append(clip))
    m.trap(0x8184743A, lambda owner, cost, *_: int(gauge >= cost))
    m.trap(0x81FFE268, lambda p, q, n, _: m.c.mem_write(p, bytes(m.c.mem_read(q, n))) or p)
    m.trap(0x8172B7E8, lambda k, *_: int(k == 115 and tick == 0))
    m.trap(0x8172B7D8, lambda k, *_: int(k == 115 and tick < hold))
    for hold in (1, 13, 14):
        for gauge in GAUGES:
            moves.clear()
            clips.clear()
            m.c.mem_write(a + 5, b"\0")
            m.c.mem_write(a + 18, b"\0")
            for tick in range(14):
                m.call(0x811FA296, a, 0)
                if moves:
                    break
            assert tick == min(13, hold)
            state = 30 if gauge >= 15 else 31
            if hold == 14 and gauge >= 50:
                state = 54 + (gauge >= 75) + (gauge >= 100)
                m.call(0x811F5B06, a, state - 54)
                assert clips == [1447]
            assert moves == [(1, state, 4)], (hold, gauge, tick, moves)
            cases[hold, gauge] = state
    print("Vita: key 115, release and 14-tick thresholds, states 30/31/54-56, clip 1447 passed")
    return cases


def check(cases):
    g, _, desc, _, _, _, a, _, _, _, (_, _, collision, _) = network_scene(
        7, "long-sword-extreme", 0x174CF64)
    g.cpu.mem_write(g.get(a + 5060) + 1236, b"\x07")

    def unhook(pc):
        if pc in g.traps:
            g.cpu.hook_del(g.traps.pop(pc))

    for pc in (0x282FD8, 0x2A2560, 0x2E9B7C, 0x2864C4, 0x2A2444, 0x53A06C):
        unhook(pc)
    action = style.setup_controller(g, a)
    update = g.style_update(desc)
    inputs = g.alloc(40)
    for pc in (0x2A2444, 0x2A2560, 0x283238, 0x2A264C, 0x2E9D54, 0x2A309C):
        unhook(pc)
    for pc in (0x2B6E5C, 0x2AD288, 0xDD4C4, 0x2864D4, 0x27D5C4, 0x3A5ED0, 0x5584A0,
               0x27F728, 0x276748, 0x5CEB4, 0x258FFC):
        g.stub(pc, lambda *_: 0)
    g.stub(0xDF814, lambda *_: g.get(a + 5060))
    g.cpu.mem_write(a + 5088, struct.pack("<2f", 600., 900.))
    g.put(0x1897F78, g.alloc(17600))
    g.put(a + 5068, 1)
    clock = g.alloc(128)
    g.put(0x2126764, clock)
    g.cpu.mem_write(clock + 104, struct.pack("<f", 2.))
    charges = []
    g.stub(0x2A309C, lambda owner, cost, *_: charges.append(cost) or 0)
    g.stub(g.originals[0x282DA8], lambda *_: PASS)

    # Keep GU's 2E9D54 command evaluator and the SDK action hook.
    def change(_, group, slot, flags):
        assert (group, flags) == (16, 0)
        action(group, slot)
        g.cpu.mem_write(a + 9384, bytes(64))
        return 1

    g.stub(g.originals[0x2AB670], change)
    for offset in (752, 756, 792, 796, 808, 812):
        pc = g.get(g.get(a) + offset)
        if pc not in g.traps:
            g.stub(pc, lambda *_: 0)

    def draw_route(kind):
        addr = g.run(g.hooks[0x1198BB4], a, kind)
        return struct.unpack("<3H", g.cpu.mem_read(addr, 6))

    for offset, fn in ((1136, lambda owner, cost, *_: int(g.get(a + 10112) >= cost)),
                       (360, lambda *_: 0), (432, lambda *_: 0)):
        pc = g.get(g.get(a) + offset)
        unhook(pc)
        g.stub(pc, fn)

    def reset(gauge=100, current=(2, 0), dt=2.):
        nonlocal previous
        previous = 0
        charges.clear()
        action(*current)
        g.put(a + 10112, gauge)
        g.cpu.mem_write(a + 10057, bytes(3))
        g.cpu.mem_write(a + 5188, bytes(12))
        g.cpu.mem_write(a + 1204, bytes(2))
        g.cpu.mem_write(a + 28, struct.pack("<f", dt))
        g.cpu.mem_write(a + 1276, struct.pack("<3f", 1., 0., 240.))
        g.put(a + 12376, 0)

    def mapped(held):
        nonlocal previous
        g.cpu.mem_write(a + 5108, struct.pack("<3H", held, previous & ~held, held & ~previous))
        previous = held
        g.cpu.mem_write(a + 5140, bytes(32))
        g.run(0x27CA28, a)
        g.run(0x1199114, a)
        return g.run(g.hooks[0x282DA8], a)

    def frame(now, limit):
        g.cpu.mem_write(a + 1276, struct.pack("<3f", now + 1, now, limit))
        assert g.run(update, a, inputs) == 0

    def contact(state):
        assert g.half(a + 1204) == 1447
        frame(40, 40)
        assert g.half(a + 1204) == 1437
        frame(40, 260)
        frame(122, 260)
        assert g.half(a + 12376) == 60
        frame(128, 260)
        g.put(collision + 8224, 0)
        g.run(g.hooks[0x16ABAC], collision)
        hit = g.get(collision + 8224)
        powers = []
        while hit:
            assert len(powers) < 2 and g.get(hit + 12) == a
            powers.append(g.half(hit + 56))
            hit = g.get(hit + 44)
        assert powers == [(30, 39, 52)[state - 54]] * 2, powers

    previous = 0
    toggle = install_flavor(g, 20)
    for layout, r in ((0, 0x40), (1, 0x800)):
        chord = r | 0x120
        g.cpu.mem_write(g.get(0x1897F78) + 17518, bytes([layout]))
        for on in (False, True):
            toggle(on)
            for gauge in (14, 15):
                reset(gauge)
                assert draw_route(0) == (16, 0x8000 + 19, 0)
                for kind in (2, 4):
                    assert draw_route(kind) == (16, 0x8000 + (30 if gauge >= 15 else 31), 0)
                assert draw_route(5) == (16, 32, 128)
            for key in (r, 0x20, 0x100, 0x120, r | 0x20, r | 0x100):
                reset()
                assert all(mapped(key) == PASS for _ in range(15))
                assert mapped(0) == PASS and not charges
            reset(current=(4, 14))
            assert mapped(chord) == PASS
            if not on:
                reset()
                assert mapped(chord) == PASS
                assert mapped(0) == PASS and not charges

        for (hold, gauge), state in cases.items():
            reset(gauge)
            for tick in range(min(hold, 13)):
                assert mapped(chord) == 0
                assert g.half(a + 9482) == 0 and not charges
            assert mapped(chord if hold == 14 else 0) == 0
            assert g.half(a + 9482) == 0x8000 + state, (layout, hold, gauge, state)
            if state >= 54:
                assert charges == [-gauge & 0xFFFFFFFF]
                contact(state)
            else:
                frame(20, 20)
                frame(48, 240)
                assert g.half(a + 12376) == (55 if state == 30 else 25)

        # Releasing any component of the chord triggers the short press.
        for remaining in (r, 0x120, r | 0x20, r | 0x100):
            reset(current=(1, 0))
            assert mapped(chord) == 0 and not g.half(a + 9482)
            assert mapped(remaining) == 0 and g.half(a + 9482) == 0x8000 + 30

        # Already running, 60 Hz, and staggered buttons with GU's different chord latch.
        reset(current=(2, 2), dt=1.)
        assert all(mapped(r) == PASS for _ in range(5))
        assert mapped(chord) == 0
        assert not g.get(a + 5188) & 0x400 and g.get(a + 5140) & (1 << 18)
        for tick in range(26):
            assert mapped(chord) == 0 and g.half(a + 9482) == 2
        assert mapped(chord) == 0 and g.half(a + 1204) == 1447

        # No delayed Spirit I when interrupted or toggled off mid-hold.
        for reason in ("off", "air", "disabled"):
            reset()
            assert mapped(chord) == 0
            if reason == "off":
                toggle(False)
            elif reason == "air":
                action(4, 14)
            else:
                g.put(a + 5068, 0)
            assert mapped(chord) == PASS
            if reason == "off":
                toggle(True)
            action(2, 0)
            g.put(a + 5068, 1)
            assert mapped(0) == PASS and not charges
    print("GU: two layouts, native fallback, 30/60 Hz, release, lead, blade, waves and cancellation passed")


if __name__ == "__main__":
    sdk, elf = map(Path, sys.argv[1:])
    use_sdk(style, sdk)
    check(source(elf))
