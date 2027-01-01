"""Restore only the documented level aliases and final fees in the linked Adam build."""
from hashlib import sha256
import json


PATCH = "table/equipment/patches/adam_legacy_levels.json"
SOURCES = {16: "weapon/w16/magnet_spike.json", 17: "weapon/w17/tonfa.json"}
FOUR = {4134, 4160, 4161, 4165, 4172, 4175, 4398, 4403, 4430, 4435, 4442, 4445}
FIVE = {4113, 4126, 4169, 4178, 4394, 4402, 4439, 4448}
# Canonical list of {weapon, source, row} for the 20 original, complete rows
# in Adam-MHGU-拓展武器.zip, ordered by ID. No dependency on a local archive.
REFERENCE = "b0e4a65173930eeb2529f09158be659a22465ffba8592bdef765038c31c754ac"


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def build_patch(files):
    original = {}
    patches = {}
    for weapon, source in SOURCES.items():
        table = json.loads(files["table/equipment/" + source])
        if table["weapon"] != weapon:
            raise ValueError(f"Unexpected weapon type in {source}")
        for row in table["equipments"]:
            wid = row["id"]
            if {"legacy_levels", "final_upgrade_price"} & row.keys():
                raise ValueError(f"Conflicting level or fee fields in {source} #{wid}")
            if wid not in FOUR and wid not in FIVE:
                continue
            cap = 4 if wid in FOUR else 5
            if wid in original or len(row["levels"]) != cap:
                raise ValueError(f"Duplicate or changed legacy weapon in {source} #{wid}")
            fields = {"legacy_levels": [[lv, cap - 1] for lv in range(11, 15)] + [[15, cap]],
                      "final_upgrade_price": 40000}
            original[wid] = dict(weapon=weapon, source=source, row=row | fields)
            expect = {k: row[k] for k in ("name", "price", "limit_level", "derived_from", "levels")}
            patches[wid] = dict(weapon=weapon, source=source, id=wid, expect=expect, set=fields)

    ids = sorted(original)
    if original.keys() != FOUR | FIVE or sha256(encode([original[i] for i in ids])).hexdigest() != REFERENCE:
        raise ValueError("Legacy weapons differ from the verified archive. Recheck levels and routes.")
    return encode({"patches": [patches[i] for i in ids]}) + b"\n"
