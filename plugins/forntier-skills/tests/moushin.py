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


def hits(g):
    h = g.alloc(184)
    g.put(h+48, 0x20)
    write(g, h+109, "B", 1)
    def accept(_, contact, target, p):
        g.put(contact+176, target)
        write(g, contact+180, "B", 1)
        return 42
    g.stub(g.trampolines[0x176AD0], accept)
    def hit(power, actor=g.actor, kind=1):
        g.put(h+12, actor)
        write(g, h+56, "hB", power, kind)
        assert g.run(0x176AD0, g.collision, h, g.enemy, 0, 0, 0, 0, 0) == 42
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


def local_fx(g):
    import reflect_fx
    setup(g)
    g.cpu.hook_del(g.traps.pop(g.symbols["moushin_emit"]))
    a = g.actor
    g.put(a+1172, g.alloc(20*160))
    g.put(a+1176, g.alloc(256))
    g.cpu.mem_write(g.get(a+1176),bytes(range(20))+b"\xff"*236)
    pel=reflect_fx.load_pel(g,"frontier_moushin",35)
    audio=g.alloc(160)
    units,sounds=[],[]
    def load(_, kind, path, flags):
        if kind==0x2125BEC:
            assert g.string(path)==r"sound\se\pl\frontier_moushin\rise"
            return audio
        assert g.string(path)==r"effect\frontier_moushin\particles"
        return pel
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
    g.put(pel+80,1)
    g.stub(0xB68280,lambda bank,req,*_:int(bank==audio and req==4185))
    g.stub(0x4EEAA4,play)
    menu.set_moushin(g)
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
