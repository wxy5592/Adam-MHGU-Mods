"""Publish disjoint Adam weapon components and the eight-controller overlay."""
from pathlib import Path
import re
import shutil
import struct
import os
import hashlib
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
from zipfile import ZipFile, ZIP_DEFLATED

sys.path.insert(0, str(ROOT.parents[1] / "tools"))
from frontier_package import CONVERTER, EFFECT, SOUND, unpack_arc
from package_release import read_overlay, write_arc

fx = ROOT / "target/sigil"
azure = ROOT / "target/azure"
vacuum = ROOT / "target/vacuum"
drill = ROOT / "target/drill"
cut_arc = ROOT / "target/cut_arc"
cluster = ROOT / "target/cluster"
scatter = ROOT / "target/scatter"
for command, output in (("sigil-effects", fx), ("azure-effects", azure), ("vacuum-effects", vacuum),
                        ("cut-arc-effects", cut_arc), ("cluster-effects", cluster), ("scatter-effects", scatter), ("drill-effects", drill)):
    if "--effects" not in sys.argv and (output / "geometry.arc").is_file() and (output not in (drill,cluster,cut_arc) or (output / "sound.arc").is_file()):
        continue
    subprocess.run([
        "cargo", "run", "--locked", "--release", "--", command,
        Path(os.environ["MHFZ_DAT"]).resolve() / ("" if output in (drill,cluster,cut_arc,vacuum) else "effect.bin"),
        "--gu-weapon", Path(os.environ["MHGU_ROMFS"]).resolve() / "nativeNX/arc/player/quest/w00.arc",
        "-o", output,
    ], cwd=CONVERTER, check=True)
if (fx / "routes.bin").read_bytes() != bytes([0, 0, 2, 0]):
    raise ValueError("Unexpected 3013:12 route")
assert (azure / "routes.bin").read_bytes() == bytes(v for i in range(14) for v in (5*i,0,5,0))

if "--no-build" not in sys.argv:
    subprocess.run(["cargo", "forge", "build", "--release"], cwd=ROOT, check=True)
relative = "Adam-1-武器公共组件/romfs/nativeNX/plugins/paired-weapons.nro"
target = ROOT / "dist" / relative
target.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(ROOT / "paired_weapons.nro", target)
core=target
target=ROOT / "dist/Adam-2-武器纹章/romfs/nativeNX/plugins/weapon-sigils.nro"
target.parent.mkdir(parents=True,exist_ok=True)
assets = unpack_arc(fx / "geometry.arc", target.parents[1], "effect/frontier_sigil/", EFFECT)
assert sum(a.suffix == ".efl" for a in assets) == 2 and any(a.name == "particles.pel" for a in assets)
aura = unpack_arc(azure / "geometry.arc", target.parents[1], "effect/frontier_azure/", EFFECT)
assert sum(a.suffix == ".efl" for a in aura) == 70 and any(a.name == "particles.pel" for a in aura)
# Reject pre-restoration caches. All five children repeat on the parent
# clock. Their lifetimes extend past the next birth, as in PC bank 3013.
assert len(aura) == 95 and {a.name for a in aura if a.suffix == ".tex"} == {"t4.tex", "t10.tex"}
for layer in aura:
    if layer.suffix != ".efl":
        continue
    raw = layer.read_bytes()
    common, model, life = (48 + (v >> 8) for v in struct.unpack_from("<3I", raw, 48))
    index = int(layer.stem[1:])
    slot = index % 5
    color = model + struct.unpack_from("<H", raw, model + 66)[0]
    keys = [struct.unpack_from("<I4B", raw, color + 4 + 12*j) for j in range(raw[color])]
    shared = raw[model+116:model+119] == b"FZR" and (
        struct.unpack_from("<H2xHH", raw, model + 120) == (index - slot + 1, slot - 1, 4))
    if (struct.unpack_from("<4I", raw, common + 72) != (1, 0, 1, 41)
            or struct.unpack_from("<I", raw, life + 4) != (64 if slot else 60,)
            or (slot and not shared)
            or (slot >= 2 and keys != [(0, 0, 0, 255, 0), (16, 48, 96, 255, 254),
                                      (48, 48, 96, 255, 254), (64, 0, 0, 255, 0)])):
        raise ValueError(f"Stale Azure effect {layer.name}, rebuild with package.py --effects")
assets = [*assets, *aura]
assert (vacuum / "routes.bin").read_bytes() == bytes([0, 0, 4, 0])
wave = unpack_arc(vacuum / "geometry.arc", target.parents[1], "effect/frontier_vac/", EFFECT)
assert sum(a.suffix == ".efl" for a in wave) == 4 and any(a.name == "particles.pel" for a in wave)
for layer in wave:
    if layer.suffix == ".efl":
        raw = layer.read_bytes()
        model = 48 + (struct.unpack_from("<I", raw, 52)[0] >> 8)
        color = model + struct.unpack_from("<H", raw, model + 66)[0]
        assert max(raw[color+11+12*j] for j in range(raw[color])) == 254, layer
assets.extend(wave)
for folder, count in ((drill, 4), (scatter, 2)):
    assert (folder / "routes.bin").read_bytes() == bytes([0, 0, count, 0])
    impact = unpack_arc(folder / "geometry.arc", target.parents[1], f"effect/frontier_{folder.name}/", EFFECT)
    assert sum(a.suffix == ".efl" for a in impact) == count and any(a.name == "particles.pel" for a in impact)
    assets.extend(impact)
sounds = unpack_arc(drill / "sound.arc", target.parents[1], "sound/se/pl/frontier_drill/", SOUND)
assert sounds
assets.extend(sounds)
assert (cluster / "routes.bin").read_bytes() == bytes.fromhex("00001b001b008d00a8000800b000a200")
blast = unpack_arc(cluster / "geometry.arc", target.parents[1], "effect/frontier_cluster/", EFFECT)
assert sum(a.suffix == ".efl" for a in blast) == 338 and any(a.name == "particles.pel" for a in blast)
assets.extend(blast)
audio = unpack_arc(cluster / "sound.arc", target.parents[1], "sound/se/pl/frontier_cluster/", SOUND)
assert all(any(a.stem == f"blast{i}" for a in audio) for i in (1,5))
assets.extend(audio)
assert (cut_arc / "routes.bin").read_bytes() == bytes.fromhex("000005000500020007000100")
arrows = unpack_arc(cut_arc / "geometry.arc", target.parents[1], "effect/frontier_cut_arc/", EFFECT)
assert sum(a.suffix == ".efl" for a in arrows) == 8 and any(a.name == "particles.pel" for a in arrows)
assets.extend(arrows)
bow = unpack_arc(cut_arc / "sound.arc", target.parents[1], "sound/se/pl/frontier_cut_arc/", SOUND)
assert any(a.stem == "bow" for a in bow)
assets.extend(bow)
main = {"mods/" + relative: core}
main.update({"mods/" + a.relative_to(ROOT / "dist").as_posix(): a for a in sorted(assets)})


def check_payload(path, files, extras):
    with ZipFile(path) as archive:
        assert archive.testzip() is None
        assert archive.namelist() == [*files, *extras]
        assert all(archive.read(name) == source.read_bytes() for name, source in files.items())


features = {"dual-wield":"Adam-2-双刀双持", "tonfa-inversion":"Adam-2-穿龙棍肉质反转",
            "weapon-day":"Adam-2-武器日", "weapon-sigils":"Adam-2-武器纹章"}
for slug, label in features.items():
    crate = ROOT.parent / slug
    if "--no-build" not in sys.argv:
        subprocess.run(["cargo", "forge", "build", "--release"], cwd=crate, check=True)
    entry = f"{label}/romfs/nativeNX/plugins/{slug}.nro"
    dest = ROOT / "dist" / entry
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(crate / (slug.replace("-","_") + ".nro"), dest)
    main["mods/" + entry] = dest

# Only this companion pack overrides the original weapon controllers.
styles = (
    "dual-blades-extreme", "switch-axe-extreme", "tonfa", "magnet-spike",
    "long-sword-extreme", "great-sword-extreme", "gunlance-extreme", "sword-shield-extreme",
)
for style in styles:
    crate = ROOT.parent / style
    nro = style.replace("-", "_") + ".nro"
    built = crate / "dist" / style / "romfs/nativeNX/plugins" / nro
    payload = built.read_bytes()
    if payload != (crate / nro).read_bytes() or b"frontier::WeaponFlavorV1" not in payload:
        raise SystemExit(f"Rebuild {style} with the 07 settings service first")
    dest = ROOT / "dist/Adam-1-边境武器配套/romfs/nativeNX/plugins" / nro
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(built, dest)
    main["mods/" + dest.relative_to(ROOT / "dist").as_posix()] = dest

# These controllers index generated resources. A later NRO cannot use the
# old five-cell HUD or the old effect selector order from 1-frontier-weapons.
archives = ROOT / "dist/Adam-1-边境武器配套/romfs/nativeNX/arc/frontier"
archives.mkdir(parents=True, exist_ok=True)
for style in ("tonfa", "magnet-spike"):
    name = style.replace("-", "_") + ".arc"
    source = ROOT.parent / style / "dist" / style / "romfs/nativeNX/arc/frontier" / name
    shutil.copyfile(source, archives / name)

# Keep SA self-contained. No dependency on a new common.arc or its aliases.
_, resources = read_overlay("switch-axe-extreme")
if not resources.get((b"effect\\frontier_sa\\particles", ".pel")):
    raise ValueError("Missing Switch Axe effect library")
write_arc(archives / "sa.arc", resources)
for name in ("tonfa.arc", "magnet_spike.arc", "sa.arc"):
    asset = archives / name
    if struct.unpack_from("<4sH", asset.read_bytes()) != (b"ARC\0", 17):
        raise ValueError(f"Invalid weapon archive: {name}")
    main["mods/" + asset.relative_to(ROOT / "dist").as_posix()] = asset

assert len({p.casefold() for p in main}) == len(main)
assert {p.name for p in main.values() if p.suffix == ".nro"} == {
    core.name, *(slug + ".nro" for slug in features),
    *(style.replace("-", "_") + ".nro" for style in styles)
}
version = re.search(r'^version = "([0-9.]+)"', (ROOT / "Cargo.toml").read_text(encoding="utf8"), re.M)[1]
out = ROOT / "dist/发布" / f"v{version}-Adam-012"
out.mkdir(parents=True,exist_ok=True)
notes = (ROOT / "测试说明.txt").read_text("utf8")
hashes = []
paths = set()
for folder in [relative.split("/")[0], *features.values(), "Adam-1-边境武器配套"]:
    files = {p:source for p,source in main.items() if p.startswith(f"mods/{folder}/")}
    assert files and not paths.intersection(files)
    paths.update(files)
    release = out / f"{folder}-v{version}.zip"
    pending = release.with_suffix(".zip.pending")
    extra = folder + "-使用说明.txt"
    with ZipFile(pending,"w",compression=ZIP_DEFLATED) as archive:
        for name,source in files.items():
            archive.write(source,name)
        archive.writestr(extra, (folder + " v" + version + "\n\n" + notes).replace("\n","\r\n").encode("utf-8-sig"))
    check_payload(pending,files,[extra])
    pending.replace(release)
    hashes.append(f"{hashlib.sha256(release.read_bytes()).hexdigest()}  {release.name}")
    print(release, len(files))
assert paths==set(main)
(out / "SHA256SUMS.txt").write_text("\n".join(hashes)+"\n", encoding="utf8")
