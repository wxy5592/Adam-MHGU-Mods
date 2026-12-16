"""E506. GU 1.4 hand rows, successful blocks, costs and two clients."""
import os
import struct
import sys
import zlib
from pathlib import Path
from unicorn import arm_const as arm

sys.path.insert(0, str(Path(__file__).parent))
from verify_hiden import api, start
from verify_style import api_for, load_registered_style
from lion import tick, write
import garou
import menu
import peer_fx

ROOT = Path(__file__).resolve().parents[2] / 'switch-axe-extreme'


def setup(sdk, reverse=False):
    g = garou.setup(start(sdk, reverse=reverse))
    menu.set_lion(g, False)
    write(g, g.eq + 1236, 'B', 8)
    write(g, g.lion_remote_eq + 1236, 'B', 8)
    write(g, g.actor + 10057, 'B', 1)
    write(g, g.actor + 9478, 'H2xH', 16, 0)
    g.fx = []
    return g


def load_controller(g):
    load_registered_style(g, ROOT / 'switch_axe_extreme.nro', base=0xA400000)
    g.play = g.get(api_for(g, b"adam::AxeHidenFxV1", b"AXF1"))
    g.stub(g.play, lambda who, cue, *_: g.fx.append((who, cue)))


def particles(g):
    from unittest.mock import patch
    import reflect_fx
    nx=ROOT/'dist/switch-axe-extreme/romfs/nativeNX'
    assets=ROOT/'target/assets/effects'
    routes=dict(zip(struct.iter_unpack('<HH',(assets/'selectors.bin').read_bytes()),
                    struct.iter_unpack('<HH',(assets/'routes.bin').read_bytes())))
    count=len(list((nx/'effect/frontier_sa').glob('*.efl')))
    with patch.object(reflect_fx,'NX',nx):
        pel=reflect_fx.load_pel(g,'frontier_sa',count)
    units=[]
    scene,manager=reflect_fx.scene_queue(g,units,lambda *_:pel)
    g.put(0x188A0D4,manager)
    g.put(0x2126F48,g.alloc(16))
    g.cpu.hook_del(g.traps.pop(g.play))
    a=g.actor
    g.put(a+1172,g.alloc(20*160))
    g.put(a+1176,g.alloc(256))
    g.cpu.mem_write(g.get(a+1176),bytes(range(20))+b'\xff'*236)
    g.run(g.play,a,0)
    assert not units
    g.put(pel+80,1)
    for selector,joint,layers in ((14,2,11),(15,12,12)):
        start,n=routes[4014,selector]
        assert n==layers
        units.clear()
        g.run(g.play,a,selector)
        assert [g.get(u+68) for u in units]==list(range(start,start+n)),len(units)
        assert all(g.half(u+194)==joint for u in units),[g.half(u+194) for u in units]
    print('4014 actual PEL/EFL, preload, AXF1 joint 2/12 submissions 11/12 passed')


def native(g):
    a = g.actor
    change = api(g)[1]
    assert change(8, 3)
    def cost(delta, expected, actor=a):
        g.put(actor + 13100, 50)
        g.cpu.reg_write(arm.UC_ARM_REG_R4, actor)
        g.cpu.reg_write(arm.UC_ARM_REG_R1, 0x11A7968)
        g.cpu.reg_write(arm.UC_ARM_REG_S0, struct.unpack('<I',struct.pack('<f',delta))[0])
        g.run(0x11A16B0, actor, 0x11A7968, until=0x11A16B4)
        assert g.get(actor + 13100) == 50 + expected, (delta, g.get(actor + 13100))
    cost(-4, -4)
    assert change(8, 4)
    for delta, expected in [(-4,-3),(-11,-8),(-3,-2),(-20,-16),(5,5)]:
        cost(delta, expected)
    cost(-4,-4,g.remote)
    write(g,a+9482,'H',0x8059)
    cost(-4,-4)
    write(g,a+9482,'H',0)
    amt = g.symbols['skills_stamina_amount']
    for caller, expected in [(0x11a6684,-50.), (0x11a6698,-50.), (0x2a5e24,-100.)]:
        got = g.run(amt, a, 1, 0xc2c80000, caller)
        assert struct.unpack('<f',struct.pack('<I', got))[0] == expected
    print('GU w08 actual vtable spend, gain, remote/Extreme exclusion and both swing returns passed')


def hits(g):
    a, c = g.actor, g.actor + 12320
    arc = (Path(os.environ['MHGU_ROMFS'])/'nativeNX/arc/player/quest/w08.arc').read_bytes()
    n = struct.unpack_from('<H',arc,6)[0]
    hdp = next(zlib.decompress(arc[x:x+p]) for name,k,p,_,x in
               struct.iter_unpack('<64s4I',arc[12:12+80*n])
               if k == 0x4E2EF008 and name.rstrip(b'\0').endswith(b'pl_we08_hitdata'))
    obj, rows = g.alloc(112), g.alloc(len(hdp))
    g.cpu.mem_write(rows, hdp)
    g.put(a+12696,obj)
    g.put(obj+104,rows+16)
    g.stub(g.trampolines[0x2B76CC],lambda *_: 17)
    def accept(_, contact, target, p):
        g.put(contact+176, target)
        write(g, contact+180, "B", 1)
        return 42
    g.stub(g.trampolines[0x176AD0],accept)
    def hit(row, valid=True):
        g.cpu.mem_write(c,bytes(184))
        g.put(c+12,a)
        g.put(c+48,0x20)
        write(g,c+52,'H2xHB',17,30,1)
        write(g,c+109,'B',1)
        assert g.run(0x2B76CC,a,c,rows+16+56*row,7) == 17
        if not valid:
            write(g,c+52,'H',18)
        assert g.run(0x176AD0,g.collision,c,g.enemy,0,0,0,0,0) == 42
    return hit


def attack(g,raw=239):
    write(g,g.eq+830,'h',raw)
    g.run(0xE3FF8,g.eq+4,g.actor)
    return g.half(g.eq+830)


def verify(sdk):
    g = setup(sdk)
    a = g.actor
    native(g)
    hit = hits(g)
    _, change, rank = api(g)
    tick(g)
    g.put(a+13100,50)
    hit(1)
    assert g.get(a+13100)==51
    assert attack(g)==286,attack(g)
    write(g,a+10057,'B',0)
    tick(g)
    write(g,a+10057,'B',1)
    g.put(a+13096,1)
    hit(9)
    assert attack(g)==286
    # Both native draw handlers also call 2A264C. Reject them even
    # if the drawn flag already rose before the real mode transition.
    for slot,mode,row in [(14,0,1),(40,1,9)]:
        write(g,a+9482,'H',slot)
        g.put(a+13096,mode)
        tick(g)
        hit(row)
        assert attack(g)==286
    g.put(a+13100,51)
    write(g,a+9482,'H',17)
    g.put(a+13096,0)
    hit(1,False)
    assert attack(g)==286 and g.get(a+13100)==51
    hit(1)
    assert attack(g)==300,attack(g)
    assert attack(g,60)==74,attack(g,60)
    assert g.get(a+13100)==52
    for _ in range(24): tick(g,120)
    tick(g,119)
    assert attack(g)==300
    tick(g,1)
    assert attack(g)==286
    print('GU hand HDP, stale serial, draw, absent FX provider, 1499.5/1500 ticks and two floors passed')
    assert change(8,4) and rank(8)==4
    load_controller(g)
    tick(g)
    g.fx.clear()
    take = peer_fx.capture(g)
    for state,monster in [(89,65535),(88,1),(89,1),(91,1)]:
        write(g,a+9482,'H',0x8000+state)
        write(g,a+12826,'H',monster)
        g.run(g.symbols['skills_guarded'],a,0,0)
        assert attack(g)==(300 if state in (89,91) and monster==1 else 286),attack(g)
    assert g.fx==[(a,14)]*2, g.fx
    tick(g)
    assert g.fx[-1]==(a,15)
    tick(g,25)
    assert len(g.fx)==3
    tick(g,1)
    assert len(g.fx)==4
    dest=setup(sdk,True)
    load_controller(dest)
    ptr=dest.alloc(24)
    for msg in (take(1),take(0)):
        for _ in range(2):
            dest.cpu.mem_write(ptr,msg)
            dest.run(0x203C68,0,ptr,1)
    assert dest.fx==[(dest.remote,14),(dest.remote,15)],dest.fx
    assert attack(dest)==239 and api(dest)[2](8)==0
    assert change(8,0)
    assert attack(g)==239
    assert change(8,4)
    assert attack(g)==286
    particles(g)
    print('E506 guard monster filter, refresh, 13-tick FX pulse, F51D duplicate suppression and reset passed')


if __name__ == '__main__':
    verify(Path(sys.argv[1]))
