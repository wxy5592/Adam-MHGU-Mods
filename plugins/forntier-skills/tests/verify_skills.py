"""Replay the packaged plugin in GU 1.4. All save files are in memory."""
import argparse
import os
from collections import Counter
from importlib import import_module
from pathlib import Path
import struct
import sys
from unicorn import UC_HOOK_CODE, arm_const as arm

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "great-sword-extreme/tests"))
sys.path.insert(0, str(ROOT.parent / 'adam-sdk-runtime/tests'))
import adam
from verify_style import MANAGER, boot, hunters, select_character
sys.path.insert(0, str(ROOT / "tests"))

# The enhanced SDK starts at 09000000 and now exceeds 2 MiB including BSS.
BASE = 0x9300000
PLUGIN = ROOT / "dist/Adam-1-战斗组件/romfs/nativeNX/plugins/frontier-combat.nro"
REGISTRATION = Path(os.environ.get("FSK_REPLAY_REGISTRATION",
                        ROOT / "dist/Adam-2-边境技能/romfs/nativeNX/plugins/frontier-skills.nro"))
BUILD = Path(os.environ.get("FSK_REPLAY_BUILD", ROOT))
if "FSK_REPLAY_BUILD" in os.environ:
    PLUGIN = BUILD / "frontier_skills.nro"


def selected_styles(g, styles):
    """Seed the active SDK format. Migrating V1 clears selected custom styles."""
    import json
    from verify_style import character_save
    if 0x7182F4 in g.hooks:
        data = {"weapon_styles": {k: {"selected": v} for k, v in styles.items()}}
        return json.dumps({"version": 2, "slot": 0, "data": data}).encode()
    return character_save(styles)


def load_registration(g):
    exports = g.registration_exports = g.load(REGISTRATION, 0x9D00000, getattr(g, "registration_host", None))
    for name in ("forge_onLoad", "forge_onInit"):
        g.run(exports[name], MANAGER)

ELF = (ROOT.parents[1] / "mhgu/main.elf").read_bytes()
LION = {0x17260C, 0x16BEA0, 0x2F0F04, 0x2EECC4, 0xE3FF8}
GOUHOU = {0x2F0F04, 0x2F1918}
IMMUNITY = {0x2F0F04, 0x2864C4}
SHUREN = {0x2B76CC, 0x203C44, 0x203C68, 0x17260C, 0x16BEA0} | IMMUNITY
UDEKI = {0x2864C4, 0x29BF34, 0x2F0C9C}
KENSHIN = {0xE0DA0, 0x2AD2D8, 0x2864C4, 0x176AD0, 0x17260C}
ADAPT = {0x176AD0, 0x16DC80, 0x1786A4, 0x177554}
KAIKI = {0xE3FF8, 0x176AD0, 0x2ACFB8, 0x2B76CC, 0x16DC80, 0x177554, 0x1786A4}
GAROU = {0x178AF4, 0xE3FF8, 0x2864C4, 0x203C44, 0x203C68, 0x17260C}
DISPLAY = {0x9D89C, 0x177554, 0x1770AC}
BATSUNOU = {0x2864C4, 0x29BF34, 0x2A5CBC}
FUTAI = {0x173944, 0xE3FF8, 0xE0DA0, 0x2F0C9C, 0x178AF4, 0x176AD0, 0x16DC80, 0x1786A4, 0x17260C, 0x203C44, 0x203C68}
THUNDER = {0x176AD0, 0x16DC80, 0x1786A4, 0x17260C, 0x2EECC4, 0x2EE5B8, 0x2EE9C4,
           0x203C44, 0x203C68, 0x29BF34, 0x2864C4, 0x2F0F04}
KATSU = {0x176AD0, 0xE3FF8, 0x17260C, 0x16BEA0, 0x2F0F04, 0x203C44, 0x203C68, 0x2F0C9C, 0x2A3E50}
MOUSHIN = {0x2A3E50, 0x176AD0, 0x2EE5B8, 0x2EE9C4, 0x17260C, 0xE3FF8, 0x2864C4, 0x2A5CBC}
MOUSHIN_OPTIONAL = {0x2A5C2C, 0x2A59E0, 0x62DF30}
FORTRESS = {0x2F2D68, 0x2F4A2C, 0x11B0A44}
AXE = {0x11A7968, 0xE3FF8, 0x2A3E50, 0x17260C, 0x2B76CC, 0x176AD0, 0x2EE5B8, 0x2864C4, 0x2F1918}
GREAT = {0x11681DC, 0xE3FF8, 0x2EE5B8, 0x2EE9C4, 0x2F0888, 0x17260C, 0x17C11C,
         0x2AD2D8, 0x2864C4, 0x2F1918}
LONG = {0x2A3054, 0x2A30A8, 0xE3FF8, 0x2AD2D8, 0x2864C4, 0x2F1918}
GUNLANCE = {0x11B0A44, 0xE3FF8, 0x2864C4, 0x2F1918}
LANCE = {0x1177160, 0x2F0C9C, 0x2B76CC, 0x176AD0, 0xE3FF8, 0x2864C4, 0x2F1918}
BOW_ARC = (0x11B4E48, 0x11B4EC4, 0x11B7C24)
BOW = {*BOW_ARC, 0x17260C, 0x17C11C, 0xE3FF8, 0x2F1918}
HORN = {0x11C4D70, 0xE3FF8, 0x2864C4, 0x2F1918}
TRAVEL = 0x281F00  # Optional, shared with the weapon host.
SITES = {TRAVEL, 0x2AD4F4} | MOUSHIN_OPTIONAL | HORN | BOW | LANCE | LONG | GREAT | AXE | {0x2F42D0} | FORTRESS | MOUSHIN | {0x2F0888} | THUNDER | FUTAI | BATSUNOU | DISPLAY | GAROU | ADAPT | KAIKI | KENSHIN | UDEKI | {0x2EE5B8, 0x2EE9C4, 0x17C11C, 0x176AD0} | LION | GOUHOU | IMMUNITY | SHUREN


def symbols(path=None, base=BASE):
    """Local symbols are kept in the matching build ELF, never required in game."""
    so = (path or BUILD / "target/armv7a-none-eabi/release/libfrontier_skills.so").read_bytes()
    offset, = struct.unpack_from("<I", so, 32)
    stride, count = struct.unpack_from("<HH", so, 46)
    sections = [struct.unpack_from("<10I", so, offset + i * stride) for i in range(count)]
    for _, kind, _, _, pos, length, link, _, _, size in sections:
        if kind != 2:
            continue
        strings = sections[link][4]
        for i in range(pos, pos + length, size):
            name, value = struct.unpack_from("<II", so, i)
            start = strings + name
            yield so[start:so.index(0, start)].decode(), base + value


def hit_services(g):
    from verify_style import api_for
    result = {}
    for site, name, tag in ((0x176AD0, b"mhgu::HunterHitResolverV1", b"HXR1"),
                            (0x16DC80, b"mhgu::HunterHitExtensionsV1", b"HXE1")):
        try:
            api = api_for(g, name, tag)
        except AssertionError:
            continue
        result[site] = g.get(api)
    return result


def start(provider=None, files=None, reverse=False, purple_path=None, register=True,
          missing=None, preceding=0, rejected=None,
          fixture_sites=None, paired=None, sdk_hook=None, utilities=None, registration_host=None):
    assert PLUGIN.read_bytes() == (BUILD / "frontier_skills.nro").read_bytes(), "repackage first"
    g = boot(ELF, None, order=())
    if registration_host:
        g.registration_host = registration_host(g)
    g.inline_hooks = g.inline_hooks | SITES
    g.grid_hooks = g.grid_hooks | SITES
    if paired:
        pair_sites = {0x5B91E8, 0x1781E4, 0x71808C, 0x2AD290, 0x16C0C8, 0x178864,
                      0x178038, 0x1748B0, 0x29B8D4, 0x27A864, 0x57F558, 0x307F20}
        g.inline_hooks |= pair_sites | {0x2AD288, 0x170968, 0x9D6F8}
        g.grid_hooks |= pair_sites | {0x2AD288, 0x16C0C0, 0x17885C, 0x170968, 0x9D6F8}
    if files:
        g.files.update(files)
    g.symbols = dict(symbols())
    g.put(0x188C76C, MANAGER)
    if utilities:
        import utilities_display
        utilities_display.prepare(g, utilities, reverse)
    if purple_path:
        import purple
        if not reverse:
            purple.install(g, purple_path, register=register)
    # The SDK now owns the shared E3FF8 trampoline. Its import is resolved
    # on load, while the first subscriber installs the hook later.
    install, attempts = g.hook, Counter()

    def count_hook(ret, addr, detour, saved):
        attempts[addr] += 1
        if addr == rejected:
            g.put(saved, 0)
            return 0
        return install(ret, addr, detour, saved)

    g.hook = count_hook
    adam.load(g)
    if not reverse:
        load_registration(g)
    g.hook = install
    order = [(PLUGIN, BASE)]
    if paired:
        sys.path.append(str(ROOT.parent / 'paired-weapons/tests'))
        import components
        components.load(g)
        order.append((paired, 0x9400000))
    if provider:
        order.insert(0, (provider, 0x9000000))
    if reverse:
        # Content loads before its SDK, but registration and the first frame
        # run after all forge_onInit callbacks have returned.
        g.hook = count_hook
        early = g.load(PLUGIN, BASE, {"mhgu_sdk_runtime_wait_for_host": lambda *_: 0})
        for callback in ("forge_onLoad", "forge_onInit"):
            g.run(early[callback], MANAGER)
        g.hook = install
        order = [row for row in reversed(order) if row[0] != PLUGIN] + [(PLUGIN, BASE)]
    for path, base in order:
        before = set(g.hooks)
        if path == PLUGIN:
            g.hook = count_hook
            services = hit_services(g)
            if services:
                g.inline_hooks |= {0x170968, 0x9D6F8}
                g.grid_hooks |= {0x170968, 0x9D6F8}
            claims = []
            if 0x176AD0 in services:
                # Observe the actual owner sent to HXR1, independent of
                # compiler symbol names or link-time optimization.
                claim = services[0x176AD0]
                g.cpu.hook_add(UC_HOOK_CODE, lambda cpu, *_: claims.append(
                    cpu.reg_read(arm.UC_ARM_REG_R0)), begin=claim, end=claim)
            if rejected in services:
                g.stub(services[rejected], lambda *_: 0)
        if path == PLUGIN and missing:
            bad = 0x16DC78 if missing == 0x16DC80 and missing in services else missing - preceding
            original = g.get(bad)
            g.put(bad, 0xE1A00000)
        ex = early if reverse and path == PLUGIN else g.load(path, base, {
            **({"forge_hook_create": sdk_hook(g)} if path == provider and sdk_hook else {}),
            "mhgu_sdk_runtime_wait_for_host": lambda *_: 0,
        })
        for callback in ("forge_onLoad", "forge_onInit", "forge_onUpdate"):
            if path == PLUGIN and reverse:
                if callback != "forge_onUpdate":
                    continue
                load_registration(g)
            if callback in ex:
                g.run(ex[callback], MANAGER)
        added = set(g.hooks) - before
        if path == PLUGIN:
            g.hook = install
            g.skill_exports = ex
            active = SITES
            if missing:
                g.put(bad, original)
            unavailable = missing or rejected
            if fixture_sites is not None:
                # Temporary registries have different subscribers from the release build.
                assert fixture_sites <= SITES
                active = fixture_sites
            elif rejected == 0x2864C4:
                # The shared skill query is attached on first update. All
                # earlier hooks remain installed but listeners requiring
                # Resistance stay unavailable. Preflight mismatches still
                # prevent the original dependent registrations entirely.
                active = SITES - {rejected}
            elif unavailable:
                reflect = {0x2EE5B8, 0x2EE9C4, 0x17C11C}
                lion = LION | {0x2EE5B8, 0x2EE9C4, 0x176AD0}
                active = set()
                # A valid weapon root still needs *all* of its shared sites.
                # E288 survives without the other Gouhou children, E293 can
                # be owned by Long Sword without Kenshin, etc.
                for root in (AXE, GREAT, LONG, GUNLANCE, LANCE, BOW, HORN):
                    if unavailable not in root:
                        active |= root
                if rejected == 0x2A30A8 and rejected in LONG:
                    active.add(0x2A3054)
                if rejected in BOW_ARC:
                    active.update(BOW_ARC[:BOW_ARC.index(rejected)])
                if unavailable not in (0x2AD4F4, 0x2864C4, 0x17260C):
                    active.add(0x2AD4F4)
                if unavailable not in (0x2F42D0, 0x2864C4):
                    active.add(0x2F42D0)
                if unavailable not in FORTRESS | BATSUNOU | UDEKI:
                    active |= FORTRESS
                elif rejected in FORTRESS:
                    order_guard = [0x2F2D68, 0x2F4A2C, 0x11B0A44]
                    active.update(order_guard[:order_guard.index(rejected)])
                if unavailable not in KATSU:
                    active |= KATSU
                if unavailable not in MOUSHIN:
                    active |= MOUSHIN | (MOUSHIN_OPTIONAL - {unavailable})
                if unavailable not in reflect:
                    active |= reflect | ({0x176AD0} - {unavailable})
                dodge = {0x17260C, 0x2EECC4, 0x2EE5B8, 0x2EE9C4}
                for required in (dodge | {0xE3FF8}, dodge | {0x17C11C, 0x2AD2D8}):
                    if unavailable not in required:
                        active |= required
                if unavailable not in lion:
                    active |= lion
                if unavailable not in GOUHOU:
                    active |= GOUHOU
                if unavailable not in IMMUNITY:
                    active |= IMMUNITY
                if unavailable not in UDEKI:
                    active |= UDEKI
                if unavailable not in BATSUNOU:
                    active |= BATSUNOU  # E497 does not require Health.
                if unavailable not in ADAPT:
                    active |= ADAPT | (DISPLAY - {unavailable})
                if unavailable not in KAIKI:
                    active |= KAIKI
                    active |= DISPLAY - {unavailable}
                elif rejected in (0x16DC80, 0x177554, 0x1786A4) or (
                        missing == 0x16DC80 and missing in services):
                    active.add(0x2ACFB8)
                    if rejected in (0x177554, 0x1786A4):
                        active.add(0x16DC80)
                    if rejected == 0x1786A4:
                        active.add(0x177554)
                # E492 has no second hit and needs neither Damage nor Stats.
                first = KENSHIN - {0x176AD0}
                if unavailable not in first:
                    active |= first
                if unavailable not in KENSHIN:
                    active |= KENSHIN | (DISPLAY - {unavailable})
                elif rejected == 0x2AD2D8:
                    active.add(0xE0DA0)
                if unavailable not in (0x2B76CC, 0x176AD0):
                    active |= {0x2B76CC, 0x176AD0}
                if unavailable not in THUNDER:
                    active |= THUNDER
                # Gap shares travel independently of the thunder hit-row and evade hooks.
                if unavailable not in (0x176AD0, 0x17260C, 0x2864C4, TRAVEL):
                    active.add(TRAVEL)
                if unavailable not in FUTAI:
                    active |= FUTAI
                if unavailable not in GAROU:
                    active |= GAROU
                if unavailable not in SHUREN:
                    active |= SHUREN
                elif rejected in (0x203C44, 0x203C68):
                    # A late Forge rejection leaves earlier trampolines installed.
                    # The incomplete subscription must stay silent at these sites.
                    active.add(0x2B76CC)
                    if rejected == 0x203C68:
                        active.add(0x203C44)
                # Forge rejection of Unguarded happens after the preceding
                # mitigation hook was installed. Preflight failure is earlier.
                if rejected == 0x2F0F04:
                    active.add(0x16BEA0)
                # Visual transport has its own subscription, even when E252
                # and E528 both lack the resistance hook.
                if unavailable == 0x2864C4 and "lion_emit" in g.symbols:
                    active |= {0x203C44, 0x203C68, 0x17260C}
                if unavailable not in (0x2EE5B8, 0x2EE9C4, 0x17C11C, 0x17260C, 0x2F0888):
                    active.add(0x2F0888)
            if provider and "reflect_emit" in g.symbols:
                active = active | {0xC90380, 0xA9958C, 0xA9A280}
            active = active - (before & {TRAVEL})
            if services:
                assert not g.hooks.keys() & services.keys()
                if 0x176AD0 in services and 0x176AD0 in active:
                    assert 0x170A98 in g.hooks and len(claims) == 1
                if 0x16DC80 in services and 0x16DC80 in active:
                    assert {0x170A98, 0x16DC78} <= g.hooks.keys()
                active = active - services.keys()
                added -= {0x170A98, 0x16DC78, 0x170968, 0x9D6F8, 0x177290, 0x177334}
            # Focused skill tests may substitute the GU continuation, while
            # settlement tests always go through GU 170968 and the SDK owner.
            g.skill_contact = claims[0] if claims and unavailable != 0x176AD0 else 0x176AD0
            g.skill_resume = g.trampolines.get(0x176AD0, 0x176AD0)
            assert added == active, (list(map(hex,added-active)),list(map(hex,active-added)), g.logs)
            expected = active | ({rejected} if rejected in SITES and rejected not in services else set())
            g.skill_attempts = attempts
            assert attempts == Counter(expected), (attempts, expected)
        else:
            shared = {TRAVEL} if path == paired else set()
            assert not any(abs(i - j) < 8 for i in added - shared for j in SITES)
    if paired:
        if 0x16DC80 in services:
            pair_sites.remove(0x1781E4)
            assert 0x1781E4 not in g.hooks and 0x16DC78 in g.hooks
        assert pair_sites <= set(g.hooks), pair_sites - g.hooks.keys()
    if provider and "reflect_emit" in g.symbols:
        assert 0xC90380 in g.hooks
    if purple_path and reverse:
        purple.install(g, purple_path, register=register)
    if utilities and not reverse:
        utilities_display.load(g, utilities)
    assert 0x5CB4DC not in g.hooks
    assert not g.io_mount and not g.opened
    if provider:
        select_character(g, 0)
    g.actor, g.eq, g.remote = hunters(g)
    g.reboot = lambda data: start(provider, dict(data), reverse, purple_path, register)
    return g


def verify_switch(g):
    import menu
    seen = []
    g.stub(g.symbols["frontier_reflect"], lambda actor, radius, *_: seen.append((actor, radius)))
    callback = g.symbols["skills_on_guard"]
    g.run(callback, g.actor)
    assert not seen
    menu.set_enabled(g, True)
    g.run(callback, g.actor)
    expected = [(g.actor, struct.unpack("<I", struct.pack("<f", 300.0))[0])]
    assert seen == expected
    menu.set_enabled(g, False)
    g.run(callback, g.actor)
    assert seen == expected
    print("Confirmed menu choice gates reflection at radius 300")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", nargs="?", type=Path)
    parser.add_argument("--paired", type=Path, help="also exercise paired-weapons debit hooks")
    parser.add_argument("--long-sword", type=Path, help="matching long_sword_extreme.nro")
    parser.add_argument("--purple", type=Path, help="also test the Options submenu with Purple-lib r34")
    parser.add_argument("--utilities", type=Path, help="replay MHGU Utilities with its standard SDK")
    parser.add_argument("--dps", type=Path, help="replay mhgu_dps_meter.nro with MHGU Utilities")
    parser.add_argument("--recomp", type=Path, help="also replay MHGURecomp 0.22.1 / 0.22.4 hit sync offline")
    parser.add_argument("--only", choices=["gap", "ammo_save", "vampire", "adapt", "evasion", "encho", "shifuku", "makunashi", "encourage", "katsu", "moushin", "thunder", "futai", "batsunou", "zetsurin", "garou", "guard", "menu", "hit", "switch", "lion", "gouhou", "immunity", "lion_resistance", "shuren", "udeki", "kenshin", "kaiki", "charge_power", "utilities"])
    args = parser.parse_args()
    if args.dps and not args.utilities:
        parser.error("--dps needs --utilities")
    if args.utilities:
        if not args.sdk or args.only not in (None, "utilities"):
            parser.error("--utilities needs a matching SDK and the utilities or full replay")
        import utilities_display
        utilities_display.verify(args)
        if args.only:
            return
    elif args.only == "utilities":
        parser.error("--only utilities needs --utilities")
    if args.paired and (not args.sdk or args.only not in (None, "gap", "adapt", "evasion", "katsu", "moushin", "thunder", "futai", "zetsurin", "garou", "kenshin", "kaiki", "charge_power")):
        parser.error("--paired needs an SDK and the gap, adapt, evasion, moushin, thunder, futai, zetsurin, garou, kenshin, kaiki or charge_power replay")
    if args.long_sword and (not args.sdk or args.only not in (None, "guard")):
        parser.error("--long-sword needs an SDK and the guard replay")
    if args.purple and args.only not in (None, "menu"):
        parser.error("--purple needs the menu replay")
    if args.recomp and args.only not in (None, "adapt", "thunder", "futai", "hit", "charge_power", "garou"):
        parser.error("--recomp needs the adapt, hit, thunder, futai, garou or charge_power replay")
    for name in ([args.only] if args.only else ["menu", "gap", "ammo_save", "vampire", "adapt", "evasion", "encho", "shifuku", "makunashi", "encourage", "katsu", "moushin", "thunder", "futai", "batsunou", "zetsurin", "garou", "guard", "hit", "switch", "lion", "gouhou", "immunity", "lion_resistance", "shuren", "udeki", "kenshin", "kaiki", "charge_power"]):
        if name == "shifuku":
            import_module(name).matrix(args.sdk)
            print(name, "passed")
            continue
        g = start(args.sdk)
        if name == "switch":
            verify_switch(g)
        else:
            module = import_module(name)
            assert module.sites <= SITES
            if name == "hit":
                module.verify(g, both=True)
                if args.sdk and "reflect_emit" in g.symbols:
                    import reflect_fx
                    for reverse in (False, True):
                        reflect_fx.verify(start(args.sdk, reverse=reverse))
            else:
                module.verify(g)
            if name == "gap":
                module.matrix(args.sdk, args.paired)
            if name == "encho":
                module.unavailable(args.sdk)
            if name in ("ammo_save", "vampire", "makunashi"):
                module.matrix(args.sdk)
            if name in ("encho", "encourage", "katsu", "zetsurin", "gouhou", "immunity", "shuren", "udeki", "kenshin"):
                module.verify_peers(start(args.sdk), start(args.sdk, reverse=True))
            if name == "adapt" and args.sdk:
                module.matrix(args.sdk, args.paired, args.recomp)
                if "lion_emit" in g.symbols:
                    module.visuals(args.sdk)
            if name == "evasion":
                module.counter(start(args.sdk, reverse=True))
                module.counter(start(args.sdk), transfer=True)
                module.overlap(args.sdk)
                if args.sdk:
                    module.matrix(args.sdk, args.paired)
                    module.unavailable(args.sdk)
                if args.sdk and "lion_emit" in g.symbols:
                    module.visuals(args.sdk)
            if name == "encourage":
                module.extras(args.sdk, "lion_emit" in g.symbols)
            if name == "katsu":
                module.matrix(args.sdk, args.paired, "lion_emit" in g.symbols)
            if name == "batsunou":
                module.peers(start(args.sdk), start(args.sdk, reverse=True))
                module.legacy(start(args.sdk))
                import zetsurin
                zetsurin.unavailable(start(args.sdk, missing=0x29BF34))
            if name == "zetsurin":
                module.unavailable(start(args.sdk, rejected=0x2864C4))
                module.unavailable(start(args.sdk, rejected=0x2A5CBC))
                module.with_garou(start(args.sdk))
                if args.paired:
                    for reverse in (False, True):
                        module.verify(start(args.sdk, paired=args.paired, reverse=reverse))
            if name in ("garou", "futai", "thunder", "moushin"):
                module.matrix(args.sdk, args.paired, args.recomp)
            if name == "moushin":
                import menu
                from lion import tick
                for site in MOUSHIN_OPTIONAL:
                    for error in (dict(missing=site), dict(rejected=site)):
                        partial = module.setup(start(args.sdk, **error))
                        assert site not in partial.hooks and (MOUSHIN_OPTIONAL - {site}) <= partial.hooks.keys()
                        menu.set_moushin(partial)
                        module.gp(partial, 20)
                        tick(partial)
                        assert module.state(partial)[:2] == (200000, 3)
                print("E516 optional cap and HUD hooks: signature failure and Forge rejection isolated")
            if name == "charge_power":
                module.matrix(args.sdk, args.paired, args.recomp)
            if name == "kaiki":
                module.matrix(args.sdk, args.paired)
            if name == "kenshin":
                module.village(start(args.sdk))
                module.settlement(start(args.sdk))
                if args.paired:
                    for reverse in (False, True):
                        module.paired(start(args.sdk, reverse=reverse, paired=args.paired))
                        for late in (False, True):
                            module.paired_handicraft(start(args.sdk, reverse=reverse, paired=args.paired),
                                                     late=late, capped=reverse)
                for site in (0xE0DA0, 0x2AD2D8):
                    partial = start(args.sdk, rejected=site)
                    module.setup(partial)
                    menu_module = import_module("menu")
                    menu_module.set_kenshin(partial)
                    assert module.abilities(partial) == (0, 0, 0, 0)
            if name == "udeki":
                module.verify_status(start(args.sdk))
            if name == "guard" and args.long_sword:
                module.verify_parry(g, args.long_sword)
            if name == "lion" and args.sdk and "lion_emit" in g.symbols:
                import lion_fx
                lion_fx.verify(start(args.sdk))
                lion_fx.verify_sustained(start(args.sdk))
        print(name, "passed")
    if args.only in (None, "lion"):
        for site in SITES:
            start(args.sdk, missing=site)
        for site, offset in [(0x62DF30, 12), (0x62DF30, 4), (0x2A3E50, 8), (0x2F0888, 8), (0x1770AC, 8), (0x16DC80, 12), (0x203C44, 4), (0x2EE5B8, 12), (0x2EE9C4, 12), (0x16BEA0, 4), (0x2EECC4, 12)]:
            start(args.sdk, missing=site, preceding=offset)
        import hit
        import lion
        hit.verify(start(args.sdk, rejected=0xE3FF8))
        lion.combat(lion.prepare(start(args.sdk, rejected=0x17C11C)))
        import gouhou
        gouhou.verify(start(args.sdk, rejected=0xE3FF8))
        gouhou.unavailable(start(args.sdk, rejected=0x2F1918))
        lion.combat(lion.prepare(start(args.sdk, missing=0x2F1918)))
        import immunity
        immunity.unavailable(start(args.sdk, rejected=0x2864C4))
        immunity.verify(start(args.sdk, rejected=0x203C68))
        import shuren
        for site in (0x2B76CC, 0x203C44, 0x203C68):
            shuren.unavailable(start(args.sdk, rejected=site))
        gouhou.verify(start(args.sdk, rejected=0x2864C4))
        import udeki
        for site in (0x29BF34, 0x2F0C9C):
            udeki.unavailable(start(args.sdk, rejected=site))
        print(f"{len(SITES)} unique event hooks, signature preflight and subscriber isolation passed")
    if args.only in (None, "hit"):
        import hit
        hit.verify_dispatch(start(args.sdk))
        hit.verify(start(args.sdk, missing=0x176AD0), routed=False)
        skipped = start(args.sdk)
        skipped.stub(0x170968, lambda *_: 2)
        hit.verify(skipped, routed=False)
        print("Native contact passthrough, missing handler and skipped dispatch passed")
    if args.recomp and args.only not in ("adapt", "charge_power", "garou", "futai", "thunder"):
        import hitsync
        hitsync.verify(start(args.sdk), args.recomp)
        import kenshin
        kenshin.settlement(start(args.sdk), args.recomp.read_bytes())
        kenshin.settlement(start(args.sdk), args.recomp.read_bytes(), (True, 0, 2, 2, (69, 6)))
    if args.sdk and not args.only:
        if "lion_emit" in g.symbols:
            import peer_fx
            peer_fx.verify(args.sdk)
        import gouhou
        gouhou.verify(start(args.sdk, reverse=True))
        verify_switch(start(args.sdk, reverse=True))
        print("Both plugin load orders passed")
    if args.purple:
        import menu
        import purple
        for reverse in (False, True):
            for registered in (False, True):
                g = start(args.sdk, reverse=reverse, purple_path=args.purple, register=registered)
                purple.verify(g)
                menu.verify(g)
        print("Both Purple-lib load orders, with and without other settings, passed")


if __name__ == "__main__":
    main()
