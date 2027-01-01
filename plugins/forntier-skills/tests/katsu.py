"""GU 1.4 T182: in-memory FSK1, stat transport, damage, KO and actual frame clock."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent))
from verify_skills import start
from verify_levels import select
from lion import write, tick, settle_body
import menu, peer_fx, lion_stats, udeki, zetsurin

sites = {0x176AD0, 0xE3FF8, 0x17260C, 0x16BEA0, 0x2F0F04,
         0x203C44, 0x203C68, 0x2F0C9C, 0x2A3E50}


def prepare(g):
    import garou, gouhou
    garou.setup(g)
    menu.set_lion(g, False)
    gouhou.setup(g)
    g.cpu.hook_del(g.traps.pop(0xDF814))
    g.put(0x188A0D4, 0)
    g.put(0x2126F48, 0)
    g.initial = lion_stats._refresh(g)[0], g.half(g.eq + 842)
    return g


def check(g, attack=0, defense=0):
    for _ in range(2):
        actual = lion_stats._refresh(g)[0], g.half(g.eq + 842)
        expected = (g.initial[0]+attack, g.initial[1]+defense)
        assert actual == expected, (actual, expected)


def boost(g, on):
    menu.preference(g, "喝", "喝强化", "关" if on else "喝强化", "喝强化" if on else "关")


def verify(g):
    prepare(g)
    check(g)
    select(g, "喝", "赤魂")
    check(g, 100)
    boost(g, False)
    check(g, 30)
    select(g, "喝", "青魂")
    check(g, 0, 100)
    boost(g, True)
    check(g, 0, 200)
    select(g, "喝", "关")
    check(g)
    select(g, "喝", "赤魂", 1)
    select(g, "喝", "青魂", 2)
    cold = g.reboot(g.files)
    for i, name in enumerate(("关", "赤魂", "青魂")):
        menu.preference(cold, "喝", "技能等级", name, slot=i)
    print("T182 OFF / E458 / E459, Z024 both directions and all three slots passed")


def direct(g):
    h = g.alloc(184)

    def incoming(_, c, a, point):
        g.put(a + 12768, 1)
        write(g, a + 12820, "HBBHHh", 0, 3, 0, 0, 0xffff, 0)
        write(g, a + 12886, "B", 1)
        return 1
    g.stub(g.trampolines.get(0x178B00, 0x178B00), incoming)
    write(g, h + 56, "hB", 5, 3)
    write(g, h + 109, "B", 1)

    def strike(projectile=False):
        g.put(h + 12, h if projectile else g.remote)
        write(g, h + 16, "B", 2 if projectile else 0)
        g.put(h + 112, g.remote)
        settle_body(g, g.collision, h, g.actor)
        g.reactions.clear()
        assert g.run(0x2EE508, g.actor) == 1
        return not g.reactions
    return strike


def verify_peers(g, peer):
    prepare(g)
    prepare(peer)
    a = peer.actor
    send = lion_stats._transport(g)
    strike = direct(peer)

    def sync():
        send(peer, lion_stats._snapshot(g, g.actor))
    select(g, "喝", "赤魂")
    boost(g, False)
    sync()
    assert not strike()
    check(peer, 30)
    tick(peer, 100)
    boost(g, True)
    sync()
    assert strike(True)
    check(peer, 100)
    select(peer, "喝", "青魂")
    check(peer, 100, 200)
    write(peer, a + 12826, "H", 17)
    peer.cpu.hook_del(peer.traps.pop(0x27C8F8))
    peer.stub(0x27C8F8, lambda *_: roll)
    for roll in range(8):
        hp, flag = udeki.damage(peer, hp=80, amount=23)
        assert (hp, flag) == (80 if roll == 0 else 57, 0), (roll, hp)
    roll = 0
    assert udeki.damage(peer, hp=20, amount=23) == (20, 0)
    write(peer, a + 12826, "H", 0xffff)
    assert udeki.damage(peer, hp=80, amount=23) == (57, 0)
    write(peer, a + 5078, "3h", 100, 100, 100)  # GU low-HP defense ends.
    tick(peer, 7099)
    check(peer, 100, 200)
    tick(peer, 1)
    check(peer, 0, 200)
    write(peer, a + 12826, "H", 17)
    assert udeki.damage(peer, hp=80, amount=23) == (57, 0)
    write(peer, a + 5078, "3h", 100, 100, 100)
    select(g, "喝", "青魂")
    select(peer, "喝", "赤魂")
    sync()
    ordinary = (10380, 10440, 10444, 10460, 10464)
    enhanced = (10392, 10396, 10400, 10404, 10408, 10412, 10416, 10420, 10560, 10564)
    boost(g, False)
    sync()
    peer.put(a + 10408, 20)
    for off in ordinary:
        peer.put(a + off, 5)
    strike()
    check(peer, 100, 100)
    assert all(peer.get(a + off) == 0 for off in ordinary)
    assert peer.get(a + 10408) == 20
    boost(g, True)
    sync()
    for off in ordinary + enhanced:
        peer.put(a + off, 5)
    assert strike()
    check(peer, 100, 200)
    assert all(peer.get(a + off) == 0 for off in ordinary + enhanced)
    peer.put(a + 10592, 1)
    peer.put(a + 10560, 1)
    strike()  # GU resolves the restrained hunter's rescue reaction.
    assert peer.get(a + 10560) == 1
    write(peer, a + 5078, "3h", 49, 100, 49)
    tick(peer, 200)
    assert peer.half(a + 5078) == 49
    write(peer, a + 5078, "3h", 50, 100, 50)
    tick(peer, 180)
    assert peer.half(a + 5078) == 51
    h = peer.alloc(184)
    peer.put(h + 12, a)
    write(peer, h + 109, "B", 1)
    write(peer, h + 56, "hB", 20, 1)
    write(peer, h + 86, "B", 5)
    peer.stub(peer.skill_resume, lambda _, c, *args: peer.cpu.mem_read(c + 86, 1)[0])
    for w, roll, expected in [(0, 89, 6), (0, 90, 5), (2, 99, 7), (13, 20, 5), (14, 89, 6), (11, 19, 6)]:
        write(peer, peer.eq + 1236, "B", w)
        assert peer.run(peer.skill_contact, peer.collision, h, 0, 0, 0, 0, 0, 0) == expected
        assert peer.cpu.mem_read(h + 86, 1)[0] == 5
    write(peer, a + 4180, "B", 8)
    tick(peer)
    check(peer, 100)
    print("T182 shared timer, ranged promotion, friendly reaction, 8 rolls, cure, heal and KO passed")


def relay(sdk):
    origin = prepare(start(sdk))
    middle = prepare(start(sdk))
    last = prepare(start(sdk, reverse=True))
    select(origin, "喝", "赤魂")
    send = lion_stats._transport(origin)
    for client in (middle, last):
        send(client, lion_stats._snapshot(origin, origin.actor))
    # Slot 1 on both recipients is the origin. Only the middle hunter relays.
    take = peer_fx.capture(middle, (0x4b53, ))
    assert direct(middle)()
    data = take(1)
    assert direct(middle)() and not take.pending
    center = last.alloc(16000)
    last.cpu.mem_write(center, bytes(last.cpu.mem_read(last.remote, 15000)))
    gear = last.alloc(1500)
    last.cpu.mem_write(gear, bytes(last.cpu.mem_read(last.get(last.remote + 5060), 1500)))
    last.put(center + 5060, gear)
    last.put(last.get(0x1885B58) + 36, center)
    listen = peer_fx.capture(last, (0x4b53, ))
    packet = last.alloc(24)
    write(last, last.actor + 64, "3f", 0., 0., 0.)
    for seq, dist, expected in [(0, 3000., 0), (0, 2999., 0), (1, 2999., 100)]:
        write(last, center + 64, "3f", dist, 0., 0.)
        last.cpu.mem_write(packet, data)
        write(last, packet + 12, "B", data[12] + seq * 16)
        last.run(0x203C68, 0, packet, 2)
        check(last, expected)
        assert not listen.pending
    print("T182 one-hop relay, duplicate and strict 3000 boundary passed")


def sonic(sdk):
    g = prepare(start(sdk))
    b = prepare(start(sdk, reverse=True))
    for i in (0x27C6F8, 0x2864D4):
        b.cpu.hook_del(b.traps.pop(i))
    zetsurin.setup(b)
    assert zetsurin.costs(b) == zetsurin.BASE
    select(g, "喝", "赤魂")
    send = lion_stats._transport(g)
    boost(g, False)
    send(b, lion_stats._snapshot(g, g.actor))
    m = b.collision
    shell = b.alloc(5300)
    h = shell + 5032
    b.put(shell, 0x1761D04)
    b.put(h + 12, shell)
    write(b, h + 16, "B", 2)
    write(b, h + 58, "B", 47)
    b.put(h + 112, b.remote)
    b.put(h + 136, 6)
    write(b, h + 5, "BBB", 1, 0, 7)
    b.put(m + 8224, h)
    b.put(m + 10288, 1)
    write(b, m + 8240, "I4f", 1, 100., 0., 0., 0.)
    write(b, b.actor + 64, "3f", 0., 0., 0.)
    tick(b)
    check(b)
    b.put(shell, 0x1762130)
    b.put(h + 136, 1)
    tick(b)
    check(b, 30)
    assert zetsurin.costs(b) == zetsurin.BASE
    boost(g, True)
    send(b, lion_stats._snapshot(g, g.actor))
    b.put(shell, 0x1761D04)
    b.put(h + 136, 6)
    write(b, h + 52, "H", 3)
    write(b, b.actor + 64, "f", 101.)
    tick(b)
    check(b, 30)
    write(b, b.actor + 64, "f", 99.)
    tick(b)
    check(b, 100)
    assert zetsurin.costs(b) == (150., 150., 1., 0.)
    write(b, b.actor + 10057, "B", 3)
    assert zetsurin.costs(b) == (150., 150., 0., 0.)
    print("T182 sonic bomb, high pitch, GU sprint and imported run passed")


def visuals(sdk):
    g = prepare(start(sdk))
    dst = prepare(start(sdk, reverse=True))
    deliver = peer_fx.observer(dst)
    take = peer_fx.capture(g)
    select(g, "喝", "赤魂")

    def pulse(route, expected):
        for _ in range(62):
            if take.pending:
                break
            tick(g)
        data = take(1)
        assert (int.from_bytes(data[16:], "little") >> 11) & 0x3fffff == (459 << 12) | route
        units = deliver(data, "katsu" if expected else None)
        assert [u[0] for u in units] == list(expected)
        assert all(u[1] == 2 for u in units)
        deliver(data)

    pulse(2, range(7, 11))
    select(g, "喝", "青魂")
    pulse(0, range(4))
    select(dst, "喝", "赤魂")
    send = lion_stats._transport(dst)
    send(g, lion_stats._snapshot(dst, dst.actor))
    strike = direct(g)
    assert strike()
    write(g, g.actor + 12826, "H", 17)
    g.cpu.hook_del(g.traps.pop(0x27C8F8))
    g.stub(0x27C8F8, lambda *_: 0)
    from unicorn import arm_const as arm
    import reflect_fx
    sounds = []
    audio = g.alloc(160)

    def load(_, kind, path, flags):
        assert kind == 0x2125BEC and g.string(path) == r"sound\se\pl\frontier_katsu\guard"
        return audio

    def play(_, group, bank, request):
        sp = g.cpu.reg_read(arm.UC_ARM_REG_SP)
        assert (group, bank, request, g.get(sp)) == (7, audio, 4096 + 114, g.actor)
        sounds.append(request)
        return 1

    _, manager = reflect_fx.scene_queue(g, [], load)
    g.put(0x188A0D4, manager)
    g.put(0x2126F48, g.alloc(16))
    g.put(0x1896F5C, g.alloc(128))
    g.put(audio + 80, 1)
    g.stub(0xB68280, lambda bank, req, *_: int(bank == audio and req == 4210))
    g.stub(0x4EEAA4, play)
    assert udeki.damage(g, hp=80, amount=23) == (80, 0)
    assert sounds == [4210]
    pulse(4, range(14, 35))
    pulse(3, [11, 12, 13, 7, 8, 9, 10])
    select(dst, "喝", "青魂")
    send(g, lion_stats._snapshot(dst, dst.actor))
    assert strike()
    pulse(1, [4, 5, 6, 0, 1, 2, 3])
    menu.preference(dst, "喝", peer_fx.OPTION, "跟随默认", "关")
    pulse(3, [])
    print("T182 five GU particle routes, 35 layers, sound 114, duplicate and preference passed")


def matrix(sdk, paired, fx):
    relay(sdk)
    sonic(sdk)
    if sdk and fx:
        visuals(sdk)
    for key in ("missing", "rejected"):
        partial = start(sdk, **{key: 0x2A3E50})
        for e in (458, 459):
            assert any(f"E{e} disabled" in msg for _, msg in partial.logs)
    if paired:
        for reverse in (False, True):
            verify(start(sdk, paired=paired, reverse=reverse))


if __name__ == "__main__":
    sdk = Path(sys.argv[1])
    g = start(sdk)
    verify(g)
    verify_peers(start(sdk), start(sdk, reverse=True))
    matrix(sdk, None, "lion_emit" in g.symbols)
