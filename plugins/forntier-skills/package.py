"""Build the standalone Forge plugin and check the exact distribution contents."""
import argparse
from collections import Counter
from hashlib import sha256
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent
MOD = "Adam-2-边境技能"
COMBAT = "Adam-1-战斗组件"
PLUGIN = Path("romfs", "nativeNX", "plugins")
EFFECTS = Path("romfs/nativeNX/effect")
AUDIO = (("gap", "heavy", "heavy13", 47), ("gap", "light", "light07", 47),
         ("gap", "bow", "bow21", 47), ("gap", "hit", "hit130", 101),
         ("katsu", "guard", "w18", 114), ("moushin", "rise", "w70", 89),
         ("setsuna", "guard", "w156", 117), ("setsuna", "guard", "w63", 247))
KICKS = Path("romfs/nativeNX/player/mot/frontier_shuren/kicks.lmt")


def direct_project():
    """Forge 2.0 accepts no --features and writes the NRO beside Cargo.toml.

    Use isolated manifests with the real Rust sources and SDK dependencies.
    Both NROs and both symbol ELFs stay out of the ordinary replay build.
    """
    root = ROOT / "target/direct-test"
    for source, build in ((ROOT, root), (ROOT / "registration", root / "registration")):
        for file in ("Cargo.lock", "build.rs", "link/switch32.ld", ".cargo/config.toml",
                     "rust-toolchain.toml", "armv7a-none-eabi.json"):
            (build / file).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source / file, build / file)
        manifest = (source / "Cargo.toml").read_text(encoding="utf8")
        lib = Path(os.path.relpath(source / "src/lib.rs", build)).as_posix()
        manifest = manifest.replace('path = "../', 'path = "../../../')
        manifest = manifest.replace("[lib]", f'[lib]\npath = "{lib}"', 1)
        if source == ROOT:
            manifest = manifest.replace("[features]", '[features]\ndefault = ["direct-test"]', 1)
        (build / "Cargo.toml").write_text(manifest, encoding="utf8")
    # Source-relative includes still point at the normal, validated assets.
    # A few particle banks resolve their routes via CARGO_MANIFEST_DIR.
    routes = root / "target/skills-fx"
    routes.mkdir(parents=True, exist_ok=True)
    for path in (ROOT / "target/skills-fx").glob("*.bin"):
        shutil.copy2(path, routes / path.name)
    return root


def direct_instructions():
    instructions = """Adam 边境技能 · 直接发动测试包

适用环境
GU 1.4、MHGURecomp 和 Forge。需已启用标准版 0-mhgu-sdk 和 Adam-0-SDK。

安装
1. 退出游戏，备份 mods 和存档。将原有战斗组件、边境技能两个目录移到 mods 外。
2. 把压缩包里的 mods 合并到 mhgurecomp.exe 所在目录，同时启用两项。每个插件只加载一份。
3. 手动排序可参考《推荐加载顺序.txt》，保留原有加载设置。测试结束后移出这两个目录，恢复之前备份的两个模组。

操作
在暂停菜单打开「Adam模组设置 → 边境技能」，进入需要测试的技能详情。
先开启基础技能或选择档位，再将「直接发动」调为「开」并确认。测试范围见 direct-test.md。
各角色的测试开关彼此独立，重启游戏后全部关闭。原有基础技能、等级和强化设置仍会保存。
"""
    order = ("0-mhgu-sdk", "Adam-0-SDK", COMBAT, MOD)
    return {
        "安装与测试.txt": instructions.replace("\n", "\r\n").encode("utf-8-sig"),
        "推荐加载顺序.txt": ("\r\n".join(order) + "\r\n").encode("utf-8-sig"),
        "direct-test.md": (ROOT / "direct-test.md").read_bytes(),
    }


def write_archive(bundle, files):
    bundle.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(bundle, "w", compression=ZIP_DEFLATED) as archive:
        for filename, data in files.items():
            archive.writestr(filename, data)
    with ZipFile(bundle) as archive:
        assert archive.namelist() == list(files) and archive.testzip() is None
        for filename, data in files.items():
            assert archive.read(filename) == data
    print(bundle)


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
    parser.add_argument("--archive-dir", type=Path, default=ROOT / "dist",
                        help="stage ZIPs separately from the working NROs")
    parser.add_argument("--damage-trace", action="store_true", help="log protections, reflection, HP and lion stages")
    parser.add_argument("--effect-bin", type=Path, help="regenerate particles from MHF-Z dat/effect.bin")
    parser.add_argument("--romfs", type=Path, help="GU 1.4 template RomFS, required with --effect-bin")
    parser.add_argument("--no-fx", action="store_true", help="omit particles, sounds and motions for tests")
    parser.add_argument("--direct-test", action="store_true",
                        help="build an isolated two-component test ZIP with direct skill activation")
    args = parser.parse_args()
    if args.direct_test and (args.no_fx or args.damage_trace):
        parser.error("--direct-test includes full effects and cannot be combined with --no-fx or --damage-trace")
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
            subprocess.run(["cargo", "run", "--locked", "--release", "--", "skill-hud",
                            args.effect_bin.resolve().parent, "-o", ROOT / "target/skill-hud.bin"],
                           cwd=CONVERTER, check=True)
            subprocess.run(["cargo", "run", "--locked", "--release", "--", "ammo-hud",
                            args.effect_bin.resolve().parent, "-o", ROOT / "target/ammo-hud.bin"],
                           cwd=CONVERTER, check=True)
        ammo_hud = (ROOT / "target/ammo-hud.bin").read_bytes()
        if (len(ammo_hud) != 6814 or ammo_hud[:4] != b"AMH1" or
                sha256(ammo_hud).hexdigest() != "6ac15aee8e33863ebecafe43bc41d08534a1bba7f53df519574b082ffb44c177"):
            parser.error("invalid ammunition HUD, regenerate with --effect-bin")
        hud = (ROOT / "target/skill-hud.bin").read_bytes()
        if (len(hud) != 6424 or hud[:8] != b"SHD1\x04\0\0\0" or
                sha256(hud).hexdigest() != "65b230cf897e0bbfd59d2d075b80a679a23eb728ba1234e0fd89a621c2928be8"):
            parser.error("invalid skill icons, regenerate with --effect-bin and --romfs")
        shield = (source / "kouryu.rgba").read_bytes()
        if sha256(shield).hexdigest() != "df0b9a6c5707397625712d962bef8af4b307ddd89565eccf1affa41eb129cd16":
            parser.error("invalid sharpness icon")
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
                    parser.error(f"invalid {tag} request {cue}, regenerate with --effect-bin")
                if magic == b"SRQR":
                    count, = struct.unpack_from("<I", data, 8)
                    requests = {struct.unpack_from("<H", data, 52 + 132*i)[0] for i in range(count)}
                    if 4096 + cue not in requests:
                        parser.error(f"missing {tag} request {cue}, regenerate with --effect-bin")
                if magic == b"SBKR" and b"\\" + wave.encode() + b"\0" not in data:
                    parser.error(f"missing wave {wave} for request {cue}, regenerate with --effect-bin")
                effects[audio / filename] = data
        for tag, filename, counts in BANKS:
            models, textures = {"gap": (29, 4), "ammo_save": (3, 2), "vampire": (5, 3), "makunashi": (5, 2), "shifuku": (26, 4), "adapt": (2, 1), "kougeki": (6, 5), "kouryu": (7, 3), "hiden": (8, 2), "katsu": (8, 3), "moushin": (12, 5), "thunder": (7, 4), "garou": (1, 1), "lion": (11, 6), "reflect": (24, 6)}[tag]
            files = sorted((source / EFFECTS / f"frontier_{tag}").glob("*"))
            expected = {".pel": 1, ".efl": sum(counts), ".mod": models, ".mrl": models, ".tex": textures}
            if not (source / filename).is_file() or Counter(p.suffix for p in files) != expected:
                parser.error(f"incomplete {tag} bank, regenerate with --effect-bin and --romfs")
            for path in files:
                effects[path.relative_to(source)] = path.read_bytes()
    env = dict(os.environ, FSK_DAMAGE_TRACE=str(int(args.damage_trace)),
               FSK_SKILL_FX=str(int(not args.no_fx)))
    project = direct_project() if args.direct_test else ROOT
    reg = project / "registration"
    for directory in (project, reg):
        # Forge reads the ELF from this exact subdirectory, even if Cargo is redirected.
        env["CARGO_TARGET_DIR"] = str(directory / "target")
        subprocess.run(["cargo", "forge", "build", "--release"], cwd=directory, env=env, check=True)
    suffix = "-diagnostic" if args.damage_trace else ""
    if args.no_fx:
        suffix += "-no-fx"
    packages = {
        MOD: {PLUGIN / "frontier-skills.nro": (reg / "frontier_skills_registration.nro").read_bytes()},
        COMBAT: {PLUGIN / "frontier-combat.nro": (project / "frontier_skills.nro").read_bytes()},
    }
    if ("直接发动\0".encode() in packages[COMBAT][PLUGIN / "frontier-combat.nro"]) != args.direct_test:
        parser.error("direct activation menu does not match requested package variant")
    if not args.no_fx:
        renderer = packages[MOD][PLUGIN / "frontier-skills.nro"]
        assert ammo_hud in renderer and drum in renderer and hud in renderer and shield in renderer
        for data in (renderer, packages[COMBAT][PLUGIN / "frontier-combat.nro"]):
            assert b"adam::SkillHudV1" in data
    for path, data in effects.items():
        shared = {"frontier_reflect", "frontier_setsuna"}.intersection(path.parts)
        packages[COMBAT if shared else MOD][path] = data
    assert not set(packages[COMBAT]).intersection(packages[MOD])
    test_files = direct_instructions() if args.direct_test else None
    for name, content in packages.items():
        files = test_files if args.direct_test else {
            "README.md": player_readme(args.damage_trace) if name == MOD else (ROOT / "combat.md").read_bytes()
        }
        for relative, data in content.items():
            path = project / "dist" / name / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            files[f"mods/{name}/{relative.as_posix()}"] = data
        if not args.direct_test:
            write_archive(args.archive_dir / f"{name}{suffix}.zip", files)
    if args.direct_test:
        bundle = args.archive_dir / "测试/直接发动/Adam-边境技能-直接发动测试包.zip"
        write_archive(bundle, test_files)
        (bundle.parent / "推荐加载顺序.txt").write_bytes(test_files["推荐加载顺序.txt"])
        digest = sha256(bundle.read_bytes()).hexdigest()
        bundle.with_suffix(".zip.sha256").write_text(f"{digest}  {bundle.name}\n", encoding="utf8")
        print(digest)


if __name__ == "__main__":
    main()
