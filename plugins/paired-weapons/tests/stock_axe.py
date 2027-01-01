"""Replay the Switch Axe F cases against the installed, unmodified controller."""
from pathlib import Path
import sys
from unittest.mock import patch
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import azure_sdk
import stock_replay
from hook_assets import hook_routes, rows, EFL, PEL

PLUGINS = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(PLUGINS / name / "tests") for name in
                ("great-sword-extreme", "switch-axe-extreme")]
import verify_style as style


def check(sdk, folder):
    azure_sdk.use_sdk(style, sdk)
    style.character_save = azure_sdk.selected_styles
    import verify_weapon_day as day

    day.AXE = folder / "switch_axe_extreme.nro"
    # These are probes of the verified 43dd2479 stock build. The menu probe
    # still uses the locally built provider's own matching ELF.
    original = day.symbol
    probes = {b"6battle3HUD": 0x57098, b"6battle10BLADE_KIND": 0x570a8,
              b"6battle3hit": 0x512c, b"4peer8PLAYBACK": 0x56684}

    def symbol(path, needle):
        if path.name == "libswitch_axe_extreme.so":
            return probes[needle]
        return original(path, needle)

    day.symbol = symbol
    import verify_hiden as hiden
    import verify_stun as stun

    def activate(g):
        stock_replay.activate(g, {13: day.AXE_BASE})
        assert style.api_for(g, b"adam::AxeHidenFxV1", b"AXF1")

    def api(g, name, tag):
        if tag == b"WFL1":
            activate(g)
        return style.api_for(g, name, tag)

    def controller(g, path, *, base):
        result = style.load_registered_style(g, path, base=base)
        activate(g)
        return result

    day.api_for = stun.api_for = api
    hiden.load_registered_style = controller
    expected = day.reference(PLUGINS.parents[1] / "mhfz主文件.elf")
    for flavor_first in (False, True):
        day.replay(sdk, expected, flavor_first)
    stun.replay(sdk, (30, 20, 70, 20, 10))
    hiden.controller(sdk)

    # The combat fixture and the controller fixture use different modules
    # named verify_hiden. Exercise the real E506 and its remote FX receiver.
    sys.modules.pop("verify_hiden")
    sys.path.insert(0, str(PLUGINS / "forntier-skills/tests"))
    import verify_hiden_axe as combat

    def combat_controller(g, path, *, base):
        assert path.name == day.AXE.name
        result = style.load_registered_style(g, day.AXE, base=base)
        stock_replay.activate(g, {13: base})
        return result

    combat.load_registered_style = combat_controller
    # The stock PEL positions all 3,834 original layers before E506. Feed
    # the real packed PEL/EFL bytes to the legacy file-based loader in RAM.
    archives = PLUGINS / "paired-weapons/dist/hooks/Adam-1-边境武器配套/romfs/nativeNX/arc/frontier"
    packed = (archives / "sa.arc").read_bytes()
    nx = combat.ROOT / "dist/switch-axe-extreme/romfs/nativeNX"
    paths = {combat.ROOT / "target/assets/effects/routes.bin": hook_routes("sa")}
    for (name, kind), (_, data) in rows(packed).items():
        if kind in (EFL, PEL):
            file = nx / name.rstrip(b"\0").decode().replace("\\", "/")
            paths[file.with_suffix(".efl" if kind == EFL else ".pel")] = zlib.decompress(data)
    original_read = Path.read_bytes

    def read(path):
        return paths[path] if path in paths else original_read(path)

    with patch.object(Path, "read_bytes", read):
        combat.verify(sdk)


if __name__ == "__main__":
    check(*map(Path, sys.argv[1:]))
