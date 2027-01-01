"""Four GS clients with the stock controller and different Adam feature sets."""
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stock_replay
import verify_gs_guard as case

def replay(sdk, folder):
    net = case.net
    case.azure_sdk.use_sdk(case.verify_style, sdk)
    net.character_save = case.azure_sdk.selected_styles
    register = net.load_registered_style
    def load(g, path, **kwargs):
        assert path.name == "great_sword_extreme.nro"
        desc = register(g, folder / path.name, **kwargs)
        stock_replay.activate(g, {10: kwargs.get("base", 0x9200000)})
        return desc
    with patch.object(net, "load_registered_style", load):
        net.verify_guard_network(case.prepare)
        net.verify_guard_without_block()
        net.verify_repeat_guard()

if __name__ == "__main__":
    replay(*map(Path, sys.argv[1:]))
