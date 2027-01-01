"""Scoped display names for the linked weapon pack. Never reassign a saved ID."""
from pathlib import Path
import json


PATCH = "table/equipment/patches/adam_weapon_names.json"
NAMES = Path(__file__).with_suffix(".json")


def build_patch(files):
    catalogue = {}
    names = set()
    for key, data in files.items():
        if not key.startswith("table/equipment/weapon/") or not key.endswith(".json"):
            continue
        table = json.loads(data)
        for row in table["equipments"]:
            ident = table["weapon"], row["id"]
            if ident in catalogue:
                raise ValueError(f"Duplicate weapon {ident}")
            catalogue[ident] = key.removeprefix("table/equipment/"), row
    changes = {}
    for kind, wid, old, new in json.loads(NAMES.read_bytes()):
        ident = kind, wid
        path, row = catalogue[ident]
        if ident in changes or row["name"] != old or new == old or not new.strip():
            raise ValueError(f"Unexpected name or duplicate edit {ident}")
        if any(c in new for c in ("·", "?", "？", "\n", "\r", "\x00")):
            raise ValueError(f"Unsupported name {ident}")
        changes[ident] = dict(weapon=kind, id=wid, source=path,
                              expect=dict(name=old, model=row["model"]), set=dict(name=new))
    for key, (_, row) in catalogue.items():
        text = row["name"]
        if isinstance(text, dict):
            text = text["default"]
        if key in changes:
            text = changes[key]["set"]["name"]
        if (key[0], text) in names:
            raise ValueError(f"Duplicate name in weapon class {key[0]}: {text}")
        names.add((key[0], text))
    if len(names) != 132:
        raise ValueError("Unexpected weapon catalogue")
    document = {"patches": [changes[key] for key in sorted(changes)]}
    return (json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()
