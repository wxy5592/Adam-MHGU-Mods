"""T216/E516: actual GU 1.4 and packaged ARM plugin, with in-memory saves."""
import struct
from unicorn import arm_const as arm, UC_HOOK_CODE
from verify_skills import start, MOUSHIN as sites
from lion import tick, write
import garou, lion_stats, menu, peer_fx, zetsurin


def setup(g):
    garou.setup(g)
    menu.set_lion(g, False)
    a = g.actor
    g.rises = []
    if "moushin_emit" in g.symbols:
        g.stub(g.symbols["moushin_emit"], lambda a, v, r, _: g.rises.append((a, v, r)))
    addr = g.symbols["moushin_tick"]
    def observe(cpu, *_):
        g.moushin = cpu.reg_read(arm.UC_ARM_REG_R0)
    g.cpu.hook_add(UC_HOOK_CODE, observe, begin=addr, end=addr)
    write(g, a+10057, "B", 1)
    write(g, a+12826, "H", 17)
    write(g, a+9478, "H2xH", 16, 82)
    write(g, g.eq+1236, "B", 11)
    g.raw = lion_stats._refresh(g)[0]
    return g


def state(g):
    return struct.unpack("<IIfI", g.cpu.mem_read(g.moushin, 16))


def gp(g, n=1, result=1, actor=None):
    # Enter GU's displaced Valor branch with r9 = owner, r0 = command result.
    for _ in range(n):
        g.cpu.reg_write(arm.UC_ARM_REG_R9, actor or g.actor)
        g.run(0x2EE9C4, result, until=0x2EE9CC)


def quest_scene(g):
    scene = g.get(0x188CA48) or g.alloc(512)
    g.put(0x188CA48, scene)
    g.put(scene + 28, 5)
    write(g, scene + 73, "B", 7)
    g.put(g.get(g.quest + 164) + 8, 12345)
    # Use an empty scene roster and neutral terrain for the GU panel.
    g.put(0x1851FE0, g.alloc(12000))
    g.stub(0x500818, lambda *_: 0)
    return scene


def reenter(g, scene, town=None):
    # No collision, sheathe, or menu callback between tasks. GU reuses the
    # same descriptor, hunter, slot and equipment on a repeat departure.
    desc = g.get(g.quest + 164)
    if town is None:
        g.put(g.quest + 164, 0)
    else:
        g.put(scene + 28, 2)
        write(g, scene + 76, "B", town)
    g.run(g.skill_exports["forge_onUpdate"])
    g.put(g.quest + 164, desc)
    g.put(scene + 28, 5)
    g.run(g.skill_exports["forge_onUpdate"])


def verify_reentry(g, sdk):
    setup(g)
    zetsurin.setup(g)
    menu.set_moushin(g)
    scene = quest_scene(g)
    for town in ([None, 0, 1] if sdk else [None]):
        gp(g, 20)
        tick(g)
        assert state(g)[:3] == (200000, 3, 30.)
        assert lion_stats._refresh(g)[0] == g.raw + 200
        assert zetsurin.costs(g) == (0.,) * 4
        # Neither a pause nor a zone change is a new quest.
        for mode, area in [(5, 7), (0, 255), (6, 8), (8, 8)]:
            g.put(scene + 28, mode)
            write(g, scene + 73, "B", area)
            g.run(g.skill_exports["forge_onUpdate"])
        assert lion_stats._refresh(g)[0] == g.raw + 200
        assert state(g)[:3] == (200000, 3, 30.)
        reenter(g, scene, town)
        assert lion_stats._refresh(g)[0] == g.raw
        assert zetsurin.costs(g) == zetsurin.BASE
        gp(g)
        tick(g)
        assert state(g)[:2] == (10000, 1)
    print("E516 same-address repeat quest, no collision on exit, attack and stamina reset passed")


def verify_capacity(g):
    setup(g)
    zetsurin.setup(g)
    scene = quest_scene(g)
    a = g.actor
    # Supply GU's environment query, leaving the real timer, cold penalty,
    # lower/upper clamps and stamina adjustment in the running ELF.
    region = g.alloc(4)
    g.put(g.get(a) + 428, region)
    g.stub(region, lambda *_: climate)
    climate = 0
    calls = []
    for addr in (0x2A5C2C, 0x2A59E0):
        pc = g.trampolines[addr]

        def original(cpu, _, size, data, entry=addr):
            calls.append((entry, cpu.reg_read(arm.UC_ARM_REG_R1)))

        g.cpu.hook_add(UC_HOOK_CODE, original, begin=pc, end=pc)

    hud = g.alloc(208)

    def bar(index, stamina=600., actor=a):
        nonlocal climate
        climate = 0
        # Enter before GU's real Dash query and stop after the palette store.
        # The test uses GU's own palette selector, regardless of theme.
        write(g, actor + 5088, "f", stamina)
        before = tuple(g.get(actor + off) for off in (5088, 5092, 10500, 10768))
        for reg, val in ((arm.UC_ARM_REG_R4, hud), (arm.UC_ARM_REG_R5, actor),
                         (arm.UC_ARM_REG_R6, hud + 188), (arm.UC_ARM_REG_R7, 600),
                         (arm.UC_ARM_REG_R8, actor + 5088)):
            g.cpu.reg_write(reg, val)
        g.run(0x62DF24, until=0x62DFC4)
        selected = g.cpu.reg_read(arm.UC_ARM_REG_R1)
        assert selected == index, (selected, index, stamina)
        assert g.get(hud + 112) == g.cpu.reg_read(arm.UC_ARM_REG_R0)
        assert tuple(g.get(actor + off) for off in (5088, 5092, 10500, 10768)) == before

    def values(actor):
        return struct.unpack("<3f", g.cpu.mem_read(actor + 5088, 12))

    def adjust(delta, protected=False, actor=a):
        write(g, actor + 5088, "3f", 550., 600., 19.)
        calls.clear()
        result = g.run(0x2A5C2C, actor, delta)
        actual = 0 if protected and delta < 0 else delta
        assert calls == [(0x2A5C2C, actual & 0xFFFFFFFF)], calls
        assert result == actor + 5092
        cap = min(900, max(150, 600 + actual))
        expected = (min(550, cap), cap, 21600 if 600 + actual > 900 else 19)
        assert values(actor) == expected, (delta, values(actor), expected)

    def decay(protected):
        nonlocal climate
        for climate, rate in [(0, 1), (4, 3), (7, 7)]:
            for timer in (20, 1):
                write(g, a + 5088, "3f", 600., 600., timer)
                calls.clear()
                g.run(0x2A59E0, a)
                if protected:
                    assert not calls and values(a) == (600, 600, timer)
                else:
                    assert len(calls) == 1 and calls[0][0] == 0x2A59E0
                    expected = (600, 600, timer - rate) if timer > rate else (450, 450, 21600)
                    assert values(a) == expected, (climate, timer, values(a), expected)

    def item_penalties(protected):
        # Two native item continuations. 2FAFEC sets r8=0xFFFF before sxth.
        for site in (0x2FBE50, 0x2FC2BC):
            write(g, a + 5088, "3f", 600., 600., 19.)
            g.cpu.reg_write(arm.UC_ARM_REG_R7, a)
            g.cpu.reg_write(arm.UC_ARM_REG_R8, 0xFFFF)
            g.run(site, until=site + 16)
            assert values(a) == ((600, 600, 19) if protected else (450, 450, 19))

    adjust(-150)
    item_penalties(False)
    decay(False)
    # Native Dash protects even with E516 off. A peer marked locally owned
    # in the fixture must still reach GU unchanged.
    for offset in (10500, 10768):
        write(g, a + offset, "f", 1.)
        bar(1)
        adjust(-900, True)
        adjust(150, True)
        item_penalties(True)
        decay(True)
        write(g, g.remote + offset, "f", 1.)
        adjust(-150, actor=g.remote)
        write(g, g.remote + offset, "f", 0.)
        write(g, a + offset, "f", 0.)
        adjust(-900)
    write(g, a + 10500, "f", 1.)
    write(g, a + 5078, "h", 0)
    adjust(-150)
    write(g, a + 5078, "h", 100)
    for flags in (5, 9):
        g.put(a + 5068, flags)
        adjust(-150)
    g.put(a + 5068, 1)
    write(g, a + 10500, "f", 0.)

    menu.set_moushin(g)
    gp(g, 10)
    tick(g)
    bar(0)
    adjust(-150)
    decay(False)
    gp(g, 10)
    tick(g)
    assert state(g)[:2] == (200000, 3)
    bar(1)
    bar(4, 150.)
    bar(1, 151.)
    bar(0, actor=g.remote)
    for delta in (-900, -150, -1, 0, 150, 900):
        adjust(delta, True)
    item_penalties(True)
    decay(True)
    adjust(-150, actor=g.remote)
    write(g, a + 10057, "B", 0)
    bar(0)
    adjust(-150)  # sheathed, even before the next collision pass
    write(g, a + 10057, "B", 1)
    write(g, a + 10500, "f", 13.)
    boost(g, False)
    bar(1)
    write(g, a + 10500, "f", 0.)
    bar(0)
    adjust(-150)
    decay(False)
    boost(g, True)
    gp(g, 10)
    tick(g)
    adjust(-150, True)
    for _ in range(15):
        tick(g, 120)
    tick(g)
    assert state(g)[:2] == (100000, 2)
    bar(0)
    adjust(-150)
    gp(g, 10)
    tick(g)
    adjust(-150, True)
    reenter(g, scene)
    bar(0)
    print("E516 HUD: native palette, low stamina, Dash, peer, sheathe, demotion and reentry passed")
    adjust(-150)
    decay(False)
    print("E516 and native Dash: cap delta, decay timer, cold, ownership, demotion and reentry passed")


def hits(g):
    h = g.alloc(184)
    g.put(h+48, 0x20)
    write(g, h+109, "B", 1)
    def accept(_, contact, target, p):
        g.put(contact+176, target)
        write(g, contact+180, "B", 1)
        return 42
    g.stub(g.skill_resume, accept)
    def hit(power, actor=g.actor, kind=1):
        g.put(h+12, actor)
        write(g, h+56, "hB", power, kind)
        assert g.run(g.skill_contact, g.collision, h, g.enemy, 0, 0, 0, 0, 0) == 42
    return hit


def boost(g, on):
    menu.preference(g, "猛进", "猛进强化", "关" if on else "猛进强化", "猛进强化" if on else "关")


def cancel_boost(g):
    saved = dict(g.files)
    with menu.window(g, 0) as (press, _, panel, text):
        menu.open_list(g, press, panel, text)
        menu.select_label(g, press, panel, text, "猛进")
        press(menu.A)
        press(menu.DOWN)
        press(menu.DOWN)
        assert text[5, 1] == "猛进强化"
        press(menu.A)
        press(menu.RIGHT)
        assert text[5, 2] == "关" and state(g)[1] == 3
        press(menu.B)
        assert text[5, 2] == "猛进强化"
        press(menu.A)
        press(menu.RIGHT)
        g.fs_failures["write"] = 0x302
        press(menu.A)
        assert "未保存" in text["help"] and state(g)[1] == 3
        press(menu.B)
        press(menu.B)
        assert menu.leave(press) == 2 and g.files == saved


def verify(g):
    setup(g)
    a = g.actor
    gp(g)
    tick(g)
    assert not hasattr(g, "moushin")
    menu.set_moushin(g)
    gp(g, result=0)
    gp(g, actor=g.remote)
    write(g, a+12826, "H", 65535)
    gp(g)
    write(g, a+12826, "H", 17)
    g.run(g.symbols["skills_guarded"], a, 0, 1)
    write(g, a+9482, "H", 81)
    gp(g)
    write(g, a+9482, "H", 82)
    tick(g)
    assert not hasattr(g, "moushin")
    gp(g)
    tick(g)
    assert state(g)[:2] == (10000, 1), state(g)
    assert g.half(g.eq+800) == g.raw+50, (g.raw, g.half(g.eq+800))
    gp(g, result=0)
    tick(g)
    assert state(g)[:2] == (10000, 1)
    gp(g, 9)
    tick(g)
    assert state(g)[:2] == (100000, 2)
    assert g.half(g.eq+800) == g.raw+130
    gp(g, 10)
    tick(g)
    assert state(g)[:3] == (200000, 3, 30.)
    assert g.half(g.eq+800) == g.raw+200
    if "moushin_emit" in g.symbols:
        assert g.rises == [(a, i, 1) for i in (1,2,3)], g.rises
    write(g, a+4180, "B", 8)
    tick(g, 40)
    assert state(g)[:2] == (200000,3)
    write(g, a+4180, "B", 7)
    gp(g)
    for _ in range(14):
        tick(g,120)
    tick(g,80)
    assert 0 < state(g)[2] < .001
    tick(g)
    assert state(g)[:2] == (100000, 2) and g.half(g.eq+800) == g.raw+130
    gp(g,10)
    tick(g)
    cancel_boost(g)
    boost(g,False)
    assert state(g)[:3] == (100000,2,0.) and g.half(g.eq+800) == g.raw+130
    gp(g,14)
    tick(g)
    assert state(g)[:2] == (100000,2)
    boost(g,True)
    gp(g,10)
    tick(g)
    assert state(g)[:2] == (200000,3)
    write(g,a+10057,"B",0)
    tick(g)
    assert g.half(g.eq+800) == g.raw
    gp(g)
    write(g,a+10057,"B",1)
    hit=hits(g)
    hit(10)
    tick(g)
    assert state(g)[:2] == (1200,0)
    hit(500,g.remote)
    hit(500,kind=66)
    hit(0)
    hit(7)
    tick(g)
    assert state(g)[:2] == (2040,1)
    for w,k,block in [(0,60,1),(1,125,1),(2,125,0),(3,75,1),(4,6,1),(6,5,0),
                     (7,90,1),(8,90,1),(9,80,1),(10,8,0),(11,120,0),(12,125,0),
                     (13,120,0),(14,60,1),(16,90,1),(17,75,1),(18,90,1)]:
        write(g,g.eq+1236,"B",w)
        tick(g)
        hit(1)
        g.run(g.symbols["skills_guarded"],a,0,0)
        tick(g)
        assert state(g)[0]==k+10000*block,(w,state(g))
    write(g,a+5078,"h",0)
    tick(g)
    write(g,a+5078,"h",100)
    hit(1)
    tick(g)
    assert state(g)[:2]==(90,0)
    hit(2000)
    tick(g)
    menu.set_moushin(g,False)
    menu.set_moushin(g)
    hit(1)
    tick(g)
    assert state(g)[:2]==(90,0)
    print("E516 Valor GP +10000, 17 weapon rows, 901 ticks, area, sheathe, faint and switches passed")


def local_banks(g, *, with_guard=False):
    import reflect_fx
    setup(g)
    g.cpu.hook_del(g.traps.pop(g.symbols["moushin_emit"]))
    a = g.actor
    g.put(a+1172, g.alloc(20*160))
    g.put(a+1176, g.alloc(256))
    g.cpu.mem_write(g.get(a+1176),bytes(range(20))+b"\xff"*236)
    pel=reflect_fx.load_pel(g,"frontier_moushin",35)
    banks = {r"effect\frontier_moushin\particles": pel}
    if with_guard:
        banks[r"effect\frontier_shifuku\particles"] = reflect_fx.load_pel(g, "frontier_shifuku", 84)
        banks[r"effect\frontier_hiden\particles"] = reflect_fx.load_pel(g, "frontier_hiden", 15)
    audio=g.alloc(160)
    units,sounds=[],[]
    def load(_, kind, path, flags):
        if kind==0x2125BEC:
            assert g.string(path)==r"sound\se\pl\frontier_moushin\rise"
            return audio
        return banks[g.string(path)]
    def play(_, group, bank, request):
        sp=g.cpu.reg_read(arm.UC_ARM_REG_SP)
        assert (group,bank,request,g.get(sp))==(7,audio,4096+89,a)
        sounds.append(request)
        return 1
    _, manager=reflect_fx.scene_queue(g,units,load)
    g.put(0x188A0D4,manager)
    g.put(0x2126F48,g.alloc(16))
    g.put(0x1896F5C,g.alloc(128))
    g.put(audio+80,1)
    for bank in banks.values():
        g.put(bank+80,1)
    g.stub(0xB68280,lambda bank,req,*_:int(bank==audio and req==4185))
    g.stub(0x4EEAA4,play)
    menu.set_moushin(g)
    return units, sounds, pel, banks.get(r"effect\frontier_shifuku\particles")


def local_fx(g):
    units, sounds, _, _ = local_banks(g)
    for i,(n,first,last,period,loop) in enumerate([(1,0,9,60,6),(9,9,21,40,17),(10,21,35,40,30)]):
        units.clear()
        gp(g,n)
        tick(g)
        assert [g.get(u+68) for u in units]==list(range(first,last))
        assert all(g.half(u+194)==2 for u in units)
        units.clear()
        tick(g,period)
        assert [g.get(u+68) for u in units]==list(range(loop,last))
        assert sounds==[4185]*(i+1)
    print("E516 actual local emission: 35 layers, joint 2, request 89 once per rise passed")


def matrix(sdk, paired, recomp):
    # E529 may supply raw attack through the same Stats event.
    import lion
    verify_reentry(start(sdk), sdk)
    verify_capacity(start(sdk))
    g=setup(start(sdk))
    menu.set_lion(g)
    menu.set_moushin(g)
    gp(g)
    tick(g)
    lion.set_level(g, 1)
    assert lion_stats._refresh(g)[0] == g.raw + 70 + 50
    menu.set_moushin(g, False)
    assert lion_stats._refresh(g)[0] == g.raw + 70
    for key in ("missing","rejected"):
        partial=start(sdk, **{key:0x2A3E50})
        assert any("E516 disabled" in msg for _,msg in partial.logs)
    for reverse in (False,True):
        g=setup(start(sdk,paired=paired,reverse=reverse))
        menu.set_moushin(g)
        gp(g,10)
        tick(g)
        assert state(g)[:2]==(100000,2)
    g=setup(start(sdk))
    zetsurin.setup(g)
    menu.set_moushin(g)
    gp(g,10)
    tick(g)
    assert zetsurin.costs(g)==(112.5,112.5,.5,.5),zetsurin.costs(g)
    write(g,g.actor+10057,"B",3)
    assert zetsurin.cost(g,zetsurin.DRAIN,1.)==0
    write(g,g.actor+10057,"B",1)
    menu.set_batsunou(g)
    assert zetsurin.costs(g)==zetsurin.ZETSURIN
    gp(g,10)
    tick(g)
    assert zetsurin.costs(g)==(0.,)*4
    assert zetsurin.cost(g,zetsurin.DRAIN,-25.)==-25.
    assert zetsurin.costs(g,g.remote)==zetsurin.BASE
    menu.set_moushin(g,False)
    assert zetsurin.costs(g)==zetsurin.ZETSURIN
    print("E516 stamina, E497 overlap, rejected site and load orders passed")
    if sdk and "moushin_emit" in g.symbols:
        local_fx(start(sdk))
        src,dest=setup(start(sdk)),garou.setup(start(sdk,reverse=True))
        menu.set_moushin(src)
        take,deliver=peer_fx.capture(src),peer_fx.observer(dest)
        for guards,first,last,period,loop in [(1,0,9,60,6),(9,9,21,40,17),(10,21,35,40,30)]:
            gp(src,guards)
            tick(src)
            tick(src,4)
            rows=deliver(take(0),"moushin")
            assert [r[0] for r in rows]==list(range(first,last)),rows
            assert all(r[1]==2 for r in rows)
            deliver.units.clear()
            tick(dest,period-1)
            assert not deliver.units
            tick(dest,1)
            assert [dest.get(u+68) for u in deliver.units]==list(range(loop,last))
        write(src,src.actor+10057,"B",0)
        tick(src,4)
        deliver(take(0))
        tick(dest,60)
        assert not deliver.units
        print("E516 two-client stage cues, joint, heartbeat, duplicate and clear passed")
