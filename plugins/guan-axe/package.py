"""Build a local GU 1.4 smithy add-on from the supplied MHF-Z and GU data."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
TOOLS = ROOT.parents[1] / "tools"
sys.path[:0] = [str(TOOLS), str(TOOLS / "tests")]
from verify_packed_release import assets, KINDS, material_refs

ARC = ROOT / "target/assets/guan_axe.arc"


def build():
    dat = Path(os.environ["MHFZ_DAT"]).resolve()
    romfs = Path(os.environ["MHGU_ROMFS"]).resolve()
    ARC.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["cargo", "run", "--locked", "--offline", "--release", "--",
                    "guan-axe", dat, "--romfs", romfs, "--model", "wi760", "-o", ARC],
                   cwd=TOOLS / "mhfz2mhgu", check=True)


def payload():
    # Preserve the two final CRLFs in the published JSON regardless of Git settings.
    source = (ROOT / "w08.json").read_text(encoding="utf-8").rstrip("\n")
    manifest = (source + "\n\n").replace("\n", "\r\n").encode()
    table = json.loads(manifest)
    assert table["weapon"] == 8 and table["archive"] == r"arc\adam\guan_axe"
    item, = table["equipments"]
    model = item["model"]
    assert item["id"] == 200 and model == r"weapon\adam\guan_axe\wi760"
    assert "traits" not in item and item["element"] == 9 and item["levels"][0]["element_value"] == 20
    mesh = assets(ARC)
    tex = {model + "_BM000", model + "_spec"}
    assert set(mesh) == {(model, KINDS[".mod"]), (model, KINDS[".mrl"])} | {
        (name, KINDS[".tex"]) for name in tex}
    assert set(material_refs(mesh[model, KINDS[".mrl"]])) == tex
    return {
        "arc/adam/guan_axe.arc": ARC.read_bytes(),
        "table/equipment/weapon/adam_guan_axe.json": manifest,
    }


if __name__ == "__main__":
    build()
    for name, data in payload().items():
        print(sha256(data).hexdigest(), name)
