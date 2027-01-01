"""Optional Zinogre weapon probes against the hooks' own matching ELF."""
from pathlib import Path
from unittest.mock import patch
import sys
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "zin-weapons/tests")]
import stock_replay
import verify_bolt as case

def replay(folder):
    style = case.style
    load = style.Game.load
    select = style.select_character
    def controller(g, path, base, *args, **kwargs):
        if base in (0x9200000,0x9900000):
            path = folder / path.name
        return load(g,path,base,*args,**kwargs)
    def ready(g,slot):
        stock_replay.activate(g,{16:0x9200000,17:0x9900000})
        select(g,slot)
    def probe(weapon, name):
        elf=HERE.parent/"hooks/target/armv7a-none-eabi/release/libadam_weapon_hooks.so"
        return stock_replay.BASE + case.symbol(elf,name)
    with patch.object(style.Game,"load",controller), patch.object(style,"select_character",ready), \
         patch.object(case,"probe",probe):
        case.replay()

if __name__=="__main__":
    replay(Path(sys.argv[2]))
