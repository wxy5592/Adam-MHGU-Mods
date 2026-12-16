"""38. Vita sockets and GU's post-split quest money. No save files."""
from pathlib import Path
import struct
import sys
from unicorn import arm_const as arm


def frontier(elf):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "great-sword-extreme/tests"))
    from verify_assets import Machine, MEM
    m = Machine(elf, thumb=True)
    actor, sp, data = 0x83A28E70, MEM + 0x20000, MEM + 0x30000
    m.put(0x82C3B320, MEM + 0x10000)
    m.put(0x82C3B324, 0)
    m.trap(0x816D5C58, lambda *_: 3)
    m.trap(0x81902A2C, lambda *_: 0)
    m.trap(0x8239DF90, lambda a,b,*_:a//b)
    m.trap(0x8239DFBE, lambda a,b,*_:a%b)
    for param in (-1,0,1,2,3,4,5,6):
        for kind in (33,38):
            m.c.mem_write(actor+2336,struct.pack("<8h",kind,0,0,param,0,0,0,0)+bytes(32))
            m.c.mem_write(data,bytes(0x2000))
            m.put(sp+0x498,data+0x1d00)
            m.put(sp+0x49c,0)
            for r,n in ((0,actor),(1,38),(2,sp),(10,data+0x1c00)):
                m.c.reg_write(arm.UC_ARM_REG_R0+r,n)
            m.c.reg_write(arm.UC_ARM_REG_SP,sp)
            m.c.emu_start(0x818a62eb,0x818a63de,count=10000)
            assert m.c.reg_read(arm.UC_ARM_REG_PC)==0x818a63de
            for off,base in ((0x1cc0,100),(0x1db0,110)):
                valid,_,num,den,k,p=struct.unpack("<4I2H",m.c.mem_read(data+off,20))
                assert valid==(kind==38 and param>0)
                if valid:
                    assert k==38 and p==param and num*100==den*(base+p) and den>0
    print("Vita 38: signed socket and both rational multipliers passed")


def check(g, actor, eq, frame, toggle, write):
    result,wallet,quest = g.alloc(160),g.alloc(2048),g.alloc(6000)
    mgr=g.get(0x1885B58)
    old=g.get(0x1897F78)
    old_weapon=g.cpu.mem_read(mgr+124+1236,1)[0]
    stubs=[]
    try:
        for pc,fn in ((0x26FE10,lambda *_:food),(0x26FE3C,lambda *_:0),(0x3F8344,lambda *_:0)):
            assert pc not in g.traps
            g.stub(pc,fn)
            stubs.append(pc)
        g.put(0x1897F78,wallet)
        write(quest+5736,"B",2)
        for p in range(46):
            for j in range(6):
                toggle(115+6+j,(p>>j)&1)
            for weapon,food,balance in ((1,0,0),(1,1,100),(7,0,0),(1,0,9999990)):
                write(mgr+124+1236,"B",weapon)
                write(result+88,"5I",300,10000,6000,4000,79)
                write(result+116,"IfI",2,1.0,51)
                g.put(wallet+36,balance)
                g.cpu.reg_write(arm.UC_ARM_REG_R4,result)
                g.run(0x38AAA8,quest,until=0x38AC58)
                actual=p if weapon==1 else 0
                # Preserve GU VFP single precision at both steps including a
                # possible one-zenny truncation (e.g. 1.04f * 1.5f).
                def f32(x):
                    return struct.unpack("<f",struct.pack("<f",x))[0]
                mult=f32(f32((100+actual)/100)*(1.5 if food else 1))
                expected=int(f32(51+f32(79+f32(600+f32(mult*10000)))))
                assert g.get(result+108)==expected,(p,weapon,food,g.get(result+108),expected)
                assert g.get(result+112)==g.get(wallet+36)==min(9999999,balance+expected)
                assert [g.get(result+i) for i in (92,96,100,128)]==[5000,3000,2000,2000]
        for j in range(6):
            toggle(115+6+j,0)
    finally:
        for pc in stubs:
            g.cpu.hook_del(g.traps.pop(pc))
        g.put(0x1897F78,old)
        write(mgr+124+1236,"B",old_weapon)
    print("07 reward: GU party division, food, separate fees, wallet cap and weapon isolation passed")


if __name__=="__main__":
    frontier(Path(sys.argv[1]))
