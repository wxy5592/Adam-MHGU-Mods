"""Replay T162 in the release ARM binaries. Storage and network are in memory."""
from pathlib import Path
from hashlib import sha256
from unicorn import arm_const as arm
import batsunou, garou, lion_stats, menu, zetsurin
from lion import tick, write
from verify_levels import select
from verify_style import api_for

sites = {0x2F42D0, 0x2864C4, 0x203C44, 0x203C68, 0x17260C, 0x2A5CBC}
LEVEL = ("关", "激励+1", "激励+2")
BOOST = ("关", "鼓舞强化+1", "鼓舞强化+2")


def prepare(g):
    garou.setup(g)
    menu.set_lion(g, False)
    a = batsunou.prepare(g)
    g.stub(0x2864E0, lambda *_: 0)
    callback = g.alloc(4)
    g.stub(callback, lambda *_: 0)
    g.put(g.get(a) + 520, callback)
    if "lion_emit" in g.symbols:
        g.drum = api_for(g, b"adam::DrumV1", b"DRM1")
        g.icons = api_for(g, b"adam::SkillHudV1", b"SHD1")
    return a


def dose(g, n):
    a = g.actor
    g.put(a + 10392, 0)
    g.cpu.reg_write(arm.UC_ARM_REG_S0, 0x41B00000)
    g.run(0x2F42D0, a, n)
    if g.get(a + 10392):
        assert g.get(a + 10396) == 0x41B00000
    return g.get(a + 10392)


def check(g, rank, own=True):
    a = g.actor
    assert g.run(0x2A69DC, a) == min(rank, 2), rank
    assert batsunou.sample(g, a) == (4 if rank == 3 else 2, 120)
    assert zetsurin.costs(g) == (zetsurin.ZETSURIN if rank == 3 else zetsurin.BASE)
    for n in (1, 2, 19, 20, 51):
        got = dose(g, n)
        assert got == (n if not rank else n//2 if rank == 1 else 0), (rank,n,got)
    # Run all three original BLs, including the GU horn-item preservation check.
    for site in (0x2D92E8, 0x11C9ADC, 0x11CA268):
        assert g.run(site, a, 174, until=site+4) == int(own and rank != 0)
    assert not g.run(0x2864C4, a, 174)
    assert not g.run(0x2864C4, a, 7)


def verify(g):
    a = prepare(g)
    tick(g)
    check(g, 0)
    current = 1
    for base in (1, 2, 0):
        select(g, "激励", LEVEL[base])
        for boost in (1, 0, 2):
            menu.preference(g, "激励", "鼓舞强化", BOOST[current], BOOST[boost])
            current = boost
            rank = min(3, base+boost) if base else 0
            tick(g)
            check(g, rank)
            if hasattr(g, "drum"):
                index = g.get(g.drum)
                assert (index == rank if rank < 2 else 2 <= index <= 82), (rank,index)
                assert g.get(g.icons) == (index << 16) | (0, 6, 7, 7)[rank]
    select(g, "激励", LEVEL[1])
    for w in (0, 4, 5, 16, 17, 18):
        write(g, g.eq+1236, "B", w)
        assert g.run(0x2A69DC, a) == 2
    write(g, g.eq+1236, "B", 0)
    menu.set_batsunou(g)
    check(g, 3)
    select(g, "激励", LEVEL[0])
    assert g.run(0x2A69DC, a) == 2 and dose(g, 19) == 19
    menu.set_batsunou(g, False)
    check(g, 0)
    select(g, "激励", LEVEL[1], 1)
    select(g, "激励", LEVEL[2], 2)
    cold = g.reboot(g.files)
    for i, name in enumerate(LEVEL):
        menu.preference(cold, "激励", "技能等级", name, slot=i)
        menu.preference(cold, "激励", "鼓舞强化", BOOST[2 if not i else 1], slot=i)
    if hasattr(g, "drum"):
        data = (Path(__file__).resolve().parents[1]/"target/encourage.bin").read_bytes()
        assert sha256(data).hexdigest() == "f3ce183c62606905665ecb315a02ac63d182b96dd1e05337cc6fe9038fd6d8f6"
    print("T162 x Z019, E212 three sites, stun rounding and s0, E497, FSK1 slots and HUD passed")


def verify_peers(g, peer):
    for c in (g, peer):
        prepare(c)
        write(c, c.remote+4180, "B", 3)
        c.put(c.eq+396, 0)
    send, back = lion_stats._transport(g), lion_stats._transport(peer)

    def transfer(src,dst,tx):
        for c in (src,dst):
            c.put(c.eq+396, 0)
        tx(dst, lion_stats._snapshot(src,src.actor))
        for c in (src,dst):
            c.put(c.eq+396,c.skills)
    select(g, "激励", LEVEL[2])
    transfer(g,peer,send)
    check(peer,3,False)
    write(peer,peer.remote+4180,"B",8)
    tick(peer,60)
    check(peer,3,False)
    if hasattr(peer, "drum"):
        assert peer.get(peer.drum) >= 2
        assert peer.get(peer.icons) == (peer.get(peer.drum) << 16) | 7
        menu.mode(peer, "默认开", "强制全关")
        tick(peer)
        assert peer.get(peer.drum) == peer.get(peer.icons) == 0
        check(peer,3,False)
    transfer(peer,g,back)
    select(g, "激励", LEVEL[0])
    check(g,0)
    transfer(g,peer,send)
    check(peer,0)
    select(g, "激励", LEVEL[1])
    menu.preference(g,"激励","鼓舞强化",BOOST[1],BOOST[0])
    transfer(g,peer,send)
    check(peer,1,False)
    select(peer, "激励", LEVEL[2])
    check(peer,3)
    select(peer, "激励", LEVEL[0])
    check(peer,1,False)
    for _ in range(3):
        peer.run(peer.skill_exports["forge_onUpdate"])
    check(peer,0,False)
    if hasattr(peer, "drum"):
        assert peer.get(peer.icons) == peer.get(peer.drum) == 0
    tick(peer)
    transfer(g,peer,send)
    check(peer,1,False)
    tick(peer,181)
    check(peer,0)
    transfer(g,peer,send)
    peer.put(peer.get(0x1885B58)+32,0)
    tick(peer)
    check(peer,0)
    print("Two clients, different areas, no E212 relay, strongest rank, hidden FX, expiry and leave passed")


def extras(sdk, fx):
    from verify_skills import start
    from struct import unpack
    for kwargs in ({"missing": 0x2F42D0}, {"rejected": 0x2F42D0}):
        g = start(sdk, **kwargs)
        prepare(g)
        select(g, "激励", LEVEL[1])
        menu.preference(g, "激励", "鼓舞强化", BOOST[1], BOOST[0])
        check(g, 0)
        select(g, "激励", LEVEL[2])
        check(g, 2)
    print("Stun signature and installation failure isolate E413, E414 remains valid")
    if not fx:
        return

    spans = []

    def host(vm):
        io, draw = vm.alloc(2048), vm.alloc(128)
        write(vm, io+8, "ff", 1280., 720.)

        def rect(ptr, x, y, right):
            assert ptr == draw
            sp = vm.cpu.reg_read(arm.UC_ARM_REG_SP)
            bottom, color = unpack("<fI", vm.cpu.mem_read(sp, 8))
            left, top, right = (unpack("<f", v.to_bytes(4, "little"))[0] for v in (x, y, right))
            assert 28 <= left < right <= 48 and 107 <= top < bottom <= 127 and color >> 24
            spans.append((left, top, right, bottom, color))
        return {"igGetIO_Nil": lambda *_: io, "igGetBackgroundDrawList_Nil": lambda *_: draw,
                "ImDrawList_AddRectFilled": rect}

    g = start(sdk, registration_host=host)
    prepare(g)

    def render(frame):
        spans.clear()
        g.put(g.drum, frame)
        g.run(g.registration_exports["forge_onImGuiFreeRender"])
        return tuple(spans)
    assert not render(0)
    base = render(1)
    assert base and base == render(2) == render(82)
    peak = render(42)
    assert len(peak) > len(base) and peak[:len(base)] == base
    assert render(22) == render(62) != peak
    for _ in range(3):
        g.run(g.skill_exports["forge_onUpdate"])
    assert g.get(g.drum) == 0
    print("ImGui callback: static and 0/20/40/60/80 drum layers, span bounds and exit passed")
