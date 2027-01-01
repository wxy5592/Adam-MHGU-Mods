"""Legacy layout only. Assemble the Adam collection from checked local component ZIPs only."""
import argparse
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
import stat
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PLUGINS = ROOT / "plugins"
OUT = ROOT / "dist/Adam-全功能整合包.zip"
BASE = "Adam说明/基础合集SHA256.txt"
HIDEN_BASE = "Adam说明/秘传更新基础合集SHA256.txt"
HIDEN_GUIDE = "Adam说明/武器秘传使用说明.md"
SOURCES = "Adam说明/组件包SHA256.txt"
SUMS = "Adam说明/SHA256SUMS.txt"
MODS_ONLY = "Adam说明/模组与新增武器.md"
# Release directory names are independent of Rust crates, NROs and save keys.
SKILLS = "Adam-2-边境技能"
COMBAT = "Adam-1-战斗组件"
ITEMS = "Adam-2-扩展道具"
ITEM_MANIFESTS = {f"table/item/extra-items/f{i}.json" for i in (1537, 1548, 4358, 4750)}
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
    integrated: bool = False


def components(integrated=None):
    for folder, crate, name, built in (
        ("Adam-0-SDK", "adam-sdk-runtime", "adam-sdk", "adam-sdk-runtime"),
        (COMBAT, "forntier-skills", "frontier-combat", "forntier-skills"),
        (SKILLS, "forntier-skills", "frontier-skills", "forntier-skills/registration"),
        ("Adam-2-游戏平衡调整", "game-balance", "game-balance", "game-balance"),
        (ITEMS, "extra-items", "extra-items", "extra-items"),
    ):
        yield Component(folder, PLUGINS / crate / "dist" / (folder + ".zip"), {name: built})

    crate = PLUGINS / "paired-weapons"
    version = re.search(r'^version = "([0-9.]+)"', (crate / "Cargo.toml").read_text("utf8"), re.M)[1]
    for folder, plugins in (
        ("Adam-1-武器公共组件", {"paired-weapons": "paired-weapons"}),
        (COMPANIONS, {"adam-weapon-hooks": "paired-weapons/hooks"}),
        ("Adam-2-双刀双持", {"dual-wield": "dual-wield"}),
        ("Adam-2-穿龙棍肉质反转", {"tonfa-inversion": "tonfa-inversion"}),
        ("Adam-2-武器日", {"weapon-day": "weapon-day"}),
        (SIGILS, {"weapon-sigils": "weapon-sigils"}),
    ):
        if folder == COMPANIONS and integrated:
            yield Component(folder, Path(integrated), {s.replace("-", "_"): s for s in STYLES}, True)
            continue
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
    if component.integrated or source.parent.parent.name == "发布":
        expected = [line.split("  ", 1)[0] for line in sidecar.read_text("utf8").splitlines()
                    if line.endswith("  " + source.name)]
        check(expected == [digest(raw)], f"Stale component checksum: {source}")
    return raw


def safe_name(name):
    parts = name.split("/")
    check(all(s and s not in (".", "..") and not s.endswith((" ", "."))
              and not re.search(r'[\\:*?"<>|\x00-\x1f]', s) for s in parts), f"Unsafe path: {name}")


def binaries(component):
    if component.integrated:
        native = component.source.parent / "mods" / component.folder / "romfs/nativeNX"
        return {f"plugins/{name}.nro": native / "plugins" / (name + ".nro")
                for name in component.plugins}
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
        return name in ITEM_MANIFESTS
    if folder in (SKILLS, COMBAT, SIGILS):
        return (name == "player/mot/frontier_shuren/kicks.lmt"
                or re.fullmatch(r"effect/frontier_[a-z_]+/[a-zA-Z0-9_.-]+\.(pel|efl|mod|mrl|tex)", name)
                or re.fullmatch(r"sound/se/pl/frontier_[a-z_]+/[a-zA-Z0-9_.-]+\.(srqr|sbkr|adpcm)", name))
    return False


def collect(component, raw, files, occupied, *, published=None):
    folder = component.folder
    root = f"mods/{folder}/romfs/nativeNX/"
    expected = binaries(component)
    # Only an authenticated historical release can reuse controller overlays.
    if folder == COMPANIONS and published and re.fullmatch(
            re.escape(COMPANIONS) + r"-v3\.[01]\.\d+\.zip", published):
        expected = {"plugins/" + style.replace("-", "_") + ".nro": None for style in STYLES}
    staging = component.source.parent
    if component.integrated:
        staging = staging / "mods"
    elif staging.parent.name == "发布":
        staging = staging.parent.parent
        if folder == COMPANIONS:
            staging = staging / "hooks"
    with ZipFile(BytesIO(raw)) as z:
        for entry in z.infolist():
            name = entry.filename
            safe_name(name)
            check(entry.orig_filename == name and not stat.S_ISLNK(entry.external_attr >> 16),
                  f"Unsupported ZIP member: {name}")
            data = z.read(entry)
            check(data, f"Empty file: {name}")
            if name in ("README.md", "使用说明.txt", "安装说明.txt", folder + "-使用说明.txt"):
                out = f"Adam说明/{folder}/{name}"
                data.decode("utf-8-sig")
            else:
                check(name.startswith(root), f"Unexpected path in {folder}: {name}")
                key = name[len(root):]
                check(key.casefold() not in occupied, f"VFS collision: {key}")
                occupied.add(key.casefold())
                if key in expected:
                    path = expected.pop(key)
                    if folder == ITEMS:
                        # A pinned pre-removal ZIP can still contain the old vault.
                        check(b"item_vault::SectionsV1" not in data and b"item-vault-" not in data,
                              "Legacy item box detected. Rebuild extra-items and the full bundle.")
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
    if MODS_ONLY in old:
        files[MODS_ONLY] = old.pop(MODS_ONLY)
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


def without_new_weapons(files):
    # Filter only after collect() authenticates each complete source archive.
    sys.path.insert(0, str(PLUGINS / "paired-weapons"))
    try:
        from companion_models import base_models_only
    finally:
        sys.path.pop(0)
    prefix = f"mods/{COMPANIONS}/romfs/nativeNX/"
    if prefix + "plugins/adam-weapon-hooks.nro" not in files:
        check(all(prefix + "plugins/" + s.replace("-", "_") + ".nro" in files for s in STYLES),
              "Expected eight integrated controllers")
        # This companion is produced without expansion models. An expanded
        # stock bank is a different input and must not be silently truncated.
        for tag in ("magnet_spike", "tonfa"):
            data = files[prefix + f"arc/frontier/{tag}.arc"]
            check(base_models_only(tag, data) == data, f"Unexpected expansion models in {tag}")
        files[MODS_ONLY] = (
            "# Adam 源码合入配套联调版\n\n"
            "含 11 个 Adam 组件，八份武器控制器直接集成配套逻辑。移出旧版配套及 adam-weapon-hooks.nro。"
            "保留匹配的增强标准 SDK、上游资源及基础武器包，配套排在基础武器包之后。"
            "新增武器需配套的联用包，不能用独立整包覆盖这些控制器和动作资源。\n"
        ).encode()
        return
    for tag in ("magnet_spike", "tonfa"):
        key = prefix + f"arc/frontier/{tag}.arc"
        files[key] = base_models_only(tag, files[key])
    files[MODS_ONLY] = (
        "# Adam 模组整合版\n\n"
        "此包只提供 Adam 的 11 个模组，不含新增武器、武器外观包或装备注册表。"
        "武器日、纹章和秘传仍使用独立 Hook。原版控制器由上游 `1-frontier-weapons` 提供。\n\n"
        "配套保留原版穿龙棍和磁斩锤的基础资源、动作、音效、特效与仪表。扩充模型由独立武器包提供。"
        "已有角色使用新增武器时，请保留原来的装备表、模型和外观插件。\n\n"
        "组件包 SHA-256 对应打包前的单包。最终文件（包括两份去除扩充模型的 ARC）以 SHA256SUMS.txt 为准。\n"
    ).encode()


def build(base=None, *, update_hiden=False, mods_only=False, integrated=None):
    files, occupied = {}, set()
    check(not integrated or (mods_only and not base), "Integrated controllers require a fresh mods-only bundle")
    packages = sorted(components(integrated), key=lambda c: c.folder)
    check(len({c.folder for c in packages}) == 11 and
          [c.folder[:7] for c in packages] == ["Adam-0-"] + ["Adam-1-"] * 3 + ["Adam-2-"] * 7,
          "Expected one Adam SDK, three shared components and seven optional features")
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
    if COMBAT not in reused:
        for wave in ("w156", "w63"):
            check(f"sound/se/pl/frontier_setsuna/{wave}.adpcm" in occupied,
                  f"Missing Setsuna wave {wave} in combat component")
    legacy_overlay = COMPANIONS in reused and "plugins/adam-weapon-hooks.nro" not in occupied
    count = 18 if legacy_overlay or integrated else 11
    check(sum(p.endswith(".nro") for p in occupied) == count, f"Expected {count} NROs")
    for bank in ("katsu", "garou", "lion", "reflect", "thunder", "moushin", "azure", "cluster",
                 "cut_arc", "drill", "scatter", "sigil", "vac"):
        check(f"effect/frontier_{bank}/particles.pel" in occupied, f"Missing effect bank: {bank}")
    if SKILLS not in reused:
        audio = f"mods/{SKILLS}/romfs/nativeNX/sound/se/pl/frontier_gap/"
        for key, wave in (("heavy", "heavy13"), ("light", "light07"), ("bow", "bow21"), ("hit", "hit130")):
            for name in (key + ".srqr", key + ".sbkr", wave + ".adpcm"):
                check(audio + name in files, f"Missing Gap sound file: {name}")
        # Verify every particle layer independently of the sound bank.
        for bank, count in (("ammo_save", 10), ("gap", 57), ("vampire", 12), ("makunashi", 20), ("shifuku", 84), ("adapt", 4), ("kougeki", 32), ("kouryu", 12)):
            prefix = f"mods/{SKILLS}/romfs/nativeNX/effect/frontier_{bank}/"
            check(prefix + "particles.pel" in files, f"Missing effect bank: {bank}")
            actual = {path for path in files if path.startswith(prefix) and path.endswith(".efl")}
            check(actual == {prefix + f"e{i}.efl" for i in range(count)},
                  f"Incorrect effect layers: {bank}")
    # The signed-off v3.0.1 snapshot used the older skill package without HID1.
    legacy = SKILLS in reused and COMPANIONS in reused and any(
        line.endswith(f"  {COMPANIONS}-v3.0.1.zip") for line in sources)
    if not legacy:
        check("effect/frontier_hiden/particles.pel" in occupied, "Missing weapon skill effects")
        files[HIDEN_GUIDE] = (ROOT / "docs/mhfz-hiden-install.md").read_bytes()
        for folder, name in ((COMBAT, "frontier-combat"), ("Adam-1-武器公共组件", "paired-weapons")):
            path = f"mods/{folder}/romfs/nativeNX/plugins/{name}.nro"
            check(b"adam::HidenV1" in files[path], f"Missing HID1 in {path}")
    if SKILLS not in reused and COMBAT not in reused:
        for folder, name in ((SKILLS, "frontier-skills"), (COMBAT, "frontier-combat")):
            path = f"mods/{folder}/romfs/nativeNX/plugins/{name}.nro"
            check(b"adam::SkillHudV1" in files[path], f"Missing skill icon service in {path}")
    check(ITEM_MANIFESTS <= occupied, "Missing extra item manifests")
    if mods_only or MODS_ONLY in files:
        without_new_weapons(files)
    guide = "adam.md"
    files["Adam安装指南.md"] = (ROOT / "docs" / guide).read_bytes()
    if integrated:
        # The historic Hiden guide installs a different controller bridge.
        # Keep its feature list and play instructions, with this build's prerequisites.
        _, heading, details = files[HIDEN_GUIDE].decode("utf-8-sig").partition("## 选择秘传")
        check(heading, "Missing Hiden play instructions")
        files[HIDEN_GUIDE] = (
            "# 武器秘传使用说明\n\n"
            "请按包内《Adam安装指南》加载同批 Adam SDK、战斗组件、武器公共组件、"
            "边境武器配套和边境技能。八个控制器来自源码合入版配套。"
            "秘传适用 14 类武器，盾斧、操虫棍、爆速斧和猎猫不在范围内。\n\n"
            + heading + details).encode("utf-8")
        # These five ZIPs have the old common install sheet for the
        # standalone controller bridge. Only its gameplay notes still apply.
        for name in list(files):
            if name.startswith("Adam说明/") and name.endswith("-使用说明.txt"):
                text = files[name].decode("utf-8-sig")
                if "adam-weapon-hooks.nro" in text:
                    start = text.index("· v3.1.4")
                    files[name] = ("本联调版使用源码合入控制器，安装顺序以包内 Adam安装指南.md 为准。\r\n"
                                   + text[start:]).encode("utf-8-sig")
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


def verify_bundle(*, require_mods_only=False, integrated=None):
    with ZipFile(OUT) as z:
        mods_only = MODS_ONLY in z.namelist()
        check(not require_mods_only or mods_only, "Expected the bundle without new weapons")
        update = HIDEN_BASE in z.namelist()
        key = HIDEN_BASE if update else BASE
        base = z.read(key).decode().strip() if key in z.namelist() else None
    verify(OUT, build(base, update_hiden=update, mods_only=mods_only, integrated=integrated))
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
    parser.add_argument("--integrated", type=Path, metavar="ZIP",
                        help="use eight source-integrated controllers with matching staged mods/ and SHA256SUMS.txt")
    parser.add_argument("--no-new-weapons", action="store_true",
                        help="exclude expansion weapon models from the companion archives")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="only verify an existing bundle")
    mode.add_argument("--extend", metavar="SHA256", help="add missing components to a verified release")
    mode.add_argument("--update-hiden", metavar="SHA256",
                      help="replace only combat, skills, weapon menu and companions")
    args = parser.parse_args()
    if args.integrated:
        args.no_new_weapons = True
    if args.no_new_weapons and (args.extend or args.update_hiden):
        parser.error("Use a complete rebuild to change the weapon resource set")
    if args.check:
        verify_bundle(require_mods_only=args.no_new_weapons, integrated=args.integrated)
    else:
        base = args.extend or args.update_hiden
        if base:
            snapshot_release(base)
        files = build(base, update_hiden=bool(args.update_hiden), mods_only=args.no_new_weapons,
                      integrated=args.integrated)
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
        verify_bundle(require_mods_only=args.no_new_weapons, integrated=args.integrated)
    with ZipFile(OUT) as z:
        print(OUT, len(z.namelist()), "files,", digest(OUT.read_bytes()))


if __name__ == "__main__":
    main()
