"""Generate the linked equipment bindings and the plugin's immutable GU level data."""
import argparse
from hashlib import sha256
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
PATCH = "table/equipment/patches/adam_compound.json"
DATA = HERE / "src/data.rs"
PLAN = json.loads((HERE / "weapons.json").read_bytes())
RATES = json.loads((HERE / "rates.json").read_bytes())
NAMES = ("无", "火", "水", "雷", "龙", "冰", "毒", "麻痹", "睡眠", "爆破")
TEMPLATE = "adam:compound"
WOLF_TABLE = "table/equipment/weapon/w16/magnet_spike.json"
WOLF_SOURCE = "e50f8c442a16d8d5d846813214dd1ab57f1ad3ab709b46aa4530d16ea551da75"
WOLF_DETAILS = "雷极24/27/29\r\n雷、龙各19/21/23"
ECLIPSE_SOURCE = "42d89959841c9c1d82011dbb7a4a7a39e0de763c9091e838f77e693bb3f7a8b8"
ECLIPSE_DETAILS = "有效命中同时施加龙属性与毒积蓄。\r\n两者各取当级面板值，不再翻倍。"
BRANCH_NAMES = {(1, 201): "神剑加拉廷", (1, 202): "极神剑加拉廷"}


def encode(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def read_tables(mod):
    nx = mod / "romfs/nativeNX"
    return {p.relative_to(nx).as_posix(): p.read_bytes()
            for p in (nx / "table/equipment/weapon").rglob("*.json")}


def wolf_source(files):
    table = json.loads(files[WOLF_TABLE])
    wolves = [r for r in table["equipments"] if r["id"] == 4194]
    if table["weapon"] != 16 or len(wolves) != 1:
        raise ValueError("Expected exactly one w16/4194")
    return table, wolves[0]


def prepare_linked(files):
    """Convert the verified 3.3 source in the packaging copy, before any patches."""
    table, row = wolf_source(files)
    if sha256(encode(row)).hexdigest() != WOLF_SOURCE:
        raise ValueError("Missing or changed original alternating w16/4194")
    eclipses = [r for r in table["equipments"] if r["id"] == 4198]
    if len(eclipses) != 1 or sha256(encode(eclipses[0])).hexdigest() != ECLIPSE_SOURCE:
        raise ValueError("Missing or changed original alternating w16/4198")
    # EEF1 patches cannot replace old effects. Convert both verified source
    # records in the packaging copy, without modifying any other equipment.
    eclipse = eclipses[0]
    eclipse["effects"] = [{"template": "adam:eclipse_simultaneous", "params": {}}]
    eclipse["details"] = ECLIPSE_DETAILS
    del row["effects"], row["element2"]
    for lv in row["levels"]:
        del lv["element_value2"]
    row["details"] = WOLF_DETAILS
    files[WOLF_TABLE] = json.dumps(table, ensure_ascii=False, indent=2).encode()


def select(files):
    """Lock both the source path and the whole row, including recipes and raw values."""
    index = {}
    for key, raw in files.items():
        if not key.startswith("table/equipment/weapon/") or not key.endswith(".json"):
            continue
        doc = json.loads(raw)
        for row in doc["equipments"]:
            identity = (doc["weapon"], row["id"])
            if identity in index:
                raise ValueError(f"Duplicate equipment {identity}")
            index[identity] = key.removeprefix("table/equipment/"), row
    for spec in PLAN:
        identity = spec["weapon"], spec["id"]
        source, row = index.get(identity, (None, None))
        # Both the original monolithic pack and the verified private route
        # have the same gameplay row. No other override is accepted.
        if identity == (16, 4194) and row and row.get("archive") == r"arc\adam\ms_4194":
            row = row.copy()
            del row["archive"]
        if source != spec["source"] or sha256(encode(row)).hexdigest() != spec["sha256"]:
            raise ValueError(f"Missing or changed source for {identity}: {source}")
        if spec["weapon"] >= 16 and spec["id"] >> 8 != spec["weapon"]:
            raise ValueError(f"Unexpected extended equipment ID for {identity}")
        if identity == (16, 4194):
            if (spec.get("origin") != "user_gu" or "pc_row" in spec
                    or spec["compound_id"] != 8 or spec["basis"] != "element"):
                raise ValueError("4194 is a user-selected GU recipe")
        elif "pc_row" not in spec or "origin" in spec:
            raise ValueError(f"Expected PC attribution for {identity}")
        yield spec, row


def levels(spec, row):
    """Copy the configured basis once. In combat, status rolls never supply element values."""
    rate = RATES[str(spec["compound_id"])]
    for lv, stage in enumerate(row["levels"], 1):
        channels = [(row.get("element" + s, 0), stage.get("element_value" + s, 0))
                    for s in ("", "2")]
        elems = [(k, v) for k, v in channels if 1 <= k <= 5]
        status = [(k, v) for k, v in channels if 6 <= k <= 9]
        keep_secondary = spec["basis"] == "primary_keep_secondary"
        if keep_secondary:
            # Only the ancestor recolour retains an independent GU thunder channel.
            if ((spec["weapon"], spec["id"], spec["compound_id"]) != (17, 4472, 11)
                    or [k for k, _ in channels] != [4, 3]):
                raise ValueError(f"Expected 4472 dragon + thunder: {spec}, {channels}")
            base = channels[0][1]
        elif spec["basis"] == "status" and not elems and len(status) == 1:
            base = status[0][1]
        elif spec["basis"] == "element" and len(elems) == 1:
            base = elems[0][1]
        else:
            raise ValueError(f"Unexpected GU attribute channels for {spec}: {channels}")
        parts = [(k, base * percent // 100) for k, percent in rate["parts"]]
        if keep_secondary:
            parts.append(channels[1])
        if len({kind for kind, _ in parts}) != len(parts):
            raise ValueError(f"Duplicate elemental channel for {spec}: {parts}")
        if not 2 <= len(parts) <= 3 or not all(1 <= k <= 5 and v > 0 for k, v in parts):
            raise ValueError(f"Invalid split for {spec}: {parts}")
        yield dict(weapon=spec["weapon"], id=spec["id"], level=lv, base=base,
                   channels=channels, parts=parts, compound=rate["name"])


def rust_data(selected):
    rows = [dict(r, compound_id=spec["compound_id"])
            for spec, row in selected for r in levels(spec, row)]
    keys = [(r["weapon"], r["id"], r["level"]) for r in rows]
    if len(selected) != 21 or len(rows) != 57 or keys != sorted(set(keys)):
        raise ValueError("Check the order and scope of the 21 compound weapons")
    lines = ["""// Generated by manifest.py --write from the linked GU equipment manifests.
// The original channels include status. Only parts are elemental damage.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Row {
    pub weapon: u16,
    pub id: u16,
    pub level: u16,
    pub base: u16,
    pub compound: u16,
    pub name: &'static core::ffi::CStr,
    pub channels: [(u16, u16); 2],
    pub parts: [(u16, u16); 3],
}

#[rustfmt::skip]
pub static ROWS: &[Row] = &["""]
    for r in rows:
        parts = r["parts"] + [(0, 0)] * (3 - len(r["parts"]))
        lines.append(f'    Row {{ weapon: {r["weapon"]}, id: {r["id"]}, level: {r["level"]}, '
                     f'base: {r["base"]}, compound: {r["compound_id"]}, name: c"{r["compound"]}", '
                     f'channels: {r["channels"]}, parts: {parts} }},')
    lines.append("""];

/// GU display level, starting at one. Unknown levels never fall back to max.
pub fn lookup(weapon: u16, id: u16, level: u16) -> Option<&'static Row> {
    let index = ROWS
        .binary_search_by_key(&(weapon, id, level), |r| (r.weapon, r.id, r.level))
        .ok()?;
    Some(&ROWS[index])
}
""")
    return "\n".join(lines)


def details(spec, row):
    """One description is shared by all ranks. Show unbuffed values in level order."""
    rows = list(levels(spec, row))
    if (spec["weapon"], spec["id"]) == (16, 4194):
        return WOLF_DETAILS
    if spec["weapon"] == 8:
        return {
            "default": "斧剑共用爆破20　强击瓶\r\n复合启用时　炎20\r\n火14　龙14",
            "chT": "斧劍共用爆破20　強擊瓶\r\n複合啟用時　炎20\r\n火14　龍14",
            "jpn": "両モードで爆破20　強撃ビン\r\n複属性有効時　炎20\r\n火14　龍14",
            "eng": "Blast 20 in both modes. Power Phial.\r\nCompound enabled (Flame 20)\r\nFire 14 / Dragon 14",
        }
    first = rows[0]
    bases = "/".join(str(r["base"]) for r in rows)
    lines = [f'复合启用时　{first["compound"]}{bases}']
    # Equal components share a single line to fit the description panel.
    groups = {}
    for i, (kind, _) in enumerate(first["parts"]):
        values = "/".join(str(r["parts"][i][1]) for r in rows)
        groups.setdefault(values, []).append(NAMES[kind])
    for values, names in groups.items():
        lines.append("、".join(names) + ("各" if len(names) > 1 else "") + values)
    for i, (kind, _) in enumerate(first["channels"]):
        if kind > 5:
            lines.append(NAMES[kind] + "/".join(str(r["channels"][i][1]) for r in rows))
    if (spec["weapon"], spec["id"]) == (17, 4445):
        lines.append(row["details"].splitlines()[0])
    if "可派生为" in row["details"]:
        target = BRANCH_NAMES.get((spec["weapon"], spec["id"]),
                                  row["details"].splitlines()[-1].removesuffix("。"))
        lines.append(f"Lv.{len(rows)}派生至{target}")
    return "\r\n".join(lines)


def build_patch(files):
    selected = list(select(files))
    if DATA.read_text(encoding="utf-8") != rust_data(selected):
        raise ValueError("Stale src/data.rs. Run manifest.py --write, then rebuild frontier-elements.")
    patches = []
    for spec, row in selected:
        guard = {k: row[k] for k in ("name", "model", "offhand_model", "levels", "element",
                                     "element2", "bin_type", "details") if k in row}
        patches.append(dict(weapon=spec["weapon"], id=spec["id"], source=spec["source"],
                            expect=guard, set={"details": details(spec, row)},
                            append_effects=[{"template": TEMPLATE, "params": {}}]))
    return encode({"patches": patches}) + b"\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weapons", type=Path, help="mod directory containing romfs/nativeNX")
    parser.add_argument("--write", action="store_true", help="regenerate src/data.rs before building")
    args = parser.parse_args()
    files = read_tables(args.weapons)
    if sha256(encode(wolf_source(files)[1])).hexdigest() == WOLF_SOURCE:
        prepare_linked(files)
    if args.write:
        DATA.write_text(rust_data(list(select(files))), encoding="utf-8", newline="\n")
    patch = build_patch(files)
    print("21 weapons / 57 levels", PATCH, sha256(patch).hexdigest())
