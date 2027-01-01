"""Historical single-Hook archives and stock-controller replay fixtures only."""
from hashlib import sha256
from pathlib import Path
import struct
import zlib

from companion_models import ROW, rows

PLUGINS = Path(__file__).resolve().parents[1]
PEL, EFL = 0x5A525C16, 0x6D5AE854
# The converter puts Hiden after the last entry of its own bank. Stock
# controllers still index the routes of all subsequent banks by layer ID.
# Pin the original route bytes present in the supported NROs, not their paths.
ROUTES = {
    "sa": ("switch-axe-extreme/target/assets/effects/routes.bin", 41,
           ((1554, 11), (1565, 12)), 3834,
           "ecf6141e84bc6ce0bd2fb85cddaeb08bf8fd2e8859a37df6fb24f152b44ae3ac"),
    "ms": ("magnet-spike/target/assets/frontier_ms_routes.bin", 127,
           ((1346, 7), (1353, 4), (1357, 6)), 1356,
           "783a0bcd56164a6fb426502fb24585c208b367d64de2e1a106b7254c45e9385d"),
}


def hook_routes(tag: str) -> bytes:
    """Return Adam's selector lookup with only the emitted layer IDs remapped."""
    path, first, added, stock, digest = ROUTES[tag]
    routes = list(struct.iter_unpack("<HH", (PLUGINS / path).read_bytes()))
    last = first + len(added)
    if tuple(routes[first:last]) != added:
        raise ValueError(f"Unexpected Hiden selectors for {tag}")
    span = sum(n for _, n in added)
    base = added[0][0]
    stock_rows, mapped = bytearray(), bytearray()
    for i, (pos, size) in enumerate(routes):
        if first <= i < last:
            pos = stock + pos - base
        else:
            if i >= last:
                pos -= span
            stock_rows.extend(struct.pack("<HH", pos, size))
        mapped.extend(struct.pack("<HH", pos, size))
    if sha256(stock_rows).hexdigest() != digest:
        raise ValueError(f"Stock particle routes changed for {tag}")
    return bytes(mapped)


def _archive(raw: bytes, tag: str) -> bytes:
    hook_routes(tag)
    _, _, added, stock, _ = ROUTES[tag]
    span = sum(n for _, n in added)
    first = added[0][0]
    count = stock + span
    prefix = rf"effect\frontier_{tag}".encode()

    def key(name, kind):
        return (prefix + b"\\" + name).ljust(64, b"\0"), kind

    def effect(i):
        return key(f"e{i}".encode(), EFL)

    resources = rows(raw)
    library = key(b"particles", PEL)
    size, compressed = resources[library]
    data = zlib.decompress(compressed)
    if size != len(data) | 0x40000000 or struct.unpack_from("<4s3I", data) != (b"PEL\0", 15, 0, count):
        raise ValueError(f"Unexpected particle library for {tag}")
    at = 16
    layers = []
    for i in range(count):
        end = at + 1 + data[at]
        row = data[end + 1:end + 161]
        if (data[at + 1:end] != effect(i)[0].rstrip(b"\0") or data[end] != 0
                or struct.unpack_from("<H", row, 48)[0] != i):
            raise ValueError(f"Invalid {tag} particle row {i}")
        layers.append((row, resources[effect(i)]))
        at = end + 161
    if data[at:] != bytes(4):
        raise ValueError(f"Unexpected {tag} PEL trailer")

    # Keep the resource names and load order. Move each 160-byte parameter
    # record with its original compressed EFL and renumber the lookup key.
    library_data = bytearray(data[:16])
    for i, (row, payload) in enumerate(layers[:first] + layers[first + span:] + layers[first:first + span]):
        target = effect(i)
        name = target[0].rstrip(b"\0")
        library_data.extend(bytes([len(name)]) + name + b"\0")
        library_data.extend(row[:48] + struct.pack("<H", i) + row[50:])
        resources[target] = payload
    library_data.extend(bytes(4))
    resources[library] = size, zlib.compress(library_data)
    if len(library_data) != len(data):
        raise ValueError(f"Particle library size changed for {tag}")

    # Preserve the original ARC table and padding. Only physical payload
    # offsets, the reordered EFLs and the compressed PEL need new values.
    start = ROW.unpack_from(raw, 12)[-1]
    out = bytearray(raw[:start])
    for i, ((name, kind), (size, packed)) in enumerate(resources.items()):
        ROW.pack_into(out, 12 + i * ROW.size, name, kind, len(packed), size, len(out))
        out.extend(packed)
    if rows(out) != resources:
        raise ValueError(f"ARC round trip failed for {tag}")
    return bytes(out)


def hook_archives(archives: Path) -> dict[str, bytes]:
    """Read generated ARC files in memory. Leave legacy companion builds alone."""
    return {
        "arc/frontier/tonfa.arc": (archives / "tonfa.arc").read_bytes(),
        "arc/frontier/sa.arc": _archive((archives / "sa.arc").read_bytes(), "sa"),
        "arc/frontier/magnet_spike.arc": _archive((archives / "magnet_spike.arc").read_bytes(), "ms"),
    }
