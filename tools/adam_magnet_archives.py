"""Split the merged Magnet Spike ARC by equipment, preserving GU resource identities."""
import json
from pathlib import Path
import struct
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/paired-weapons"))
from companion_models import pack_rows, rows


BASE = "arc/frontier/magnet_spike.arc"
TABLE = "table/equipment/weapon/w16/magnet_spike.json"
MOD, MRL, TEX = 0x58A15856, 0x2749C8A8, 0x241F5DEB
PREFIX = "weapon\\frontier\\magnet_spike\\"

# S03 uses fourteen M05 textures. Keep both weapons in the same load unit.
MODELS = {4176: "wk565", 4194: "m05", 4197: "wk580", 4198: "m06", 4199: "wk403", 4203: "s03"}
BY_ID = {i: f"arc/adam/ms_{4194 if i == 4203 else i}.arc" for i in MODELS}
SHARDS = frozenset(BY_ID.values())


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sync_eclipse_boost(raw: bytes) -> bytes:
    """Use the matching stock EFLs for 4198. Backup controller ARCs have no private bank."""
    entries = rows(raw)
    prefix = b"effect\\frontier_ms\\"
    private = prefix + b"ecl4198"
    pel, efl = 0x5A525C16, 0x6D5AE854
    # Five MGV1 routes (12..16) address the consecutive ranges 146..179 and 0..33.
    first, count = 146, 34
    members = {(name.rstrip(b"\0"), kind) for name, kind in entries if name.startswith(private)}
    if not members:
        return raw
    _require(members == {(private, pel)} | {(private + b"_%d" % i, efl) for i in range(count)},
             "Incomplete or unexpected Eclipse boost bank")

    def bank(name):
        key = name.ljust(64, b"\0"), pel
        _require(key in entries, f"Missing particle bank {name!r}")
        size, compressed = entries[key]
        data = zlib.decompress(compressed)
        _require(len(data) == size & 0x1fffffff and len(data) >= 20
                 and data[:12] == struct.pack("<4sII", b"PEL\0", 15, 0), f"Bad PEL {name!r}")
        records = []
        pos = 16
        for i in range(struct.unpack_from("<I", data, 12)[0]):
            _require(pos < len(data), f"Short PEL {name!r}")
            end = pos + 1 + data[pos]
            record = data[end + 1:end + 161]
            _require(len(record) == 160 and data[end] == 0
                     and struct.unpack_from("<H", record, 48)[0] == i, f"Bad selector {i} in {name!r}")
            records.append((data[pos + 1:end], record[:48] + record[50:]))
            pos = end + 161
        _require(data[pos:] == bytes(4), f"Unexpected PEL tail {name!r}")
        return records

    standard, special = bank(prefix + b"particles"), bank(private)
    _require(len(standard) >= first + count and len(special) == count, "Unexpected boost route count")
    changes = {}
    for i, (target, fields) in enumerate(special):
        source, original = standard[first + i]
        _require(source == prefix + b"e%d" % (first + i) and target == private + b"_%d" % i
                 and fields == original, f"Mismatch in Eclipse boost slot {i}")
        src, dst = (source.ljust(64, b"\0"), efl), (target.ljust(64, b"\0"), efl)
        _require(src in entries, f"Missing original boost layer {source!r}")
        if entries[dst] != entries[src]:
            changes[dst] = entries[src]
    if not changes:
        return raw
    # Copy the encoded stock layer directly. Inverting the old 15% gain loses precision.
    entries.update(changes)
    result = pack_rows(entries)
    _require(rows(result) == entries, "Eclipse boost ARC round trip failed")
    return result


def _path(key):
    return key.removesuffix(".arc").replace("/", "\\")


def _textures(entry):
    """All MRL 34 texture records, including aliases like wk565 -> z76."""
    size, payload = entry
    data = zlib.decompress(payload)
    _require(len(data) == size & 0x1fffffff, "Bad MRL size")
    magic, version, _, count, _, start, end = struct.unpack_from("<4s6I", data)
    _require((magic, version) == (b"MRL\0", 34) and 28 <= start
             and start + count * 76 == end <= len(data), "Bad MRL texture directory")
    for kind, name in struct.iter_unpack("<I8x64s", data[start:end]):
        _require(kind == TEX, "Expected rTexture in MRL")
        yield name, kind


def split(files):
    """Update the nativeNX-relative bytes map only after the full partition passes."""
    _require(not SHARDS.intersection(k.casefold() for k in files), "Existing Magnet Spike shards")
    table = json.loads(files[TABLE])
    _require(table["weapon"] == 16 and table["archive"] == _path(BASE), "Wrong base archive")
    merged = rows(files[BASE])
    _require(len(merged) == 1880, "Expected merged Magnet Spike assets")
    order = {k: i for i, k in enumerate(merged)}
    owners = {}

    def assign(key, owner):
        _require(key in merged, f"Missing resource {key!r}")
        _require(owners.setdefault(key, owner) == owner, f"Cross-archive reference {key!r}")

    moved = set()
    for row in table["equipments"]:
        ident = row["id"]
        if ident in BY_ID:
            _require(ident not in moved and row["model"] == PREFIX + MODELS[ident]
                     and not row.get("offhand_model") and "archive" not in row,
                     f"Unexpected model or archive for {ident}")
            row["archive"] = _path(BY_ID[ident])
            moved.add(ident)
        elif row.get("archive", table["archive"]) != table["archive"]:
            continue  # 4129 already uses the separate relics archive.
        for field in ("model", "offhand_model"):
            if row.get(field):
                assign((row[field].encode("ascii").ljust(64, b"\0"), MOD), BY_ID.get(ident, BASE))
    _require(moved == MODELS.keys(), "Missing Magnet Spike equipment")

    # Follow the full material directory even for meshes not bound in this table.
    # Keep the original dependency order required by GU's sequential parser.
    for name, kind in merged:
        if kind != MOD or not name.startswith(PREFIX.encode("ascii")):
            continue
        mesh = name, MOD
        material = name, MRL
        owner = owners.get(mesh, BASE)
        assign(material, owner)
        _require(order[material] < order[mesh], f"Late MRL {name!r}")
        for tex in _textures(merged[material]):
            assign(tex, owner)
            _require(order[tex] < order[material], f"Late texture {tex!r}")

    # Carry unbound spare maps with their exact family. Never use a loose prefix
    # match (wk403_ancestor and wk565_thunder are separate, lightweight models).
    for ident, stem in MODELS.items():
        root = (PREFIX + stem).encode("ascii")
        for key in merged:
            name, kind = key
            if kind == TEX and (name.startswith(root + b"_BM") or name.rstrip(b"\0") == root + b"_spec"):
                assign(key, BY_ID[ident])

    groups = {key: {} for key in [BASE, *sorted(SHARDS)]}
    for key, entry in merged.items():
        groups[owners.get(key, BASE)][key] = entry
    _require(len(groups[BASE]) == 1801 and all(groups.values()), "Unexpected shard membership")
    result = {key: pack_rows(group) for key, group in groups.items()}
    for key, group in groups.items():
        _require(rows(result[key]) == group, f"ARC round trip failed for {key}")
    result[TABLE] = json.dumps(table, ensure_ascii=False, indent=2).encode("utf-8")
    files.update(result)
