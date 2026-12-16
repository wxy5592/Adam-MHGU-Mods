"""E501. Exercise GU ARM code in packaged NRO, including native lethal checks."""
from verify_skills import FUTAI as sites, start
from lion import write, tick
import garou
import gouhou
import kenshin
import lion
import lion_stats as stats
import menu
import udeki


def verify(g):
    garou.setup(g)
    a = g.actor
    menu.set_futai(g)
    assert stats._refresh(g) == (340, 90, 37, 22)
    g.put(g.eq+396, g.skills)
    for skill in (29, 30, 31, 274, 300, 140, 141, 142, 316):
        garou.skill(g, skill, True)
        assert stats._refresh(g)[:2] == (388 if skill == 300 else 340, 90), skill
        assert g.run(0x2864C4, a, skill) == 1
        garou.skill(g, skill, False)
    g.put(g.eq+396, 0)
    write(g, a+5078, "h", 40)
    g.put(g.eq+396, g.skills)
    for index in (186, 269, 287, 312):
        garou.skill(g,index,True)
        assert stats._refresh(g)[0] == 510
        assert g.half(g.eq+842) == 61
        garou.skill(g,index,False)
    g.put(g.eq+396, 0)
    for w in [0, 4, 6, 10, 11, 13, 14, 16, 17, 18]:
        write(g, g.eq+1236, "B", w)
        for hp in (41, 40, 1, 0, 40, 41):
            write(g, a+5078, "h", hp)
            tick(g)
            # Vita uses a single-precision multiply and truncation (340 * 1.3f < 442).
            raw = (441 if w in (4, 6) else 510) if 0 < hp <= 40 else 340 if hp else 240
            assert stats._refresh(g)[0] == raw, (w, hp, stats._panel(g, g.eq))
            if hp == 40:
                assert g.half(g.eq+842) == 61
    write(g, g.eq+1236, "B", 0)
    write(g, a+5078, "h", 100)
    garou.roll(g, 100, 1.5)
    garou.roll(g, 100, 1.5, shot=True)
    garou.roll(g, 100, 1.25, kind=66)
    garou.roll(g, -100, .75)
    garou.skill(g, 150, True)
    garou.roll(g, 100, 1.5)
    menu.set_garou(g)
    garou.capacity(g, 150)
    garou.roll(g, 100, 1.60)
    lion.set_level(g, 3)
    assert stats._refresh(g) == (520, 100, 44, 26)
    menu.set_futai(g, False)
    assert stats._refresh(g) == (420, 80, 44, 26)
    garou.roll(g, 100, 1.50)
    print("E501 raw, affinity, native overlap, E180 40/41, E252/E529 and restoration passed")


def lethal(g):
    gouhou.setup(g)
    a = g.actor
    menu.set_udeki(g)
    assert udeki.damage(g, hp=80) == (1, 1)
    menu.set_futai(g)
    assert udeki.food(g, 0) == 1.7
    for source in (0, 192, 312, 43, 89):
        if source in (192, 312):
            garou.skill(g, source, True)
        for addr, idx in [(0x2864D4, 43), (0x2864E0, 89)]:
            g.cpu.hook_del(g.traps.pop(addr))
            g.stub(addr, lambda actor, skill, *_, idx=idx: int(source == idx == skill))
        for route in (0, 2, 5):
            assert udeki.damage(g, hp=80, route=route) == (0, 0)
            assert g.get(a+10356) == g.get(a+10360) == 0
        if source in (192, 312):
            garou.skill(g, source, False)
    assert udeki.damage(g, hp=80, amount=79) == (1, 0)
    menu.set_futai(g, False)
    assert udeki.damage(g, hp=80) == (1, 1)
    print("E501 blocks E232, native 192/312, food 43 and 89 without using flags")


def strike(w, band=0, ammo=0, element=0):
    def before(g, h, z):
        # Keep the fixture's fixed 200 raw for isolated hitzone tests.
        g.put(g.eq+396, 0)
        menu.set_futai(g)
        g.put(g.eq+396, g.skills)
        write(g, g.eq+800, "h", 200)
        if element:
            write(g, h+80, "H", 100)
            g.expected_status = 100
            write(g, z+3, "5B", 0, 0, 0, 0, 0)
        if w not in (4, 6, 10):
            return
        p, setup = g.alloc(6100), g.alloc(128)
        g.put(p+4972, setup)
        g.put(setup+4, 52 if w == 10 else 42)
        g.put(setup+8, ammo)
        g.put(setup+12, g.actor)
        g.put(p, 0x1761870 if w == 10 else 0x1760820)
        g.put(h+12, p)
        write(g, h+16, "B", 2)
        g.put(h+112, g.actor)
        g.put(h+48, 0x200001)
        write(g, h+82, "B", band)
        cb = g.alloc(4)
        g.put(g.get(g.actor)+740, cb)
        g.stub(cb, lambda *_: 0)
    return before


def matrix(sdk, paired, recomp):
    lethal(start(sdk))
    for reverse in (False, True):
        g = start(sdk, paired=paired, reverse=reverse)
        lion.prepare(g)
        kenshin.setup(g)
        g.put(g.eq+396, 0)
        menu.set_futai(g)
        assert g.get(g.actor+10104) == 300
        menu.set_kenshin(g)
        menu.set_futai(g, False)
        assert g.get(g.actor+10104) == 300
        menu.set_kenshin(g, False)
        assert g.get(g.actor+10104) == 250
    for flag in (16, 32, 64, 128, 512):
        kenshin.settlement(start(sdk), case=(False,0,flag,0,(43,8)), before=strike(0,element=flag))
    for w, expected in [(11,(38,7)), (13,(38,7)), (14,(43,8)), (16,(43,8)),
                        (17,(33,6)), (18,(43,8)), (4,(93,)), (6,(88,)), (10,(65,))]:
        kenshin.settlement(start(sdk), case=(False,w,16,0,expected), before=strike(w,12,element=16))
    kenshin.settlement(start(sdk), case=(True,0,1,1,(34,6)), before=strike(0))
    for w, band, ammo, physical, total in [
            (10,12,0,23,33), (10,12,0,24,39), (10,12,0,29,44), (10,12,0,30,40),
            (10,13,0,24,29), (4,12,0,50,88), (4,13,0,50,81), (6,12,3,50,78),
            (4,12,6,50,81)]:
        kenshin.settlement(start(sdk), case=(False,w,0,0,(total,)),
                           before=strike(w,band,ammo), physical=physical)
    if recomp:
        kenshin.settlement(start(sdk, paired=paired), recomp.read_bytes(),
                           case=(False,0,16,0,(43,8)), before=strike(0,element=16))
        kenshin.settlement(start(sdk), recomp.read_bytes(), case=(False,10,16,0,(65,)),
                           before=strike(10,12,element=16))
    for fail in ("rejected", "missing"):
        g = garou.setup(start(sdk, **{fail:0x173944}))
        menu.set_futai(g)
        assert stats._refresh(g)[:2] == (240,-10)
        garou.roll(g,100,1.25)
        assert any("E501 disabled" in msg for _,msg in g.logs)
    g, peer = garou.setup(start(sdk)), garou.setup(start(sdk, reverse=True))
    forward, backward = stats._transport(g), stats._transport(peer)
    for x, y in [(True, False), (False, True), (True, True), (False, False)]:
        for client, on in ((g,x),(peer,y)):
            menu.set_futai(client,on)
        for dest, send, on in ((peer,forward,x),(g,backward,y)):
            send(dest,(340,90,37,22) if on else (240,-10,37,22))
            garou.roll(dest,100,1.5 if on else 1.25,dest.remote)
    if sdk and "garou_impact" in g.symbols:
        import peer_fx
        src, dest = garou.setup(start(sdk)), garou.setup(start(sdk,reverse=True))
        take, deliver = peer_fx.capture(src), peer_fx.observer(dest)
        menu.set_futai(src)
        menu.set_garou(src)
        menu.set_shuren(src)
        garou.capacity(src,150)
        garou.roll(src,100,1.6)
        tick(src,4)
        packet = take(3)
        assert int.from_bytes(packet[20:],"little") & 0xffff8000 == 0xa6578000
        assert [r[0] for r in deliver(packet,"garou")] == [0,1] and not take.pending
        garou.roll(dest,100,1.6,dest.remote)
        menu.preference(dest,"不退之构",peer_fx.OPTION,"跟随默认","关")
        garou.roll(src,100,1.6)
        tick(src,4)
        deliver(take(3))
    print("E501 shared E033, five elements, E495, bow/guns, missing signature, peers and FX passed")
