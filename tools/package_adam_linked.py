"""Build the weapon overlay against a verified source-integrated Adam bundle."""
import argparse
from pathlib import Path
import json
import sys
import zlib
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

sys.path.insert(0, str(Path(__file__).resolve().parent))
import package_adam as adam
import adam_magnet_archives as magnet
import adam_relic_compat as relics
import adam_weapon_names as names
from adam_legacy_levels import PATCH as LEGACY, build_patch
sys.path.insert(0, str(adam.PLUGINS / "paired-weapons"))
from companion_models import MODEL_TYPES, pack_rows, rows
sys.path.insert(0, str(adam.PLUGINS / "frontier-elements"))
from manifest import PATCH as COMPOUND, build_patch as compound_patch, prepare_linked

NAME = "Adam-新增武器合集"
PREFIX = f"mods/{NAME}/romfs/nativeNX/"
COMP = f"mods/{adam.COMPANIONS}/romfs/nativeNX/"
BANKS = {"arc/frontier/magnet_spike.arc": 303, "arc/frontier/tonfa.arc": 320}
PLUGINS = {"plugins/" + n + ".nro" for n in (
    "alatreon_fold", "eclipse_carry", "fatalis_gaze", "zin_refresh", "stygian_spike")}
TABLES = {"table/equipment/weapon/" + n + ".json" for n in (
    "adam_guan_axe", "adam_relic_00", "adam_relic_01", "adam_relic_11",
    "w16/adam_zin_ms", "w16/magnet_spike", "w17/adam_zin_tf", "w17/tonfa")}
MODELS = {"arc/adam/" + n + ".arc" for n in ("guan_axe", "relics", "zin_bolt", "zin_ms", "zin_tf")}
ALLOWED = PLUGINS | TABLES | MODELS | BANKS.keys() | {"table/kireajiData.kad"}
ELEMENT_PLUGIN = "plugins/frontier_elements.nro"
OUTPUT_PLUGINS = PLUGINS | {ELEMENT_PLUGIN}
DUAL = "table/equipment/patches/adam_dual_attributes.json"


def verify_dual(files):
    """Guard the opt-in list against ID reuse and old or swapped weapon tables."""
    expected = []
    for key in TABLES:
        table = json.loads(files[key])
        if table["weapon"] not in (16, 17):
            continue
        for w in table["equipments"]:
            if not w.get("element2") or w["id"] in (4194, 4198):
                continue
            expected.append(dict(weapon=table["weapon"], id=w["id"],
                                 source=key.removeprefix("table/equipment/"),
                                 expect={k: w[k] for k in ("element", "element2")},
                                 set={"dual_attributes": True}))
    expected.sort(key=lambda row: row["id"])
    adam.check(len(expected) == 18 and json.loads(files[DUAL]) == {"patches": expected},
               "Unexpected dual attribute targets, channels or sources")


WOLF_MOTION = (br"weapon\frontier\magnet_spike\mot\1".ljust(64, b"\0"), 0x76820D81)


def merge(key, original, overlay, motions):
    base, extra = rows(original), rows(overlay)
    if key.endswith("magnet_spike.arc"):
        # The stock 70-entry list reserves slot 69, but its offset is zero.
        # The wolf controller consumes a real motion from that final slot.
        candidate = rows(motions.read_bytes())[WOLF_MOTION]
        old = zlib.decompress(base[WOLF_MOTION][1])
        new = zlib.decompress(candidate[1])
        adam.check(adam.digest(new) == "11cb6da37156ba1ee9b96972120b635bd33543dd77068266ecc8a8010280f312",
                   "Unexpected blade motion bank")
        if old != new:
            adam.check(adam.digest(old) == "46b33ea1f264c67e3ee391526870567033176bc46b43df5d14bea6f92519e0d1"
                       and old[:284] + len(old).to_bytes(4, "little") + old[288:] == new[:len(old)],
                       "Wolf motion replacement changed an existing slot")
            base[WOLF_MOTION] = candidate
        print("Wolf LMT slot 69 at 0x1050, other motion entries preserved")
    adam.check(not base.keys() & extra.keys(), f"ARC key collision in {key}")
    adam.check(len(extra) == BANKS[key], f"Unexpected expansion rows in {key}")
    tag = Path(key).stem
    for name, kind in extra:
        stem = name.rstrip(b"\0")
        model = stem.startswith(f"weapon\\frontier\\{tag}\\".encode()) and kind in MODEL_TYPES
        flame = (tag == "magnet_spike" and stem.startswith(b"effect\\frontier_ms\\ecl4198")
                 and kind in (0x5A525C16, 0x6D5AE854))
        adam.check(model or flame, f"Unexpected expansion resource {stem!r}")
    combined = pack_rows(base | extra)
    adam.check(rows(combined) == base | extra, f"ARC round trip failed for {key}")
    if key == magnet.BASE:
        combined = magnet.sync_eclipse_boost(combined)
    print(key, len(base), "+", len(extra), "=", len(base) + len(extra))
    return combined


def build(source, integrated, motions):
    adam.verify_bundle(require_mods_only=True, integrated=integrated)
    native = source / "romfs/nativeNX"
    members = {p.relative_to(native).as_posix() for p in native.rglob("*") if p.is_file()}
    adam.check(members == ALLOWED, f"Unexpected weapon inputs {members ^ ALLOWED}")
    adam.check(not any(p.is_symlink() for p in native.rglob("*")), "Symlink in weapon inputs")
    files = {k: (native / k).read_bytes() for k in members}
    prepare_linked(files)
    files[relics.PATCH] = relics.build_patch()
    files[names.PATCH] = names.build_patch(files)
    files[DUAL] = Path(__file__).with_name("adam_dual_attributes.json").read_bytes()
    verify_dual(files)
    files[LEGACY] = build_patch(files)
    files[COMPOUND] = compound_patch(files)
    files[ELEMENT_PLUGIN] = (adam.PLUGINS / "frontier-elements/frontier_elements.nro").read_bytes()
    adam.check(b"mhgu::HunterElementsV1" in files[ELEMENT_PLUGIN]
               and b"adam:compound" in files[ELEMENT_PLUGIN], "Missing compound weapon binding")
    files["plugins/stygian_spike.nro"] = (adam.PLUGINS / "stygian-spike/stygian_spike.nro").read_bytes()
    eclipse = files["plugins/stygian_spike.nro"]
    adam.check(all(tag in eclipse for tag in (b"mhgu::HunterHitExtensionsV1",
               b"mhgu::HunterElementsV1", b"adam:eclipse_simultaneous"))
               and b"adam:stygian_alternate" not in eclipse, "Expected direct Eclipse provider")
    visual = b"frontier::MagnetVisualV1"
    for plugin in ("alatreon-fold", "eclipse-carry"):
        name = plugin.replace("-", "_") + ".nro"
        data = (adam.PLUGINS / plugin / name).read_bytes()
        adam.check(visual in data, f"Missing MGV1 in {name}")
        files["plugins/" + name] = data
    for k in OUTPUT_PLUGINS:
        adam.check(files[k][16:20] == b"NRO0", f"Broken NRO {k}")
    with ZipFile(adam.OUT) as z:
        adam.check(visual in z.read(COMP + "plugins/magnet_spike.nro"),
                   "Magnet Spike controller needs MGV1")
        combat, = [n for n in z.namelist() if n.endswith("/frontier-combat.nro")]
        adam.check(b"mhgu::HunterHitAttributesV1" in z.read(combat), "Combat component needs HXA1")
        adam.check(all(tag in z.read(combat) for tag in (b"mhgu::HunterElementsV1", b"mhgu::AffinityScopeV1")),
                   "Combat component needs HEL1 and AFS1")
        paired, = [n for n in z.namelist() if n.endswith("/paired-weapons.nro")]
        adam.check(b"paired::ElementHandsV1" in z.read(paired), "Missing PEH1")
        for api in (b"adam::ElementDetailV1", b"adam::ElementDetailV2"):
            adam.check(api in z.read(paired) and api in files[ELEMENT_PLUGIN],
                       f"Incompatible compound detail service: {api!r}")
        occupied = {p.split("/romfs/nativeNX/", 1)[1].casefold() for p in z.namelist()
                    if "/romfs/nativeNX/" in p}
        adam.check(occupied.intersection(k.casefold() for k in files) == BANKS.keys(),
                   "Unexpected companion or weapon VFS overlap")
        for key in BANKS:
            files[key] = merge(key, z.read(COMP + key), files[key], motions)
    # The model lookup uses the equipment's own archive. Keep common actions,
    # visual effects, and every companion resource at the controller's path.
    magnet.split(files)
    adam.check(not occupied.intersection(magnet.SHARDS), "Companion shadows a private archive")
    adam.check(compound_patch(files) == files[COMPOUND], "Archive split changed combat bindings")
    ids, levels = {}, 0
    for key in TABLES:
        table = json.loads(files[key])
        for w in table["equipments"]:
            ident = table["weapon"], w["id"]
            adam.check(ident not in ids, f"Duplicate weapon {ident}")
            ids[ident] = w
            levels += len(w["levels"])
    adam.check((len(ids), levels) == (132, 480), "Wrong weapon manifest set")
    adam.check(ids[16, 4198]["effects"] == [{"template": "adam:eclipse_simultaneous", "params": {}}]
               and all(b"adam:stygian_alternate" not in v for k, v in files.items() if k.endswith(".json")),
               "Missing Eclipse binding or an alternating effect survived")
    wolf = ids[16, 4194]
    adam.check(not wolf.get("effects") and not wolf.get("element2")
               and [v["element_value"] for v in wolf["levels"]] == [24, 27, 29]
               and all("element_value2" not in v for v in wolf["levels"]),
               "Wolf must have only one GU base, with no alternating effect")
    adam.check(sum(bool(w.get("element2")) for (kind, _), w in ids.items() if kind == 16) == 8,
               "Only 4194 changes to a single base")
    print("132 weapons, 480 levels, 8 tables, 18 dual opt-ins, 21 compound weapons (57 levels), 20 legacy weapons, 6 plugins, 2 common ARCs and 5 private ARCs")
    files = {PREFIX + k: data for k, data in files.items()}
    files["联调说明.txt"] = (
        "GU 1.4 离线联调构建，尚未完成实机和联机验证。\r\n"
        "保留配套八个控制器。此包排在同批 Adam 合集之后。请使用本批标准 SDK，避免首次预览误用原版模型。\r\n"
        "磁斩锤的公共动作和特效仍在主包。6 件高清武器另用 5 个按需加载的资源包，4194 与 4203 共用一包。请保留全部文件。\r\n"
        "勿和旧版同名整包、狼系派生覆盖包或旧控制器 Hook 同时加载。\r\n"
        "18 件常规同击双属性保持原样。双牙斩锤【雷狱】4194 每击雷极，雷龙各 19/21/23。\r\n"
        "光辉or暗影（蚀日 4198）同击龙毒，龙 20/23/25/27、毒积蓄 12/15/16/18，不再翻倍。\r\n"
        "本包替代旧版交替规则。请保留随包 stygian_spike.nro 和 4198 新绑定，勿加载旧交替补丁。\r\n"
        "21 件武器的 57 档复合属性由同批 SDK、战斗组件、武器公共组件及本包的 frontier_elements.nro 共同支持。\r\n"
        "三剑只开放 Adam 新制和购买。已有上游装备可继续强化，但不自动转成 Adam 版。\r\n"
        "复合武器的装备详情第 1 页显示原作属性名和基数，保留异常、技能加成和独立雷。双狼显示雷极 24/27/29，极神剑显示光 32 与原麻痹。旧上游装备不追加光属性。\r\n"
        "青电主棍为雷极，混沌黑蚀龙棍为暗加毒，祖龙棍为黑焰加原雷，原雷只结算一次。\r\n"
        "详情按等级列出未加成分量，原生双剑仍分手。帝征斧保留爆破 20 和强击瓶。\r\n"
        "煌黑龙的磁强开刃和蚀日的专属磁强粒子需要同批 MGV1 磁斩锤配套。蚀日磁强粒子已恢复原色和透明度。\r\n"
        "10 件磁斩锤和 10 件穿龙棍恢复旧等级。旧 Lv11–14 对应倒数第二级，Lv15 对应末级，最后一次强化为 40,000z。\r\n"
        "载入时保留存档原值，成功强化或派生才写入新等级。请先备份角色，未声明的旧等级请先核对来源。\r\n"
        f"配套 Adam 合集 SHA-256  {adam.digest(adam.OUT.read_bytes())}\r\n"
    ).encode("utf-8-sig")
    files["文件校验.sha256"] = adam.checksum_list(files)
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="3.3 weapon-only mod directory with ARC deltas")
    parser.add_argument("output", type=Path)
    parser.add_argument("--integrated", type=Path, required=True)
    parser.add_argument("--wolf-arc", type=Path, required=True,
                        help="known full magnet_spike.arc containing motion slot 69")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    files = build(args.source, args.integrated, args.wolf_arc)
    out = args.output / (NAME + ".zip")
    if not args.check:
        args.output.mkdir(parents=True, exist_ok=True)
        adam.check(not any(args.output.iterdir()), "Use a new output directory")
        with ZipFile(out, "x") as z:
            for path, data in sorted(files.items()):
                z.writestr(ZipInfo(path), data, compress_type=ZIP_DEFLATED)
                dest = args.output / path
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
        out.with_suffix(".zip.sha256").write_bytes(adam.checksum_list({out.name: out.read_bytes()}))
    adam.verify(out, files)
    adam.check(out.with_suffix(".zip.sha256").read_bytes() == adam.checksum_list({out.name: out.read_bytes()}),
               "Weapon checksum mismatch")
    for path, data in files.items():
        adam.check((args.output / path).read_bytes() == data, f"Weapon staging mismatch {path}")
    print(out, adam.digest(out.read_bytes()))


if __name__ == "__main__":
    main()
