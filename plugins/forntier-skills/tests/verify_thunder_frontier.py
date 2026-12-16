"""Run E494 in the supplied Vita ELF, relocating only the matching PC records."""
from pathlib import Path
import sys
import struct
from hashlib import sha256
from unicorn import UC_HOOK_CODE, arm_const as arm
sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_lion_frontier import machine, ELF, HUNTER, WORLD, STOP, DATA, load_dat

STATE = 0x83AED500 + 1348
ATTACK = (75, 6, 125, 125, 125, 5, 90, 125, 125, 125, 12, 100, 125, 125)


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
    root = move(0x9B0, 0x9AC)
    table, grants = move(root), move(root + 4)
    assert (root, table) == (0xC7A120, 0xC7A204)
    assert get(DATA + move(236) + 20*34, "H12xhHhHhH") == (201,10,494,20,494,30,494)
    assert get(DATA + table, "fIhh") == (0.5,250000,60,5)
    assert get(DATA + grants, "5H") == (452,457,353,370,535)
    for i in (452,457,353,370,491,494):
        assert run(0x81814D76,actor=i) == int(i in (452,457,353,370))
    move(table+12)
    assert get(DATA+move(table+16),"14H") == ATTACK
    dodges = DATA + move(table+20)
    assert get(dodges,"14H") == tuple(62500 if i in (1,5) else 50000 for i in range(14))
    assert get(DATA+move(table+24),"14H") == (1,)*14
    events, fx = [], []
    master = sigil = False
    stub(0x8114690C, lambda actor,e: int(e == 494 or (master and e == 305)))
    stub(0x8182B03C, lambda a,b: 1)
    stub(0x81733B20, lambda a,b: events.append(b))
    z=0
    boost = move(0xAA4,0xAA0)
    assert get(DATA+boost+22,"2H") == (600,1800)
    stub(0x8122A608, lambda a,b: int(b==z))
    stub(0x81818714, lambda a,b: 1)
    stub(0x81FD38F4, lambda desc,_: fx.append(get(desc+64,"II10xH2xh")))
    # Play through the real E494 timer query, candidate maximum and both
    # root additions. Only the input step, other skills and sigil are supplied.
    move(16)
    move(0x72C)
    move(0xA8C, 0xA88)
    stub(0x81900FDE, lambda *_: 0)
    stub(0x816BC05C, lambda *_: 0)
    stub(0x816D6DC4, lambda a, kind: int(sigil and kind == 96))
    stub(0x81699568, lambda a, vec: put(vec, "3f", 10, 7, -5))
    put(HUNTER+32, "12f", 1,0,0,0, 0,1,0,0, 0,0,1,0)

    def walk(active):
        nonlocal master, sigil
        assert run(0x81814D5C) == active
        put(HUNTER+812, "H", 1004)
        for weapon in range(14):
            put(HUNTER+3, "B", weapon)
            for master, sigil in ((0,0), (0,1), (1,0), (1,1)):
                put(HUNTER+172, "3f", 11,19,32)
                vm.reg_write(arm.UC_ARM_REG_R6, HUNTER)
                vm.reg_write(arm.UC_ARM_REG_R7, 2)
                vm.reg_write(arm.UC_ARM_REG_SP, STOP-64)
                vm.emu_start(0x817DF6F3, 0x817DF926, count=2500)
                assert vm.reg_read(arm.UC_ARM_REG_PC) == 0x817DF926
                # Mode 2 light bowgun has its own independent +0.25.
                extra = (2.5 if weapon == 5 else 0) + (2 if weapon == 4 and master else 0)
                extra += 5 if active else 2 * sigil
                assert get(HUNTER+172, "3f") == (11+extra, 19, 32-extra/2)
        master = sigil = False
        put(HUNTER+3, "B", 0)

    walk(False)
    put(HUNTER+172, "3f", 3.,4.,0.)
    run(0x81815662)
    assert get(STATE)==(5,),get(STATE)
    run(0x818150DC)
    for i in range(4):
        run(0x8181510A, 62500)
        assert get(STATE)==(62500*(i+1),)
    assert events == [11]
    walk(False)  # Full gauge, timer not yet started.
    run(0x818154D2)
    assert get(STATE,"Ih") == (250000,1800)
    for z,duration in ((12,2400),(13,3600),(0,1800)):
        put(STATE+320,"I",4)
        fx.clear()
        run(0x818154D2)
        assert get(STATE,"Ih")== (250000,duration)
        walk(True)
    run(0x8181510A,50000)
    assert events == [11]
    run(0x818158F4)
    assert fx == [(3004,9,10,3),(3004,0,2,0),(3004,1,5,0),(3004,1,8,0)],fx
    descriptor = 0x107000
    put(descriptor+76,"I",HUNTER)
    put(descriptor+86,"h",3)
    stub(0x8168F52C,lambda *_: WORLD+80)
    stub(0x8100C0EA,lambda *_: 0)
    for _ in range(3):
        run(0x81815A00,actor=descriptor)
    assert len(fx)==4
    run(0x81815A00,actor=descriptor)
    assert fx[-1][:2]==(3004,10)
    run(0x81815194)
    assert get(STATE,"Ih") == (250000,1799)
    put(STATE+4,"h",1)
    run(0x81815194)
    assert get(STATE,"Ih") == (0,0)
    walk(False)
    put(WORLD+64,"6h",0,30,45,50,10,20)
    run(0x81817B42,5,WORLD+64)
    assert get(WORLD+64,"6h") == (0,35,50,55,10,20)
    print("Vita E494 + PC rows, movement, drawn travel x14, sigil/SnS stacking, activation, timer, particle selectors and physical rows passed")


if __name__ == "__main__":
    main(*map(Path,sys.argv[1:]))
