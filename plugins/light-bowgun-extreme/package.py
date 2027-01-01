"""Build the Extreme light bowgun Forge overlay from local Frontier and GU data."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[1] / "tools"))
from frontier_package import CONVERTER, EFFECT, MOTION, SOUND, build_forge, stage_overlay, unpack_arc

ASSETS = ROOT / "target/assets"
NRO = "light_bowgun_extreme.nro"


def convert(dat, romfs):
    subprocess.run(["cargo", "build", "--locked", "--release"], cwd=CONVERTER, check=True)
    tool = CONVERTER / "target/release" / ("mhfz2mhgu.exe" if os.name == "nt" else "mhfz2mhgu")
    # As in the other Frontier weapons, w00 supplies the GU particle material
    # template. No native quest ARC is replaced by this plugin.
    subprocess.run([
        tool, "light-bowgun", dat, "--gu-weapon", romfs / "nativeNX/arc/player/quest/w00.arc",
        "-o", ASSETS,
    ], check=True)


def populate(nx):
    unpack_arc(ASSETS / "motions.arc", nx, "player/mot/frontier_lbg/", MOTION)
    unpack_arc(ASSETS / "sound.arc", nx, "sound/se/pl/frontier_lbg/", SOUND)
    unpack_arc(ASSETS / "effects/geometry.arc", nx, "effect/frontier_lbg/", EFFECT)
    hit = nx / "player/hit/frontier_lbg/blade_8.hts"
    hit.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ASSETS / hit.name, hit)
    (nx / "plugins").mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / NRO, nx / "plugins" / NRO)


def package(dat, romfs, *, assets_only=False):
    convert(dat, romfs)
    if assets_only:
        return ASSETS
    build_forge(ROOT)
    return stage_overlay(ROOT / "dist/light-bowgun-extreme", populate)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dat", type=Path)
    parser.add_argument("romfs", type=Path)
    parser.add_argument("--assets-only", action="store_true", help="only prepare source inputs for Forge")
    args = parser.parse_args()
    print(package(args.dat.resolve(), args.romfs.resolve(), assets_only=args.assets_only))
