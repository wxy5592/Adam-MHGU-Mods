"""E333. Vita blocks and real GU HID1, magazine, cooldown and wire encoding."""
import argparse
from hashlib import sha256
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_hiden_source import DATA, ELF, HUNTER, STOP, WORLD, arm, load_dat, machine, UC_HOOK_CODE
from verify_hiden import api
from verify_fortress import replay, select, setup, timer, write, zetsurin
from verify_style import hunters, select_character, character_save, SAVE

PAIR = replay.ROOT.parent / "paired-weapons"
GL = PAIR.parent / "gunlance-extreme"
sys.path.insert(0, str(PAIR / "tests"))
import verify_hiden_menu as menu

STOCK, HIDEN = (5, 2, 3), (7, 3, 4)


def source(path, dat):
    binary = path.read_bytes()
    assert sha256(binary).hexdigest() == ELF
    raw = load_dat(dat)
    assert sha256(raw).hexdigest().startswith("9331becf8fad1423")
    vm = machine(binary)
    vm.mem_map(0x100000, 0x10000)
    vm.mem_map(DATA, (len(raw) + 4095) & ~4095)
    vm.mem_write(DATA, raw)

    def put(address, fmt, value):
        vm.mem_write(address, struct.pack("<" + fmt, value))

    def get(offset, fmt="H"):
        return struct.unpack("<" + fmt, vm.mem_read(HUNTER + offset, struct.calcsize("<" + fmt)))[0]

    def run(entry, end):
        vm.reg_write(arm.UC_ARM_REG_SP, STOP - 32)
        vm.reg_write(arm.UC_ARM_REG_R6, HUNTER)
        vm.reg_write(arm.UC_ARM_REG_R8, HUNTER)
        vm.emu_start(entry | 1, end, count=3000)
        assert vm.reg_read(arm.UC_ARM_REG_PC) == end

    def stub(pc, fn):
        def hook(cpu, *_):
            cpu.reg_write(arm.UC_ARM_REG_R0, int(fn(cpu.reg_read(arm.UC_ARM_REG_R1))))
            cpu.reg_write(arm.UC_ARM_REG_PC, cpu.reg_read(arm.UC_ARM_REG_LR))
        vm.hook_add(UC_HOOK_CODE, hook, begin=pc, end=pc)

    put(0x82BB48C0, "I", DATA)
    put(0x82C3B320, "I", WORLD)
    for offset in (0xEC, 0x660, 0x72C, 16):
        put(DATA + offset, "I", DATA + struct.unpack_from("<I", raw, offset)[0])
    stub(0x8114690C, lambda e: e == effect or (extra and e == 186))
    stub(0x816BC05C, lambda _: 0)
    stub(0x8122A608, lambda q: q == 20 and fortress)
    put(HUNTER + 3, "B", 9)
    assert struct.unpack("<6h", vm.mem_read(0x825909C0, 12)) == STOCK + HIDEN
    for effect in (0, 336, 335, 334, 333):
        full = effect == 333
        for family in range(3):
            put(HUNTER + 3188, "B", family)
            for extra in (0, 1):
                run(0x8181CCB2, 0x8181CD12)
                assert get(0xB64) == (HIDEN if full else STOCK)[family] + extra
        for fortress in (False, True):
            run(0x81206E14, 0x81206E92)
            assert get(0xB24) == (960 if fortress else 1200) >> full
        vm.reg_write(arm.UC_ARM_REG_LR, STOP | 1)
        vm.reg_write(arm.UC_ARM_REG_R0, HUNTER)
        vm.reg_write(arm.UC_ARM_REG_R1, 1201)
        run(0x8120255C, STOP)
        assert vm.reg_read(arm.UC_ARM_REG_R0) == (1201 >> full)
        for start, end in ((0x8120549E, 0x812053BE), (0x81207732, 0x8120777A)):
            put(HUNTER + 8, "I", 42)
            put(HUNTER + 3108, "f", 1.)
            run(start, end)
            actual = get(8, "I"), get(1264), get(3108, "f")
            assert actual == ((28, 92, 1.5) if full else (42, 139, 1.))
    print("Vita: 5 ranks, 3 families, Load Up, Q020, ignition expiry and both ignition paths passed")


def steady(args, reverse, family):
    """Commit FSK1 while HID1 already owns a full live chamber."""
    from verify_steady_shot import set_rank, weapon
    g = menu.start(args, reverse, True)
    select_character(g, 0)
    a, eq, peer = hunters(g)
    g.actor, g.eq = a, eq
    g.put(a, 0x174E110)
    g.put(a+4, 1)
    g.put(a+5068, 1)
    g.put(a+5078, 0x640064)
    g.put(0x188AD90, g.alloc(512))
    g.put(g.get(0x188AD90)+164, g.alloc(4000))
    g.put(eq+396, g.alloc(1200))
    weapon(g, 9)
    stock, full = STOCK[family], HIDEN[family]
    write(g, eq+362, "3h", family, 1, stock)
    write(g, eq+854, "3h", family, 1, stock)
    write(g, a+11138, "BBBB", stock, stock, stock, 0x77)
    write(g, 0x281F08, "2I", 0xECBD8B04, 0xE8BD88F0)
    g.cpu.ctl_remove_cache(0x281EF8, 0x281F10)
    _, change, _ = api(g)
    setter = dict(replay.symbols(PAIR / "target/armv7a-none-eabi/release/libpaired_weapons.so",
                                 menu.BASE))["flavor_set"]

    def check(target, cap, loaded):
        for _ in range(2):
            g.run(0x281EF8, a)
            actual = (g.half(eq+854), g.half(eq+858), g.half(a+11140), g.half(a+11138))
            expected = (target, cap, 0x7700+cap, loaded*0x101)
            assert actual == expected, (family, actual, expected)

    assert change(9, 4)
    check(family, full, stock)
    g.run(0x2AD4F4, a, full)
    set_rank(g, 1)
    assert g.half(a+11138) == full*0x101
    check(family, full+1, full)
    g.run(0x2AD4F4, a, 1)
    check(family, full+1, full+1)
    set_rank(g, 0)
    check(family, full, full)
    assert change(9, 0)
    check(family, stock, stock)
    other = (family+1) % 3
    assert g.run(setter, 313+other, 1)
    loaded = min(stock, STOCK[other])
    check(other, STOCK[other], loaded)
    set_rank(g, 2)
    check(other, STOCK[other]+1, loaded)
    assert g.run(setter, 313+other, 0)
    check(family, stock+1, loaded)
    set_rank(g, 0)
    check(family, stock, loaded)
    print("HID1, FSK1 Load Up, full magazine, sigil 75 and restoration passed", reverse, family)


def magazine(args, reverse, flavor):
    g = menu.start(args, reverse, flavor)
    select_character(g, 0)
    a, eq, peer = hunters(g)
    g.put(g.get(0x1885B58) + 32, peer)
    for actor in (a, peer):
        g.put(actor, 0x174E110)
        g.put(actor + 5068, 1)
        write(g, actor + 11138, "BBBB", 1, 0, 5, 0x77)
    write(g, eq + 1236, "B", 9)
    _, change, rank = api(g)
    setter = dict(replay.symbols(PAIR / "target/armv7a-none-eabi/release/libpaired_weapons.so",
                                 menu.BASE))["flavor_set"]
    # Real 281F00 detour and displaced words, return in lieu of world movement.
    write(g, 0x281F08, "2I", 0xECBD8B04, 0xE8BD88F0)
    g.cpu.ctl_remove_cache(0x281EF8, 0x281F10)

    def refresh(family, capacity, count):
        g.run(0x281EF8, a)
        assert (g.half(eq + 854), g.half(eq + 858)) == (family, capacity)
        assert g.half(a + 11140) == 0x7700 + capacity
        assert g.half(a + 11138) == count * 0x101, (g.half(a + 11138), count)

    for style in (*range(6), 15):
        if style == 15:
            g.files[SAVE] = character_save({9: 15})
            select_character(g, 0)
        write(g, eq + 1241, "B", style)
        for family in range(3):
            for extra in (0, 1):
                stock, full = STOCK[family] + extra, HIDEN[family] + extra
                write(g, eq + 854, "3h", family, 1, stock)
                write(g, a + 11138, "BBB", 1, 1, stock)
                for value in (0, 1, 2, 3, 4):
                    assert change(9, value)
                    assert rank(9) == value
                    refresh(family, full if value == 4 else stock, 1)
                g.run(0x2AD4F4, a, full)
                refresh(family, full, full)
                assert change(9, 0)
                refresh(family, stock, stock)
    assert change(9, 4)
    g.run(0x281EF8, peer)
    assert g.half(peer + 11140) == 0x7705
    if flavor:
        for to in (0, 1, 2):
            assert g.run(setter, 313 + to, 1)
            write(g, a + 11138, "BB", 1, 1)
            refresh(to, HIDEN[to] + 1, 1)
            g.run(0x2AD4F4, a, 8)
            refresh(to, HIDEN[to] + 1, HIDEN[to] + 1)
            assert g.run(setter, 313 + to, 0)
            refresh(2, 5, min(5, HIDEN[to] + 1))
    select_character(g, 1)
    refresh(2, 4, min(g.cpu.mem_read(a + 11138, 1)[0], 4))
    print("All styles, magazine, native reload, slot and peer passed", reverse, flavor)


def cooldown(sdk):
    g = replay.start(sdk)
    a = setup(g)
    peer_eq = g.alloc(1500)
    g.put(g.remote + 5060, peer_eq)
    g.put(peer_eq + 396, g.alloc(1200))
    write(g, peer_eq + 1236, "B", 9)
    write(g, g.eq + 1236, "B", 9)
    _, change, rank = api(g)
    base = 0x9A00000
    g.load(GL / "gunlance_extreme.nro", base)
    symbols = dict(replay.symbols(GL / "target/armv7a-none-eabi/release/libgunlance_extreme.so", base))
    fire = next(pc for key, pc in symbols.items() if key.endswith("19set_wyvern_cooldown"))
    encode = next(pc for key, pc in symbols.items() if key.partition(".llvm.")[0].endswith("6battle12encode_state"))
    for fortress in (False, True):
        if fortress:
            select(g, "要塞", "要塞+2")
        for value in (0, 1, 2, 3, 4):
            assert change(9, value)
            full = rank(9) >= 4
            assert timer(g, a) == (1920 if fortress else 2400) >> full
            assert timer(g, g.remote) == 2400
            for expert in (False, True):
                zetsurin.skill(g, 175, expert)
                for actor in (a, g.remote):
                    bits = struct.unpack("<I", struct.pack("<f", 2406.))[0]
                    g.cpu.reg_write(arm.UC_ARM_REG_S0, bits)
                    g.run(fire, actor, bits)
                    ticks = 1203 >> (actor == a and (full or expert))
                    if actor == a and fortress:
                        ticks = ticks * 4 // 5
                    actual = struct.unpack("<f", g.cpu.mem_read(actor + 13096, 4))[0]
                    assert actual == 2 * ticks, (actor, expert, value, actual, ticks)
                for slot, count, code in ((28, 7, 7 if full or expert else 6),
                                          (30, 8, 0), (31, 8, 0), (30, 7, 7), (6, 7, 6)):
                    write(g, a + 9478, "H2xH", 16, 0x8000 + slot)
                    write(g, a + 11138, "B", count)
                    assert g.run(encode, a) == code, (slot, value, expert)
                zetsurin.skill(g, 175, False)
    print("GU and Extreme Q020, rounding, 175, ignition marker and 8-round encoding passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("vita", type=Path)
    parser.add_argument("dat", type=Path)
    parser.add_argument("--plugin", type=Path, default=PAIR / "paired_weapons.nro")
    parser.add_argument("--skills", type=Path, default=replay.PLUGIN)
    parser.add_argument("--steady-only", action="store_true")
    args = parser.parse_args()
    for reverse in (False, True):
        for family in range(3):
            steady(args, reverse, family)
    if args.steady_only:
        sys.exit(0)
    source(args.vita, args.dat)
    cooldown(args.sdk)
    for reverse in (False, True):
        for flavor in (False, True):
            magazine(args, reverse, flavor)
