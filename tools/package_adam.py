"""Assemble the Adam collection from checked local component ZIPs only."""
import argparse
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
import stat
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PLUGINS = ROOT / "plugins"
OUT = ROOT / "dist/Adam-全功能整合包.zip"
BASE = "Adam说明/基础合集SHA256.txt"
HIDEN_BASE = "Adam说明/秘传更新基础合集SHA256.txt"
HIDEN_GUIDE = "Adam说明/武器秘传使用说明.md"
SOURCES = "Adam说明/组件包SHA256.txt"
SUMS = "Adam说明/SHA256SUMS.txt"
# Release directory names are independent of Rust crates, NROs and save keys.
SKILLS = "Adam-2-边境技能"
COMBAT = "Adam-1-战斗组件"
ITEMS = "Adam-2-扩展道具"
EQUIPMENT = "Adam-2-装备箱与装备组合"
SIGILS = "Adam-2-武器纹章"
COMPANIONS = "Adam-1-边境武器配套"
HIDEN_UPDATE = {COMBAT, SKILLS, "Adam-1-武器公共组件", COMPANIONS}
WEAPON_ARCHIVES = {"arc/frontier/" + name for name in ("tonfa.arc", "magnet_spike.arc", "sa.arc")}
STYLES = ("dual-blades-extreme", "switch-axe-extreme", "tonfa", "magnet-spike",
          "long-sword-extreme", "great-sword-extreme", "gunlance-extreme", "sword-shield-extreme")


@dataclass(frozen=True)
class Component:
    folder: str
    source: Path
    plugins: dict[str, str]


def components():
    for folder, crate, name, built in (
        ("Adam-0-SDK", "adam-sdk-runtime", "adam-sdk", "adam-sdk-runtime"),
        (COMBAT, "forntier-skills", "frontier-combat", "forntier-skills"),
        (SKILLS, "forntier-skills", "frontier-skills", "forntier-skills/registration"),
        ("Adam-2-游戏平衡调整", "game-balance", "game-balance", "game-balance"),
        (ITEMS, "extra-items", "extra-items", "extra-items"),
        (EQUIPMENT, "equipment-vault", "equipment-vault", "equipment-vault"),
    ):
        yield Component(folder, PLUGINS / crate / "dist" / (folder + ".zip"), {name: built})

    crate = PLUGINS / "paired-weapons"
    version = re.search(r'^version = "([0-9.]+)"', (crate / "Cargo.toml").read_text("utf8"), re.M)[1]
    for folder, plugins in (
        ("Adam-1-武器公共组件", {"paired-weapons": "paired-weapons"}),
        (COMPANIONS, {style.replace("-", "_"): style for style in STYLES}),
        ("Adam-2-双刀双持", {"dual-wield": "dual-wield"}),
        ("Adam-2-穿龙棍肉质反转", {"tonfa-inversion": "tonfa-inversion"}),
        ("Adam-2-武器日", {"weapon-day": "weapon-day"}),
        (SIGILS, {"weapon-sigils": "weapon-sigils"}),
    ):
        source = crate / f"dist/发布/v{version}-Adam-012/{folder}-v{version}.zip"
        yield Component(folder, source, plugins)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


def read_source(component):
    source = component.source
    raw = source.read_bytes()
    sidecar = source.with_name("SHA256SUMS.txt")
    if source.parent.parent.name == "发布":
        expected = [line.split("  ", 1)[0] for line in sidecar.read_text("utf8").splitlines()
                    if line.endswith("  " + source.name)]
        check(expected == [digest(raw)], f"Stale component checksum: {source}")
    elif component.folder == EQUIPMENT:
        expected = source.with_suffix(".sha256").read_text("utf8").splitlines()
        check(expected == [f"{digest(raw)}  {source.name}"], f"Stale component checksum: {source}")
    return raw


def safe_name(name):
    parts = name.split("/")
    check(all(s and s not in (".", "..") and not s.endswith((" ", "."))
              and not re.search(r'[\\:*?"<>|\x00-\x1f]', s) for s in parts), f"Unsafe path: {name}")


def binaries(component):
    expected = {}
    for stem, crate in component.plugins.items():
        original = {"adam-sdk": "adam_sdk_runtime", "frontier-skills": "frontier_skills_registration",
                    "frontier-combat": "frontier_skills"}.get(stem, stem.replace("-", "_"))
        expected[f"plugins/{stem}.nro"] = PLUGINS / crate / (original + ".nro")
    return expected


def allowed_asset(folder, name):
    if folder == COMPANIONS:
        return name in WEAPON_ARCHIVES
    if folder == ITEMS:
        return re.fullmatch(r"table/item/extra-items/f[0-9]+\.json", name)
    if folder in (SKILLS, COMBAT, SIGILS):
        return (name == "player/mot/frontier_shuren/kicks.lmt"
                or re.fullmatch(r"effect/frontier_[a-z_]+/[a-zA-Z0-9_.-]+\.(pel|efl|mod|mrl|tex)", name)
                or re.fullmatch(r"sound/se/pl/frontier_[a-z_]+/[a-zA-Z0-9_.-]+\.(srqr|sbkr|adpcm)", name))
    return False


def collect(component, raw, files, occupied, *, published=None):
    folder = component.folder
    root = f"mods/{folder}/romfs/nativeNX/"
    expected = binaries(component)
    staging = component.source.parent
    if staging.parent.name == "发布":
        staging = staging.parent.parent
    with ZipFile(BytesIO(raw)) as z:
        if folder == EQUIPMENT:
            check(set(z.namelist()) == {root + "plugins/equipment-vault.nro", "使用说明.md"},
                  "Invalid equipment-vault package")
            if not published:
                check(z.read("使用说明.md") == (PLUGINS / "equipment-vault/README.md").read_bytes(),
                      "Stale equipment-vault instructions")
        for entry in z.infolist():
            name = entry.filename
            safe_name(name)
            check(entry.orig_filename == name and not stat.S_ISLNK(entry.external_attr >> 16),
                  f"Unsupported ZIP member: {name}")
            data = z.read(entry)
            check(data, f"Empty file: {name}")
            if (name in ("README.md", "使用说明.txt", "安装说明.txt", folder + "-使用说明.txt")
                    or (folder == EQUIPMENT and name == "使用说明.md")):
                out = f"Adam说明/{folder}/{name}"
                data.decode("utf-8-sig")
            else:
                check(name.startswith(root), f"Unexpected path in {folder}: {name}")
                key = name[len(root):]
                check(key.casefold() not in occupied, f"VFS collision: {key}")
                occupied.add(key.casefold())
                if key in expected:
                    path = expected.pop(key)
                    if not published:
                        check(digest(data) == digest(path.read_bytes()), f"Stale NRO: {name}")
                else:
                    check(allowed_asset(folder, key), f"Unexpected asset: {name}")
                    if not published:
                        staged = staging / name.removeprefix("mods/")
                        check(digest(data) == digest(staged.read_bytes()), f"Stale asset: {name}")
                out = name
            check(out not in files, f"Duplicate file: {out}")
            files[out] = data
    check(not expected, f"Missing plugins: {list(expected)}")
    # v3.0.1 predates the companion archives. Only its pinned snapshot is exempt.
    if folder == COMPANIONS and published != COMPANIONS + "-v3.0.1.zip":
        check(WEAPON_ARCHIVES <= occupied, "Missing companion HUD or weapon effects")


def checksum_list(files):
    return "".join(f"{digest(data)}  {path}\n" for path, data in sorted(files.items())).encode()


def published_inputs(sha, packages, files, occupied, *, update_hiden=False):
    # Pin the exact release bytes. Local builds and staging may have moved on.
    check(re.fullmatch("[0-9a-f]{64}", sha), "Invalid base SHA-256")
    snapshot = OUT.parent / "基础合集" / (sha + ".zip")
    raw = snapshot.read_bytes()
    check(digest(raw) == sha, "Base bundle checksum mismatch")
    with ZipFile(BytesIO(raw)) as z:
        old = {name: z.read(name) for name in z.namelist()}
        check(z.namelist() == sorted(old), "Invalid base ZIP manifest")
    manifest = old.pop(SUMS)
    check(manifest == checksum_list(old), "Invalid base file checksums")
    old.pop("Adam安装指南.md")
    old.pop(BASE, None)
    old.pop(HIDEN_BASE, None)
    old.pop(HIDEN_GUIDE, None)
    sources = old.pop(SOURCES).decode().splitlines()
    reused = set()
    replaced = set()
    for comp in packages:
        folder = comp.folder
        suffix = r"-v\d+\.\d+\.\d+" if comp.source.parent.parent.name == "发布" else ""
        pattern = r"[0-9a-f]{64}  " + re.escape(folder) + suffix + r"\.zip"
        matches = [line for line in sources if re.fullmatch(pattern, line)]
        if not matches:
            continue
        check(len(matches) == 1, f"Duplicate base component: {folder}")
        # Recover original component paths and reapply the same allowlists.
        data = BytesIO()
        docs = f"Adam说明/{folder}/"
        with ZipFile(data, "w") as z:
            for name in list(old):
                if name.startswith((f"mods/{folder}/", docs)):
                    z.writestr(name.removeprefix(docs), old.pop(name))
        published = matches[0].split("  ", 1)[1]
        if update_hiden and folder in HIDEN_UPDATE:
            collect(comp, data.getvalue(), {}, set(), published=published)
            replaced.add(folder)
            sources.remove(matches[0])
        else:
            collect(comp, data.getvalue(), files, occupied, published=published)
            reused.add(folder)
    check(not old and len(reused) == len(sources) > 0, "Unrecognized base components")
    if update_hiden:
        check(replaced == HIDEN_UPDATE and len(reused) + len(replaced) == len(packages),
              "Weapon skill update needs a complete base release")
    files[HIDEN_BASE if update_hiden else BASE] = (sha + "\n").encode()
    return reused, sources


def build(base=None, *, update_hiden=False):
    files, occupied = {}, set()
    packages = sorted(components(), key=lambda c: c.folder)
    check(len({c.folder for c in packages}) == 12 and
          [c.folder[:7] for c in packages] == ["Adam-0-"] + ["Adam-1-"] * 3 + ["Adam-2-"] * 8,
          "Expected one Adam SDK, three shared components and eight optional features")
    reused, sources = published_inputs(base, packages, files, occupied,
                                       update_hiden=update_hiden) if base else (set(), [])
    for component in packages:
        if component.folder in reused:
            continue
        raw = read_source(component)
        collect(component, raw, files, occupied)
        sources.append(f"{digest(raw)}  {component.source.name}")
    check("player/mot/frontier_shuren/kicks.lmt" in occupied, "Missing hand-to-hand motion bank")
    for bank in ("katsu", "moushin", "setsuna", "cluster", "cut_arc", "drill"):
        for suffix in ("srqr", "sbkr", "adpcm"):
            check(any(p.startswith(f"sound/se/pl/frontier_{bank}/") and p.endswith("." + suffix)
                      for p in occupied), f"Missing {bank} {suffix}")
    check(len([p for p in occupied if p.endswith(".nro")]) == 19, "Expected 19 NROs")
    for bank in ("katsu", "garou", "lion", "reflect", "thunder", "moushin", "azure", "cluster",
                 "cut_arc", "drill", "scatter", "sigil", "vac"):
        check(f"effect/frontier_{bank}/particles.pel" in occupied, f"Missing effect bank: {bank}")
    # The signed-off v3.0.1 snapshot used the older skill package without HID1.
    legacy = SKILLS in reused and COMPANIONS in reused and any(
        line.endswith(f"  {COMPANIONS}-v3.0.1.zip") for line in sources)
    if not legacy:
        check("effect/frontier_hiden/particles.pel" in occupied, "Missing weapon skill effects")
        files[HIDEN_GUIDE] = (ROOT / "docs/mhfz-hiden-install.md").read_bytes()
        for folder, name in ((COMBAT, "frontier-combat"), ("Adam-1-武器公共组件", "paired-weapons")):
            path = f"mods/{folder}/romfs/nativeNX/plugins/{name}.nro"
            check(b"adam::HidenV1" in files[path], f"Missing HID1 in {path}")
    items = {f"table/item/extra-items/f{i}.json" for i in (1537, 1548, 4358, 4750)}
    check(items <= occupied, "Missing extra item manifests")
    files["Adam安装指南.md"] = (ROOT / "docs/adam.md").read_bytes()
    sources.sort(key=lambda line: line.split("  ", 1)[1])
    files[SOURCES] = ("\n".join(sources) + "\n").encode()
    check(len({p.casefold() for p in files}) == len(files), "Case-insensitive path conflict")
    files[SUMS] = checksum_list(files)
    return files


def verify(path, files):
    with ZipFile(path) as z:
        check(z.namelist() == sorted(files), f"Invalid ZIP manifest: {path}")
        for name, data in files.items():
            check(digest(z.read(name)) == digest(data), f"SHA-256 mismatch: {name}")


def verify_bundle():
    with ZipFile(OUT) as z:
        update = HIDEN_BASE in z.namelist()
        key = HIDEN_BASE if update else BASE
        base = z.read(key).decode().strip() if key in z.namelist() else None
    verify(OUT, build(base, update_hiden=update))
    check(OUT.with_suffix(".zip.sha256").read_bytes() == checksum_list({OUT.name: OUT.read_bytes()}),
          "Bundle checksum mismatch")


def snapshot_release(sha):
    raw = OUT.read_bytes()
    check(digest(raw) == sha and OUT.with_suffix(".zip.sha256").read_bytes()
          == checksum_list({OUT.name: raw}), "Base release or sidecar changed")
    path = OUT.parent / "基础合集" / (sha + ".zip")
    path.parent.mkdir(exist_ok=True)
    if not path.exists():
        with path.open("xb") as f:
            f.write(raw)
    check(path.read_bytes() == raw, "Base snapshot mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="only verify an existing bundle")
    mode.add_argument("--extend", metavar="SHA256", help="add missing components to a verified release")
    mode.add_argument("--update-hiden", metavar="SHA256",
                      help="replace only combat, skills, weapon menu and companions")
    args = parser.parse_args()
    if args.check:
        verify_bundle()
    else:
        base = args.extend or args.update_hiden
        if base:
            snapshot_release(base)
        files = build(base, update_hiden=bool(args.update_hiden))
        OUT.parent.mkdir(exist_ok=True)
        pending = OUT.with_suffix(".zip.pending")
        with ZipFile(pending, "w") as z:
            for path, data in sorted(files.items()):
                z.writestr(ZipInfo(path), data, compress_type=ZIP_DEFLATED)
        verify(pending, files)
        if base:
            snapshot_release(base)
        pending.replace(OUT)
        OUT.with_suffix(".zip.sha256").write_bytes(checksum_list({OUT.name: OUT.read_bytes()}))
        verify_bundle()
    with ZipFile(OUT) as z:
        print(OUT, len(z.namelist()), "files,", digest(OUT.read_bytes()))


if __name__ == "__main__":
    main()
