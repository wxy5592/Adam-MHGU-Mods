"""Retail 816FA248 updates the working slash hitzone before its division by 100."""
import struct
import sys
from pathlib import Path
from unicorn import arm_const as arm

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT.parent/"great-sword-extreme/tests"),str(ROOT.parents[1]/"tools")]


def source(elf,dat):
    from verify_assets import Machine, MEM
    from mhfz_dat import load_dat
    d=load_dat(dat)
    def ptr(n):
        return struct.unpack_from("<I",d,n)[0]
    params=ptr(ptr(0xb90)+20)
    assert struct.unpack_from("<h",d,params+92)==(2,)
    m=Machine(elf,True)
    c=m.c
    actor,enemy,attack,fp,bank,base,table,days=(MEM + i*0x2000 for i in range(1,9))
    m.put(0x82bb48c0,bank)
    m.put(bank+0xb8c,base)
    m.put(base+20,table)
    c.mem_write(table,d[params:params+166])
    m.trap(0x81869e3a,lambda *_:days)
    c.mem_write(days,bytes(c.mem_read(0x825916bc,14*4)))
    m.put(fp+0x13c,enemy)
    for weapon,day,species,part,flag,expect in (
            (13,14,1,7,2,52),(13,14,11,7,3,52),(13,14,1,6,2,50),
            (13,14,1,7,1,50),(13,14,2,7,2,50),(13,0,1,7,2,50),(0,14,1,7,2,50)):
        m.put(days+13*4,day)
        for at,v in ((actor+3,weapon),(enemy+3,species),(attack+119,flag)):
            c.mem_write(at,bytes([v]))
        c.mem_write(fp+0x5c,struct.pack("<4h",9,50,40,20))
        for reg,value in ((5,enemy),(6,part),(9,actor),(10,attack),(11,fp)):
            c.reg_write(arm.UC_ARM_REG_R0+reg,value)
        c.reg_write(arm.UC_ARM_REG_SP,MEM+0x3ff000)
        c.emu_start(0x816fa249,0x816fa290,count=1000)
        assert c.reg_read(arm.UC_ARM_REG_PC)==0x816fa290
        got=struct.unpack("<4h",c.mem_read(fp+0x5c,8))
        assert got==(9,expect,40,20),(got,expect)
        c.emu_start(0x816fcc15,0x816fcc48,count=24)
        value=struct.unpack("<f",struct.pack("<I",c.reg_read(arm.UC_ARM_REG_S0)))[0]
        assert abs(value-expect/100)<1e-6
    print("Vita: marked tail +2 slash hitzone, part, weapon, day, impact and no-tail controls passed")


if __name__=="__main__":
    source(Path(sys.argv[1]),Path(sys.argv[2]))

def gu(g,actor,hit,monster,status,part,collision,shapes):
    row=g.alloc(16)
    breaks=g.get(g.get(monster+30188)+104)
    saved=[(a,bytes(g.cpu.mem_read(a,n))) for a,n in
           ((breaks,10),(part+8,1),(status+957,1),(hit+132,4))]
    g.cpu.mem_write(row,bytes([50,40]))
    try:
        for day,kind,stage,index,shape,expected in (
            (True,1,0,0,1,52),(False,1,0,0,1,50),(True,2,0,0,1,50),
            (True,1,1,0,1,50),(True,1,0,1,1,50),(True,1,0,0,2,50),
            (True,1,0,0,1,52)):
            g.toggle_day(day)
            g.cpu.mem_write(breaks,struct.pack("<2H2B",1000,1,kind,0))
            g.cpu.mem_write(status+957,bytes([stage]))
            g.cpu.mem_write(part+8,bytes([index]))
            g.put(hit+132,shapes[rf"player\hit\frontier_ms\melee_{shape}"])
            # This fixture enters GU below the main dispatch. Feed the real
            # AWPH subscriber an isolated PhysicalInput, then check GU's scale.
            source = row
            if 0x16DC78 in g.hooks:
                assert 0x1781E4 not in g.hooks
                ctx, inputs, source = g.alloc(40), g.alloc(16), g.alloc(16)
                g.cpu.mem_write(ctx, struct.pack("<3I2H6I", actor, hit, monster, g.half(hit+52),
                                                 0, collision, part, 0, 0, 0, 0))
                g.cpu.mem_write(inputs, struct.pack("<IIff", 50, 40, 100., 0.))
                g.run(g.weapon_physical, ctx, inputs)
                assert struct.unpack("<IIff", g.cpu.mem_read(inputs,16)) == (expected,40,100.,0.)
                g.cpu.mem_write(source, bytes([g.get(inputs),g.get(inputs+4)]))
            for reg,val in ((4,hit),(5,actor),(6,source),(8,part),(9,collision),(11,monster)):
                g.cpu.reg_write(arm.UC_ARM_REG_R0+reg,val)
            g.cpu.reg_write(arm.UC_ARM_REG_S0,0x42c80000)
            g.cpu.reg_write(arm.UC_ARM_REG_S1,0)
            g.run(0x1781e4,collision,monster,source,g.alloc(4),until=0x1781f8)
            scale=struct.unpack("<f",struct.pack("<I",g.cpu.reg_read(arm.UC_ARM_REG_S0)))[0]
            assert abs(scale-expected/100)<1e-6,(scale,day,kind,stage,index,shape)
            assert g.cpu.mem_read(row,2)==bytes([50,40])
        print("GU magnet day: 1781E4 through 16DC6C, +2 slash only, DTT stages and unchanged source passed")
    finally:
        for at,data in saved:
            g.cpu.mem_write(at,data)
        g.toggle_day(False)
