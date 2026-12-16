"""Build the independent MHGURecomp archive, never bundle the SDK or user files."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import json
import shutil
import subprocess

root = Path(__file__).resolve().parent
mod = "Adam-2-扩展道具"
native = Path(mod, "romfs", "nativeNX")


def frontier_items(source):
    """One SDK manifest per item. Never collect unrelated files from dist."""
    entries = {}
    for path in sorted((source / "src/items").glob("*/item.json")):
        data = path.read_bytes()
        doc = json.loads(data.decode("utf8"))
        rows = doc.get("items") if isinstance(doc, dict) else None
        if (not isinstance(rows, list) or len(rows) != 1 or len(doc) != 1
                or not isinstance(rows[0], dict)):
            raise ValueError(f"{path}: expected one item under items")
        row = rows[0]
        gu, carry = row.get("id"), row.get("max_carry")
        if type(gu) is not int or not 20001 <= gu <= 36700:
            raise ValueError(f"{path}: expected GU ID for MHF-Z F1..F16700")
        if type(carry) is not int or not 1 <= carry <= 99:
            raise ValueError(f"{path}: invalid max_carry")
        if not row.get("name") or not row.get("description"):
            raise ValueError(f"{path}: missing name or description")
        target = native / "table/item/extra-items" / f"f{gu - 20000}.json"
        if target in entries:
            raise ValueError(f"{path}: duplicate GU item {gu}")
        entries[target] = data
    return entries


def archive(source):
    items = frontier_items(source)
    out = source / "dist" / f"{mod}.zip"
    relative = native / "plugins/extra-items.nro"
    staged = out.parent / relative
    staged.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source / "extra_items.nro", staged)
    files = {"mods/" + relative.as_posix(): staged.read_bytes()}
    for path, data in items.items():
        target = out.parent / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        files["mods/" + path.as_posix()] = data
    files["使用说明.txt"] = (source / "使用说明.txt").read_text("utf8").replace("\n", "\r\n").encode("utf-8-sig")
    with ZipFile(out, "w", compression=ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    with ZipFile(out) as z:
        assert z.testzip() is None
        assert z.namelist() == list(files)
        assert all(z.read(name) == data for name, data in files.items())
    return out


if __name__ == "__main__":
    subprocess.run(["cargo", "forge", "build", "--release"], cwd=root, check=True)
    print(archive(root))
