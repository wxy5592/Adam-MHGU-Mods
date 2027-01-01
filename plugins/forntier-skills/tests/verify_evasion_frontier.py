"""Run E480/E502 using the Vita instructions and matching PC data."""
from hashlib import sha256
from pathlib import Path
import struct
import sys

from unicorn import UC_HOOK_CODE, arm_const as arm
sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_lion_frontier import (CONTACT, DATA, ELF, HUNTER, MONSTER, OBJECT, QUEST,
                                  QUEUE, STOP, WORLD, load_dat, machine)


def main(path, dat):
    elf = path.read_bytes()
    assert sha256(elf).hexdigest() == ELF, "unexpected MHF-Z Vita executable"
    vm = machine(elf)
    vm.mem_map(0x100000, 0x10000)

    def put(addr, fmt, *values):
        vm.mem_write(addr, struct.pack("<" + fmt, *values))

    def get(addr, fmt="I"):
        return struct.unpack("<" + fmt, vm.mem_read(addr, struct.calcsize("<" + fmt)))

    def run(entry, arg=0, end=STOP, **registers):
        registers.update(SP=STOP - 16, LR=STOP | 1, R0=HUNTER, R1=arg)
        for name, value in registers.items():
            vm.reg_write(getattr(arm, "UC_ARM_REG_" + name), value)
        vm.emu_start(entry | 1, end, count=10000)
        assert vm.reg_read(arm.UC_ARM_REG_PC) == end, hex(entry)
        return vm.reg_read(arm.UC_ARM_REG_R0)

    def stub(address, action):
        def call(cpu, *_):
            args = [cpu.reg_read(arm.UC_ARM_REG_R0 + i) for i in range(4)]
            cpu.reg_write(arm.UC_ARM_REG_R0, action(*args) or 0)
            cpu.reg_write(arm.UC_ARM_REG_PC, cpu.reg_read(arm.UC_ARM_REG_LR))
        vm.hook_add(UC_HOOK_CODE, call, begin=address, end=address)

    # Relocate only the directories the original Vita instructions read.
    # PC's slot 0xA1C corresponds to Vita's runtime slot 0xA18.
    data = load_dat(dat)
    vm.mem_map(DATA, (len(data) + 4095) & ~4095)
    vm.mem_write(DATA, data)
    put(0x82BB48C0, "I", DATA)

    def relocate(offset, target=None):
        ptr, = get(DATA + offset)
        assert 0 < ptr < len(data)
        put(DATA + (offset if target is None else target), "I", DATA + ptr)
        return ptr

    relocate(16)
    skills = DATA + relocate(236)
    assert get(skills + 71*34, "H12xhH") == (207, 15, 502)
    assert get(skills + 72*34, "H12xhH") == (194, 15, 480)
    for index, row in ((10,(3,1,207,1,0)), (11,(3,2,207,2,0)), (47,(21,1,194,1,0))):
        assert get(DATA + get(DATA + 0xAA8)[0] + 10*index, "5H") == row
    for index, row in ((19,(10,9,1)), (20,(11,9,1)), (21,(11,10,2)), (41,(47,23,1))):
        assert get(DATA + get(DATA + 0xAB0)[0] + 6*index, "3H") == row
    combos = DATA + get(DATA + 0x594)[0]
    assert all({480,502}.isdisjoint(get(combos + 28*i, "7I")) for i in range(382))
    actions = relocate(0x8C0)
    for i in range(15):
        relocate(actions + 8*i + 4)
    params = relocate(0xA1C, 0xA18)
    relocate(params + 24)
    relocate(params + 28)
    relocate(0xAA4, 0xAA0)
    weapon = DATA + relocate(0x65C)
    assert [get(weapon + 228*i + 216, "2B") for i in range(14)] == [
        (2,1),(0,0),(2,1),(3,1),(4,2),(0,0),(5,2),(3,1),(2,1),(2,1),
        (0,0),(4,1),(3,1),(3,1)]
    state = 0x83AED500
    put(0x82C3B320, "II", WORLD, QUEST)
    put(QUEST + 156, "I", MONSTER)
    put(HUNTER, "B", 1)
    put(HUNTER + 3394, "B", 3)
    effects, events = [], []
    flags = {23}
    enabled = {480,502}
    stub(0x8114690C, lambda _, e, *_rest: int(e in enabled))
    stub(0x8122A608, lambda _, q, *_rest: int(q in flags))
    for addr in (0x81EC913E,0x81EC90F6,0x816E4D98,0x8182C996,0x8121D226,
                 0x812787FA,0x819251B8,0x816C8478,0x81843064,0x8168CA9C):
        stub(addr, lambda *_: 0)
    stub(0x81733B20, lambda _, e, *_rest: events.append(e))
    stub(0x81FD38F4, lambda d, *_: effects.append(get(d+64, "II") + get(d+82, "H")))
    stub(0x81E703E0, lambda _, g, s, j: effects.append((g,s,j)))
    stub(0x81DDB6A2, lambda _, p, obj, ext: events.append(("obj",obj)))
    stub(0x81F497FC, lambda g, s, *_: effects.append((g,s)))
    put(CONTACT + 172, "I", MONSTER)
    put(MONSTER + 16, "B", 1)
    put(HUNTER + 1025, "B", 6)
    put(HUNTER + 3, "B", 3)
    put(HUNTER + 20, "BB", 49, 1)
    put(HUNTER + 2854, "H", 90)
    put(HUNTER + 2860, "H", 100)

    def dodge(i):
        events.clear()
        effects.clear()
        put(CONTACT + 220, "H", i)
        put(HUNTER + 1262, "H", 1)
        run(0x81F04F48, CONTACT)
        run(0x81F04F48, CONTACT)
        run(0x81F04B82)
        assert get(QUEUE + 8) == (18,)
        put(HUNTER + 1262, "H", 0)
        run(0x81F04B82)
        run(0x81147438)
        assert events == [28, ("obj",127), 11]
        expected = [(3010,22,14)] if i < 3 else []
        expected.append((3017,23))
        if i == 2:
            expected.append((3004,8,10))
        assert effects == expected + [(3004,7,10)]

    for i in (1,2,3):
        dodge(i)
        assert get(HUNTER + 2854, "H") == (min(100,90+5*i),)
        assert get(state + 1666, "B") == (3,)
        assert run(0x811476E8,200) == 300
    for n in (2,1,0):
        run(0x8184344C, 0xFFFF)
        assert get(state + 1666, "B") == (n,)
        assert get(HUNTER + 2854, "H") == (100,)
    row = get(0x827152E0)[0] + 40*128
    assert row == 0x827152B8 and get(row+4, "H10xH") == (30,66)
    assert get(get(0x82C77E64 + 4*66)[0]+12, "7f") == (450.,0.,0.,0.,0.,0.,0.)
    put(OBJECT+344, "I", 0x2000000)
    put(OBJECT+4, "HH", 9,127)
    assert run(0x816F26FA, OBJECT) == 0
    print("E480: queued duplicate, sharpness cap, Q023, three waivers and object 127 passed")
    for q, step in ((0,0),(9,20),(10,40)):
        flags.clear()
        flags.add(q)
        run(0x8114779A)
        effects.clear()
        for tick in range(241):
            if tick%30 == 0 or tick == 29:
                run(0x811476D0)
            run(0x81147438)
            assert run(0x811476E8,200) == 300 + min(120,step*(tick//30)), (q,tick)
        selectors = (7,8,11,12) if step else (7,8)
        assert set(effects) == {(3004, n, 10) for n in selectors}
        for _ in range(600):
            run(0x81147438)
        assert run(0x811476E8,200) == 200
    for w, duration in enumerate((600,750,600,600,450,600,450,600,600,600,600,450,600,600)):
        put(HUNTER + 3, "B", w)
        run(0x8114779A)
        run(0x811476D0)
        run(0x81147438)
        assert get(state + 1356, "h") == (duration,), (w,get(state+1356,"h"))
    flags.clear()
    enabled.remove(502)
    checked = 0
    for w in range(14):
        if w in (1,5,10):
            continue
        put(HUNTER+3, "B", w)
        seen = set()
        for table in (w,14):
            count, base = get(DATA + actions + table*8, "II")
            for j in range(count):
                group, motion, points = get(base + 16*j, "3H")
                if (group,motion) in seen:
                    continue
                seen.add((group,motion))
                checked += 1
                put(HUNTER+20, "BB", motion,group)
                put(CONTACT+220, "H", 100+checked)
                found = run(0x81F04E6A, CONTACT)
                assert found == base + 16*j, (w,group,motion,points,found)
    assert checked == 505, checked
    print(checked, "PC action rows replayed")
    print("E502: base, Q009, Q010, stack lock, cap, expiry and 14 weapon timers passed")


if __name__ == "__main__":
    main(*map(Path,sys.argv[1:]))
