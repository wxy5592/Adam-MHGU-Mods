"""Run GU 1.4 against the two packaged direct-test plugins and matching symbols."""
import argparse
import sys
from importlib import import_module
from pathlib import Path
from zipfile import ZipFile
from hashlib import sha256

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_skills as replay


def use_test_package():
    root = replay.ROOT / "target/direct-test"
    replay.BUILD = root
    combat = root / "dist/Adam-1-战斗组件/romfs/nativeNX"
    skills = root / "dist/Adam-2-边境技能/romfs/nativeNX"
    replay.PLUGIN = combat / "plugins/frontier-combat.nro"
    replay.REGISTRATION = skills / "plugins/frontier-skills.nro"
    assert replay.REGISTRATION.read_bytes() == (root / "registration/frontier_skills_registration.nro").read_bytes()
    assert "直接发动\0".encode() in replay.PLUGIN.read_bytes()
    bundle = replay.ROOT / "dist/测试/直接发动/Adam-边境技能-直接发动测试包.zip"
    digest = sha256(bundle.read_bytes()).hexdigest()
    assert bundle.with_suffix(".zip.sha256").read_text("utf8").split()[0] == digest
    with ZipFile(bundle) as z:
        order = z.read("推荐加载顺序.txt")
        assert order == (bundle.parent / "推荐加载顺序.txt").read_bytes()
        assert order.decode("utf-8-sig").splitlines() == [
            "0-mhgu-sdk", "Adam-0-SDK", "Adam-1-战斗组件", "Adam-2-边境技能"]
        assert z.read("direct-test.md") == (replay.ROOT / "direct-test.md").read_bytes()
        assert len(z.namelist()) == len(set(z.namelist()))
        assert {n for n in z.namelist() if n.endswith(".nro")} == {
            "mods/" + p.relative_to(root / "dist").as_posix()
            for p in (replay.PLUGIN, replay.REGISTRATION)}
        paths = set()
        for name in z.namelist():
            if name.startswith("mods/"):
                mod, path = name[5:].split("/", 1)
                assert mod in ("Adam-1-战斗组件", "Adam-2-边境技能")
                assert path.startswith("romfs/nativeNX/") and path not in paths
                paths.add(path)
                assert z.read(name) == (root / "dist" / mod / path).read_bytes()
    print("Two packaged plugins and resources match the replay build", digest, flush=True)
    import lion_fx
    import reflect_fx
    lion_fx.NX = reflect_fx.NX = skills
    lion_fx.COMBAT_NX = reflect_fx.COMBAT_NX = combat


if __name__ == "__main__":
    suites = ("menu", "stages", "gates", "extras")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("--only", choices=suites)
    args = parser.parse_args()
    use_test_package()
    for suite in (args.only,) if args.only else suites:
        import_module("direct_" + suite).verify(args.sdk)
        print("direct-test", suite, "passed", flush=True)
