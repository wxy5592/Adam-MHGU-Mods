"""Regression against the user's read-only PC tables and Vita IDA export."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mhfz_item_index as idx


def exact(items, query):
    return [r["fz"] for rank, r in idx.search(items, query) if rank == 0]


def main():
    data = idx.load_dat(idx.DAT)
    path = idx.DAT.parent.parent / "MHF External tool 5.39d-0822"
    translations = idx.chinese(path, data) if path.is_dir() else None
    items = list(idx.rows(data, translations))
    idx.check(items)
    assert items[0]["gu"] == "" and items[0]["status"] == "空槽"
    assert items[-1]["status"] and items[-1]["offset"] == "0xc3f210"
    assert all(r["gu"] == i + 20000 for i, r in enumerate(items) if i)
    assert all(len(r["raw"]) == 72 for r in items)
    r = items[1546]
    assert (r["offset"], r["name_offset"], r["desc_offset"]) == ("0xbb9f08", "0x2a88c5", "0x23dc99")
    assert (r["carry_raw"], r["rarity_raw"], r["sell_raw"]) == (1, 4, 100)
    assert items[4392]["jp"] == "支給用根性札"
    for q in ("F1546", "1546", "0x60A", "GU21546", "根性札", "毅力符"):
        assert exact(items, q) == [1546], q
    for q in ("根性札Ｇ", "根性札グレート", "毅力符G"):
        assert exact(items, q) == [4360], q
    assert exact(items, "补给用根性札") == [4392]
    for q in ("高级高速磨刀石", "高级高速砥石", "高級高速砥石", "GU24750"):
        assert exact(items, q) == [4750], q
    assert exact(items, "飛竜種の翼") == [1313]
    assert not idx.search(items, "F16701") and not idx.search(items, "GU20000")
    if translations:
        assert exact(items, "飛龍種的翅膀") == [1313]
        if sys.platform == "win32":
            assert exact(items, "飞龙种的翅膀") == [1313]
    by_name = idx.defaultdict(list)
    for r in items:
        by_name[r["jp"]].append(r["fz"])
    name, ids = next((n, ids) for n, ids in by_name.items() if len(ids) > 1 and idx.norm(n))
    assert set(ids) <= set(exact(items, name))
    changed = bytearray(data)
    for at in (0xfc, 0xa70, 0xb9c0a0 + idx.COUNT * 4, 0xb8bba0 + idx.COUNT * 4):
        changed[at] ^= 1
        try:
            next(idx.rows(changed, None))
        except ValueError:
            pass
        else:
            raise AssertionError(f"accepted changed table at {at:#x}")
        changed[at] ^= 1
    refs = idx.callers(idx.IDA)
    assert ("81841CCA", "81742C8C") in refs[1546]
    assert ("818412EE", "81742EF4") in refs[4360]
    assert any("em110-supremacy-doragyurosu" in p for p in idx.providers(idx.HOME / "MHGURecomp/mods")[21313])
    print(f"PASS {len(items)} slots, table bounds, original names, variants, ID mapping, "
          f"translations={bool(translations)}, {len(refs)} literal IDs and existing material")


if __name__ == "__main__":
    main()
