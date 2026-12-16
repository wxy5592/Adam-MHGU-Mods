"""Ordinary-sigil scope. Confirm dispatch rows and max-only speed arbitration."""
from pathlib import Path
import itertools
import struct
import sys
from unicorn import arm_const as arm
sys.path.insert(0,str(Path(__file__).resolve().parent))
from azure_source import Machine, MEM, load_dat


def f32(x):
    return struct.unpack("<I",struct.pack("<f",x))[0]


def direct_checks(elf):
    # Thumb BL to the four generic socket helpers. This does not rule out
    # inlined scans or confirm recipes, so do not classify unused keys as
    # working sigils solely because they exist in the client text table.
    import capstone
    import re
    image=elf.read_bytes()
    ph,=struct.unpack_from("<I",image,28)
    stride,count=struct.unpack_from("<HH",image,42)
    for i in range(count):
        kind,start,base,_,size=struct.unpack_from("<5I",image,ph+i*stride)
        if kind==1 and base<=0x816d6482<base+size:
            break
    else:
        raise ValueError("Missing Vita program")
    code=image[start:start+size]
    thumb=capstone.Cs(capstone.CS_ARCH_ARM,capstone.CS_MODE_THUMB)
    thumb.skipdata=True
    calls,unknown,keys=set(),set(),set()
    registers={0x816d6482:"r1",0x816d6592:"r2",0x816d6a40:"r1",0x816d6dc4:"r1"}
    for m in re.finditer(rb"(?=[\xf0-\xf7].[\xd0-\xdf\xf0-\xff])",code,re.S):
        off=m.start()-1
        if off<20 or off&1:
            continue
        a,b=struct.unpack_from("<2H",code,off)
        pc=base+off
        s=(a>>10)&1
        target=pc+4-(s<<24)+((1^((b>>13)&1)^s)<<23)+((1^((b>>11)&1)^s)<<22)+((a&1023)<<12)+((b&2047)<<1)
        reg=registers.get(target)
        if not reg:
            continue
        calls.add(pc)
        for ins in reversed(list(thumb.disasm(code[off-20:off],pc-20))):
            if ins.op_str.startswith(reg+",") and ins.mnemonic.startswith(("mov","add","ldr")):
                if ins.mnemonic in ("movs","mov.w","movw","mov") and ins.op_str.startswith(reg+", #"):
                    keys.add(int(ins.op_str[5:],0))
                else:
                    unknown.add(pc)
                break
        else:
            unknown.add(pc)
    assert len(calls)==192
    # Forwarding 816D6DC4, the 61-row dispatch and five +99 weapon IDs.
    assert unknown=={0x816d6dde,0x816d8328,0x816d72c6,0x816d79e8,0x81791546,0x817a3398,0x8192e622}
    assert not keys.intersection({16,64,65,66,68,69,70,72,85,86,88,89,91,93})
    print("Vita: 192 direct socket calls, including seven indirect keys, checked")


def check(elf, dat):
    direct_checks(elf)
    d=load_dat(dat)
    m=Machine(elf,True)
    # 816D82B4 stops after 0x3D entries. These are the categories with
    # live motion-value rows, not all possible effects in the game.
    rows=list(struct.iter_unpack("<4H",m.c.mem_read(0x82585A86,61*8)))
    assert {k for i,k,v,flags in rows}=={55,56,57,58,59,60,61,62,67,82,87,90,92}
    assert {k for i,k,v,flags in rows if 85<=k<=93}=={87,90,92}
    assert not any(k in (85,86,88,89,91,93) for _,k,_,_ in rows)
    print("Vita 61 rows: only draw families 87,90,92 have dispatch entries")
    actor,state,params,ptr,buff=[MEM+0x10000*i for i in range(1,6)]
    m.put(0x82bb48c0,state)
    m.put(state+0xa88,params)
    off,=struct.unpack_from("<I",d,0xa8c)
    m.c.mem_write(params,d[off:off+36])
    assert m.c.mem_read(params+32,4)==struct.pack("<f",.2)
    m.put(state+0x9ac,ptr)
    m.put(ptr,buff)
    m.trap(0x816d6dc4,lambda _,key,*__:int(on and key==96))
    m.trap(0x81814d5c,lambda *_:int(status>0))
    m.trap(0x8114690c,lambda _,k,*__:int(skill>0 and k==523))
    m.trap(0x8114a6f6,lambda *_:m.c.reg_write(arm.UC_ARM_REG_S0,f32(skill)))
    m.trap(0x8122a4ec,lambda *_:m.c.reg_write(arm.UC_ARM_REG_S0,f32(other)))
    m.trap(0x8182c996,lambda *_:4 if special else 0)
    m.trap(0x81227758,lambda *_:m.c.reg_write(arm.UC_ARM_REG_S0,f32(special)))
    for on,status,skill,other,special in itertools.product((0,1),*(4*[(0,.1,.3)])):
        m.put(buff,f32(status))
        m.call(0x817cc7f2,actor)
        assert m.c.reg_read(arm.UC_ARM_REG_S0)==f32(max(.2*on,status,skill,other,special))
    print("Vita 96: 162 speed combinations select the strongest of five bonuses")


if __name__=="__main__":
    check(*map(Path,sys.argv[1:]))
