"""Cross-check the four equipment records against a GU 1.4 ROMFS without writing files."""
import argparse
import json
import os
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Each branch starts from a different native catalogue. Levels here are one-based.
BRANCHES = {
    16: ("00", 8, 9, 4099, 4100, 3, "zin_ms", "卫士磁斩锤", "王牙磁斩锤【雷轰】"),
    17: ("11", 17, 20, 4355, 4356, 2, "zin_tf", "双战棍", "王牙棍【雷公】"),
}
MODELS = {4099: "wk401", 4100: "zin", 4355: "wh656", 4356: "wi529"}
ATTACK = {
    4100: [125, 135, 165, 205, 265, 295, 315],
    4356: [125, 135, 185, 205, 260, 270, 310],
}
THUNDER = {
    4100: [33, 36, 40, 45, 47, 49, 51],
    4356: [20, 22, 23, 24, 26, 27, 28],
}
# Fixed ingredients that intentionally differ from the template. Category costs
# are accounted for separately, including when these rows have a category.
CHANGED = {
    (4100, 1): [(1238, 4), (1244, 2), (1252, 3)],
    (4100, 3): [(1239, 4), (1245, 2), (1253, 3), (1255, 1)],
    (4100, 5): [(1240, 4), (1246, 2), (1254, 3), (1251, 1)],
    (4100, 6): [(1492, 3), (1249, 2)],
    (4356, 1): [(1244, 1), (1247, 2), (1238, 4)],
    (4356, 3): [(1245, 2), (1248, 4), (1242, 2), (1255, 1)],
    (4356, 5): [(1246, 2), (1249, 3), (1243, 2), (1240, 2)],
}


def rows(path, width):
    raw = path.read_bytes()
    count, = struct.unpack_from("<I", raw, 4)
    assert len(raw) == 8 + width * count, (path, count, len(raw))
    return [raw[i:i + width] for i in range(8, len(raw), width)]


def materials(recipe, expected, category, points, items, where):
    assert set(recipe) == {"materials"}, where
    pairs = recipe["materials"]
    assert 1 <= len(pairs) <= 4, where
    assert all(type(i) is int and 1 <= i <= 2990 and type(n) is int and 1 <= n <= 255
               for i, n in pairs), where
    remaining = dict(pairs)
    assert len(remaining) == len(pairs), (where, "duplicate item")
    for item, count in expected:
        assert remaining.pop(item, None) == count, (where, item, count)
    if category:
        assert len(remaining) == 1 and points > 0, where
        item, count = remaining.popitem()
        # GU 0x185694 reads a byte and eight little-endian category IDs.
        value, *cats = struct.unpack_from("<B8H", items[item], 27)
        assert category in cats and value * count == points, (where, category, points, item)
    assert not remaining, (where, remaining)


def verify_branch(table, items, curves, weapon):
    w, parent, child, base_id, zin_id, gate, archive, name, zin_name = BRANCHES[weapon]
    manifest = json.loads((ROOT / f"w{weapon}.json").read_text(encoding="utf-8"))
    assert manifest["weapon"] == weapon and manifest["archive"] == "arc\\adam\\" + archive
    base, zin = manifest["equipments"]
    assert (base["id"], zin["id"], base["name"], zin["name"]) == (base_id, zin_id, name, zin_name)
    assert "forge_recipe" not in zin and "derivations" not in zin
    assert base["model"] != zin["model"]
    branch, = base["derivations"]
    assert (branch["level"], branch["target"]) == (gate, zin_id)

    dual = int(w == "11")
    heads = rows(table / f"weapon{w}BaseData.w{w}d", 33 + dual)
    levels = rows(table / f"weapon{w}LevelData.w{w}d", 15 + 2 * dual)
    forge = rows(table / f"weaponCreateW{w}.wcd", 38)
    recipes = {struct.unpack_from("<HH", row): row for row in rows(table / f"weaponProcessW{w}.wpd", 32)}
    assert (gate, child) in zip(heads[parent][-10::2], heads[parent][-9::2])
    assert not any(struct.unpack_from("<H", row, 2)[0] == child for row in forge)

    for equipment, native in ((base, parent), (zin, child)):
        eid = equipment["id"]
        assert eid >> 8 == weapon and eid & 255 and equipment["details"].strip()
        assert "shop" not in equipment and "derived_from" not in equipment
        assert equipment["model"] == f"weapon\\adam\\{archive}\\{MODELS[eid]}"
        assert equipment.get("offhand_model") == (equipment["model"] + "_off" if dual else None)
        head = heads[native]
        assert struct.unpack_from("<I", head)[0] == native
        assert equipment["rarity"] == head[11] + 1
        assert equipment["price"] == struct.unpack_from("<I", head, 12)[0]
        assert equipment["price_change_level"] == head[16] and equipment["limit_level"] == head[10]
        assert equipment.get("element", 0) == head[17] == (3 if eid == zin_id else 0)
        assert equipment.get("element2", 0) == (7 if eid == 4356 else 0)
        effects = [{"template": "frontier_tf:dual_element", "params": {}}] if eid == 4356 else []
        assert equipment.get("effects", []) == effects
        native_levels = [row for row in levels if row[4] == native]
        assert len(equipment["levels"]) == len(native_levels) == head[9] + head[10]
        for lv, (row, gu) in enumerate(zip(equipment["levels"], native_levels), 1):
            where = eid, lv
            assert gu[5] == lv
            assert (row["sharpness_type"], row["sharpness_level"]) == (gu[6], gu[7]), where
            assert gu[6] < 164 and gu[7] <= 12 and row["slots"] == gu[-1] <= 3, where
            curve = struct.unpack("<7H", curves[gu[6]])
            assert tuple(sorted(curve)) == curve and curve[-1] == 450, where
            atk, defense, affinity, thunder = struct.unpack_from("<hBbh", gu, 8)
            assert row.get("defense", 0) == defense and row.get("affinity", 0) == affinity, where
            assert row["attack"] == (ATTACK[eid][lv - 1] if eid == zin_id else atk), where
            assert row.get("element_value", 0) == (THUNDER[eid][lv - 1] if eid == zin_id else 0), where
            assert abs(row["attack"] - atk) * 100 <= atk * 5, where
            assert abs(row.get("element_value", 0) - thunder) * 100 <= thunder * 15, where
            assert row.get("element_value2", 0) == (5 + lv if eid == 4356 else 0), where
            assert ("upgrade_recipe" in row) == (lv < len(native_levels)), where

            # GU process rows are keyed by destination. WTR3 stores costs at the source level.
            price_row = recipes[native, lv]
            fixed = [struct.unpack_from("<HB", price_row, 4 + 3 * j) for j in range(4)]
            category, points = struct.unpack_from("<HH", price_row, 16)
            if lv > 1:
                recipe = equipment["levels"][lv - 2]["upgrade_recipe"]
            elif eid == zin_id:
                recipe = branch["recipe"]
            else:
                recipe = base["forge_recipe"]
                # Defender has no direct Lv.1 forge. Use its Lv.1 derivation materials.
                if dual:
                    create, = (r for r in forge if struct.unpack_from("<HH", r) == (1, parent))
                    fixed = [struct.unpack_from("<HB", create, 6 + 4 * j) for j in range(4)]
                    category, points = struct.unpack_from("<HH", create, 22)
            materials(recipe, CHANGED.get(where, [(i, n) for i, n in fixed if i]),
                      category, points, items, where)
    print(f"w{weapon}: {name} Lv.{gate} → {zin_name} / {len(base['levels'])}+{len(zin['levels'])} levels verified")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--romfs", type=Path, default=os.environ.get("MHGU_ROMFS"))
    args = parser.parse_args()
    if not args.romfs:
        parser.error("Set MHGU_ROMFS or supply --romfs <GU 1.4 ROMFS>")
    table = args.romfs / "nativeNX" / "table"
    items = rows(table / "itemData.itm", 44)
    assert len(items) == 2991 and all(struct.unpack_from("<I", r)[0] == i for i, r in enumerate(items))
    curves = rows(table / "kireajiData.kad", 14)
    for weapon in BRANCHES:
        verify_branch(table, items, curves, weapon)


if __name__ == "__main__":
    main()
