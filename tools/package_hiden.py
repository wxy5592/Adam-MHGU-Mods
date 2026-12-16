"""Package the five Adam components used by weapon skills without replacing the full release."""
import argparse
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import package_adam as adam

OUT = adam.ROOT / "dist/Adam-武器秘传.zip"
FOLDERS = {"Adam-0-SDK", "Adam-1-武器公共组件", adam.COMPANIONS, adam.COMBAT, adam.SKILLS}


def build():
    files, sources, occupied = {}, {}, set()
    found = set()
    for component in adam.components():
        if component.folder not in FOLDERS:
            continue
        raw = adam.read_source(component)
        adam.collect(component, raw, files, occupied)
        sources[component.source.name] = raw
        found.add(component.folder)
    adam.check(found == FOLDERS, f"Missing components: {FOLDERS - found}")
    adam.check("effect/frontier_hiden/particles.pel" in occupied, "Missing weapon skill FX")
    adam.check(adam.WEAPON_ARCHIVES <= occupied, "Missing companion resources")
    for folder, binary in ((adam.COMBAT, "frontier-combat"), ("Adam-1-武器公共组件", "paired-weapons")):
        path = f"mods/{folder}/romfs/nativeNX/plugins/{binary}.nro"
        adam.check(b"adam::HidenV1" in files[path], f"Missing HID1 in {path}")
    files["武器秘传使用说明.md"] = (adam.ROOT / "docs/mhfz-hiden-install.md").read_bytes()
    files[adam.SOURCES] = adam.checksum_list(sources)
    files[adam.SUMS] = adam.checksum_list(files)
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    files = build()
    sums = OUT.with_suffix(".zip.sha256")
    if not args.check:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        pending = OUT.with_suffix(".zip.pending")
        with ZipFile(pending, "w") as z:
            for name, payload in sorted(files.items()):
                z.writestr(ZipInfo(name), payload, compress_type=ZIP_DEFLATED)
        adam.verify(pending, files)
        pending.replace(OUT)
        sums.write_bytes(adam.checksum_list({OUT.name: OUT.read_bytes()}))
    adam.verify(OUT, files)
    adam.check(sums.read_bytes() == adam.checksum_list({OUT.name: OUT.read_bytes()}),
               "Weapon skill archive checksum mismatch")
    print(OUT, len(files), "files", adam.digest(OUT.read_bytes()))


if __name__ == "__main__":
    main()
