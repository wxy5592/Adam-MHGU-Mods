"""核对 MHF-Z 道具索引与四件发布道具。翻译表、IDA 导出及外部模组目录均为可选输入。"""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mhfz_item_index as idx


def exact(items, query):
    return [r["fz"] for rank, r in idx.search(items, query) if rank == 0]


def verify_providers(mods, expected):
    # providers() always indexes the repository alongside the input folder.
    found = idx.providers(mods or idx.ROOT / "plugins")
    for item in (21537, 21548, 24358, 24750):
        assert any("plugins/extra-items/src/items/" in Path(p).as_posix()
                   for p in found[item]), f"Missing Adam item GU{item}"
    if mods:
        # A local source record must not satisfy an external fixture assertion.
        for item in expected or [21537]:
            paths = [(idx.HOME / p).resolve() for p in found[item]]
            if not any(p.is_relative_to(mods) and "romfs/nativeNX/table/item/" in p.as_posix()
                       for p in paths):
                raise AssertionError(f"Missing external item GU{item} under {mods}")


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="可用解压后的分目录整包进行外部核对，例如 --mods mods --expect-gu 21537 --expect-gu 24750")
    parser.add_argument("--dat", type=Path, default=idx.DAT, help="PC 的 mhfdat.bin，默认读取仓库上级的 MHF/dat/")
    parser.add_argument("--translation", type=Path, help="可选中文对照目录，含 ja、zh、ptr 三份子目录")
    parser.add_argument("--refs", type=Path, help="可选的 Vita IDA decompiled.c 导出")
    parser.add_argument("--mods", type=Path, help="可选的外部 mods 目录，按各模组 romfs/nativeNX/table/item/ 查找")
    parser.add_argument("--expect-gu", type=int, action="append", help="指定外部道具编号，可重复，提供 --mods 时默认 21537")
    args = parser.parse_args()
    if args.expect_gu and not args.mods:
        parser.error("--expect-gu 需要配合 --mods")
    if args.mods and not args.mods.is_dir():
        parser.error("--mods 必须指向存在的目录")
    verify_providers(args.mods.resolve() if args.mods else None, args.expect_gu)
    data = idx.load_dat(args.dat)
    translations = idx.chinese(args.translation, data) if args.translation else None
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
    refs = None
    if args.refs:
        refs = idx.callers(args.refs)
        assert ("81841CCA", "81742C8C") in refs[1546]
        assert ("818412EE", "81742EF4") in refs[4360]
    print(f"PASS {len(items)} slots, table bounds, original names, variants, ID mapping, "
          f"4 Adam items, translations={bool(translations)}, "
          f"literal IDs={len(refs) if refs is not None else 'skipped'}, external mods={bool(args.mods)}")


if __name__ == "__main__":
    main()
