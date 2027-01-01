"""Replay MHF-Z Vita E529 with the matching PC mhfdat.bin (ECD or decoded)."""
import argparse
from hashlib import sha256
from pathlib import Path
import struct
import sys

from unicorn import UC_HOOK_CODE, arm_const as arm

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/mhfz-monster-port"))
from trace_actions import machine
sys.path.insert(0, str(Path(__file__).parent))
from verify_frontier import ELF
sys.path.insert(0, str(ROOT / "tools"))
from mhfz_dat import load_dat

HUNTER = 0x83A28E70
STATE = 0x83AED500 + 1640  # player slot 0
FLAGS = STATE + 28
FX_FLAGS = 0x83AED500 + 1812
UP, DOWN = 0x8000, 0x10000
DATA, WORLD, QUEST = 0x2000000, 0x102000, 0x105000
MONSTER, CONTACT, OBJECT, GUARD, STOP = 0x106000, 0x107000, 0x107200, 0x107600, 0x10F000
QUEUE = 0x8317AF10
ATTACK = (120, 4, 125, 100, 125, 3, 110, 110, 150, 80, 4, 100, 90, 90)
EVADE = (16000, 16000, 16000, 16000, 10000, 16000, 10000, 12000, 16000, 16000, 16000, 10000, 12000, 12000)
SPECIAL = (12000, 0, 0, 0, 0, 0, 0, 12000, 0, 0, 0, 0, 12000, 12000)
TIMED = (20000, 0, 0, 16000, 16000, 0, 0, 20000, 0, 16000, 0, 16000, 20000, 20000)
SHELL = (2., 2., 2., 2.6, 3.4, 4., 4.6, 5.4, 6.)
LIMITS = (12000, 64000, 200000, 240000)
BONUSES = ((70, 100, 180), (10, 25, 40), (1.05, 1.10, 1.20), (1.05, 1.10, 1.20))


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
    # PC's slot 0xB94 corresponds to Vita's runtime slot 0xB90.
    data = load_dat(dat)
    vm.mem_map(DATA, (len(data) + 4095) & ~4095)
    vm.mem_write(DATA, data)
    put(0x82BB48C0, "I", DATA)

    def relocate(offset, target=None):
        ptr, = get(DATA + offset)
        assert 0 < ptr < len(data)
        put(DATA + (offset if target is None else target), "I", DATA + ptr)
        return ptr

    assert get(DATA + relocate(16) + 604, "H") == (27,)
    skill = DATA + relocate(236) + 17 * 34
    assert skill == DATA + 0xC7D842 and get(skill, "H12xhH") == (223, 10, 529)
    guard = DATA + relocate(240) + 86 * 48
    assert guard == DATA + 0x1913DE0 and get(guard, "H38xhh") == (87, 3, 5)
    actions = relocate(2240)
    for i in range(15):
        relocate(actions + i * 8 + 4)
    directory = relocate(0xB94, 0xB90)
    table = relocate(directory)
    assert (directory, table) == (0xC79A80, 0xC79AC0)
    assert get(DATA + table + 44, "4hi") == (3, 20, 20, 0, 1500)
    rows = (*BONUSES, LIMITS, LIMITS, ATTACK, EVADE, SPECIAL, TIMED, SHELL)
    for i, (fmt, values) in enumerate(zip("hhffiihhhhf", rows, strict=True)):
        addr = DATA + relocate(table + 4 * i)
        expected = struct.pack("<" + fmt * len(values), *values)
        assert vm.mem_read(addr, len(expected)) == expected, (i, hex(addr - DATA))
    print("PC mhfdat.bin 0xB94 -> 0xC79A80 -> 0xC79AC0: T223, E529, 11 arrays and 5 constants passed")
    put(0x82C3B320, "II", WORLD, QUEST)
    put(QUEST + 156, "I", MONSTER)
    put(HUNTER, "B", 1)
    put(HUNTER + 3394, "B", 3)
    put(CONTACT + 28, "I", OBJECT)
    put(OBJECT + 65, "B", 1)
    # Keep the original player slot, ownership, flags and VFP arithmetic.
    # Supply skill availability, FX, audio and network events.
    enabled = True
    resistances = set()
    effects, sounds, events = [], [], []

    def submit(descriptor, *_):
        # 81F49E98 builds an attached particle with a zero local offset.
        bank, selector, kind, actor, area, node = get(descriptor + 64, "4IHH")
        assert (kind, actor, area) == (7, HUNTER, 0)
        assert get(descriptor, "3f") == (0., 0., 0.)
        assert get(descriptor + 92) == (0x81FD39BB,)  # joint position update
        effects.append((bank, selector, node))

    stub(0x8114690C, lambda _, effect, *_rest: int(effect in resistances or (enabled and effect == 529)))
    stub(0x81FD38F4, submit)
    stub(0x818DCBC2, lambda _, sound, *_rest: sounds.append(sound))
    stub(0x81733B20, lambda _, event, *_rest: events.append(event))
    for addr in (0x81142DEE, 0x812281D4, 0x812283D8):  # unrelated on-hit callbacks
        stub(addr, lambda *_: 0)
    put(OBJECT + 0x13C, "I", MONSTER)

    def state():
        return (*get(STATE, "2i4xh"), *get(FLAGS))

    def reset(weapon=0):
        put(HUNTER + 3, "B", weapon)
        put(FLAGS, "I", 0)
        run(0x8114AC18)
        assert get(STATE, "3ih") == (0, 0, 0, 0)

    def hit(power, kind=0, number=0):
        put(CONTACT + 4, "HH", kind, number)
        put(CONTACT + 108, "H", power)
        run(0x816FA290, end=0x816FA328, R5=OBJECT, R9=HUNTER, R10=CONTACT, R11=OBJECT)

    def tick():
        run(0x8180F48C, end=0x8180F4A0, R10=HUNTER)

    reset()
    enabled = False
    hit(20)
    assert state() == (0, 0, 0, 0)
    enabled = True
    for index, kind in enumerate((0x56, 0x57, 0x58, 0x76, 0x85, 0x1D, 0xA8)):
        assert get(0x82700DE0 + 32 * index, "H") == (kind,)  # 81D8F6EE
        put(MONSTER + 3, "B", kind)
        hit(20)
    put(MONSTER + 3, "B", 0)
    hit(20, 9, 99)  # not a qualifying weapon contact
    for n in range(101, 105):
        hit(20, 9, n)
    assert state() == (0, 0, 0, 0)
    hit(1, 9, 100)
    assert state()[0] == 0  # excluded by the earlier contact-type filter
    hit(1, 9, 105)
    assert state() == (120, 0, 0, 0)
    for weapon in (1, 5):
        reset(weapon)
        hit(0, 6, 26)  # zero physical power, e.g. a sleep round
        assert state() == (1500, 0, 0, 0)
        reset(weapon)
        hit(200, 6, 14)  # Lv3 cluster number, independent of type 38
        assert state() == (200 * ATTACK[weapon] * 5, 0, 0, 0)
    for weapon in range(14):
        reset(weapon)
        hit(1)
        assert state()[0] == (1500 if weapon in (1, 5) else ATTACK[weapon])
        reset(weapon)
        hit(501)
        assert state()[0] == ATTACK[weapon] * 501
    for shell_level in (*range(9), 255):
        reset(9)
        put(OBJECT + 65, "B", shell_level)
        hit(7, 38, 14)
        # The level is clipped before indexing. Truncation precedes x5.
        assert state()[0] == int(7 * 80 / SHELL[min(8, shell_level)]) * 5
    print("Vita E529 hit gate, reflect exclusion, 14 coefficients, gunner minimum and shell rounding passed")

    # Run owner, source, invincibility, action lookup, queue and consumer.
    reset(3)
    for addr in (0x81F04E6A, 0x81EC913E, 0x81EC90F6, 0x816E4D98, 0x8182C996, 0x8121D226):
        stub(addr, lambda *_: 0)
    put(CONTACT + 172, "I", MONSTER)
    put(HUNTER + 21, "B", 1)
    for lock, source, action in ((0, 1, 49), (1, 0, 49), (1, 1, 48)):
        put(HUNTER + 1262, "H", lock)
        put(MONSTER + 16, "B", source)
        put(HUNTER + 20, "B", action)
        run(0x81F04F48, CONTACT)
        assert get(QUEUE) == (0,)
    put(HUNTER + 20, "B", 49)
    for _ in range(2):
        run(0x81F04F48, CONTACT)
    assert get(QUEUE, "4I") == (CONTACT, 0, 0x40, 0)
    for lock, expected in ((1, 0), (0, 16000), (0, 16000)):
        put(HUNTER + 1262, "H", lock)
        run(0x81F04B82)
        assert state() == (0, expected, 0, 0)
    assert get(QUEUE, "3I") == (0, 0, 0)
    for weapon, gain in enumerate(EVADE):
        reset(weapon)
        run(0x8114B0C2, 0)
        assert state() == (0, gain, 0, 0)

    # Supply guard input, facing and the success of individual weapon actions.
    # 81818AB2 and 8114B18C still run the original timing and skill gates.
    jewel_id = 89
    jewel = False
    stub(0x8134EC6C, lambda h, i, *_: int(jewel and i == jewel_id))
    for addr in (0x8122A608, 0x8182A7AA, 0x817423E4, 0x81818C3E,
                 0x811CF6B4, 0x81742486, 0x811D3D58, 0x81817392, 0x811E57BA,
                 0x818184E8, 0x811EC060, 0x812082D4, 0x81EC9058, 0x8120F4AA,
                 0x8121D2E6, 0x8121D310, 0x812208B8, 0x8121D2D8):
        stub(addr, lambda *_: 0)
    for addr in (0x817C7B0C, 0x81813350, 0x811D95F8, 0x811FAEE6):
        stub(addr, lambda *_: 1)
    held = True
    stub(0x817C7C3E, lambda *_: int(held))
    for addr in (0x816D4ECC, 0x816D4F28):
        stub(addr, lambda _, skill, *_rest: GUARD if skill == 87 else 0)
    reset(3)
    assert run(0x8181894E) == 1
    assert get(GUARD + 4, "4h") == (3, 3, 0, 5)
    put(HUNTER + 2044, "h", 74)
    run(0x81818AB2)
    assert run(0x8114B18C) == 0
    put(HUNTER + 2044, "h", 75)
    for active in (1, 1, 1, 0, 0, 0, 0, 0, 0):
        run(0x81818AB2)
        assert run(0x8114B18C) == active
    assert get(GUARD + 12, "B") == (2,)
    held = False
    run(0x81818AB2)
    assert get(GUARD + 12, "B") == (0,)
    for weapon in (0, 3, 4, 7, 9, 11, 12, 13):
        for window in (0, 1):
            reset(weapon)
            put(GUARD + 12, "B", window)
            run(0x81744DA0, end=0x81744F34)
            expected = TIMED[weapon] if window else SPECIAL[weapon]
            assert state() == (0, expected, 0, 0), (weapon, window, state())
    print("Vita E529 evade queue, 3/5-frame timing, special guard and no double credit passed")

    reset()
    hit(99)
    run(0x8114B0C2, 1)
    assert state() == (11880, 12000, 0, 0)
    hit(1)
    assert state() == (12000, 12000, 0, UP)
    assert run(0x8114B38E) == 0
    for level, midpoint in enumerate((38000, 132000, 220000), 1):
        if level > 1:
            hit(2000)
            assert state()[0] == 240000 and state()[3] == 0
            for _ in range(2 if level == 2 else 5):
                run(0x8114B0C2, 0)
            assert state()[3] == UP
        tick()
        assert state() == (midpoint, midpoint, level, 0), state()
        assert get(STATE + 8, "i") == (19,)
        assert run(0x8114B38E) == 1
        for i, entry in enumerate((0x8114B292, 0x8114B310, 0x8114B2CC, 0x8114B34A)):
            value = run(entry)
            if i >= 2:
                value = struct.unpack("<f", struct.pack("<I", vm.reg_read(arm.UC_ARM_REG_S0)))[0]
            assert abs(value - BONUSES[i][level - 1]) < 1e-6
        assert effects == [(3020, 1 if level == 3 else 2, 1)]
        effects.clear()
        run(0x8114B3B0)
        assert get(FX_FLAGS) == (0x10000000 if level == 3 else 0x08000000,)
        pulse = [(3020, 3, 2)] if level == 3 else [(3020, 4, n) for n in (14, 18)[:level]]
        for delay in (19, 15):
            for _ in range(delay - 1):
                tick()
            assert not effects
            tick()
            assert effects == pulse and get(STATE + 8) == (15,)
            effects.clear()
        put(FX_FLAGS, "I", 0)
    assert sounds == [160, 160, 161]
    hit(2000)
    run(0x8114B0C2, 2)
    tick()
    assert state() == (240000, 240000, 3, 0) and len(sounds) == 3 and not effects
    assert events and set(events) == {11}
    print("Vita E529 threshold orders, promotion, midpoint, cap, stats, audio and 3020:1-4 timing/nodes passed")

    # Ownership, same area and active target are all necessary for decay.
    put(STATE, "i", 200020)
    for owner, active, area in ((0, 0, 0), (0, 1, 1), (1, 1, 0)):
        put(WORLD + 9208, "B", owner)
        put(MONSTER + 3194, "B", active)
        put(MONSTER + 2040, "H", area)
        tick()
        assert state() == (200020, 240000, 3, 0)
    put(WORLD + 9208, "B", 0)
    tick()
    assert state() == (200000, 240000, 3, 0)
    tick()
    assert state() == (199980, 240000, 3, DOWN)
    tick()
    assert state() == (131980, 132000, 2, 0)
    put(MONSTER + 3194, "B", 0)

    guarded = False
    stub(0x817429EA, lambda *_: int(guarded))
    stub(0x8182E22C, lambda *_: 0)
    stub(0x8181D906, lambda *_: 0)

    def hurt(power, reaction=1, source=1):
        put(MONSTER + 16, "B", source)
        put(CONTACT + 108, "HH", power, reaction)
        run(0x816F6518, end=0x816F6562, R9=HUNTER, R10=CONTACT, R11=MONSTER)

    # The two Thumb jump tables at 8114B236 and 8114B26A route resisted
    # reactions to 81812F2C or E349. A positive unblocked hit can be exempt.
    for resistance, reactions in ((197, (18, 20, 26)), (350, (46, 53, 54, 55)), (349, (56,))):
        resistances.add(resistance)
        for reaction in reactions:
            hurt(21, reaction)
            assert state()[3] == 0
        resistances.clear()
        for reaction in reactions:
            hurt(21, reaction)
            assert state()[3] == DOWN
            put(FLAGS, "I", 0)
    hurt(21, source=0)
    hurt(0, reaction=2)
    hurt(20)
    guarded = True
    hurt(21)
    assert state() == (131980, 132000, 2, 0)
    guarded = False
    hurt(21)
    hurt(21)
    assert state() == (131980, 132000, 2, DOWN)
    tick()
    assert state() == (38000, 38000, 1, 0)
    hurt(1, reaction=2)
    tick()
    assert state() == (6000, 6000, 0, 0)
    hurt(21)
    tick()
    assert state() == (0, 0, 0, 0)
    hit(100)
    run(0x8114B0C2, 0)
    hurt(21)
    assert state()[3] == UP | DOWN
    tick()
    assert state() == (38000, 38000, 1, DOWN)
    tick()
    assert state() == (6000, 6000, 0, 0)
    reset()
    print("Vita E529 owner/area decay, damage gates, downshift, simultaneous flags and reset passed")

    # Hunter jewel 89 shares 87's guard state, not the equipment skill graph.
    jewel = held = True
    for jewel_id,opening,lock in ((87,3,5),(88,4,4),(89,4,4)):
        assert get(guard + 48*(jewel_id-87), "H38x3h") == (jewel_id,opening,lock,24 if jewel_id==89 else 0)
        assert run(0x8181894E)==1 and get(GUARD+4,"4h")== (opening,opening,0,lock)
    assert run(0x8181894E) == 1 and get(GUARD + 4, "4h") == (4, 4, 0, 4)
    for style in range(4):
        put(HUNTER + 3394, "B", style)
        actual = set()
        for weapon in range(14):
            put(HUNTER + 3, "B", weapon)
            if run(0x81838D56):
                actual.add(weapon)
        expected = {3, 4, 9, 11, 13} | ({0} if style != 2 else set())
        assert actual == expected | ({7} if style == 3 else set()) | ({12} if style >= 2 else set())
    put(HUNTER + 3, "B", 3)
    put(HUNTER + 2044, "h", 74)
    run(0x81818AB2)
    assert not run(0x81818A4C)
    put(HUNTER + 2044, "h", 75)
    put(OBJECT + 172, "I", HUNTER)
    for frame in range(10):
        run(0x81818AB2)
        active = int(frame < 4)
        assert run(0x81818A4C) == run(0x8114B18C) == active
        for obj, base in ((103, 48), (104, 68)):
            assert get(get(0x827152E0)[0] + 40*(obj+1) + 4, "H") == (base,)
            put(OBJECT + 6, "H", obj)
            put(OBJECT + 108, "H", base)
            put(OBJECT + 344, "I", 0)
            run(0x81DDBF74, obj, end=0x81DDBFEC, R4=OBJECT)
            assert get(OBJECT + 108, "H") == (base + active*24,)
            assert get(OBJECT + 344) == (active << 25,)
    held = False
    run(0x81818AB2)
    assert get(GUARD + 12, "B") == (0,)
    print("Jewel 89: 14 x 4 styles, stamina, 4/4 ticks, E529 and objects 103/104 +24 passed")

    # Run the action dispatcher, effect constructor, and first update.
    # 2:11 and 2:60 both play the normal guard. Only 2:60 requests
    # effect 17. Stop as soon as the effect's sound dispatch returns.
    fx = 0x108000
    for address in (0x817E8CEE, 0x8183E574, 0x8182B488, 0x81F85E88,
                    0x818FE0BE, 0x81F96734, 0x8183EF12, 0x8182DFB6, 0x81936A7E):
        stub(address, lambda *_: 0)
    stub(0x8183B4F2, lambda *_: 1)
    stub(0x81F818E2, lambda *_: fx)
    stub(0x818DCFA2, lambda _, cue, *_rest: sounds.append(cue))
    for action in (11, 60):
        sounds.clear()
        put(HUNTER + 5, "B", 0)
        put(HUNTER + 20, "BB", action, 2)
        run(0x8180A55C, end=0x8180A7EE)
        assert sounds == [103], sounds
        assert get(fx + 3, "B") == ((17 if action == 60 else 0),)
    assert get(fx + 36)[0] & ~1 == 0x81FA0FCC
    put(fx + 24, "I", fx + 256)
    vm.reg_write(arm.UC_ARM_REG_R0, fx)
    vm.reg_write(arm.UC_ARM_REG_SP, STOP - 16)
    vm.emu_start(0x81FA0FCD, 0x81FA0C4E, count=500)
    assert vm.reg_read(arm.UC_ARM_REG_PC) == 0x81FA0C4E
    assert sounds == [103, 117], sounds
    print("Vita guard 2:11 vs 2:60, effect 17 -> common01 request 117 passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("elf", type=Path, nargs="?", default=ROOT / "mhfz/eboot.bin.elf")
    parser.add_argument("mhfdat", type=Path, nargs="?")
    args = parser.parse_args()
    main(args.elf, args.mhfdat or args.elf.with_name("mhfdat.bin"))
