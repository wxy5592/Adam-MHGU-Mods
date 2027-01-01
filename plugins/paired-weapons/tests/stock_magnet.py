"""Replay the stock Magnet Spike with Adam's day and Magnet Star services."""
from pathlib import Path
import json
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import azure_sdk
import stock_replay
from hook_assets import hook_routes

PLUGINS = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(PLUGINS / name / "tests") for name in
                ("magnet-spike", "great-sword-extreme", "mhgu-sdk-runtime")]
import verify_style as style


def check(sdk, folder):
    azure_sdk.use_sdk(style, sdk)
    style.character_save = azure_sdk.selected_styles
    import verify_battle as battle
    import verify_media

    # Probes from the matching 11a44ed2 stock ELF. The V2 equipment fixture
    # must select both the trial and phantom weapon during the sound replay.
    probes = {"5sound6sample": 0x248f4, "2fx6motion": 0x23a2c, "8Playback6sample": 0x10b88}
    verify_media.media_symbol = lambda suffix, contains="": 0x9200000 + probes[suffix]

    def equipment(g, slot):
        save = json.loads(g.files[style.SAVE])
        data = save["data"]
        if "inventory" in data:
            box = data["equipment_box"] = data.pop("inventory")
            box["next_id"] = 3
            g.files[style.SAVE] = json.dumps(save).encode()
        style.select_character(g, slot)

    verify_media.select_character = equipment

    def select(g, slot):
        # B000000..BFFFFFF is the simulated GU particle heap in this scene.
        stock_replay.activate(g, {16: 0x9200000}, base=0xc800000)
        assert style.api_for(g, b"adam::MagnetStarV1", b"MGS1")
        style.select_character(g, slot)

    battle.select_character = select
    battle.PLUGIN = folder / "magnet_spike.nro"
    sys.argv.append("--day")
    archives = PLUGINS / "paired-weapons/dist/hooks/Adam-1-边境武器配套/romfs/nativeNX/arc/frontier"
    packed = (archives / "magnet_spike.arc").read_bytes()
    arm = battle.PLUGIN.parents[1] / "arc/frontier/magnet_spike.arc"
    routes = verify_media.ASSETS / "frontier_ms_routes.bin"
    reads = {arm: packed, routes: hook_routes("ms")}
    original = Path.read_bytes

    def read(path):
        return reads[path] if path in reads else original(path)

    with patch.object(Path, "read_bytes", read):
        battle.replay()
    print("Stock Magnet Spike day, normal and shock KO, cut-only hitzones, "
          "hold, finisher, Magnet Star refill and peer marks passed")


if __name__ == "__main__":
    check(*map(Path, sys.argv[1:]))
