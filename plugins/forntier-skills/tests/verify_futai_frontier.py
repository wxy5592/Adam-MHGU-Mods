"""T206: verify PC tables and execute the Vita inline hit/affinity paths in memory."""
from pathlib import Path
import struct
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from frontier_resistance import setup
from verify_garou_frontier import Vita, OWNER, ENV, HIT, flash, arm


def verify(path, dat):
    vm, data, put, run, _ = setup(path, dat)
    assert struct.unpack_from("<17h", data, 0xC7D7DC) == (
         206,-25,0,-15,0,-10,0,10,501,20,501,30,501,40,501,40,501)
    for pc, expected in [(0x8102B1AE, (180,33)), (0x8102B21A, (475,423,232,439,486,407,449,431,285))]:
        put(0x101000+501*4,335)
        put(0x101000+501*4+2140,18)
        n = run(pc,0x101000,501,0x105000,16)
        assert struct.unpack(f"<{n}H",vm.mem_read(0x105000,2*n)) == expected
    rows = [struct.unpack_from("<7I",data,0xc7a760+i*28) for i in range(335,353)]
    assert all(r[0]==501 for r in rows)
    params = {r[2]:r[3:5] for r in rows if r[1]==5}
    assert params == {22:(100,0),32:(25,0),31:(100,0),40:(0,5),45:(0,0),41:(0,0),46:(0,0)}
    elf = path.read_bytes()
    v = Vita(elf)
    # Replace the equipped set, type-5 queries and unrelated song/buff helpers.
    v.put(0x82C3B320,"I",ENV)
    v.put(ENV+9215,"B",1)
    v.replace(0x816C7DBA,lambda h,k,*_: int(k in params))
    v.replace(0x816C81CE,lambda h,k,*_: params[k][0])
    v.replace(0x816C801C,lambda ix,h,k,_: params[k][ix])
    v.replace(0x81838E38,lambda h,k,*_: int(garou and k==252))
    v.replace(0x8114690C,lambda h,k,*_: int(k==501))
    for pc in (0x8114973c,0x81279698,0x81279B52,0x81818BF8,0x8122A29A):
        v.replace(pc)
    for garou, expected in [(False,1.5),(True,1.6)]:
        v.run(0x8166D92E,OWNER)
        assert v.vm.reg_read(arm.UC_ARM_REG_S0) == struct.unpack("<I",struct.pack("<f",expected))[0]
        assert v.run(0x8166D9A2,OWNER) == 1
    assert v.run(0x818DA844,OWNER) == v.run(0x818DAB5E,OWNER) == 100
    flash(elf,True)
    v.put(0x82BB48C0,"I",0x118000)
    v.put(0x118000+1836,"I",0x119000)
    v.put(0x118000+16,"I",0x11c000)
    v.put(0x11c000+658,"H",170)
    assert struct.unpack_from("<I",data,1836)==(0xe73780,)
    v.vm.mem_write(0x119000,data[0xe73780:0xe73780+170*32])
    v.put(HIT+119,"B",3)
    v.put(HIT+172,"I",OWNER)
    for w, bonus in enumerate([15,5,15,15,15,10,10,15,15,10,5,5,15,15]):
        v.put(OWNER+3,"B",w)
        v.put(HIT+348,"I",0)
        v.put(0x120000,"10h",0,0,23,50,0,10,15,20,25,0)
        v.run(0x816f8350,OWNER,0,HIT,0x120000)
        assert v.get(0x120000,"10h") == (0,5,28,55,*[x+bonus for x in (0,10,15,20,25)],0)
        assert v.get(HIT+348)==(0,)
    assert [i for i in range(256) if v.run(0x8166D8F4,i)] == [0,1,2,3,4,5,9,10,11,49,50,51]
    for typ, bands in [(6,(1,2,3)),(24,(1,3))]:
        v.put(HIT+4,"2H",typ,1)
        v.put(HIT+28,"I",0x120000)
        for band in range(5):
            v.put(0x120001,"B",band)
            for row in (15,28,29,30,34,35,50):
                v.vm.reg_write(arm.UC_ARM_REG_R6,row)
                v.vm.reg_write(arm.UC_ARM_REG_R9,OWNER)
                v.vm.reg_write(arm.UC_ARM_REG_R10,HIT)
                v.run(0x816fda40,end=0x816fdaba)
                bonus = (10 if 29<=row<=34 else 5) if band in bands else 0
                assert v.vm.reg_read(arm.UC_ARM_REG_R6)==row+bonus
    print("T206 E501 PC/Vita: children, exclusions, affinity, critical FX, 14 weapons and distance passed")


if __name__ == "__main__":
    verify(Path(sys.argv[1]),Path(sys.argv[2]))
