"""Check loose and packed Extreme hammer resources without replacing any release.

The eight style overlays and the standard SDK must already be built. Only an
isolated temporary directory beneath this plugin's target is written. The
runtime replay substitutes the GU resource manager, keeping the registry
hooks and controller registrations in the actual NROs.
"""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
sys.path[:0] = [str(REPO / "tools"), str(REPO / "tools/tests")]
import package_release as release
import verify_packed_release as checks

WEAPON = "hammer-extreme"
ARC = r"arc\frontier\hm"
COMMON = r"arc\frontier\common"
LOOSE = ROOT / "dist" / WEAPON / "romfs/nativeNX"
MOTION = r"player\mot\frontier_hm\4"
RETAIL = r"player\mot\w02"


def resources(stage):
    nx = stage / release.WEAPONS_FOLDER / "romfs/nativeNX"
    archives = nx / "arc/frontier"
    assert (nx / "plugins/hammer_extreme.nro").read_bytes() == (
        LOOSE / "plugins/hammer_extreme.nro").read_bytes()
    loose = {}
    for file in LOOSE.rglob("*"):
        if file.is_file() and file.suffix != ".nro":
            name = str(file.relative_to(LOOSE).with_suffix("")).replace("/", "\\")
            assert "frontier_hm" in name.split("\\")[:-1]
            loose[name, release.KINDS[file.suffix]] = file.read_bytes()
    assert len(loose) == 361
    common = checks.assets(archives / "common.arc")
    private = checks.assets(archives / "hm.arc")
    assert all("frontier_common" in key[0].split("\\") for key in common)
    assert private.keys() <= loose.keys() and not common.keys() & loose.keys()
    for tag in release.WEAPONS.values():
        if tag == "hm":
            continue
        other = checks.assets(archives / f"{tag}.arc")
        assert not other.keys() & loose.keys()
        for (name, kind), blob in other.items():
            if kind in (release.KINDS[".mrl"], release.KINDS[".sbkr"]):
                assert b"frontier_hm" not in blob, name
    # The packed EFLs may refer only to their own MODs and private/common TEXs.
    merged = common | private
    checks.verify_model_effects(merged, list(merged), "frontier_hm", 250)
    for (name, kind), data in private.items():
        if kind == release.KINDS[".sbkr"]:
            for wave, _ in checks.sound_refs(data):
                assert (wave, release.KINDS[".adpcm"]) in merged, wave
        if kind not in (release.KINDS[".mrl"], release.KINDS[".sbkr"]):
            assert data == loose[name, kind], name
    for kind in (".lmt", ".hts", ".vib", ".sbkr", ".srqr", ".pel"):
        assert any(k == release.KINDS[kind] for _, k in private)
    print(f"hammer resources: {len(loose)} loose, {len(private)} packed, "
          f"{len(loose)-len(private)} redirected to common")


def replay(stage, mode):
    g = checks.boot((REPO / "mhgu/main.elf").read_bytes(), None, ("registry",))
    manager, obj = g.alloc(32), g.alloc(128)
    attempts, reads, mounts = [], [], {}
    asynchronous = mode == "async"

    def lookup(mgr, kind, path, flags):
        assert manager == mgr
        name = g.string(path)
        if kind != 0x2124DF0:
            reads.append(name)
            return obj
        assert name in (COMMON, ARC) and name not in attempts and flags == (2 if asynchronous else 1)
        attempts.append(name)
        if mode == "loose" or (mode == "existing common" and name == ARC):
            return 0
        res = mounts[name] = g.alloc(128)
        g.put(res + 80, 0 if asynchronous else 1)
        return res

    def request(name):
        p = g.alloc(len(name) + 1)
        g.cpu.mem_write(p, name.encode() + b"\0")
        return g.run(g.hooks[checks.LOAD], manager, 0x2125210, p, 2 if asynchronous else 1)

    g.stub(g.originals[checks.LOAD], lookup)
    assert request(MOTION) == obj and not attempts
    if mode in ("loose", "existing common"):
        nro = g.load(LOOSE / "plugins/hammer_extreme.nro", 0x9200000)
        for cb in ("forge_onLoad", "forge_onInit"):
            g.run(nro[cb], checks.MANAGER)
    else:
        checks.load_weapon(g, stage, WEAPON, 0x9200000)
    assert request(RETAIL) == obj and request(r"effect\frontier_hm_other\particles") == obj
    assert not attempts
    reads.clear()
    if asynchronous:
        assert request(MOTION) == 0 and attempts == [COMMON] and not reads
        g.put(mounts[COMMON] + 80, 1)
        assert request(MOTION) == 0 and attempts == [COMMON, ARC] and not reads
        g.put(mounts[ARC] + 80, 1)
    paths = [MOTION, r"player\mot\frontier_hm\0", r"player\mot\frontier_hm\2",
             r"player\hit\frontier_hm\hit_3_0", r"effect\frontier_hm\particles",
             r"sound\se\pl\frontier_hm\weapon", r"sound\se\pl\frontier_hm\feedback", RETAIL]
    for path in paths:
        assert request(path) == obj
    assert reads == paths and attempts == ([COMMON] if mode == "loose" else [COMMON, ARC])
    print(f"GU hammer registration alone ({mode}): mount order, isolation and retail fallback passed")


def main():
    sys.path.insert(0, str(REPO / "plugins/zin-weapons/tests"))
    from standard import use_sdk
    use_sdk(Path(sys.argv[1])).PROVIDER_BASE = 0x8C00000
    assert release.WEAPONS["hammer"] == "hm"
    with TemporaryDirectory(prefix="hm-release-", dir=ROOT / "target") as scratch:
        destination = Path(scratch) / "mods"
        with patch.object(release, "RELEASE_DIR", destination):
            stage = release.package()
        assert stage == destination
        checks.verify_payloads(stage)
        resources(stage)
        checks.verify_native_directory(stage)
        for mode in ("loose", "existing common", "packed", "async"):
            replay(stage, mode)


if __name__ == "__main__":
    main()
