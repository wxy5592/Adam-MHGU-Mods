"""Read the wk580 poses from a local copy of the matching Adam release."""
import argparse
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

ENTRY = "mods/Adam-新增武器合集/romfs/nativeNX/plugins/alatreon_fold.nro"
NRO_SHA256 = "3aac53ff2ecedd229d2d1e369c1647df6915f659723cf85db27e60f18a720c94"
POSE_SHA256 = "818a720d9952a9f553e47eaa53883d819e15e3f2adbfb6b6185f9d75bc16b269"
OUTPUT = Path(__file__).resolve().parent / "target/assets/poses.bin"


def poses(path):
    if path.suffix.lower() == ".zip":
        with ZipFile(path) as archive:
            if archive.getinfo(ENTRY).file_size != 192512:
                raise ValueError("Unexpected alatreon_fold.nro size")
            data = archive.read(ENTRY)
    else:
        data = path.read_bytes()
    if sha256(data).hexdigest() == NRO_SHA256:
        # The offset applies only to this exact NRO build.
        data = data[32768:32768 + 149328]
    if sha256(data).hexdigest() != POSE_SHA256:
        raise ValueError("Use the matching release ZIP, alatreon_fold.nro, or wk580 poses.bin")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--check", action="store_true", help="validate without writing files")
    args = parser.parse_args()
    data = poses(args.source)
    if not args.check:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        if OUTPUT.exists():
            if OUTPUT.read_bytes() != data:
                raise ValueError(f"Different local motion file exists at {OUTPUT}")
        else:
            with OUTPUT.open("xb") as target:
                target.write(data)
    print(len(data), "bytes", POSE_SHA256)


if __name__ == "__main__":
    main()
