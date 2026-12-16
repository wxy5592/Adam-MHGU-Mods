"""Check companion archives against the actual controller builds and standard release."""
from pathlib import Path
import struct
import sys
import zlib

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools"))
import package_adam as adam
from package_release import KINDS, read_overlay


def decode(data):
    magic, version, rows = struct.unpack_from("<4sHH", data)
    assert (magic, version) == (b"ARC\0", 17)
    entries = {}
    for i in range(rows):
        name, kind, packed, size, offset = struct.unpack_from("<64s4I", data, 12 + i * 80)
        name = name.rstrip(b"\0")
        assert name and b".." not in name and (name, kind) not in entries
        payload = zlib.decompress(data[offset:offset + packed])
        assert len(payload) == size & 0x1fffffff
        entries[name, kind] = payload
    return entries


def main(original):
    folders = {"Adam-1-武器公共组件", adam.COMPANIONS, adam.COMBAT, adam.SKILLS}
    files, occupied = {}, set()
    for component in adam.components():
        if component.folder in folders:
            adam.collect(component, adam.read_source(component), files, occupied)
            folders.remove(component.folder)
    assert not folders
    prefix = f"mods/{adam.COMPANIONS}/romfs/nativeNX/"
    for style in adam.STYLES:
        src = ROOT / "plugins" / style / "dist" / style / "romfs/nativeNX"
        name = "plugins/" + style.replace("-", "_") + ".nro"
        assert (src / name).read_bytes() == files[prefix + name]
        assert (original / name).is_file()
    for key in sorted(adam.WEAPON_ARCHIVES):
        data = files[prefix + key]
        members = decode(data)
        old = decode((original / key).read_bytes())
        # All old VFS keys must still resolve after the archive is replaced.
        missing = old.keys() - members.keys()
        assert not missing, (key, list(missing)[:4])
        tag = Path(key).stem
        if tag == "sa":
            _, resources = read_overlay("switch-axe-extreme")
            assert members == {(name, KINDS[ext]): raw for (name, ext), raw in resources.items()}
        else:
            style = tag.replace("_", "-")
            source = ROOT / "plugins" / style / "dist" / style / "romfs/nativeNX" / key
            assert data == source.read_bytes()
        if tag == "tonfa":
            gauge = (br"GUI\frontier_tf\gauge", KINDS[".tex"])
            assert gauge in members
        print(key, len(members), "resources,", len(members.keys() - old.keys()), "additional keys")
    print("Verified four component packages, eight controllers and three complete archives")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
