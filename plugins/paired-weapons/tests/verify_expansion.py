"""Check the final virtual paths when Adam follows the PR weapon replacement."""
import json
from pathlib import Path
from zipfile import ZipFile
import sys
from verify_hiden_package import decode, ROOT, adam, KINDS


def check(pr, companion, trial=None):
    prefix = "mods/1-frontier-weapons/romfs/nativeNX/"
    overlay = f"mods/{adam.COMPANIONS}/romfs/nativeNX/"
    with ZipFile(pr) as base, ZipFile(companion) as update:
        shared = {p[len(prefix):] for p in base.namelist() if p.startswith(prefix)}
        shared &= {p[len(overlay):] for p in update.namelist() if p.startswith(overlay)}
        assert shared == {f"{folder}/{tag}.{ext}" for tag in ("magnet_spike", "tonfa")
                          for folder, ext in (("plugins", "nro"), ("arc/frontier", "arc"))}
        for number, tag, count in [(16, "magnet_spike", 53), (17, "tonfa", 57)]:
            folder = ROOT / "plugins" / tag.replace("_", "-")
            path = f"arc/frontier/{tag}.arc"
            orig = decode(base.read(prefix + path))
            final = decode(update.read(overlay + path))
            local = decode((folder / "dist" / folder.name / "romfs/nativeNX" / path).read_bytes())
            assert final == {**orig, **local}
            assert [k for k in final if k in orig and k[0].startswith(b"weapon")] == [
                k for k in orig if k[0].startswith(b"weapon")]
            assert update.read(overlay + f"plugins/{tag}.nro") == (folder / f"{tag}.nro").read_bytes()
            table = json.loads(base.read(prefix + f"table/equipment/weapon/w{number}/{tag}.json"))
            ids = {w["id"] for w in table["equipments"]}
            assert len(ids) == len(table["equipments"]) == count
            assert table["archive"] == "arc\\frontier\\" + tag
            models = set()
            for w in table["equipments"]:
                for field in ("model", "offhand_model"):
                    if field in w:
                        name = w[field].encode()
                        models.add(name)
                        for ext in (".mod", ".mrl"):
                            key = name, KINDS[ext]
                            assert orig[key] == final[key], (w["id"], key)
            if trial:
                with ZipFile(trial) as extra:
                    payload = next(k for k in extra.namelist() if f"/w{number}/" in k)
                    assert ids.isdisjoint(w["id"] for w in json.loads(extra.read(payload))["equipments"])
                    for k in update.namelist():
                        if k.startswith(overlay):
                            assert update.read(k) == extra.read(k)
            print(tag, count, "entries,", len(models), "model paths,", len(final), "resources verified")


if __name__ == "__main__":
    check(*sys.argv[1:])
