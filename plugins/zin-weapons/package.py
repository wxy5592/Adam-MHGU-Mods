"""Build Zinogre assets and verify both Adam weapon manifests locally."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
CONVERTER = REPO / "tools/mhfz2mhgu"
OUT = CONVERTER / "target/zin-ridge"
sys.path.insert(0, str(REPO / "tools/tests"))
from verify_packed_release import assets, KINDS


def build():
    dat = Path(os.environ["MHFZ_DAT"]).resolve()
    rom = Path(os.environ["MHGU_ROMFS"]).resolve() / "nativeNX/arc"
    subprocess.run([sys.executable, "-B", "-X", "utf8", ROOT / "tests/verify_tables.py"], check=True)
    subprocess.run(["cargo", "run", "--locked", "--offline", "--release", "--",
                    "zin-weapons", dat, "--material-template", rom / "enemy/em030_00.arc",
                    "--gu-weapon", rom / "player/quest/w00.arc", "-o", OUT],
                   cwd=CONVERTER, check=True)


def payload():
    files = {}
    for weapon, suffix in ((16, "ms"), (17, "tf")):
        name = f"zin_{suffix}"
        manifest = ROOT / f"w{weapon}.json"
        table = json.loads(manifest.read_bytes())
        assert table["weapon"] == weapon and table["archive"] == rf"arc\adam\{name}"
        arc = OUT / f"{name}.arc"
        mesh = assets(arc)
        expected = {entry[key] for entry in table["equipments"]
                    for key in ("model", "offhand_model") if key in entry}
        assert {p for p, k in mesh if k == KINDS[".mod"]} == expected
        assert all((p, KINDS[".mrl"]) in mesh for p in expected)
        # The split ZIP uses indented JSON with CRLF line endings.
        encoded = json.dumps(table, ensure_ascii=False, indent=2) + "\n"
        files[f"table/equipment/weapon/w{weapon}/adam_{name}.json"] = encoded.replace("\n", "\r\n").encode()
        files[f"arc/adam/{name}.arc"] = arc.read_bytes()

    arc = OUT / "bolt/geometry.arc"
    assert (OUT / "bolt/routes.bin").read_bytes() == bytes.fromhex("0000020002000200")
    fx = assets(arc)
    assert (r"effect\frontier_zin_bolt\particles", KINDS[".pel"]) in fx
    assert all(p.startswith("effect\\frontier_zin_bolt\\") for p, _ in fx)
    assert sum(k == KINDS[".efl"] for _, k in fx) == 4
    files["arc/adam/zin_bolt.arc"] = arc.read_bytes()
    return files


if __name__ == "__main__":
    build()
    for name, raw in payload().items():
        print(sha256(raw).hexdigest(), name)
