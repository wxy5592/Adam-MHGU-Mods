"""Verify the integrated controller and 4198 boost PEL in the two extracted Adam mods."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
import struct
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "paired-weapons"))
from companion_models import rows

PREFIX = b"effect\\frontier_ms\\"
STANDARD = PREFIX + b"particles"
PRIVATE = PREFIX + b"ecl4198"
SERVICE = b"frontier::MagnetVisualV1\0"
PEL, EFL, MOD, MRL, TEX = 0x5A525C16, 0x6D5AE854, 0x58A15856, 0x2749C8A8, 0x241F5DEB
# BoostStart, slash/impact pulses, slash/impact sparks in frontier_ms_routes.bin.
ROUTES = [(146, 18), (164, 2), (166, 2), (168, 6), (174, 6)]
START = ROUTES[0][0]
LAYERS = sum(count for _, count in ROUTES)


def check_controller(companion, expansion, build):
    controller = (companion / "plugins/magnet_spike.nro").read_bytes()
    carry = (expansion / "plugins/eclipse_carry.nro").read_bytes()
    assert controller == (build / "magnet_spike.nro").read_bytes(), "Controller build mismatch"
    assert SERVICE in controller and SERVICE in carry, "Missing MagnetVisualV1"
    assert STANDARD + b"\0" in controller and PRIVATE + b"\0" in carry
    assert PRIVATE not in controller, "The appearance plugin should own the private path"

    table = (build / "target/assets/frontier_ms_routes.bin").read_bytes()
    assert controller.count(table) == 1, "Packaged controller does not embed this route table"
    assert list(struct.iter_unpack("<HH", table[12 * 4:17 * 4])) == ROUTES
    relative = b"".join(struct.pack("<HH", first - START, count) for first, count in ROUTES)
    assert relative in controller, "Private boost routes missing or remapped"
    print("magnet_spike.nro", sha256(controller).hexdigest())
    print("eclipse_carry.nro", sha256(carry).hexdigest())


def effects(folder):
    """Read effects in ARC order. Weapon models and the wolf LMT are checked separately."""
    raw = (folder / "arc/frontier/magnet_spike.arc").read_bytes()
    print(folder.parent.parent.name, "magnet_spike.arc", sha256(raw).hexdigest())
    files = {}
    for (path, kind), (size, compressed) in rows(raw).items():
        if not path.startswith(b"effect\\"):
            continue
        key = path.rstrip(b"\0"), kind
        data = zlib.decompress(compressed)
        assert key not in files and len(data) == size & 0x3FFFFFFF, key
        files[key] = data
    return files


def bank(data):
    magic, version, flags, count = struct.unpack_from("<4s3I", data)
    assert (magic, version, flags) == (b"PEL\0", 15, 0)
    entries = []
    cursor = 16
    for index in range(count):
        end = cursor + 1 + data[cursor]
        name = data[cursor + 1:end]
        assert data[end] == 0
        record = data[end + 1:end + 161]
        assert len(record) == 160 and struct.unpack_from("<H", record, 48)[0] == index, name
        # The local selector number is the only record field allowed to change.
        entries.append((name, record[:48] + record[50:]))
        cursor = end + 161
    assert data[cursor:] == bytes(4)
    return entries


def c_string(data, start):
    return data[start:data.index(b"\0", start)]


def compare_layer(original, private, name):
    """Reconstruct the entire dimmed EFL from the standard layer, including both RGBA samples."""
    assert original[:4] == b"EFL\0" and struct.unpack_from("<I", original, 8)[0] + 48 == len(original)
    block, = struct.unpack_from("<I", original, 52)
    assert block & 255 == 5, name
    model = 48 + (block >> 8)
    mesh = c_string(original, model + 80)
    blend = original[model + 3]
    assert blend in (0, 1, 6), name
    # Alpha blend scales A. Additive and reverse-subtractive layers scale RGB.
    channels = (3,) if blend == 1 else (0, 1, 2)
    curve = model + struct.unpack_from("<H", original, model + 66)[0]
    keys = original[curve]
    assert keys and original[curve + 1:curve + 4] == b"\x02\0\0", name
    expected = bytearray(original)
    for index in range(keys):
        for sample in (8, 12):
            offset = curve + 12 * index + sample
            for channel in channels:
                pos = offset + channel
                expected[pos] = (15 * original[pos] + 50) // 100
    assert private == expected and private != original, f"Unexpected dimming or non-color change in {name!r}"
    return mesh, blend, keys


def check_banks(companion, expansion):
    base, files = effects(companion), effects(expansion)
    additions = {(PRIVATE, PEL)} | {(PRIVATE + b"_%d" % i, EFL) for i in range(LAYERS)}
    assert not any(name.startswith(PRIVATE) for name, _ in base)
    assert files.keys() - base.keys() == additions, "Unexpected or missing private resources"
    assert [key for key in files if key not in additions] == list(base), "Changed stock effect order"
    for key, data in base.items():
        assert files[key] == data, f"Standard resource changed: {key!r}"

    order = {key: index for index, key in enumerate(files)}
    standard, private = bank(files[STANDARD, PEL]), bank(files[PRIVATE, PEL])
    assert len(standard) == 1373 and len(private) == LAYERS
    models, textures, blends = set(), set(), Counter()
    key_count = 0
    for route, (first, count) in enumerate(ROUTES, start=12):
        for index in range(first, first + count):
            slot = index - START
            normal_name, normal_fields = standard[index]
            dim_name, dim_fields = private[slot]
            assert normal_name == PREFIX + b"e%d" % index and dim_name == PRIVATE + b"_%d" % slot
            assert normal_fields == dim_fields, dim_name
            mesh, blend, keys = compare_layer(files[normal_name, EFL], files[dim_name, EFL], dim_name)
            models.add(mesh)
            blends[blend] += 1
            key_count += keys
            for name, library in ((normal_name, STANDARD), (dim_name, PRIVATE)):
                assert order[mesh, MOD] < order[name, EFL] < order[library, PEL], name
        print(f"Route {route}: {first} -> {first - START}, {count} layers")

    for mesh in models:
        material = files[mesh, MRL]
        assert files[mesh, MOD][:3] == b"MOD" and material[:3] == b"MRL"
        assert order[mesh, MRL] < order[mesh, MOD], mesh
        count, start = struct.unpack_from("<I4xI", material, 12)
        for i in range(count):
            texture = c_string(material, start + 76 * i + 12)
            assert files[texture, TEX][:3] == b"TEX" and order[texture, TEX] < order[mesh, MRL], texture
            textures.add(texture)
    assert blends == {0: 30, 1: 1, 6: 3} and key_count == 124, (blends, key_count)
    assert len(models) == 11 and len(textures) == 4, (models, textures)
    print("PASS: stock effects unchanged, 34 private layers, 124 keys at 15%, 11 models and 4 textures")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to enable validation")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mods", type=Path, help="Extracted mods directory containing both Adam packages")
    parser.add_argument("build", type=Path, help="Merged plugins/magnet-spike build with NRO and target/assets")
    args = parser.parse_args()
    companion = args.mods / "Adam-1-边境武器配套/romfs/nativeNX"
    expansion = args.mods / "Adam-新增武器合集/romfs/nativeNX"
    check_controller(companion, expansion, args.build)
    check_banks(companion, expansion)
