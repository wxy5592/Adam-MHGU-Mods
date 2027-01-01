"""Convert MHF-Z E252, E453/E454, E523, E458/E459, E460/E461, E462/E463, E494, E514, E516, E518, E520 and E529 to independent GU particle banks."""
import argparse
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "target/skills-fx"
BANKS = (("ammo_save", "ammo_save.bin", (10,)), ("gap", "gap.bin", (18, 12, 11, 16)),
         ("vampire", "vampire.bin", (6, 6)), ("adapt", "adapt.bin", (4,)), ("kougeki", "kougeki.bin", (10, 6, 10, 6)), ("kouryu", "kouryu.bin", (3, 9)),
         ("makunashi", "makunashi.bin", (4, 8, 8)), ("shifuku", "shifuku.bin", (7, 33, 8, 34, 2)),
         ("hiden", "hiden.bin", (6, 6, 3)), ("katsu", "katsu.bin", (4, 3, 4, 3, 21)),
         ("moushin", "moushin.bin", (6, 3, 8, 4, 9, 5)),
         ("thunder", "thunder.bin", (15, 2, 2, 2)), ("garou", "garou.bin", (2,)), ("lion", "routes.bin", (41, 15, 8, 6)), ("reflect", "reflect.bin", (30, 1, 1, 1, 1, 20)))
sys.path.insert(0, str(ROOT.parents[1] / "tools"))
from frontier_package import CONVERTER, EFFECT, SOUND, stage_overlay, unpack_arc


def build(effect_bin: Path, romfs: Path) -> Path:
    """Keep each skill's indices local and leave input archives outside the overlay."""
    source = effect_bin.resolve(strict=True)
    template = (romfs / "nativeNX/arc/player/quest/w00.arc").resolve(strict=True)

    def populate(nx):
        for tag, filename, counts in BANKS:
            with TemporaryDirectory(dir=nx.parent.parent) as tmp:
                out = Path(tmp)
                evasion = tag in ("kougeki", "kouryu")
                command = "evasion-effects" if evasion else f"{tag.replace('_', '-')}-effects"
                subprocess.run([
                    "cargo", "run", "--locked", "--release", "--", command, source, * (["--sharpness"] if tag == "kouryu" else []),
                    "--gu-weapon", template, "--output", out,
                ], cwd=CONVERTER, check=True)
                if tag == "kouryu":
                    (nx.parent.parent / "kouryu.rgba").write_bytes((out / "kouryu.rgba").read_bytes())
                files = unpack_arc(out / "geometry.arc", nx, f"effect/frontier_{tag}/", EFFECT)
                if tag in ("moushin", "katsu", "gap"):
                    unpack_arc(out / "sound.arc", nx, f"sound/se/pl/frontier_{tag}/", SOUND)
                if tag == "reflect":
                    unpack_arc(out / "sound.arc", nx, "sound/se/pl/frontier_setsuna/", SOUND)
                routes = (out / "routes.bin").read_bytes()
                expected = [(sum(counts[:i]), count) for i, count in enumerate(counts)]
                if list(struct.iter_unpack("<HH", routes)) != expected or (
                    sum(counts) != sum(p.suffix == ".efl" for p in files)
                ):
                    raise ValueError(f"Incomplete {tag} particle bank")
                (nx.parent.parent / filename).write_bytes(routes)

    return stage_overlay(OUTPUT, populate)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("effect_bin", type=Path, help="MHF-Z dat/effect.bin")
    parser.add_argument("romfs", type=Path, help="GU 1.4 RomFS containing nativeNX")
    args = parser.parse_args()
    print(build(args.effect_bin, args.romfs))
