"""Load the actual optional NROs in the GU ARM fixture; no disk saves."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "adam-sdk-runtime/tests"))
import adam
NAMES=("dual-wield","tonfa-inversion","weapon-day","weapon-sigils")
LEGACY = {0x1781E4}
HXE1 = {0x170968, 0x9D6F8, 0x177290, 0x177334, 0x170A98, 0x16DC78}


def physical_sites(g):
    """Use the live type table; a client loaded before the SDK waits for SCN1."""
    from verify_style import api_for
    try:
        api_for(g, b"mhgu::SceneV1", b"SCN1")
    except AssertionError:
        return set()
    try:
        api_for(g, b"mhgu::HunterHitExtensionsV1", b"HXE1")
    except AssertionError:
        return LEGACY
    return HXE1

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
