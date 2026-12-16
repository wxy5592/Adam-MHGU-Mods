"""Test packaging in isolation. Never distribute these fixture rows."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from package import archive


def main():
    with TemporaryDirectory() as temp:
        root = Path(temp)
        (root / "extra_items.nro").write_bytes(b"fixture")
        (root / "使用说明.txt").write_text("测试", encoding="utf8")
        plugin = "mods/Adam-2-扩展道具/romfs/nativeNX/plugins/extra-items.nro"
        target = "mods/Adam-2-扩展道具/romfs/nativeNX/table/item/extra-items/f1546.json"
        with ZipFile(archive(root)) as z:
            assert z.namelist() == [plugin, "使用说明.txt"]
        first = root / "src/items/a/item.json"
        second = root / "src/items/b/item.json"
        first.parent.mkdir(parents=True)
        second.parent.mkdir(parents=True)
        row = dict(id=21546, name="测试", description="fixture", max_carry=1)
        data = json.dumps({"items": [row]}, ensure_ascii=False).encode()
        first.write_bytes(data)
        with ZipFile(archive(root)) as z:
            assert z.namelist() == [plugin, target, "使用说明.txt"]
            assert z.read(target) == data
        for change in ({}, {"id": 20000}, {"id": 36701}, {"id": 21547, "max_carry": 100},
                       {"id": 21547, "name": ""}):
            second.write_text(json.dumps({"items": [row | change]}), encoding="utf8")
            try:
                archive(root)
            except ValueError:
                pass
            else:
                raise AssertionError(change)
        first.rename(first.with_suffix(".disabled"))
        second.rename(second.with_suffix(".disabled"))
        with ZipFile(archive(root)) as z:
            assert z.namelist() == [plugin, "使用说明.txt"]
    print("PASS empty package, single item, stable path, duplicate, ID and carry bounds, disabled rows")


if __name__ == "__main__":
    main()
