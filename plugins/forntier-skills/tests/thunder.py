"""T201 / E494, packaged ARM NRO. Do not write game files."""
import struct
from unicorn import UC_HOOK_CODE, arm_const as arm
from verify_skills import start, THUNDER as sites
import menu, garou, kenshin, futai, udeki, peer_fx
from lion import tick, write



def state(g):
    return struct.unpack("<II", g.cpu.mem_read(g.thunder, 8))


def watch(g):
    addr = g.symbols["thunder_tick"]
    def record(cpu, *_):
        g.thunder = cpu.reg_read(arm.UC_ARM_REG_R0)
    g.cpu.hook_add(UC_HOOK_CODE, record, begin=addr, end=addr)
    g.arcs = []
    if "thunder_emit" in g.symbols:
        g.stub(g.symbols["thunder_emit"], lambda a, v, r, _: g.arcs.append((a,v,r)))
    menu.set_thunder(g)
    tick(g)
    assert state(g) == (0,0)


def dodge(g, count=1):
    for _ in range(count):
        g.run(g.symbols["skills_dodged"],g.actor)


def activate(g):
    dodge(g, 5)
    tick(g)
    assert state(g) == (250000,2400), state(g)


def verify(g):
    garou.setup(g)
    a = g.actor
    watch(g)
    g.put(g.eq+396,g.skills)
    assert g.run(0x2864C4,a,166) == 0
    write(g,a+64,"3f",3.,4.,0.)
    tick(g)
    assert state(g) == (5,0),state(g)
    write(g,a+4180,"B",8)
    write(g,a+64,"3f",100.,4.,0.)
    tick(g)
    assert state(g)==(5,0)
    write(g,a+4180,"B",7)
    tick(g)
    write(g,a+12826,"H",65535)
    dodge(g)
    assert state(g)==(5,0)
    write(g,a+12826,"H",17)
    dodge(g)
    assert state(g)==(50005,0)
    write(g,a+9478,"H2xH",64,1)
    tick(g)
    assert state(g)==(50005,0)
    write(g,a+9482,"H",6)
    tick(g)
    assert state(g)==(0,0)
    write(g,a+9478,"H2xH",2,1)
    tick(g)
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
            assert state(g)==(0 if frames else amount,0),state(g)
    g.put(manager+8224,0)
    write(g,a+9478,"H2xH",64,7)
    tick(g)
    write(g,a+9478,"H2xH",2,1)
    tick(g)
    h = g.alloc(184)
    def accept(_,contact,target,p):
        g.put(contact+176,target)
        write(g,contact+180,"B",1)
        return 42
    g.stub(g.trampolines[0x176AD0],accept)
    g.put(h+48,0x20)
    write(g,h+109,"B",1)
    def hit(power,actor=a,kind=1):
        g.put(h+12,actor)
        write(g,h+56,"hB",power,kind)
        assert g.run(0x176AD0,g.collision,h,g.enemy,0,0,0,0,0)==42
    hit(100,g.remote)
    hit(100,kind=66)
    hit(0)
    assert state(g)==(0,0)
    for weapon,k in [(0,75),(4,6),(6,5),(10,12),(11,90),(13,90),(14,75),(16,125),(17,100),(18,125)]:
        write(g,g.eq+1236,"B",weapon)
        tick(g)
        hit(100)
        dodge(g)
        assert state(g)==(100*k+(62500 if weapon in (4,6) else 50000),0),(weapon,state(g))
    write(g,g.eq+1236,"B",0)
    tick(g)
    dodge(g,4)
    hit(666)
    tick(g)
    assert state(g)==(249950,0)
    hit(1)
    tick(g,1)
    assert state(g)==(250000,0)
    tick(g,1)
    assert state(g)==(250000,2400)
    assert g.run(0x2864C4,a,166)==1
    assert udeki.rate(g,(2,1))==1.265 and udeki.rate(g,(1,1))==1.333
    write(g,a+9478,"H2xH",64,7)
    dodge(g)
    hit(900)
    tick(g,8)
    assert state(g)==(250000,2396)
    if "thunder_emit" in g.symbols:
        assert g.arcs==[(a,1,1),(a,1,0)], g.arcs
    for _ in range(39):
        tick(g,120)
    tick(g,110)
    assert state(g)==(250000,1)
    tick(g)
    assert state(g)==(0,0)
    assert g.run(0x2864C4,a,166)==0 and udeki.rate(g,(2,1))==1.
    write(g,g.eq+1236,"B",4)
    tick(g)
    dodge(g,4)
    tick(g)
    assert state(g)==(250000,2400)
    menu.set_udeki(g)
    assert udeki.rate(g,(2,1))==1.265
    menu.set_thunder(g,False)
    assert udeki.rate(g,(2,1))==1.265 and g.run(0x2864C4,a,166)==0
    menu.set_thunder(g)
    tick(g)
    assert state(g)==(0,0)
    activate(g)
    write(g,a+5078,"h",0)
    tick(g)
    write(g,a+5078,"h",100)
    tick(g)
    assert state(g)==(0,0)
    print("E494 movement, weapon rows, Adept, launch, 2400 ticks, shared children, toggle and faint passed")


def matrix(sdk,paired,recomp):
    for site in (0x29BF34,0x2864C4,0x1786A4,0x203C68):
        partial=start(sdk,missing=site)
        assert any("E494 disabled" in msg for _,msg in partial.logs), partial.logs
    def before(g,h,z):
        watch(g)
        activate(g)
    case=(False,0,0,0,(28,5))
    kenshin.settlement(start(sdk),case=case,physical=55)
    kenshin.settlement(start(sdk),case=case,before=before)
    if recomp:
        kenshin.settlement(start(sdk,paired=paired),recomp.read_bytes(),case=case,before=before)
    # Combined +10 must match an unmodified input of 60, without a second settlement.
    def combined(g,h,z):
        futai.strike(0)(g,h,z)
        before(g,h,z)
    kenshin.settlement(start(sdk),case=(False,0,0,0,(31,6)),before=combined)
    def shot(g,h,z):
        futai.strike(10,13)(g,h,z)
        g.put(g.eq+396,0)
        menu.set_futai(g,False)
        g.put(g.eq+396,g.skills)
        write(g,g.eq+800,"h",200)
        before(g,h,z)
    kenshin.settlement(start(sdk),case=(False,10,0,0,(55,)),before=shot)
    import immunity
    g=garou.setup(start(sdk))
    immunity.setup(g)
    watch(g)
    activate(g)
    for index,(src,dest) in enumerate(immunity.CASES[:7]):
        immunity.hit(g,src)
        assert bool(g.get(g.actor+dest)) == (index>=5), (index,src,dest)
    menu.set_immunity(g)
    menu.set_thunder(g,False)
    immunity.hit(g)
    assert not g.half(g.actor+10380)
    menu.set_immunity(g,False)
    immunity.hit(g)
    assert g.half(g.actor+10380)
    import thunder_travel
    from verify_skills import TRAVEL
    for failure in (dict(missing=TRAVEL), dict(rejected=TRAVEL)):
        g = garou.setup(start(sdk, **failure))
        watch(g)
        activate(g)
        assert TRAVEL not in g.hooks and udeki.rate(g, (2, 1)) == 1.265
    for host, reverse in [(None, False)] + ([(paired, False), (paired, True)] if paired else []):
        g = garou.setup(start(sdk, paired=host, reverse=reverse))
        watch(g)
        thunder_travel.verify(g, host)
    if sdk and "thunder_emit" in g.symbols:
        src, dest = garou.setup(start(sdk)),garou.setup(start(sdk,reverse=True))
        watch(src)
        take,deliver = peer_fx.capture(src),peer_fx.observer(dest)
        activate(src)
        tick(src)
        packet=take(0)
        assert int.from_bytes(packet[20:],"little") & 0xffff8000 == 0xa65a0000
        rows=deliver(packet,"thunder")
        assert [r[0] for r in rows]==list(range(17)),rows
        assert all(r[1]==2 for r in rows)
        deliver.units.clear()
        tick(dest,8)
        assert [dest.get(u+68) for u in deliver.units]==[17,18,19,20,19,20]
        menu.set_thunder(src,False)
        tick(src,4)
        deliver(take(0))
        tick(dest,16)
        assert not deliver.units
    print("E494 settlement, paired load orders, duplicate packets, peer FX and stop passed")
