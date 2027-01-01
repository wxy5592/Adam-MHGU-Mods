"""Exercise E480 and E502 with the release ARM plugins and in-memory FSK1 saves."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from verify_skills import start
from verify_levels import select
from verify_skill_hud import client
from lion import tick, write
import garou, hit, kenshin, lion_stats, menu, peer_fx, skill_hud_render

sites = {0x17260C, 0x2EECC4, 0x2EE5B8, 0x2EE9C4, 0x17C11C, 0x2AD2D8, 0xE3FF8}


def prepare(g):
    garou.setup(g)
    menu.set_lion(g, False)
    kenshin.setup(g)
    lion_stats._base(g, g.eq)
    g.put(g.eq + 396, 0)
    g.put(g.actor + 10100, 150)
    write(g, g.actor + 12826, "H", 17)
    tick(g)
    return g


def dodge(g):
    g.run(g.symbols["skills_dodged"], g.actor)


def verify(g):
    prepare(g)
    def attack():
        return g.half(g.eq + 830)
    a = g.actor
    assert attack() == 240
    dodge(g)
    assert attack() == 240 and g.get(a + 10100) == 150
    select(g, "巧击", "开")
    write(g, a + 12826, "H", 65535)
    dodge(g)
    assert attack() == 240
    write(g, a + 12826, "H", 17)
    for rank, step in ((1,20),(2,40),(0,0)):
        if rank != 1:
            menu.preference(g,"巧击","巧击强化","巧击强化+"+str(1 if rank else 2),
                            "巧击强化+2" if rank else "关")
        assert attack()==240
        dodge(g)
        assert attack()==340
        tick(g,59)
        dodge(g)
        assert attack()==340
        for i in range(1,8):
            tick(g,1 if i==1 else 60)
            dodge(g)
            assert attack()==340+min(120,step*i), (rank,i,attack())
        assert g.get(a + 10100)==150
        for _ in range(10):
            tick(g,120)
        assert attack()==240
    print("E502: base, Z003+1/+2, 59/60-frame lock, cap, expiry, no sharpness changes")
    select(g,"巧流","开")
    dodge(g)
    assert attack()==340 and g.get(a+10100)==155
    select(g,"巧击","关")
    assert attack()==240
    g.put(g.eq+396,g.skills)
    assert [kenshin.wear(g,-1) for _ in range(3)]==[0,0,-1]
    tick(g)
    g.put(a+10100,250)
    dodge(g)
    assert [kenshin.wear(g,-2,1),kenshin.wear(g,-2),kenshin.wear(g,-2),kenshin.wear(g,-1)]==[-2,0,0,-1]
    menu.preference(g,"巧流","巧流强化","巧流强化","关")
    tick(g)
    g.put(a+10100,150)
    dodge(g)
    assert g.get(a+10100)==155 and kenshin.wear(g,-1)==-1
    print("E480: coactivation, independent disable, max sharpness, fixed cost, Z021 off/on")
    cold=g.reboot(g.files)
    menu.preference(cold,"巧击","巧击强化","关")
    menu.preference(cold,"巧流","巧流强化","关")
    menu.preference(cold,"巧流","技能开关","开")
    menu.preference(cold,"巧流","技能开关","关",slot=1)
    menu.preference(cold,"巧击","巧击强化","巧击强化+1",slot=1)


def counter(g, transfer=False):
    kenshin.setup(g)
    a=g.actor
    def scene(manager,check):
        g.put(a+9488,0)
        write(g,a+4,"B",1)
        q=g.alloc(200)
        g.put(0x188AD90,q)
        g.put(q+164,g.alloc(4096))
        write(g,g.get(0x2126764)+104,"f",2.)
        g.stub(g.trampolines[0x17260C],lambda m,*_:m)
        write(g,a+12826,"H",17)
        g.put(g.get(a+1176),1)
        select(g,"巧流","开")
        g.run(0x17260C,manager)
        dodge(g)
        # 29CDFC in kenshin.setup refreshes grade 4 (1.2) to grade 3 (1.05).
        import struct
        assert g.get(a+5104)==3
        mult=struct.unpack("<f",g.cpu.mem_read(0x1624B4C+3*4,4))[0]
        assert abs(mult-1.05)<1e-6
        assert int(250*.3*mult*.5)==39
        check([39],part=4,sharpness=125,deduct=True)
        check([],sharpness=125)
        if transfer:
            target = g.get(g.get(0x1851FE0)+28)
            status = g.get(target+5160)
            write(g,status+424,"B",8)
            write(g,target+29732,"B",1)
            for i,owner in enumerate((0,1),1):
                g.run(0x17260C,manager)
                dodge(g)
                write(g,target+29728,"B",owner)
                check([39],part=4,sharpness=125+5*i)
                check([],sharpness=125+5*i)
                if not owner:
                    assert g.run(0x97DDC,target) == 0
                assert g.get(status+880)==2961
            print("E480: remote replica, transfer in both directions, single damage credit passed")
            return
        g.run(0x17260C,manager)
        dodge(g)
        select(g,"巧流","关")
        check([],sharpness=130)
        print("E480: GU object 127, nearest part, one 39-point hit, no extra wear, cancel on disable")
    hit.verify(g,guard_scene=scene)


def visuals(sdk):
    g=client(sdk)
    kenshin.setup(g)
    a=g.actor
    g.put(a+10100,150)
    write(g,a+12826,"H",17)
    select(g,"巧流","开")
    select(g,"巧击","开")
    receiver=garou.setup(start(sdk, reverse=True))
    deliver=peer_fx.observer(receiver)
    take=peer_fx.capture(g)
    dodge(g)
    tick(g,4)
    assert g.get(g.icons)==1<<24
    skill_hud_render.check(g,0,0,0,shield=True)
    for _ in range(3):
        tick(g,4)
    packets=list(take.pending)
    assert len(packets)==4,[p.hex() for p in packets]
    cues=[]
    for p in packets:
        kind=p[12]&3
        if kind==0:
            deliver(p)
        elif kind==3:
            cues.append(len(deliver(p,"kouryu")))
        else:
            effect=(int.from_bytes(p[16:24],"little")>>23)&1023
            cues.append(len(deliver(p,{480:"kouryu",502:"kougeki"}[effect])))
    assert sorted(cues)==[3,9,10],cues
    deliver.units.clear()
    tick(receiver,10)
    assert len(deliver.units)==6
    assert kenshin.wear(g,-1)==0 and kenshin.wear(g,-1)==0
    tick(g)
    assert g.get(g.icons)==0
    skill_hud_render.check(g,0,0,0)
    print("E480 protection icon, F51D joint, burst, E502 flash, pulse, receive-only and duplicate passed")


def overlap(sdk):
    g=prepare(start(sdk))
    a=g.actor
    select(g,"巧流","开")
    select(g,"巧击","开")
    menu.set_lion(g)
    menu.set_thunder(g)
    import thunder, lion
    thunder.watch(g)
    write(g,a+9478,"H2xH",2,1)
    tick(g)
    motion(g,a)
    assert g.half(g.eq+830)==340 and g.get(a+10100)==155
    assert lion.state(g)[1]==16000 and thunder.state(g)[0]==50000
    write(g,a+5078,"h",0)
    tick(g)
    write(g,a+5078,"h",100)
    tick(g)
    assert lion_stats._refresh(g)[0]==240
    print("Normal dodge, empty roll, guard, repeated contact, E494/E529 sharing and faint passed")


def unavailable(sdk):
    # Use no extra gauge subscribers. Losing Stats also disables E529.
    for site, raw, sharp in ((0x2AD2D8,340,150),(0xE3FF8,240,155),(0x2EECC4,240,150)):
        g = start(sdk, rejected=site)
        kenshin.setup(g)
        lion_stats.prepare(g)
        g.put(g.eq+396,0)
        g.put(g.actor+10100,150)
        q = g.alloc(200)
        g.put(0x188AD90,q)
        g.put(q+164,g.alloc(4096))
        write(g,g.actor+12826,"H",17)
        g.run(0xE1FE4,g.eq+4,g.actor,0,0,0)
        select(g,"巧击","开")
        select(g,"巧流","开")
        dodge(g)
        assert (g.half(g.eq+830),g.get(g.actor+10100)) == (raw,sharp), hex(site)
    print("E480/E502 isolated on loss of Sharpness, Stats and Adept")


def matrix(sdk, paired=None):
    import moushin
    from verify_style import api_for
    g = prepare(start(sdk, paired=paired))
    a = g.actor
    select(g,"巧击","开")
    select(g,"巧流","开")
    scene = moushin.quest_scene(g)
    for town in (None, 0, 1):
        tick(g)
        dodge(g)
        assert g.half(g.eq+830) == 340
        moushin.reenter(g,scene,town)
        assert lion_stats._refresh(g)[0] == 240
        g.put(g.eq+396,g.skills)
        assert kenshin.wear(g,-1) == -1
        g.put(g.eq+396,0)
    print("Same-address quest reentry via village, lobby or invalid descriptor passed")
    registry = api_for(g, b"mhgu::WeaponRegistryV9", b"WPN9")
    g.stub(g.get(registry+4), lambda *_: custom)
    for raw, gain, n, seconds in (
        (0,5,2,20), (1,8,4,15), (2,3,2,20), (3,5,3,20), (4,0,0,25),
        (6,0,0,20), (7,7,3,20), (8,5,3,20), (9,10,2,20), (10,0,0,20),
        (11,12,5,15), (12,5,2,20), (13,12,5,15), (14,5,2,20),
        (16,10,3,20), (17,4,4,15), (18,5,3,20)
    ):
        custom = 0x10000+raw if raw >= 16 else 0
        write(g,g.eq+1236,"B",0 if custom else raw)
        write(g,a+9478,"H2xH",2,1)
        g.put(a+10100,150)
        tick(g)
        dodge(g)
        assert g.get(a+10100) == 150+gain, (raw,g.get(a+10100))
        g.put(g.eq+396,g.skills)
        assert [kenshin.wear(g,-1) for _ in range(n+1)] == [0]*n+[-1], raw
        g.put(g.eq+396,0)
        for _ in range(seconds//2-1):
            tick(g,120)
        tick(g,119 if seconds%2==0 else 120)
        if seconds%2:
            tick(g,59)
        assert g.half(g.eq+830) == 340, (raw,g.half(g.eq+830))
        tick(g,1)
        assert g.half(g.eq+830) == 240, raw
    for raw, motion, gain in ((16,59,9),(16,63,9),(16,117,9),(16,118,10),(17,115,4),(17,116,4),(17,136,10),(17,1,6),(17,11,3),(17,77,10),(7,32,5),(1,31,10)):
        custom = 0x10000+raw if raw >= 16 else 0
        write(g,g.eq+1236,"B",0 if custom else raw)
        write(g,a+9478,"H2xH",16,0x8000+motion)
        g.put(a+10100,150)
        tick(g)
        dodge(g)
        assert g.get(a+10100) == 150+gain, (raw,motion,g.get(a+10100))
    print("17 GU weapon categories, 12 Frontier motions, timers, waivers and ranged exclusion passed")


def motion(g,a,gain=5):
    manager,body = g.collision,g.alloc(184)
    g.put(a + 12896, 0)
    write(g, manager + 28, "B3x7f", 2, 10, 0, 0, 0, 0, 30, 0)
    g.put(manager + 8224, body)
    write(g, body + 5, "BxBB", 1, 7, 1)
    write(g, body + 16, "B", 1)
    write(g, body + 52, "H2xHB", 77, 20, 1)
    write(g, body + 96, "f", 40)
    resource, vt, fn, group, rows = (g.alloc(n) for n in (8, 80, 4, 16, 4))
    g.put(body + 132, resource)
    g.put(resource, vt)
    g.put(vt + 68, fn)
    g.stub(fn, lambda *_: group)
    g.put(group + 4, 1)
    g.put(group + 8, rows)
    g.put(rows, 1)
    g.put(manager + 10288, 1)
    # Empty roll, overlapping guard, then a real two-sample dodge of serial 77.
    for x,guard,amount in [(200,False,0),(0,True,0),(0,False,50000)]:
        write(g,manager+8240,"B3x7f",1,10,x,0,0,0,0,0)
        for frames in (4.,2.,0.):
            write(g,a+11072,"f",frames)
            tick(g)
            if guard and frames==4.:
                g.run(g.symbols["skills_guarded"],a,0,0)
            assert g.get(a+10100)==(150+gain if not frames and amount else 150)

    g.put(manager+8224,0)


if __name__=="__main__":
    sdk=Path(sys.argv[1])
    verify(start(sdk))
    counter(start(sdk,reverse=True))
    counter(start(sdk),transfer=True)
    overlap(sdk)
    matrix(sdk)
    unavailable(sdk)
    visuals(sdk)
