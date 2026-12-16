"""Replay E516 in the supplied Vita ELF. Only skill queries and ownership are fixed."""
from pathlib import Path
import sys
import struct
from hashlib import sha256
from unicorn import UC_HOOK_CODE, arm_const as arm
sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_lion_frontier import machine, ELF, HUNTER, WORLD, STOP, DATA, load_dat


def main(path, dat):
    elf = path.read_bytes()
    assert sha256(elf).hexdigest() == ELF
    vm = machine(elf)
    vm.mem_map(0x100000, 0x10000)
    data = load_dat(dat)
    vm.mem_map(DATA, (len(data) + 4095) & ~4095)
    vm.mem_write(DATA, data)

    def put(addr, fmt, *vals):
        vm.mem_write(addr, struct.pack("<" + fmt, *vals))

    def get(addr, fmt="I"):
        return struct.unpack("<" + fmt, vm.mem_read(addr, struct.calcsize("<" + fmt)))

    def move(off, dest=None):
        ptr, = get(DATA + off)
        assert 0 < ptr < len(data)
        put(DATA + (off if dest is None else dest), "I", DATA + ptr)
        return ptr

    def run(addr, arg=0, actor=HUNTER):
        for reg, val in zip((arm.UC_ARM_REG_R0, arm.UC_ARM_REG_R1, arm.UC_ARM_REG_SP,
                             arm.UC_ARM_REG_LR), (actor, arg, STOP - 16, STOP | 1)):
            vm.reg_write(reg, val)
        vm.emu_start(addr | 1, STOP, count=10000)
        assert vm.reg_read(arm.UC_ARM_REG_PC) == STOP, hex(addr)
        return vm.reg_read(arm.UC_ARM_REG_R0)

    def stub(addr, func):
        def call(cpu, *_):
            result = func(cpu.reg_read(arm.UC_ARM_REG_R0), cpu.reg_read(arm.UC_ARM_REG_R1))
            cpu.reg_write(arm.UC_ARM_REG_R0, result or 0)
            cpu.reg_write(arm.UC_ARM_REG_PC, cpu.reg_read(arm.UC_ARM_REG_LR))
        vm.hook_add(UC_HOOK_CODE, call, begin=addr, end=addr)

    put(0x82BB48C0, "I", DATA)
    put(0x82C3B320, "I", WORLD)
    put(HUNTER, "B", 1)
    t = move(236)
    assert get(DATA + t + 21*34, "H12xhHhHhHhHhH") == (216,10,516,10,516,10,516,10,516,10,516)
    assert get(DATA + get(DATA+0xAA8)[0] + 52*10, "5H") == (26,1,216,1,0)
    assert get(DATA + get(DATA+0xAB0)[0] + 46*6, "3H") == (52,28,1)
    combos=DATA+get(DATA+0x594)[0]
    assert all(516 not in get(combos+28*i,"7I") for i in range(382))
    move(0x648)
    w=move(0x65C)
    root=move(0xB94,0xB90)
    move(root+4)
    move(0x928,0x92C)
    assert get(0x82590B74,"9I") == (21,19,30,22,20,20,32,31,20)
    state=0x83AED500
    stub(0x81818BF8,lambda *_:state)
    stub(0x8182B54E,lambda *_:1)
    stub(0x8114690C,lambda a,e:int(e==516 and active))
    stub(0x8122A608,lambda a,q:int(q==28 and boost))
    stub(0x8182B5C6,lambda a,m:int(m==0x84000000))
    for addr in (0x819026B2,0x8164DDE2,0x8181DC60):
        stub(addr,lambda *_:0)
    stub(0x816AF566,lambda a,b:b)
    def check(points,stage):
        assert get(state+1392)[0]==points and run(0x817CBDC2)==stage
        assert run(0x818121DE if boost else 0x8181206A,250)==(250,300,380,450)[stage]
        assert run(0x81843580,75)==(56 if stage>=2 else 75)
        assert run(0x81843766,4)==int(stage==3)
    active,boost=False,True
    run(0x81811F0E,209999)
    check(0,0)
    active=True
    for i,k in enumerate((60,6,125,75,125,5,120,90,125,80,8,75,90,90)):
        put(HUNTER+3,"B",i)
        block=0 if i in (2,5,6,8,10) else 10000
        assert get(DATA+w+228*i+204,"2i2h")== (k,block,50,130)
        for boost in (False,True):
            run(0x817C7F46)
            for delta,points,stage in [(1999,1999,0),(1,2000,1),(97999,99999,1),(1,100000,2),
                                       (99999,199999 if boost else 100000,2),(1,200000 if boost else 100000,3 if boost else 2)]:
                run(0x81811F0E,delta)
                check(points,stage)
    for i in range(900):
        run(0x81812160)
        if i==448:
            run(0x81811F0E,2000)
    check(200000,3)
    run(0x81812160)
    check(100000,2)
    run(0x81811F0E,100000)
    check(200000,3)
    run(0x817C7F46)
    check(0,0)
    print("Vita E516 and PC tables: 14 rows, Z026/Q028, stamina, FX, cap, 901 ticks and reset passed")


if __name__=="__main__":
    main(*map(Path,sys.argv[1:]))
