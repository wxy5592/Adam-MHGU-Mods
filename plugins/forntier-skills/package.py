"""Build the standalone Forge plugin and check the exact distribution contents."""
import argparse
from collections import Counter
import os
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent
MOD = "Adam-2-边境技能"
COMBAT = "Adam-1-战斗组件"
PLUGIN = Path("romfs", "nativeNX", "plugins")
EFFECTS = Path("romfs/nativeNX/effect")
AUDIO = (("katsu", "guard", "w18", 114), ("moushin", "rise", "w70", 89),
         ("setsuna", "guard", "w63", 247))
KICKS = Path("romfs/nativeNX/player/mot/frontier_shuren/kicks.lmt")


def player_readme(diagnostic):
    """Keep the player instructions self-contained when distributed without sources."""
    source = (ROOT / "README.md").read_text(encoding="utf8")
    intro, rest = source.split("## 文档导航\n", 1)
    player = rest[rest.index("## 安装与操作\n"):rest.index("## 新增技能\n")]
    player = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", player)
    player = player.replace("技能与独立文档", "技能")
    variant = "诊断版（记录饿狼+2、豪放+3、反射、蓄力威力提升+2、剑神+3、熟练、怪奇、手练+2、缠雷、猛进与狮子奋迅日志）" if diagnostic else "普通版（未开启技能诊断日志）"
    return (intro + f"**{variant}**\n\n" + player.rstrip() + "\n").encode("utf8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--damage-trace", action="store_true", help="log protections, reflection, HP and lion stages")
    parser.add_argument("--effect-bin", type=Path, help="regenerate particles from MHF-Z dat/effect.bin")
    parser.add_argument("--romfs", type=Path, help="GU 1.4 template RomFS, required with --effect-bin")
    parser.add_argument("--no-fx", action="store_true", help="omit particles and kick motions for tests")
    args = parser.parse_args()
    if bool(args.effect_bin) != bool(args.romfs) or args.no_fx and args.effect_bin:
        parser.error("use --effect-bin and --romfs together, or --no-fx")
    source = ROOT / "target/skills-fx"
    sys.path.insert(0, str(ROOT))
    if args.effect_bin:
        from skills_fx import build
        source = build(args.effect_bin, args.romfs)
    effects = {}
    if not args.no_fx:
        from skills_fx import BANKS
        motion = ROOT / "target/shuren.lmt"
        if args.effect_bin:
            from frontier_package import CONVERTER
            subprocess.run(["cargo", "run", "--locked", "--release", "--", "shuren-motions",
                            args.effect_bin.resolve().parent, "-o", motion], cwd=CONVERTER, check=True)
            subprocess.run(["cargo", "run", "--locked", "--release", "--", "encourage-hud",
                            args.effect_bin.resolve().parent, "-o", ROOT / "target/encourage.bin"],
                           cwd=CONVERTER, check=True)
        drum = (ROOT / "target/encourage.bin").read_bytes()
        if len(drum) != 3285 or drum[:4] != b"DRM1" or drum[-81::40] != bytes([0, 255, 0]):
            parser.error("invalid T162 HUD, regenerate with --effect-bin and --romfs")
        if not motion.is_file():
            parser.error("missing hand-to-hand motions, regenerate with --effect-bin and --romfs")
        lmt = motion.read_bytes()
        if lmt[:8] != b"LMT\0C\0\x82\0" or any(
            not 528 <= int.from_bytes(lmt[i:i+4], "little") < len(lmt) for i in (8, 12, 520, 524)
        ):
            parser.error("invalid E528 kick bank")
        effects[KICKS] = lmt
        for tag, bank, wave, cue in AUDIO:
            audio = Path(f"romfs/nativeNX/sound/se/pl/frontier_{tag}")
            for filename, magic in ((bank + ".srqr", b"SRQR"), (bank + ".sbkr", b"SBKR"),
                                    (wave + ".adpcm", None)):
                data = (source / audio / filename).read_bytes()
                if not data or (magic and data[:4] != magic):
                    parser.error(f"invalid common01 request {cue}, regenerate with --effect-bin")
                effects[audio / filename] = data
        for tag, filename, counts in BANKS:
            models, textures = {"hiden": (8, 2), "katsu": (8, 3), "moushin": (12, 5), "thunder": (7, 4), "garou": (1, 1), "lion": (11, 6), "reflect": (24, 6)}[tag]
            files = sorted((source / EFFECTS / f"frontier_{tag}").glob("*"))
            expected = {".pel": 1, ".efl": sum(counts), ".mod": models, ".mrl": models, ".tex": textures}
            if not (source / filename).is_file() or Counter(p.suffix for p in files) != expected:
                parser.error(f"incomplete {tag} bank, regenerate with --effect-bin and --romfs")
            for path in files:
                effects[path.relative_to(source)] = path.read_bytes()
    env = dict(os.environ, FSK_DAMAGE_TRACE=str(int(args.damage_trace)),
               FSK_SKILL_FX=str(int(not args.no_fx)))
    subprocess.run(["cargo", "forge", "build", "--release"], cwd=ROOT, env=env, check=True)
    reg = ROOT / "registration"
    subprocess.run(["cargo", "forge", "build", "--release"], cwd=reg, env=env, check=True)
    suffix = "-diagnostic" if args.damage_trace else ""
    if args.no_fx:
        suffix += "-no-fx"
    packages = {
        MOD: {PLUGIN / "frontier-skills.nro": (reg / "frontier_skills_registration.nro").read_bytes()},
        COMBAT: {PLUGIN / "frontier-combat.nro": (ROOT / "frontier_skills.nro").read_bytes()},
    }
    if not args.no_fx:
        assert drum in packages[MOD][PLUGIN / "frontier-skills.nro"]
    for path, data in effects.items():
        shared = {"frontier_reflect", "frontier_setsuna"}.intersection(path.parts)
        packages[COMBAT if shared else MOD][path] = data
    assert not set(packages[COMBAT]).intersection(packages[MOD])
    for name, content in packages.items():
        files = {"README.md": player_readme(args.damage_trace) if name == MOD
                 else (ROOT / "combat.md").read_bytes()}
        for relative, data in content.items():
            path = ROOT / "dist" / name / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            files[f"mods/{name}/{relative.as_posix()}"] = data
        bundle = ROOT / "dist" / f"{name}{suffix}.zip"
        with ZipFile(bundle, "w", compression=ZIP_DEFLATED) as archive:
            for filename, data in files.items():
                archive.writestr(filename, data)
        with ZipFile(bundle) as archive:
            assert archive.namelist() == list(files) and archive.testzip() is None
            for filename, data in files.items():
                assert archive.read(filename) == data
        print(bundle)


if __name__ == "__main__":
    main()
