"""Check companion archives against the actual controller builds and standard release."""
from pathlib import Path
import struct
import sys
import zlib
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools"))
import package_adam as adam
from package_release import KINDS, read_overlay
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from companion_models import models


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


def verify_tonfa_hud(original, members):
    gauge = (br"GUI\frontier_tf\gauge", KINDS[".tex"])
    six = (br"GUI\frontier_tf\gauge6", KINDS[".tex"])
    # GU samples the full 144x72 cells. Even transparent rows below the
    # five-segment art belong to the 447 original frames.
    assert members[gauge] == original[gauge], "tonfa.arc changed the upstream HUD atlas"
    assert six in members, "tonfa.arc lacks the dedicated six-segment HUD atlas"
    for key, width in ((gauge, 32 * 144), (six, 192)):
        tex = members[key]
        # GaugePlate requires 1024 lines. The converter writes one RGBA8 level.
        size, = struct.unpack_from("<I", tex, 8)
        assert tex[:4] == b"TEX\0" and tex[12:16] == bytes((1, 7, 1, 0)), key
        assert (size >> 6 & 0x1fff, size >> 19, size & 0x3f) == (width, 1024, 1), key
        payload, offset = struct.unpack_from("<II", tex, 16)
        assert offset == 0 and payload == len(tex) - 24 == width * 1024 * 4, key


def main(original, mods_only=False):
    folders = {"Adam-1-武器公共组件", adam.COMPANIONS, adam.COMBAT, adam.SKILLS}
    files, occupied = {}, set()
    for component in adam.components():
        if component.folder in folders:
            adam.collect(component, adam.read_source(component), files, occupied)
            folders.remove(component.folder)
    assert not folders
    prefix = f"mods/{adam.COMPANIONS}/romfs/nativeNX/"
    if mods_only:
        adam.verify_bundle(require_mods_only=True)
        with ZipFile(adam.OUT) as package:
            assert not any("/table/equipment/" in p or "/arc/adam/" in p for p in package.namelist())
            bundled = {key: package.read(prefix + key) for key in adam.WEAPON_ARCHIVES}
    for style in adam.STYLES:
        name = "plugins/" + style.replace("-", "_") + ".nro"
        assert prefix + name not in files
        assert (original / name).is_file()
    hooks = ROOT / "plugins/paired-weapons/hooks/adam_weapon_hooks.nro"
    assert files[prefix + "plugins/adam-weapon-hooks.nro"] == hooks.read_bytes()
    from hook_assets import hook_archives
    inputs = ROOT / "plugins/paired-weapons/target/hook-inputs"
    remapped = hook_archives(inputs)
    for key in sorted(adam.WEAPON_ARCHIVES):
        data = files[prefix + key]
        members = decode(data)
        assert remapped[key] == data
        before = decode((inputs / Path(key).name).read_bytes())
        assert before.keys() == members.keys()
        old = decode((original / key).read_bytes())
        # All old VFS keys must still resolve after the archive is replaced.
        missing = old.keys() - members.keys()
        assert not missing, (key, list(missing)[:4])
        tag = Path(key).stem
        if tag == "sa":
            _, resources = read_overlay("switch-axe-extreme")
            assert before == {(name, KINDS[ext]): raw for (name, ext), raw in resources.items()}
        else:
            style = tag.replace("_", "-")
            source = ROOT / "plugins" / style / "dist" / style / "romfs/nativeNX" / key
            local = decode(source.read_bytes())
            expanded = decode(models(tag))
            assert before == {**expanded, **local}
            assert len(expanded.keys() - local.keys()) == {"magnet_spike": 240, "tonfa": 320}[tag]
            assert all(members[k] == v for k, v in expanded.items() if k[0].startswith(b"weapon"))
        if tag == "tonfa":
            verify_tonfa_hud(old, members)
        if mods_only:
            # The two original weapons per style come from the base archives.
            # All non-expansion bytes must still be the Hook package's data.
            reduced = decode(bundled[key])
            if tag == "tonfa":
                verify_tonfa_hud(old, reduced)
            removed = set() if tag == "sa" else expanded.keys() - local.keys()
            assert members.keys() - reduced.keys() == removed
            assert reduced == {k: v for k, v in members.items() if k not in removed}
            assert all(old.get(k) == members[k] for k in removed & old.keys())
            assert {**old, **reduced} == {k: v for k, v in members.items()
                                        if k in old or k not in removed}
            print(key, len(reduced), "bundled resources,", len(removed), "expansion assets excluded")
        print(key, len(members), "resources,", len(members.keys() - old.keys()), "additional keys")
    print("Verified four component packages, one hook plugin, no controller overrides and three complete archives")


if __name__ == "__main__":
    main(Path(sys.argv[1]), "--no-new-weapons" in sys.argv[2:])
