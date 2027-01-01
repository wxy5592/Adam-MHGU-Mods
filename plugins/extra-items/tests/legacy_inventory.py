"""Validate an IV01 export with the expanded standard SDK, entirely in memory."""
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify import ROOT, SAVE, setup, load, stream, save
from release_items import scan
sys.path.insert(0, str(ROOT.parents[1] / "tools"))
from export_item_vault import BOX, NAME, prepare, totals


def replay(folder):
    base, target, delta, draft = prepare(folder)
    before = json.loads((folder / NAME).read_bytes())
    copy = json.loads(draft)
    copy["data"].pop("item_box_extra")
    assert before == copy
    g = setup({SAVE: draft})
    assert g.expanded, "requires a standard SDK with item box expansion"
    scan(g)
    load(g, base)
    for _ in range(2):
        native = stream(g)
        save(g)
        data = json.loads(g.files[SAVE])["data"]
        counted = totals(native, retail=True)
        for _, item, qty in data.get("item_box_extra", []):
            counted[item] += qty
        for row in data.get("custom_items", []):
            counted[row["item_id"]] += row["count"]
        assert counted == target, (counted - target, target - counted, g.logs[-2:])
        load(g, native)
    print("PASS SDK inventory twice:", len(target), "IDs,", sum(target.values()),
          "items including", sum(delta.values()), "restored")


def cases(path):
    pack = lambda item, n: struct.pack("<HH", item, n)
    full = pack(9, 9999) + pack(9, 1) + pack(21548, 5)
    body = struct.pack("<4sIII", b"IV01", 0, 3, 0) + full + pack(9, 90) + bytes(9196)
    check = 2166136261
    for b in body:
        check = ((check ^ b) * 16777619) & 0xffffffff
    source = body + struct.pack("<I", check)
    vault = path / "item-vault-0.bin"
    vault.write_bytes(source)
    system = path / "system"
    with system.open("wb") as f:
        f.seek(BOX)
        f.write((9 + (90 << 12)).to_bytes(5463, "little"))
    sdk = path / NAME
    sdk.write_text('{"version":1,"slot":0,"data":{"equipment_sets":{}}}', "utf8")
    replay(path)
    for file, bad in [(vault, source[:-1]), (vault, bytes(len(source))),
                      (system, bytes(BOX + 5463)), (path / "item-vault-0.pending", source),
                      (sdk, b'{"version":1,"slot":1,"data":{}}'),
                      (sdk, b'{"version":1,"slot":0,"data":{"item_box_extra":[[0,9,1]]}}')]:
        previous = file.read_bytes() if file.exists() else None
        file.write_bytes(bad)
        try:
            prepare(path)
        except ValueError:
            assert file.read_bytes() == bad
        else:
            raise AssertionError(file)
        if previous is None:
            file.unlink()
        else:
            file.write_bytes(previous)
    print("PASS short/corrupt IV01, mismatched system, pending save, wrong slot and existing overflow")


if __name__ == "__main__":
    with TemporaryDirectory(dir=ROOT / "target") as tmp:
        cases(Path(tmp))
    if len(sys.argv) > 2:
        replay(Path(sys.argv[2]))
