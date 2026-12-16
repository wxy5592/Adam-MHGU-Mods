"""Replay the 75-unit release or rebuild the prior 74-gate comparison in isolation."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_skills as replay
from verify_registry import copy_project
import zetsurin
import zetsurin_native
import zetsurin_styles


def compare(sdk, plugins, quest, gate):
    source = replay.ROOT
    standard = source / "dist/Adam-1-战斗组件.zip"
    suffix = "-cost75-gate74"
    if gate == 75:
        with ZipFile(standard) as archive:
            assert archive.read("mods/" + replay.PLUGIN.relative_to(source / "dist").as_posix()) == replay.PLUGIN.read_bytes()
        zetsurin_native.verify(sdk, plugins / "switch_axe_extreme.nro", quest)
        zetsurin_styles.verify(sdk, plugins)
        return
    output = standard.with_stem(standard.stem + suffix)
    with TemporaryDirectory(dir=source / "target") as temp:
        root = Path(temp)
        copy_project(root)
        # Recreate the old mixed comparison only in this temporary tree.
        skill = root / "src/skills/zetsurin/mod.rs"
        code = skill.read_text(encoding="utf8")
        cost = "const EVADE_COST: u16 = 75;"
        assert code.count(cost) == 1
        skill.write_text(code.replace(cost, "const EVADE_COST: u16 = 74;"), encoding="utf8")
        hunter = root / "src/skills/events/hunter.rs"
        code = hunter.read_text(encoding="utf8")
        override = "saved.s16 = (-amount).to_bits();"
        assert code.count(override) == 1
        hunter.write_text(code.replace(override, "// Keep GU's original -150 before Constitution +2."),
                          encoding="utf8")
        readme = root / "README.md"
        note = (f"**本机对照测试版** 绝伦标准回避扣 75，起手需要 {gate}。"
                "跑者、体术+2 和饿狼保持原样。下文描述的是正式版。\n\n")
        readme.write_text(note + readme.read_text(encoding="utf8"), encoding="utf8")
        shutil.copytree(source / "target/skills-fx", root / "target/skills-fx")
        shutil.copyfile(source / "target/shuren.lmt", root / "target/shuren.lmt")
        runner = ("import runpy,sys; sys.path.insert(0,sys.argv.pop()); "
                  "runpy.run_path('package.py', run_name='__main__')")
        subprocess.run([sys.executable, "-X", "utf8", "-c", runner, source], cwd=root, check=True)
        plugin = root / replay.PLUGIN.relative_to(source)
        bundle = root / standard.relative_to(source)
        entry = "mods/" + plugin.relative_to(root / "dist").as_posix()
        with ZipFile(standard) as before, ZipFile(bundle) as after:
            assert before.namelist() == after.namelist()
            assert {n for n in before.namelist() if before.read(n) != after.read(n)} == {entry}
            assert after.read(entry) == plugin.read_bytes()
        with patch.multiple(replay, ROOT=root, PLUGIN=plugin):
            g = replay.start(sdk)
            zetsurin.setup(g)
            zetsurin.menu.set_garou(g)
            zetsurin.menu.set_batsunou(g)
            assert zetsurin.costs(g) == (75., 75., .5, .5)
            zetsurin.menu.set_batsunou(g, False)
            assert zetsurin.costs(g) == zetsurin.BASE
            zetsurin_native.verify(sdk, plugins / "switch_axe_extreme.nro", quest, debit=75., gate=gate)
            zetsurin_styles.verify(sdk, plugins, debit=75., minimum=gate)
        shutil.copyfile(bundle, output)
    print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("plugins", type=Path)
    parser.add_argument("--quest", required=True, type=Path)
    parser.add_argument("--gate", type=int, choices=(74, 75), default=75)
    args = parser.parse_args()
    compare(args.sdk, args.plugins, args.quest, args.gate)
