"""ARC helpers shared by current packages and historical controller imports."""
from hashlib import sha256
import os
from pathlib import Path
import shutil
import struct
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "target" / "weapons-2031799.zip"
PREFIX = "mods/1-frontier-weapons/romfs/nativeNX/"
HASHES = {
    "magnet_spike": "29b05e7ed626fd17a7454c72118ba8a61a9fcf456515544880f6a1c349bbc423",
    "tonfa": "5498c1b57ec7e90b57801f997880386b1dffcca8af1600d3ebc5cabb49406a84",
}
ROW = struct.Struct("<64s4I")
MODEL_TYPES = {0x241F5DEB, 0x2749C8A8, 0x58A15856}


def models(tag):
    """Load the historical PR 2031799 model source for legacy bundles and replays."""
    source = Path(os.environ.get("MHGU_ADAM_WEAPONS", CACHE))
    if not source.is_file():
        raise FileNotFoundError("Set MHGU_ADAM_WEAPONS to the PR 2031799 replacement ZIP")
    with ZipFile(source) as z:
        raw = z.read(PREFIX + f"arc/frontier/{tag}.arc")
    if sha256(raw).hexdigest() != HASHES[tag]:
        raise ValueError(f"Unexpected {tag} archive in {source}")
    if source.resolve() != CACHE.resolve() and tag == "magnet_spike":
        CACHE.parent.mkdir(exist_ok=True)
        shutil.copyfile(source, CACHE)
    return raw


def rows(data):
    magic, version, count, reserved = struct.unpack_from("<4sHHI", data)
    if (magic, version, reserved) != (b"ARC\0", 17, 0):
        raise ValueError("Expected a GU 1.4 ARC")
    result = {}
    for index in range(count):
        key, kind, length, size, pos = ROW.unpack_from(data, 12 + index * ROW.size)
        if (key, kind) in result or not length or pos + length > len(data):
            raise ValueError((key, kind, pos))
        result[key, kind] = (size, data[pos:pos + length])
    return result


def companion_arc(tag, local):
    """Rebuild the historical single-Hook controller overlay."""
    # The PR's weapon textures, materials and meshes precede the animation banks.
    # All original keys (including the six-cell HUD) keep their local payload.
    original = rows(local)
    source = rows(models(tag))
    extra = source.keys() - original.keys()
    prefix = f"weapon\\frontier\\{tag}\\".encode()
    if any(not k.startswith(prefix) or kind not in MODEL_TYPES for k, kind in extra):
        raise ValueError(f"Unreviewed non-model resources in {tag}")
    merged = {key: original.get(key, pair) for key, pair in source.items()
              if key[0].startswith(prefix) and key[1] in MODEL_TYPES}
    merged.update(original)
    return pack_rows(merged)


def pack_rows(merged):
    start = (12 + ROW.size * len(merged) + 0x7fff) & ~0x7fff
    out = bytearray(start)
    struct.pack_into("<4sHHI", out, 0, b"ARC\0", 17, len(merged), 0)
    for i, ((key, kind), (size, payload)) in enumerate(merged.items()):
        ROW.pack_into(out, 12 + ROW.size * i, key, kind, len(payload), size, len(out))
        out.extend(payload)
    return bytes(out)


def base_models_only(tag, data):
    """Keep the two original weapons per style and the shipped Hook resources."""
    # Do not rebuild effects from an old controller archive. In particular the
    # Magnet Star layer numbers must match the Hook NRO in the component ZIP.
    stems, extra_count = {
        "tonfa": (("wi010", "wk007"), 320),
        "magnet_spike": (("wk400", "wk451"), 240),
    }[tag]
    prefix = f"weapon\\frontier\\{tag}\\".encode()
    originals = set()
    for stem in stems:
        name = prefix + stem.encode()
        for suffix in (b"_BM000", b"_spec"):
            originals.add(((name + suffix).ljust(64, b"\0"), 0x241F5DEB))
        for suffix in ((b"", b"_off") if tag == "tonfa" else (b"",)):
            for kind in (0x2749C8A8, 0x58A15856):
                originals.add(((name + suffix).ljust(64, b"\0"), kind))
    entries = rows(data)
    models = {k for k in entries if k[0].startswith(b"weapon\\") and k[1] in MODEL_TYPES}
    extra = models - originals
    if (not originals <= models or len(extra) not in (0, extra_count)
            or any(not k[0].startswith(prefix) for k in extra)):
        raise ValueError(f"Unexpected weapon model set in {tag}")
    if not extra:
        return data
    kept = {k: v for k, v in entries.items() if k not in extra}
    result = pack_rows(kept)
    if rows(result) != kept:
        raise ValueError(f"Resource mismatch after removing expansion models from {tag}")
    return result
