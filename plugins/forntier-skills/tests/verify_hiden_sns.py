"""T129 motion: real Vita branches and PC tables, then GU NROs with fixed root input."""
from hashlib import sha256
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_hiden_source import DATA, ELF, HUNTER, STOP, WORLD, arm, load_dat, machine, UC_HOOK_CODE

PAIR = Path(__file__).resolve().parents[2] / "paired-weapons"
sys.path.insert(0, str(PAIR / "tests"))
import verify_hiden_menu as menu
from verify_style import hunters, select_character
from verify_hiden import api


def source(elf, dat):
    binary = elf.read_bytes()
    assert sha256(binary).hexdigest() == ELF
    raw = load_dat(dat)
    assert sha256(raw).hexdigest().startswith("9331becf8fad1423")
    vm = machine(binary)
    vm.mem_map(0x100000, 0x10000)
    vm.mem_map(DATA, (len(raw) + 4095) & ~4095)
    vm.mem_write(DATA, raw)

    def put(address, fmt, *values):
        vm.mem_write(address, struct.pack("<" + fmt, *values))

    def stub(pc, fn):
        def hook(cpu, *_):
            ret = fn(cpu.reg_read(arm.UC_ARM_REG_R1))
            cpu.reg_write(arm.UC_ARM_REG_R0, ret or 0)
            cpu.reg_write(arm.UC_ARM_REG_PC, cpu.reg_read(arm.UC_ARM_REG_LR))

        vm.hook_add(UC_HOOK_CODE, hook, begin=pc, end=pc)

    put(0x82BB48C0, "I", DATA)
    put(0x82C3B320, "I", WORLD)
    for dst, src in ((16, 16), (0x72C, 0x72C), (0xA88, 0xA8C)):
        ptr, = struct.unpack_from("<I", raw, src)
        put(DATA + dst, "I", DATA + ptr)
    # Give 817CC7F2's second candidate its actual PC value of +0.50.
    for dst, src in ((0x9AC, 0x9B0), (0xC7A120, 0xC7A120)):
        ptr, = struct.unpack_from("<I", raw, src)
        put(DATA + dst, "I", DATA + ptr)
    assert struct.unpack_from("<f", raw, 0xC7A204) == (0.5,)
    assert struct.unpack_from("<f", raw, 0xE73780 + 5 * 32) == struct.unpack_from(
        "<f", raw, 0xC79FE0 + 32)
    # Original local ownership test, skill-rank lookup, row selection, max,
    # world transform and both vector additions. Supply only the input state.
    stub(0x81900FDE, lambda _: 0)
    stub(0x8114690C, lambda e: int(e in effects))
    stub(0x816BC05C, lambda _: 0)
    stub(0x816D6DC4, lambda kind: int(sigil and kind == 96))
    stub(0x81814D5C, lambda _: boosted)
    stub(0x81818BF8, lambda _: 0)
    stub(0x81699568, lambda vec: put(vec, "3f", 10, 7, -5))
    put(HUNTER, "B", 1)
    put(HUNTER + 32, "12f", 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0)
    for mode, weapon, local, clip in ((2, 4, 1, 1004), (9, 4, 1, 1004),
                                     (2, 4, 0, 1004), (2, 4, 1, 1422), (2, 0, 1, 1004)):
        put(HUNTER + 3, "B", weapon)
        put(HUNTER + 12, "H", 1 - local)
        put(HUNTER + 16, "B", 1 - local)
        put(HUNTER + 812, "H", clip)
        for effects in ((), (308,), (307,), (306,), (305,)):
            for sigil, boosted in ((0, 0), (1, 0), (1, 1)):
                put(HUNTER + 172, "3f", 11, 19, 32)
                vm.reg_write(arm.UC_ARM_REG_R6, HUNTER)
                vm.reg_write(arm.UC_ARM_REG_R7, mode)
                vm.reg_write(arm.UC_ARM_REG_SP, STOP - 64)
                vm.emu_start(0x817DF6F3, 0x817DF926, count=2500)
                assert vm.reg_read(arm.UC_ARM_REG_PC) == 0x817DF926
                delta = 0
                if clip == 1004 and local:
                    delta = max(sigil, 2.5 * boosted) + int(weapon == 4 and mode == 2 and 305 in effects)
                actual = struct.unpack("<3f", vm.mem_read(HUNTER + 172, 12))
                assert actual == (11 + 2 * delta, 19, 32 - delta), (mode, effects, sigil, boosted, actual)
    print("Vita 817DF4BC: SnS +20%, sigil +20%, both +40%, local, clip and rank gates passed")


def gu(args, reverse, flavor):
    from verify_style import SAVE, load_registered_style
    from verify_skills import selected_styles

    def load_style(g):
        g.inline_hooks |= {0x116D464}
        nro = PAIR.parent / "sword-shield-extreme/sword_shield_extreme.nro"
        desc = load_registered_style(g, nro, base=0xA400000)
        g.sns_tick = g.style_update(desc)

    g = menu.start(args, reverse, flavor, initialize=load_style)
    select_character(g, 0)
    actor, eq, peer = hunters(g)
    g.put(g.get(0x1885B58) + 32, peer)
    g.put(actor, 0x174A354)
    g.put(peer, 0x174A354)
    _, change, rank = api(g)

    def put(address, fmt, *values):
        g.cpu.mem_write(address, struct.pack("<" + fmt, *values))

    # Keep the actual GU entry, Forge detour and trampoline. Substitute only
    # the raw motion with a known 3D step. Start from a nonzero world position.
    assert 0x281F00 in g.hooks
    put(0x281F08, "2I", 0xECBD8B04, 0xE8BD88F0)
    g.cpu.ctl_remove_cache(0x281EF8, 0x281F10)
    steps = []

    def root(cpu, *_):
        hunter = cpu.reg_read(arm.UC_ARM_REG_R4)
        steps.append(hunter)
        put(hunter + 64, "3f", 21, 26, 27)

    g.cpu.hook_add(UC_HOOK_CODE, root, begin=0x281F08, end=0x281F08)
    put(eq + 1236, "B", 1)
    # 2E5810 should route all three states to 5004 before movement.
    put(actor + 10057, "B", 1)
    for slot in (0, 16, 30):
        put(actor + 9478, "H2xH", 2, slot)
        put(actor + 5, "B", 0)
        setter = 0x281D08 if slot == 30 else 0x281B4C
        assert g.run(0x2E5810, actor, until=setter) == actor
        assert g.cpu.reg_read(arm.UC_ARM_REG_R1) == 5004
    put(actor + 28, "f", 2.)
    put(actor + 5088, "f", 900.)
    put(actor + 1284, "f", 240.)
    g.put(actor + 240, g.alloc(128))
    g.put(actor + 1188, 1)
    g.put(actor + 5068, 1)
    inputs = g.alloc(40)
    setter = dict(menu.skills.symbols(
        PAIR / "target/armv7a-none-eabi/release/libpaired_weapons.so", menu.BASE))["flavor_set"]

    def frame(extra, group=2, slot=30, drawn=1, owner=actor, tick=False):
        put(owner + 9478, "H2xH", group, slot)
        put(owner + 10057, "B", drawn)
        put(owner + 64, "3f", 11, 19, 32)
        if tick:
            assert g.run(g.sns_tick, owner, inputs) == 0xFFFFFFFF
        steps.clear()
        g.run(0x281EF8, owner)
        assert steps == [owner], (steps, owner)
        actual = struct.unpack("<3f", g.cpu.mem_read(owner + 64, 12))
        assert actual == (21 + 2 * extra, 26, 27 - extra), (group, slot, extra, actual)

    for sigil in ((0, 1, 0) if flavor else (0,)):
        assert bool(g.run(setter, 65, sigil)) == flavor
        if flavor:
            assert g.run(setter, 6, sigil)  # SnS weapon day never adds movement
        for raw in (0, 1, 2, 3, 4):
            assert change(1, raw)
            assert rank(1) == raw
            extra = sigil + int(raw == 4)
            for style in range(6):
                put(eq + 1241, "B", style)
                for slot in (0, 16, 30):
                    frame(extra, slot=slot)
            frame(0, drawn=0)
            frame(0, owner=peer)
        g.files[SAVE] = selected_styles(g, {1: 14})
        select_character(g, 0)
        for slot in (0, 16, 30):
            frame(1 + sigil, slot=slot, tick=True)
        for group, slot in ((1, 6), (2, 1), (2, 2), (32, 0), (16, 13),
                            *((16, 0x8000 + i) for i in (2, 36, 47, 53, 54, 57))):
            frame(0, group, slot)
        put(eq + 1236, "B", 7)
        frame(0)
        put(eq + 1236, "B", 1)
        select_character(g, 1)
        frame(0)
        select_character(g, 0)
        frame(1 + sigil)
        g.files.pop(SAVE, None)
        select_character(g, 0)
    print(f"GU SnS walk, sprint, evades, all ranks, peer, slot and style gates passed, "
          f"reverse={reverse}, flavor={flavor}", flush=True)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("vita", type=Path)
    parser.add_argument("dat", type=Path)
    parser.add_argument("--plugin", type=Path, default=PAIR / "paired_weapons.nro")
    parser.add_argument("--skills", type=Path, default=menu.skills.PLUGIN)
    args = parser.parse_args()
    source(args.vita, args.dat)
    for reverse in (False, True):
        for flavor in (False, True):
            gu(args, reverse, flavor)
