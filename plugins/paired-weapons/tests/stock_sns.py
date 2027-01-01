"""Run the existing SnS, native wave and coexistence fixtures on the upstream NRO."""
from pathlib import Path
from unittest.mock import patch
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(Path(__file__).resolve().parent), str(ROOT / "plugins/sword-shield-extreme/tests")]
import stock_replay
import verify_flavor as case
import verify_native_wave as native
import verify_weapon_arts as arts
import azure_sdk

def replay(sdk, controllers):
    case.use_standard_sdk(sdk)
    arts.character_save = azure_sdk.selected_styles
    original = arts.load_registered_style
    def load(g, path):
        assert path.name == 'sword_shield_extreme.nro'
        desc = original(g, controllers / path.name)
        stock_replay.activate(g, {14: 0x9200000})
        return desc
    game = case.verify_style.Game
    entries = {0x1696FC, 0x16C0C0, 0x1FFFF4, 0x2B76CC, 0x281EF8, 0x17885C, 0x178030}
    run = case.verify_contacts.replay
    with patch.object(arts, "load_registered_style", load), \
            patch.object(arts.subprocess, "check_output", return_value=""), \
            patch.object(game, "grid_hooks", game.grid_hooks | entries):
        run(case.check)
        run(azure=case.coexist, extra_resources=case.particles)
        run(azure=case.azure)
        with patch.object(arts, "character_save", return_value=azure_sdk.selected_styles({})):
            run(azure=case.azure, native=True)
            with patch.object(arts.Scene, "tick", return_value=None):
                run(azure=native.check, native=True, extra_resources=native.extra_resources)

if __name__ == "__main__":
    replay(*map(Path, sys.argv[1:]))
