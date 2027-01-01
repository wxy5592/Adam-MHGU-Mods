"""GU 1.4 E528. Use native LMT relocation and playback, damage and stat packets."""
from pathlib import Path
import struct
from unicorn import arm_const as arm

import gouhou
import lion_stats
import menu
from lion import write, tick, settle_body

sites = {0x2B76CC, 0x203C44, 0x203C68, 0x17260C, 0x16BEA0, 0x2864C4, 0x2F0F04}
ROOT = Path(__file__).resolve().parents[1]


def setup(g):
    lion_stats.prepare(g)
    lion_stats._refresh(g)
    gouhou.setup(g)
    g.clock, g.collision, g.quest = (g.alloc(n) for n in (128, 10600, 512))
    g.put(0x188AD90, g.quest)
    g.put(g.quest + 164, g.alloc(4096))
    g.put(0x2126764, g.clock)
    g.put(0x1857830, g.collision)
    g.stub(g.trampolines[0x17260C], lambda mgr, *_: mgr)
    for a in (g.actor, g.remote):
        write(g, a + 4180, "B", 7)
        write(g, a + 5078, "hhh", 100, 100, 100)
        write(g, a + 4, "B", 1)


def motion_bank(g):
    raw = (ROOT / "dist/Adam-2-边境技能/romfs/nativeNX/player/mot/frontier_shuren/kicks.lmt").read_bytes()
    obj, stream, vt, heap, buf = (g.alloc(n) for n in (176, 128, 100, 128, len(raw)))
    for a in (obj, stream, heap):
        g.put(a, vt)
    for slot, fn in ((28, lambda *_: buf), (60, lambda *_: 0), (76, lambda *_: len(raw)),
                     (52, lambda _, addr, size, __: g.cpu.mem_write(addr, raw[:size]))):
        ptr = g.alloc(4)
        g.put(vt + slot, ptr)
        g.stub(ptr, fn)
    g.stub(0x7AA47C, lambda *_: heap)
    assert g.run(0xB49E78, obj, stream) == 1
    g.put(obj + 80, 1)
    for slot in (0, 1, 128, 129):
        header = g.run(0xB49E54, obj, slot)
        assert header and g.get(header + 8) == (251 if slot & 1 else 105)
    manager, table, loader = (g.alloc(n) for n in (128, 64, 4))
    g.put(0x2126A64, manager)
    g.put(manager, table)
    g.put(table + 48, loader)

    requests = []
    def load(_, kind, path, flags):
        assert kind == 0x2125210 and flags == 1
        assert g.string(path) == r"player\mot\frontier_shuren\kicks"
        requests.append(flags)
        return obj

    g.stub(loader, load)
    g.stub(0x957400, lambda a, res, slot, _: g.put(a + 3844 + 4 * slot, res))
    return requests


def verify(g):
    setup(g)
    a = g.actor
    assert g.run(0x2864C4, a, 152) == 0
    menu.set_shuren(g)
    for weapon in (0, 3, 7, 8, 11, 13, 14, 16, 17):
        write(g, g.eq + 1236, "B", weapon)
        assert g.run(0x2864C4, a, 152) == 1
        assert g.run(0x2864C4, a, 153) == 0
    assert g.run(0x2864C4, g.remote, 152) == 0
    write(g, g.eq + 1236, "B", 0)
    g.put(a + 5068, 5)
    assert g.run(0x2864C4, a, 152) == 0
    g.put(a + 5068, 1)
    # Real 11681DC with the GS parameter table lookup supplied.
    def scale(actor, index, *_):
        assert actor == a and index == 5
        g.cpu.reg_write(arm.UC_ARM_REG_S0, 0x3f4ccccd)
    g.stub(0x282870, scale)
    for on, expected in ((True, 32.), (False, 40.), (True, 32.)):
        menu.set_shuren(g, on)
        g.cpu.reg_write(arm.UC_ARM_REG_S0, 0x42200000)
        g.run(0x11681DC, a)
        assert g.cpu.reg_read(arm.UC_ARM_REG_S0) == struct.unpack("<I", struct.pack("<f", expected))[0]
    if "lion_emit" in g.symbols:
        requests = motion_bank(g)
    verify_refresh(g)
    if "lion_emit" not in g.symbols:
        print("E528 Focus and stat refresh passed, motions omitted by --no-fx")
        return
    assert requests == [1], requests
    g.put(a + 240, g.alloc(128))
    g.put(a + 1188, 1)
    g.put(g.get(a) + 376, g.get(g.get(a) + 520))
    c, row = a + 12320, g.alloc(64)
    g.put(c + 12, a)
    write(g, a + 9478, "4H", 16, 1, 800, 0)
    for sex in (0, 1):
        write(g, g.eq + 1240, "B", sex)
        for previous, index in ((1, 0), (2, 1), (13, 1)):
            write(g, a + 9480, "3H", 2, 800, previous)
            write(g, c + 56, "hB", 2, 1)
            g.put(c + 116, 50)
            g.run(0x2B76CC, a, c, row, 36)
            assert g.half(a + 1204) == 0xf00 | sex << 7 | index
            assert g.half(c + 56) == (25 if index else 15)
            assert struct.unpack("<2f", g.cpu.mem_read(c + 92, 8)) == ((48., 30.) if index else (28., 20.))
            assert g.get(c + 116) == g.run(0x53A058, a)
            for frame in (75, 76, 233, 234):
                write(g, a + 1280, "f", frame)
                g.put(a + 11072, 0)
                tick(g)
                assert bool(g.get(a + 11072)) == bool(index and 76 <= frame < 234)
    write(g, a + 10057, "B", 1)
    for flags, request, expected in ((36, 50, 10), (68, 2207, 10), (68, 125, 2), (4, 50, 2)):
        g.put(c + 116, request)
        write(g, c + 56, "h", 2)
        g.run(0x2B76CC, a, c, row, flags)
        assert g.half(c + 56) == expected
    menu.set_shuren(g, False)
    write(g, c + 56, "h", 2)
    g.run(0x2B76CC, a, c, row, 36)
    assert g.half(c + 56) == 2
    # Full common action, including the original contact constructor and
    # the GS vtable callback. Simulate the stock motion and shape resources.
    encode = g.get(g.get(a) + 188)
    packed = {request: g.run(encode, a, request) for request in (50, 5111, 2207)}
    g.stub(0x281998, lambda actor, request, *_: write(g, actor + 1204, "H", packed[request]))
    for pc in (0x282FD8, 0x887660, 0x887648):
        if pc not in g.traps:
            g.stub(pc, lambda *_: 0)
    write(g, row, "4hB", 24, 8, 2, 0, 1)
    g.stub(0x2A8A50, lambda *_: row)
    g.put(a + 12692, g.alloc(184))
    write(g, a + 10057, "B", 0)
    for n, (on, previous, value) in enumerate(((False, 2, 2), (True, 2, 25), (True, 1, 15)), 1):
        menu.set_shuren(g, on)
        write(g, a + 9478, "4H", 16, 2, 800, previous)
        write(g, a + 5, "B", 0)
        g.run(0x2B81A0, a)
        assert g.half(c + 56) == value and g.half(c + 52) == n
        assert g.get(c + 116) == g.run(0x53A058, a)
        g.run(0x16919C, c)
        assert g.cpu.mem_read(c + 5, 1)[0]
        write(g, a + 1204, "H", 21)
        g.run(0x16919C, c)
        assert not g.cpu.mem_read(c + 5, 1)[0]
    # Native GS action descriptor -> 2B7240 -> 2B72D4 -> 2B76CC.
    # Supply w00.arc pl_we00_hitdata row 8 and the foot shape resource.
    assert g.get(0x1823C18) == 5111 and g.get(0x1823C18 + 20) == 0x16ABB58
    assert g.half(0x16ABB58) == 8 and g.get(0x16ABB58 + 4) == 2
    write(g, row, "10H", 12, 6, 2, 0, 1, 10, 1, 0, 3, 0)
    g.stub(0x2A8A88, lambda *_: row)
    g.stub(0x2E9B7C, lambda *_: 0)
    g.put(a + 12700, g.alloc(256))
    write(g, a + 10057, "B", 1)
    for on in (True, False):
        menu.set_shuren(g, on)
        g.run(0x2A8D10, a, 0x1823C18)
        assert g.run(0x53A058, a) == 5111 and g.half(c + 56) == (10 if on else 2)
    # Let GU start the taunt and trigger one fist at a time.
    g.stub(0x27BCD0, lambda *_: 0)
    g.stub(0x280C1C, lambda *_: next(fists))
    write(g, row, "10H", 0, 4, 1, 0, 1, 10, 1, 0, 10, 0)
    write(g, a + 10057, "B", 0)
    write(g, a + 5, "B", 0)
    g.run(0x2B9484, a)
    assert g.run(0x53A058, a) == 2207
    for index in range(4):
        fists = iter([int(i == index) for i in range(4)])
        menu.set_shuren(g, index != 0)
        serial = g.half(c + 52)
        g.run(0x2B9484, a)
        assert g.half(c + 52) == serial + 1 and g.half(c + 56) == (10 if index else 1)
    assert requests == [1], requests
    print("E528 Focus, single LMT preload, both models, kicks, GS 5111, invulnerability and punch passed")


def unavailable(g):
    setup(g)
    menu.set_shuren(g)
    assert g.run(0x2864C4, g.actor, 152) == 0
    assert any("E528 disabled" in line for _, line in g.logs)
    if 0x2B76CC in g.trampolines:
        c = g.actor + 12320
        g.put(c + 12, g.actor)
        g.put(c + 116, 2207)
        write(g, c + 56, "h", 2)
        g.run(0x2B76CC, g.actor, c, g.alloc(64), 68)
        assert g.half(c + 56) == 2


def verify_refresh(g):
    net, proc, state = [g.alloc(n) for n in (1700, 128, 256)]
    g.put(0x18843F0, net)
    g.put(net + 520, state)
    g.put(state + 232, 2)
    g.put(net + 1072, proc)
    packets = []

    def capture(owner, _, packet, size):
        assert owner == proc and size == 16
        assert g.get(g.cpu.reg_read(arm.UC_ARM_REG_SP)) == 0x1040
        packets.append(g.get(packet + 20) & 0xffff8000 == 0xa6528000)

    g.stub(g.originals.get(0x9FC3D8, 0x9FC3D8), capture)
    tick(g)
    tick(g)
    tick(g, 60)
    menu.set_shuren(g, False)
    tick(g)
    tick(g, 70)
    assert packets == [True, True, False], packets
    menu.set_shuren(g)


def verify_peers(g, peer):
    import garou
    garou.setup(g)  # Sender needs native stat refresh when E252 changes.
    setup(peer)
    send = lion_stats._transport(g)
    hit = peer.alloc(184)
    a = peer.actor

    def incoming(_, c, actor, point):
        peer.put(actor + 12768, 1)
        write(peer, actor + 12820, "HBBHHh", 0, 3, 0, 0, 0xffff, 0)
        write(peer, actor + 12886, "B", 1)
        return 1

    peer.stub(peer.trampolines.get(0x178B00, 0x178B00), incoming)
    write(peer, hit + 56, "hB", 5, 3)
    write(peer, hit + 109, "B", 1)

    def strike(source, projectile=False):
        peer.put(hit + 12, source if not projectile else hit)
        write(peer, hit + 16, "B", 2 if projectile else 0)
        peer.put(hit + 112, source)
        settle_body(peer, peer.collision, hit, a)
        peer.reactions.clear()
        assert peer.run(0x2EE508, a) == 1
        return not peer.reactions

    for attacker, victim in ((False, True), (True, False), (True, True), (False, False)):
        menu.set_shuren(g, attacker)
        menu.set_shuren(peer, victim)
        send(peer, lion_stats._snapshot(g, g.actor))
        for projectile in (False, True):
            assert strike(peer.remote, projectile) == attacker, (attacker, victim, projectile)
        assert not strike(hit)
        for offset in (10392, 10404, 10412, 10532):
            peer.put(a + offset, 100)
            assert not strike(peer.remote)
            peer.put(a + offset, 0)
        if attacker:
            old = peer.get(peer.quest + 164)
            peer.put(peer.quest + 164, old + 16)
            assert not strike(peer.remote)
            tick(peer)
            peer.put(peer.quest + 164, old)
            assert not strike(peer.remote)
            send(peer, lion_stats._snapshot(g, g.actor))
            write(peer, peer.remote + 4180, "B", 8)
            tick(peer)
            write(peer, peer.remote + 4180, "B", 7)
            assert not strike(peer.remote)
            send(peer, lion_stats._snapshot(g, g.actor))
            assert strike(peer.remote)
        tick(peer, 181)
        assert not strike(peer.remote)
    # End with the same sender keeping E252 while removing only E528.
    garou.capacity(g, 150.)
    menu.set_garou(g)
    assert lion_stats._snapshot(g, g.actor)[1] == 40
    for attacker in (True, False):
        menu.set_shuren(g, attacker)
        send(peer, lion_stats._snapshot(g, g.actor))
        for projectile in (False, True):
            assert strike(peer.remote, projectile) == attacker
    print("E528 two GU instances, attacker ownership, rescue, shots, timeout and E252 coexistence passed")
