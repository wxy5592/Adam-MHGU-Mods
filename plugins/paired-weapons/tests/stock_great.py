"""Replay GS using the stock controller and the standard SDK."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import stock_replay
import azure_sdk

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "plugins/great-sword-extreme/tests"))
import verify_gs_day as case
v = case.verify_style

def replay(sdk, controllers):
    azure_sdk.use_sdk(v, sdk)
    v.character_save = azure_sdk.selected_styles
    v.CONTENT = controllers / "great_sword_extreme.nro"
    g = v.boot((ROOT / "mhgu/main.elf").read_bytes(), v.character_save({0: 10}))
    stock_replay.activate(g, {10: 0x9200000})
    v.verify_great_sword(g, case.check)
    print("GS: stock controller, day, sigils, guard and charge replay passed")

if __name__ == "__main__":
    replay(*map(Path, sys.argv[1:]))
