"""ARM replay of style 12, using GU's own actions, contacts and packets."""
import importlib.util
import os
from pathlib import Path
import sys
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[3]
GAME = REPO.parent / "MHGURecomp"
PLUGINS = REPO / "plugins"
os.environ.setdefault("MHGU_ROMFS", str(GAME / "data/romfs"))
sys.path[:0] = [str(Path(__file__).resolve().parent),
                str(PLUGINS / "great-sword-extreme/tests")]
import azure_sdk
import stock_replay
import verify_style as style


def suite(test):
    spec = importlib.util.spec_from_file_location(
        "long_" + test, PLUGINS / f"long-sword-extreme/tests/verify_{test}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def check(sdk, folder):
    azure_sdk.use_sdk(style, sdk)
    style.character_save = azure_sdk.selected_styles
    day, sigils, draw = map(suite, ("weapon_day", "sigils", "draw"))
    import verify_gs_db_multiplayer as network

    def load(g, path, *, base=0x9200000):
        assert path.name == "long_sword_extreme.nro"
        g.stock_long = base
        return style.load_registered_style(g, folder / path.name, base=base)

    install = day.install_flavor

    def flavor(g, index):
        toggle = install(g, index)
        sites = stock_replay.activate(g, {12: g.stock_long})
        assert g.stock_long + 0x5a8c in sites
        return toggle

    day.install_flavor = sigils.install_flavor = draw.install_flavor = flavor
    with patch.object(network, "load_registered_style", load):
        day.check()
        sigils.check(False)
        draw.check(draw.source(REPO.parent / "mhfz主文件.elf"))

    sys.path.insert(0, str(PLUGINS / "forntier-skills/tests"))
    import verify_hiden_long as hiden

    def with_skills(g, path, *, base):
        desc = load(g, path, base=base)
        stock_replay.activate(g, {12: base})
        return desc

    with patch.object(hiden, "load_registered_style", with_skills):
        hiden.verify(sdk)

    from verify_fortress import replay as skills, setup, select, write, arm
    from unicorn import UC_HOOK_CODE
    g = skills.start(sdk)
    a = setup(g)
    write(g, g.eq + 1236, "B", 7)
    base = 0xa400000
    load(g, folder / "long_sword_extreme.nro", base=base)
    bind = g.get(style.api_for(g, b"mhgu::InPlaceGuardV1", b"IPG1"))
    guard = []
    g.cpu.hook_add(UC_HOOK_CODE, lambda c, *_: guard.append(
        (c.reg_read(arm.UC_ARM_REG_R0), c.reg_read(arm.UC_ARM_REG_R1))), begin=bind, end=bind)
    stock_replay.activate(g, {12: base})
    (style_id, policy), = guard
    assert style_id == 12
    for boost in (False, True, False):
        select(g, "要塞", "要塞+2" if boost else "要塞+1")
        write(g, a + 9478, "H2xH", 16, 0x8000 + 78)
        g.put(a + 9488, 16)
        ptr = g.run(policy, a)
        assert (g.half(ptr) if ptr else 0) == 18204 * boost
        if ptr:
            assert not g.run(g.get(ptr+4), a, 18204, 1, 1)
            assert g.get(base + 0x35008) == a
        g.put(a + 9488, 0)
        assert not g.run(policy, a)
    print("GU: FGB1, IPG1 and the original guard settlement passed")


if __name__ == "__main__":
    folder = Path("romfs/nativeNX/plugins")
    check(
        Path(sys.argv[1]) if len(sys.argv) > 1 else GAME / "mods/0-mhgu-sdk" / folder / "mhgu-sdk.nro",
        Path(sys.argv[2]) if len(sys.argv) > 2 else GAME / "mods/1-frontier-weapons" / folder,
    )
