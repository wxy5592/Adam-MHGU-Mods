"""Inspect weapon ARC resources and particle materials."""
import struct
import zlib

KINDS = {
    ".tex": 0x241F5DEB,
    ".adpcm": 0x79C47B59,
    ".mrl": 0x2749C8A8,
    ".mod": 0x58A15856,
    ".efl": 0x6D5AE854,
    ".pel": 0x5A525C16,
    ".sbkr": 0x15D782FB,
    ".srqr": 0x1BCC4966,
    ".hts": 0x5653C1B0,
    ".lmt": 0x76820D81,
    ".vib": 0x358012E8,
}


def verify_particle_alpha(name, data):
    count, = struct.unpack_from("<I", data, 8)
    table, = struct.unpack_from("<I", data, 24)
    for index in range(count):
        row = table + 60 * index
        commands, = struct.unpack_from("<I", data, row + 24)
        block, = struct.unpack_from("<I", data, row + 52)
        params = struct.iter_unpack("<3I", data[block:block + 12 * (commands & 0xfff)])
        features = {key: value for kind, value, key in params if kind & 15 == 0}
        assert features.get(0x1c76e57d) == 0xa826a57e, (name, index, "FAlbedoMap")
        assert features.get(0x171dd572) == 0x8e54a573, (name, index, "FTransparencyAlpha")


def assets(path):
    b = path.read_bytes()
    assert b[:6] == b"ARC\0\x11\0"
    result = {}
    for i in range(struct.unpack_from("<H", b, 6)[0]):
        name, k, cs, ds, p = struct.unpack_from("<64s4I", b, 12 + 80 * i)
        key = name.rstrip(b"\0").decode(), k
        v = zlib.decompress(b[p : p + cs])
        assert len(v) == ds & 0x1FFFFFFF and key not in result
        if k == KINDS[".mrl"] and key[0].startswith(r"effect\frontier_"):
            verify_particle_alpha(key[0], v)
        result[key] = v
    return result


LOAD = 0xBCAD18
PARSE = 0xB39F58


def material_refs(data):
    count, _, table = struct.unpack_from("<3I", data, 12)
    return [data[at + 12:at + 76].split(b"\0", 1)[0].decode()
            for at in range(table, table + count * 76, 76)]


def sound_refs(data):
    groups, count = struct.unpack_from("<2I", data, 8)
    assert groups == 1
    at = 32
    for _ in range(count):
        end = data.index(0, at)
        yield data[at:end].decode(), data[end + 1:end + 81]
        at = end + 81
    assert at == len(data)
