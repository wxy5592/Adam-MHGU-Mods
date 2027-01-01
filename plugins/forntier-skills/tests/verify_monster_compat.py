"""GU 1.4, real bridge and gear detours, and water's 89-code-site preflight."""
import argparse
import struct
import sys
from pathlib import Path
from unicorn import UC_HOOK_CODE, UC_HOOK_INTR, arm_const

sys.path.insert(0, str(Path(__file__).parent))
import verify_skills as skills
from verify_style import MANAGER, api_for, boot, hunters, select_character
import futai
import gap
import kenshin
from lion import tick, write


NX = Path("romfs/nativeNX/plugins")
WATER = 0xA000000
OLD = (0x11B88CC, 0x2A309C)
NEW = {0x11B4E48, 0x11B4EC4, 0x2A30A8}


def check_water(g, data):
    # The plugin uses Recomp's fixed +0x200000 even though the fixture
    # loads main.elf at zero. Mirror each pair temporarily, including any
    # real guest branches already installed by the tested components.
    rows = [struct.unpack_from("<3I", data, 0x227360 + 12*i) for i in range(89)]
    assert {site for site, _, _ in rows} >= set(OLD)
    original = {site: bytes(g.cpu.mem_read(site, 8)) for site, _, _ in rows}
    displaced = {site: bytes(g.cpu.mem_read(site+0x200000, 8)) for site in original}
    try:
        for site, x, y in rows:
            assert original[site] == struct.pack("<II", x, y), hex(site)
            g.cpu.mem_write(site+0x200000, original[site])
        check = WATER + 0xAB620
        assert g.run(check) == 1
        for site in OLD:
            g.cpu.mem_write(site+0x200000, struct.pack("<II", 0xE51FF004, WATER))
            assert g.run(check) == 0 and f"mismatch +{site:x}" in g.logs[-1][1]
            g.cpu.mem_write(site+0x200000, original[site])
        assert g.run(check) == 1
    finally:
        for site, saved in displaced.items():
            g.cpu.mem_write(site+0x200000, saved)
    print("Water 89 original instruction pairs and both negative controls passed")


def game(args, water_check=False, reverse=False, corrupt=False, early=False, arrows=False,
         query_plugins=None, tamper=None, expect_refusal=False):
    g = boot(skills.ELF, None, order=())
    g.symbols = dict(skills.symbols())
    g.put(0x188C76C, MANAGER)
    chains = {}
    fixture_hook = g.hook

    def hook(ret, site, dest, saved):
        # A later detour calls its predecessor via the displaced literal
        # branch. Do not let separate Unicorn callbacks mask the outer hook.
        if site in g.traps:
            # The fixture's in-memory save manager is itself a host stub.
            return fixture_hook(ret, site, dest, saved)
        if saved:
            tramp = g.alloc(16)
            g.cpu.mem_write(tramp, bytes(g.cpu.mem_read(site, 8))
                            + struct.pack("<II", 0xE51FF004, site+8))
            g.put(saved, tramp)
            g.trampolines[site] = g.originals[site] = tramp
        chains.setdefault(site, []).append(dest)
        g.hooks[site] = dest
        g.cpu.mem_write(site, struct.pack("<II", 0xE51FF004, dest))
        g.cpu.mem_write(ret, bytes(24))
        return ret

    g.hook = hook
    plugins = [
        (args.mods / "0-mhgu-sdk" / NX / "mhgu-sdk.nro", 0x9000000),
        (args.mods / "Adam-0-SDK" / NX / "adam-sdk.nro", 0x9C00000),
        (skills.PLUGIN, skills.BASE),
        (args.mods / "Adam-2-边境技能" / NX / "frontier-skills.nro", 0x9D00000),
        (args.mh3g / NX / "00-legacy-monster-bridge.nro", 0x9E00000),
        (args.mh3g / NX / "01-mhgu-water-runtime.nro", WATER),
    ]
    if query_plugins is None:
        query_plugins = [(args.x / NX / "hc_espinas_gear.nro", 0xA400000)]
    plugins.extend(query_plugins)
    x = int(any(path.name == "hc_espinas_gear.nro" for path, _ in query_plugins))
    if arrows:
        plugins.append((args.elements, 0xA700000))
    ex = [g.load(path, base, {"mhgu_sdk_runtime_wait_for_host": lambda *_: 0})
          for path, base in plugins]
    text = {base: struct.unpack_from("<I", path.read_bytes(), 0x24)[0]
            for path, base in plugins}

    def query(cpu, number, _):
        pc = cpu.reg_read(arm_const.UC_ARM_REG_PC)
        assert number == 2 and g.get(pc - 4) == 0xEF000006, (hex(pc), number)
        base = cpu.reg_read(arm_const.UC_ARM_REG_R2)
        info = cpu.reg_read(arm_const.UC_ARM_REG_R0)
        cpu.mem_write(info, struct.pack("<QQ6I", base, text[base], 3, 0, 5, 0, 0, 0))
        cpu.reg_write(arm_const.UC_ARM_REG_R0, 0)

    g.cpu.hook_add(UC_HOOK_INTR, query)
    if corrupt:
        g.put(plugins[6][1] + 0x40, 0)
    # Isolate registration from unrelated forge recipes and quest resources.
    g.romfs.clear()
    g.skill_exports, g.registration_exports = ex[2:4]
    if early:
        ex = ex[:2] + ex[:3:-1] + ex[2:4]
    elif arrows:
        ex = ex[:4] + ex[-1:] + ex[4:-1]
    elif reverse:
        ex = ex[:4] + ex[:3:-1]
    for cb in ("forge_onLoad", "forge_onInit", "forge_onUpdate"):
        if cb == "forge_onUpdate" and tamper:
            tamper(g)
        for exports in ex:
            if cb in exports:
                g.run(exports[cb], MANAGER)
    if early:
        assert any("SDK refused event for 176ad0" in line for _, line in g.logs)
        assert 0x170A98 not in chains and 0x16DC78 not in chains
        assert len(chains[0x176AD0]) == 2  # No competing skill fallback.
        return
    if corrupt:
        assert len(chains[0x2864C4]) == 1 and len(chains[0x173944]) == 2
        for site in ("2864c4", "173944"):
            assert any(f"signature mismatch at {site}" in line for _, line in g.logs)
        return
    g.chains = chains
    if expect_refusal:
        assert len(chains[0x2864C4]) == len(query_plugins)
        assert len(chains[0x173944]) == 2 + x
        assert any("signature mismatch at 2864c4" in line for _, line in g.logs)
        disabled = [line for _, line in g.logs if "disabled, missing event mask" in line]
        assert len(disabled) == 64 and all(line.endswith("mask 0x400") for line in disabled)
        return g
    assert not any("disabled" in text or "mismatch" in text for _, text in g.logs), g.logs
    assert NEW <= g.hooks.keys() and not g.hooks.keys() & set(OLD)
    assert len(chains[0x173944]) == 2 + x
    assert len(chains[0x2864C4]) == 1 + len(query_plugins)
    if water_check:
        check_water(g, plugins[5][0].read_bytes())
    select_character(g, 0)
    g.actor, g.eq, g.remote = hunters(g)
    g.skill_resume = 0x176AD0
    return g


def arrow(args, identifier, expected, rows):
    g = game(args, arrows=True)
    api_for(g, b"adam::TrioArrowV1", b"TAR1")
    eqm = api_for(g, b"mhgu::EquipmentManagerV1", b"EQM1")
    seen = []

    def before(g, h, z):
        futai.strike(10, 12, element=16)(g, h, z)
        write(g, g.eq+834, "H", 1)

        # Only the EQM1 slot is a fixture. The real TAR1 provider verifies
        # the 3G bridge and GU uses actual 176AD0 elemental arithmetic.
        def slot(actor, kind, preview, out, *_):
            if actor != g.actor or kind or preview:
                return 0
            write(g, out, "Bx4H", 0, 10, identifier, 1, 1)
            return 1

        g.stub(g.get(eqm+24), slot)

        def record(cpu, addr, *_):
            seen.append((addr, cpu.reg_read(arm_const.UC_ARM_REG_R0), g.get(h+72)))

        for pt in (0x176F50, 0x176FE0, 0x17706C):
            g.cpu.hook_add(UC_HOOK_CODE, record, begin=pt, end=pt)

    kenshin.settlement(g, case=(False, 10, 16, 0, (expected,)), before=before)
    assert seen == rows and g.get(g.actor+12320+72) == 16, (identifier, seen)
    print(f"E501 bow {identifier}, {expected} damage, restored fire bit passed")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mods", type=Path)
    parser.add_argument("mh3g", type=Path)
    parser.add_argument("x", type=Path)
    parser.add_argument("--elements", type=Path,
                        default=skills.ROOT.parent / "frontier-elements/target/compat3g/frontier_elements.nro")
    args = parser.parse_args()
    game(args, corrupt=True)
    print("A different gear build ID is rejected at both queries")
    game(args, early=True)
    print("Monster plugins before the initial HXR1 claim trigger the SDK rejection, no legacy fallback")
    for reverse in (False, True):
        g = game(args, reverse=reverse)
        gap.setup(g)
        gap.weapon(g, 10)
        gap.choose(g)
        tick(g)
        write(g, g.gap+12, "f", 30.)
        gap.charge(g, (48, 96, 144))
        print(f"E523 with X, reverse={reverse}, charge 48/96/144 passed")
    for flag in (16, 32, 64, 128, 512):
        g = game(args, flag == 16, reverse=flag in (32, 128))
        kenshin.settlement(g, case=(False, 0, flag, 0, (43, 8)),
                           before=futai.strike(0, element=flag))
        print(f"E501 + E525 with 3G and X, element {flag:#x}, 43+8 passed")
    arrow(args, 25103, 70, [(0x176F50, 4, 0x290), (0x176FE0, 4, 0x290), (0x17706C, 2, 0x290)])
    arrow(args, 25245, 68, [(0x176F50, 4, 0x90), (0x17706C, 4, 0x90)])
    arrow(args, 25244, 65, [(0x176F50, 5, 0x10)])


if __name__ == "__main__":
    main()
