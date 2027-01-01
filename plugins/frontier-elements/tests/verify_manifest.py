"""Compare the shipping overlay with GU rows and optional PC and review data."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys
from zipfile import ZipFile

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "tools")]
import manifest

PREFIX = "mods/Adam-新增武器合集/romfs/nativeNX/"
FROZEN = "bc9ddc888fe785dc69d01a3ec400c4fed940772f46a16ef298c48053401bfe06"
PREVIOUS = "09ed3ccda59c26013baadbc2f2b0db10d8e9f4f50d512600dc8f53ace73ee8fd"
TONFA = "ddb533ec950ba00d6959ca1d2168cca2a84db4693523b9c4e35750f75f0a7485"
WOLF = (16, 4194)
WOLF_LEVELS = ((24, 19), (27, 21), (29, 23))
BRANCH_UPDATES = {201: ("神剑【加拉廷】·原型", "神剑加拉廷"),
                  202: ("神剑【加拉廷】", "极神剑加拉廷")}
UNRESOLVED = {4371, 4383, 4444}
LEGACY = [[11, 3], [12, 3], [13, 3], [14, 3], [15, 4]]
# Frozen digest of sorted [class, id, level, base, name, channels, parts] vectors
# from the original 43 reviewed levels. Excludes the three old 4472 previews.
REVIEWED = "afa56c1a98f96861f2fb15b186d2c4f657ff0ffde7d122d2f8af2b904a2cbef1"
# PC row, model, type, raw element, basis. Status bytes are both zero on PC.
SOURCES = {
    4445: (11596, 3670, 8, 28, "element"),
    4469: (15305, 4950, 13, 77, "element"),
    4472: (11606, 3682, 11, 22, "primary_keep_secondary"),
}
# Hand-computed from the released GU tables, independently of the generator.
# Each tuple is (original channel pair, expected final elements).
EXPECTED = {
    4445: [
        ([(3, 38), (0, 0)], [(3, 30), (4, 30)]),
        ([(3, 38), (0, 0)], [(3, 30), (4, 30)]),
        ([(3, 38), (0, 0)], [(3, 30), (4, 30)]),
        ([(3, 50), (0, 0)], [(3, 40), (4, 40)]),
    ],
    4469: [
        ([(4, 20), (6, 12)], [(5, 16), (4, 16)]),
        ([(4, 23), (6, 15)], [(5, 18), (4, 18)]),
        ([(4, 25), (6, 16)], [(5, 20), (4, 20)]),
        ([(4, 27), (6, 18)], [(5, 21), (4, 21)]),
    ],
    4472: [
        ([(4, 28), (3, 15)], [(1, 14), (4, 42), (3, 15)]),
        ([(4, 32), (3, 18)], [(1, 16), (4, 48), (3, 18)]),
        ([(4, 34), (3, 20)], [(1, 17), (4, 51), (3, 20)]),
    ],
}


def pc(path):
    from mhfz_dat import load_dat
    data = load_dat(path)
    rates, rows = (struct.unpack_from("<I", data, off)[0] for off in (0x6A8, 0x7C))
    assert (rates, rows) == (0x18F08A0, 0x987B20)
    for kind in range(6, 19):
        start = rates + (kind - 6) * 10
        pairs = [[k, v] for k, v in struct.iter_unpack("BB", data[start:start+10]) if k]
        assert pairs == manifest.RATES[str(kind)]["parts"], kind
    specs = [s for s in manifest.PLAN if (s["weapon"], s["id"]) != WOLF]
    assert len(specs) == 20
    for spec in specs:
        assert data[rows + 52 * spec["pc_row"] + 15] == spec["compound_id"], spec
    for pc_row, model, kind, value, _ in SOURCES.values():
        start = rows + 52 * pc_row
        assert struct.unpack_from("<H", data, start)[0] == model
        assert data[start+3] == 11 and data[start+15:start+19] == bytes((kind, value, 0, 0))
    print("PC", sha256(data).hexdigest(), "13 rates and all 20 source bindings verified")


def compare(rows, path):
    reference = json.loads(path.read_bytes())
    cases = {(r["weapon"], r["id"], r["level"]): r for r in reference
             if r["decision"] != "双元素待定"}
    assert len(cases) == 43 and len(reference) in (43, 46)
    for row in rows:
        if (row["weapon"], row["id"]) == WOLF or row["weapon"] == 17 and row["id"] in EXPECTED:
            continue
        key = row["weapon"], row["id"], row["level"]
        expected = cases.pop(key)
        assert row["base"] == expected["base"] and row["compound"] == expected["compound"]
        names = manifest.NAMES
        assert {names[k]: v for k, v in row["parts"]} == expected["parts"]
        assert {names[k]: v for k, v in row["channels"] if k > 5} == expected["keep_status"]
        assert {names[k]: v for k, v in row["channels"] if 1 <= k <= 5} == expected["current_elements"]
    assert not cases
    print("Original review: 19 copied bases, 24 existing elements. New levels checked separately.")


def check_levels(rows):
    frozen = []
    added = set()
    wolf = []
    for r in rows:
        wid = r["id"]
        if (r["weapon"], wid) == WOLF:
            base, value = WOLF_LEVELS[r["level"] - 1]
            assert r["channels"] == [(3, base), (0, 0)] and r["base"] == base, r
            assert r["parts"] == [(3, value), (4, value)] and r["compound"] == "雷极", r
            wolf.append(r["level"])
        elif r["weapon"] == 17 and wid in EXPECTED:
            lv = r["level"]
            channels, parts = EXPECTED[wid][lv - 1]
            assert r["channels"] == channels and r["base"] == channels[0][1], r
            assert r["parts"] == parts, r
            assert r["compound"] == {4445: "雷极", 4469: "暗", 4472: "黑焰"}[wid]
            added.add((wid, lv))
        else:
            frozen.append([r[k] for k in ("weapon", "id", "level", "base", "compound",
                                          "channels", "parts")])
    assert added == {(k, lv) for k, group in EXPECTED.items() for lv in range(1, len(group)+1)}
    assert len(frozen) == 43 and sha256(manifest.encode(sorted(frozen))).hexdigest() == REVIEWED
    assert wolf == [1, 2, 3]
    print("43 frozen levels, 11 reviewed tonfa levels and 3 user-selected GU wolf levels verified")


def check_tonfa(change, spec):
    wid, guard, text = change["id"], change["expect"], change["set"]["details"]
    pc_row, _, kind, _, basis = SOURCES[wid]
    assert (spec["pc_row"], spec["compound_id"], spec["basis"]) == (pc_row, kind, basis)
    assert change["source"] == "weapon/w17/tonfa.json"
    assert "offhand_model" in guard and len(guard["levels"]) == len(EXPECTED[wid])
    assert len(text.splitlines()) <= 4
    if wid == 4445:
        assert guard["details"].splitlines()[0] in text
        assert "雷极38/38/38/50" in text and "30/30/30/40" in text
    elif wid == 4469:
        assert guard["element2"] == 6
        assert "暗20/23/25/27" in text and "毒12/15/16/18" in text and "16/18/20/21" in text
    else:
        assert guard["element2"] == 3
        assert [v["element_value2"] for v in guard["levels"]] == [15, 18, 20]
        assert all(line in text for line in ("黑焰28/32/34", "火14/16/17", "龙42/48/51", "雷15/18/20"))


def drift(files):
    count = 0

    def reject(other):
        nonlocal count
        try:
            manifest.build_patch(other)
        except ValueError:
            count += 1
            return
        raise AssertionError("accepted drift")

    for spec in manifest.PLAN:
        key = "table/equipment/" + spec["source"]
        table = json.loads(files[key])
        row, = [r for r in table["equipments"] if r["id"] == spec["id"]]
        reject(files | {key: manifest.encode(table | {"weapon": 5})})
        reject(files | {key: manifest.encode(table | {"equipments": table["equipments"] + [row]})})
        reject({("table/equipment/weapon/other.json" if k == key else k): v
                for k, v in files.items()})
        for field in ("name", "element", "model"):
            original = row[field]
            row[field] = 0
            reject(files | {key: manifest.encode(table)})
            row[field] = original
        if (spec["weapon"], spec["id"]) == WOLF:
            for field, value in (("effects", [{"template": "adam:stygian_alternate", "params": {}}]),
                                 ("element2", 4)):
                row[field] = value
                reject(files | {key: manifest.encode(table)})
                del row[field]
            for lv in row["levels"]:
                lv["element_value2"] = 19
                reject(files | {key: manifest.encode(table)})
                del lv["element_value2"]
        if spec["id"] in (4469, 4472):
            original = row["element2"]
            row["element2"] = 2
            reject(files | {key: manifest.encode(table)})
            row["element2"] = original
            for lv in row["levels"]:
                lv["element_value2"] += 1
                reject(files | {key: manifest.encode(table)})
                lv["element_value2"] -= 1
        row["levels"][0]["element_value"] += 1
        reject(files | {key: manifest.encode(table)})
    assert count == 161
    print(count, "class, duplicate, source, name, channel, model and level mutations rejected")


def check_wolf_conversion(before, after):
    # Validate the allowed changes independently of the converter. The source
    # row, including the replaced details and STYG template, remains pinned.
    doc = json.loads(before)
    row, = [r for r in doc["equipments"] if r["id"] == 4194]
    assert row.pop("effects") == [{"template": "adam:stygian_alternate", "params": {}}]
    assert row.pop("element2") == 4
    assert [lv.pop("element_value2") for lv in row["levels"]] == [19, 22, 24]
    row["details"] = "雷极24/27/29\r\n雷、龙各19/21/23"
    eclipse, = [r for r in doc["equipments"] if r["id"] == 4198]
    assert eclipse["effects"] == [{"template": "adam:stygian_alternate", "params": {}}]
    eclipse["effects"] = [{"template": "adam:eclipse_simultaneous", "params": {}}]
    eclipse["details"] = "有效命中同时施加龙属性与毒积蓄。\r\n两者各取当级面板值，不再翻倍。"
    routed = json.loads(after)
    private = {4176, 4194, 4197, 4198, 4199, 4203}
    if any(r["id"] in private and "archive" in r for r in routed["equipments"]):
        for item in routed["equipments"]:
            if item["id"] in private:
                route = 4194 if item["id"] == 4203 else item["id"]
                assert item.pop("archive") == rf"arc\adam\ms_{route}"
        after = json.dumps(routed, ensure_ascii=False, indent=2).encode()
    assert doc == routed
    rebuilt = {manifest.WOLF_TABLE: before}
    manifest.prepare_linked(rebuilt)
    assert rebuilt == {manifest.WOLF_TABLE: after}
    for changed in (after, before.replace(b"adam:stygian_alternate", b"adam:changed", 1)):
        sample = {manifest.WOLF_TABLE: changed}
        try:
            manifest.prepare_linked(sample)
        except ValueError:
            assert sample[manifest.WOLF_TABLE] == changed
        else:
            raise AssertionError("converted a mismatched or already modified source")


def verify(mod, baseline=None):
    nx = mod / "romfs/nativeNX"
    files = manifest.read_tables(mod)
    assert len(files) == 8
    previous = None
    if baseline:
        digest = sha256(baseline.read_bytes()).hexdigest()
        assert digest in (FROZEN, PREVIOUS, TONFA)
        with ZipFile(baseline) as z:
            if digest in (PREVIOUS, TONFA):
                previous = json.loads(z.read(PREFIX + manifest.PATCH))["patches"]
                assert len(previous) == (17 if digest == PREVIOUS else 20)
            for name, data in files.items():
                old = z.read(PREFIX + name)
                if name == manifest.WOLF_TABLE:
                    check_wolf_conversion(old, data)
                else:
                    assert old == data, name
            for name in ("adam_dual_attributes.json", "adam_legacy_levels.json"):
                key = "table/equipment/patches/" + name
                assert z.read(PREFIX + key) == (nx / key).read_bytes()
        print("4194/4198 gameplay changes and private model archives verified. Legacy levels and dual opt-ins remain byte-identical")
    patch = (nx / manifest.PATCH).read_bytes()
    changes = json.loads(patch)["patches"]
    assert len(changes) == 21, f"Expected 21 compound bindings, found {len(changes)}"
    assert manifest.build_patch(files) == patch
    if previous is not None:
        for x in previous:
            if x["weapon"] == 1 and x["id"] in BRANCH_UPDATES:
                old, new = BRANCH_UPDATES[x["id"]]
                text = x["set"]["details"]
                assert text.endswith("Lv.3派生至" + old)
                x["set"]["details"] = text.removesuffix(old) + new
        assert [x for x in changes if (x["weapon"], x["id"]) != WOLF
                and (digest != PREVIOUS or x["id"] not in EXPECTED)] == previous
        print(len(previous), "previous bindings checked including exactly two Galatine branch names")
    legacy = json.loads((nx / "table/equipment/patches/adam_legacy_levels.json").read_bytes())["patches"]
    assert len(legacy) == 20
    bolt, = [p for p in legacy if (p["weapon"], p["id"]) == (17, 4445)]
    assert bolt["set"] == {"legacy_levels": LEGACY, "final_upgrade_price": 40000}
    assert bolt["expect"]["derived_from"]["target_level"] == 3
    specs = {(s["weapon"], s["id"]): s for s in manifest.PLAN}
    rows, confirmed = [], []
    tables = [json.loads(raw) for raw in files.values()]
    assert sum(len(t["equipments"]) for t in tables) == 132
    assert sum(len(w["levels"]) for t in tables for w in t["equipments"]) == 480
    assert sum(len(t["equipments"]) for t in tables if t["weapon"] == 17) == 59
    alternates = {(t["weapon"], w["id"]) for t in tables for w in t["equipments"]
                  for fx in w.get("effects", []) if (fx if isinstance(fx, str) else fx["template"])
                  == "adam:stygian_alternate"}
    assert not alternates
    direct = [(t["weapon"], w["id"]) for t in tables for w in t["equipments"]
              for fx in w.get("effects", []) if (fx if isinstance(fx, str) else fx["template"])
              == "adam:eclipse_simultaneous"]
    assert direct == [(16, 4198)]
    dual = json.loads((nx / "table/equipment/patches/adam_dual_attributes.json").read_bytes())["patches"]
    assert len(dual) == 18 and all(x["id"] not in (4194, 4198) for x in dual)
    for change in changes:
        key = change["weapon"], change["id"]
        spec = specs.pop(key)
        assert key[1] not in UNRESOLVED
        assert key[0] or key[1] not in range(201, 207)
        assert change["source"] == spec["source"]
        assert change["set"].keys() == {"details"}
        assert change["append_effects"] == [{"template": "adam:compound", "params": {}}]
        assert set(change) == {"weapon", "id", "source", "expect", "set", "append_effects"}
        if key[0] == 1 and key[1] in BRANCH_UPDATES:
            old, new = BRANCH_UPDATES[key[1]]
            assert change["expect"]["details"].endswith(old + "。")
            assert change["set"]["details"].endswith("Lv.3派生至" + new)
        if key == WOLF:
            assert spec["origin"] == "user_gu" and "pc_row" not in spec
            assert spec["compound_id"] == 8 and change["source"] == "weapon/w16/magnet_spike.json"
            assert "element2" not in change["expect"]
            assert change["set"]["details"] == "雷极24/27/29\r\n雷、龙各19/21/23"
        if key[0] == 17 and key[1] in EXPECTED:
            check_tonfa(change, spec)
            if key[1] == 4445:
                assert change["expect"]["levels"] == bolt["expect"]["levels"]
        for r in manifest.levels(spec, change["expect"]):
            if spec["basis"] == "status":
                confirmed.append(r)
                assert r["channels"] == [({0: 8, 1: 7, 8: 9, 17: 9}[r["weapon"]], r["base"]), (0, 0)]
            if key == (8, 200):
                assert change["expect"]["bin_type"] == 0 and r["channels"][0] == (9, 20)
            rows.append(r)
    assert not specs and len(confirmed) == 19 and len(rows) == 57
    assert len({(r["weapon"], r["id"]) for r in confirmed}) == 9
    check_levels(rows)
    print("Verified 132 items, 480 levels, 21 bindings, 57 compound levels", sha256(patch).hexdigest())
    drift(files)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weapons", type=Path, help="extracted weapon mod directory")
    parser.add_argument("--baseline", type=Path, help="verified legacy, dual or tonfa weapon archive")
    parser.add_argument("--reference", type=Path, help="reviewed reference-cases.json")
    parser.add_argument("--dat", type=Path, help="MHF-Z PC mhfdat.bin")
    args = parser.parse_args()
    result = verify(args.weapons, args.baseline)
    if args.reference:
        compare(result, args.reference)
    if args.dat:
        pc(args.dat)
