"""Load the actual optional NROs in the GU ARM fixture; no disk saves."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "adam-sdk-runtime/tests"))
import adam
NAMES=("dual-wield","tonfa-inversion","weapon-day","weapon-sigils")

def load(g, names=NAMES, reverse=False):
    from verify_style import MANAGER
    for name in (reversed(names) if reverse else names):
        i=NAMES.index(name)
        path=ROOT.parent / name / (name.replace("-","_")+".nro")
        exports=g.load(path, 0xA000000+i*0x100000, {})
        for fn in ("forge_onLoad","forge_onInit","forge_onUpdate"):
            if fn in exports: g.run(exports[fn], MANAGER)

def prepare(g,names=NAMES):
    adam.load(g)
    load(g,names)
