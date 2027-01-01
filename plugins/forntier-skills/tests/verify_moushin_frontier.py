"""Replay E516 in the supplied Vita ELF. Only skill queries and ownership are fixed."""
from pathlib import Path
import sys
import struct
from hashlib import sha256
from unicorn import UC_HOOK_CODE, arm_const as arm
sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_lion_frontier import machine, ELF, HUNTER, WORLD, STOP, DATA, load_dat


def pc_rise(effect):
    # Reuse the independent PAC/JKR reader, not the effect converter.
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "paired-weapons/tests"))
    from azure_pc import EFFECT, jkr, member, short, unpack
    raw = effect.read_bytes()
    assert sha256(raw).hexdigest() == EFFECT
    banks = jkr(member(raw, 18))
    assert unpack("<HH", member(banks, 0), 4 + 13 * 4) == (1, 3017)
    bank = member(banks, 14)
    assert unpack("<7H", bank) == (4, 145, 165, 281, 35, 109, 3)
    for i, selector, definition, delay, scale in (
        (88, 22, 43, 0, .25), (143, 32, 43, 0, .7),
        (144, 32, 80, 0, 1.), (141, 31, 80, 10, .35),
    ):
        row = 28 + 112 * i
        assert unpack("<3H", bank, row + 76) == (definition, delay, selector)
        assert all(abs(v - scale) < 1e-6 for v in unpack("<3f", bank, row + 48))
    colors = 28 + 145 * 112 + 165 * 24
    layer = colors + 281 * 16 + 35 * 16 + 108 * 56
    assert unpack("<H2xIH", bank, layer + 4) == (80, 182, 20)
    assert short(bank, layer + 32) == 95
    keys = [bank[p+8:p+12] for p in range(colors, colors + 281 * 16, 16) if bank[p+6] == 95]
    assert keys == [bytes((255, 90, 90, 255))]
    print("PC 3017: stage 2/3 scale, m182, red colour key and 0/10 frame delays passed")


def main(path, dat, effect=None):
    if effect is not None:
        pc_rise(effect)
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

    # F1548 calls this separate cap setter. Keep the real E516 stage query
    # and Q028 gate, fixing local ownership and unrelated protections only.
    active, boost = True, True
    put(HUNTER + 2932, "H", 0)
    stub(0x8182B03C, lambda *_: 1)
    for addr in (0x8181D906, 0x82018E7E):
        stub(addr, lambda *_: 0)
    for delta, stage, expected in [(0, 0, 75), (100000, 2, 75), (100000, 3, 450), (0, 0, 75)]:
        if delta:
            run(0x81811F0E, delta)
        else:
            run(0x817C7F46)
        assert run(0x817CBDC2) == stage
        put(HUNTER + 2858, "H", 450)
        put(HUNTER + 2044, "H", 450)
        run(0x81843FDC, -450)
        assert get(HUNTER + 2858, "H") == get(HUNTER + 2044, "H") == (expected,)
    print("Vita F1548 cap setter: stage 3 protection and post-reset clamp passed")

    # PC E388 is type 5, key 3 (816C7D3A). Replay the crystal branch of
    # 81743CF4, fixing only its two immunity queries. The status buildup
    # precedes the -375 call and must still happen under Dash or E516.
    assert get(combos + 48 * 28, "7I") == (388, 5, 3, 0, 0, 0, 0)
    stub(0x816C7DBA, lambda a, key: int(key == 3 and resistant))
    stub(0x81817AD2, lambda *_: 0)
    for boost, points, stage in ((False, 100000, 2), (True, 2000, 1), (True, 100000, 2),
                                 (True, 199999, 2), (True, 200000, 3)):
        run(0x817C7F46)
        run(0x81811F0E, points)
        assert run(0x817CBDC2) == stage
        for dash in (0, 1):
            put(HUNTER + 2932, "H", dash)
            protected = stage == 3 or dash > 0
            # Real local stamina bar, including the warning before the E516
            # query. At clock zero the Dash and warning colours are fixed.
            put(0x83A8F6E4, "H", 0)
            for stamina in (75, 76, 450):
                put(HUNTER + 2044, "H", stamina)
                vm.reg_write(arm.UC_ARM_REG_R5, 0xFF123456)
                vm.reg_write(arm.UC_ARM_REG_R9, HUNTER)
                vm.reg_write(arm.UC_ARM_REG_SP, STOP - 256)
                vm.emu_start(0x81778E35, 0x81778EB0, count=5000)
                assert vm.reg_read(arm.UC_ARM_REG_PC) == 0x81778EB0
                color = vm.reg_read(arm.UC_ARM_REG_R0)
                expect = 0xFFFF4040 if stamina <= 75 else 0xFFE7E79F if protected else 0xFF123456
                assert color == expect, (stage, dash, stamina, hex(color))
            for resistant in (False, True):
                put(HUNTER + 2858, "H", 450)
                put(HUNTER + 2044, "H", 450)
                put(HUNTER + 3228, "H", 0)
                put(HUNTER + 3232, "H", 45)
                vm.reg_write(arm.UC_ARM_REG_R6, HUNTER)
                vm.reg_write(arm.UC_ARM_REG_SP, STOP - 16)
                vm.emu_start(0x8174426B, 0x817442A0, count=2000)
                assert vm.reg_read(arm.UC_ARM_REG_PC) == 0x817442A0
                assert get(HUNTER + 3228, "H") == (0 if resistant else 45,)
                cap = 450 if protected or resistant else 75
                assert get(HUNTER + 2858, "H") == get(HUNTER + 2044, "H") == (cap,)

            # F1548, periodic loss and a positive cap gain. The latter must
            # go through without granting any additional current stamina.
            for delta in (-450, -75, 75):
                put(HUNTER + 2858, "H", 300)
                put(HUNTER + 2044, "H", 300)
                run(0x81843FDC, delta)
                cap = 300 if protected and delta < 0 else max(75, 300 + delta)
                assert get(HUNTER + 2858, "H") == (cap,)
                assert get(HUNTER + 2044, "H") == (min(300, cap),)
    print("Vita E516 HUD: 75/76 warning, 199999/200000, Q028 and Dash colour passed")
    print("Vita E516 crystal buildup, E388, Dash, stage gates, drug, decay and cap gains passed")


if __name__=="__main__":
    main(*map(Path,sys.argv[1:]))
