"""Exercise registered action transitions with verify_j's fixture.
Supply stick direction, stamina debit, terrain and skill responses.
"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from verify_j import Controller,PASS
from unicorn import arm_const as arm
from verify_fire import float32

def run(sdk):
    t=Controller(sdk)
    a,g=t.actor,t.g
    def replace(pc,fn):
        if pc in g.traps:g.cpu.hook_del(g.traps.pop(pc))
        g.stub(pc,fn)
    charges=[]
    replace(0x2A5EBC,lambda *_:charges.append(float32(g.cpu.reg_read(arm.UC_ARM_REG_S0))))
    replace(0x27e608,lambda *_: int(g.half(t.input+34)>=48))
    replace(0x27f678,lambda *_:0x3100)
    replace(0x27f5d0,lambda *_:0x3100-g.half(t.input+32))
    replace(0x2a98ac,lambda *_:0)
    replace(0x2f1900,lambda *_:0)
    def idle():
        g.exit_controller(t.update,a)
        t.select()
        t.action(1,0)
        t.put(a+5,'B',1)
        g.put(a+9488,0)
        t.put(a+1206,'B',0)
        charges.clear()
    def sprint():
        idle()
        for angle in (0,1,0,1):
            t.tick(angle=angle)
        t.state(66)
    for angle,slot in [(0xC000,42),(0x4000,43)]:
        charges.clear()
        t.open()
        t.tick(24,0,angle,8)
        t.state(slot)
        t.tick(22,0,angle,8)
        t.state(slot)
        t.tick(30)
        t.state(slot+32)
        t.tick(30,0,angle,8)
        t.state(slot+32)
        assert t.counters()==(2,8) and charges==[-150.,-150.]
    idle()
    t.tick(0,1<<23)
    t.state(9)
    t.tick(28,1<<23)
    t.state(17)
    t.tick(52,1<<23)
    t.state(18)
    t.tick(55,1<<23)
    t.state(18)
    t.empty()
    for key,want in [(32,44),(1<<23,47)]:
        sprint()
        t.tick(30,key,1)
        t.state(want)
        if want==44:
            assert t.counters()==(4,9) and not charges
            t.tick(120,32,1)
            t.state(66)
            assert t.counters()==(4,9)
        else:
            assert t.counters()==(3,9) and charges==[-150.]
            assert g.half(a+1204)==1445
            t.tick(120)
            assert g.half(a+1204)==1446
            t.tick(120)
            assert g.half(a+1204)==1449
            t.tick(14,0,1)
            t.state(66)
    replace(0x2864C4,lambda actor,skill,*_:int(skill==166))
    sprint()
    t.tick(30,1<<23,1)
    t.state(48)
    t.tick(120)
    for i in range(3):
        assert g.half(a+1204)==1446
        t.tick(119)
        t.tick(22)
    assert g.half(a+1204)==1449
    print('PASS two steps only, three bashes, double flick, dash reload and both slide lengths')

if __name__=="__main__":
    run(Path(sys.argv[1]))
