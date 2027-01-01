"""Historical standalone Setsuna bundle only. The split release ships these components separately."""
import re
from hashlib import sha256
from pathlib import Path, PurePosixPath
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent
SKILLS = ROOT.parent / "forntier-skills"
VERSION = re.search(r'^version = "([0-9.]+)"', (ROOT / "Cargo.toml").read_text(encoding="utf8"), re.M)[1]
OUT = ROOT / "dist/刹那/Adam-012"
WEAPONS = ROOT / f"dist/发布/v{VERSION}-Adam-012"
BUNDLE = OUT / f"刹那之守护-配套整合版-v{VERSION}.zip"
INSTRUCTIONS = """历史独立整合包，仅供旧版兼容核对。正式分目录版请使用随包组件和推荐加载顺序。\n本包包含 Adam-1-武器公共组件、Adam-2-武器纹章和 Adam-1-战斗组件，可独立使用刹那之守护。
请先安装 Forge、标准版 0-mhgu-sdk 和 Adam-0-SDK。退出游戏，备份旧版武器风味强化、
旧双持和旧技能插件到 mods 之外，保留存档和角色配置，再将包内 mods 合并到游戏根目录。
已安装同版三个组件的玩家无需重复安装。另需边境技能菜单时再装同版 Adam-2-边境技能。
使用极之型专用效果时请另装基础资源、基础武器包和 Adam-1-边境武器配套。

建议按 Adam-0-SDK、Adam-1 公共组件与配套、Adam-2 功能包排列。同级四个武器功能包互不要求先后。文件覆盖取决于实际加载顺序，务必将 Adam-1-边境武器配套置于 1-frontier-weapons 及所有提供同名控制器的单武器包之后。升级前将同一功能的旧版无编号目录移出 mods，并更新加载列表，避免新旧并存。

从主菜单进入 Adam模组设置 → 武器风味强化 → 选择武器 → 【专属强化】刹那之守护。
可选关、刹那之守护【小】、刹那之守护【中】、刹那之守护【大】。
默认【大】，按角色和武器分别保存。仅【大】自带反击，无需开启反射。
"""


def package():
    OUT.mkdir(exist_ok=True, parents=True)
    files = {}
    for source, folder, target, primary in (
        (WEAPONS / f"Adam-1-武器公共组件-v{VERSION}.zip", "Adam-1-武器公共组件",
         "paired-weapons.nro", ROOT / "paired_weapons.nro"),
        (WEAPONS / f"Adam-2-武器纹章-v{VERSION}.zip", "Adam-2-武器纹章",
         "weapon-sigils.nro", ROOT.parent / "weapon-sigils/weapon_sigils.nro"),
        (SKILLS / "dist/Adam-1-战斗组件.zip", "Adam-1-战斗组件",
         "frontier-combat.nro", SKILLS / "frontier_skills.nro"),
    ):
        with ZipFile(source) as archive:
            for name in archive.namelist():
                path = PurePosixPath(name)
                if path.parts[:2] != ("mods", folder) and name not in {"README.md", f"{folder}-使用说明.txt"}:
                    raise ValueError(name)
                if name in files or ".." in path.parts or "\\" in name:
                    raise ValueError(name)
                files[name] = archive.read(name)
        if files[f"mods/{folder}/romfs/nativeNX/plugins/{target}"] != primary.read_bytes():
            raise ValueError(f"Repackage {folder} before bundling")
    files["安装说明.txt"] = INSTRUCTIONS.replace("\n", "\r\n").encode("utf-8-sig")
    assert len({name.casefold() for name in files}) == len(files)
    assert sum(name.endswith(".nro") for name in files) == 3
    assert any(name.endswith("frontier_setsuna/w63.adpcm") for name in files)
    pending = BUNDLE.with_suffix(".zip.pending")
    with ZipFile(pending, "w", compression=ZIP_DEFLATED) as bundle:
        for name, data in files.items():
            bundle.writestr(name, data)
    with ZipFile(pending) as bundle:
        assert bundle.testzip() is None and bundle.namelist() == list(files)
        assert all(bundle.read(name) == data for name, data in files.items())
    pending.replace(BUNDLE)
    digest = sha256(BUNDLE.read_bytes()).hexdigest()
    BUNDLE.with_suffix(".sha256").write_text(f"{digest}  {BUNDLE.name}\n", encoding="utf8")
    print(digest, len(files), BUNDLE)


if __name__ == "__main__":
    package()
