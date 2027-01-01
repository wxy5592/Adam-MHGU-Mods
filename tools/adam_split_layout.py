"""上游 0f76432 全套的独立目录布局。清单中的 folder 决定每个发布单元的主要安装目录。"""
from adam_incremental import ROOT, SDK, EXCLUDED, require, safe


OUTPUT = "Adam-分目录覆盖版.zip"
LAYOUT = "0f76432-adam-split-v3"
LAST = ROOT / "tools/adam_split_release.json"
COMP = "Adam-1-边境武器配套"
EXTRA = "Adam-新增武器合集"
SHARED = "Adam-1-武器基础资源"
# 与 0f76432 原件相同才省略。不同批次的六份武器 ARC 随控制器交付。
STOCK = {
    "GUI/frontier_magnet_spike/icon.tex": "f72d9fc19a4fffc93b33094492497bfb429f96072fece4926bbef7ae274dc856",
    "GUI/frontier_tonfa/icon.tex": "29b93d527dcad04ed644dbcfb370a83e6a6bc2c8530bb772695fbc21a8b97f8b",
    "arc/frontier/common.arc": "c9b9286dfdf8c7ef225a8b742768acde4de8365307ccae8378a2c7c482b2d30b",
}
TABLES = {
    "table/equipment/weapon/w16/magnet_spike.json",
    "table/equipment/weapon/w17/tonfa.json",
}
# 两包均提供同一批公共服务。战斗与面板组件供复合属性使用。
SERVICES = {"mhgu-sdk", "adam-sdk", "frontier-combat", "paired-weapons"}
UPSTREAM = ("0-mhgu-sdk", "1-frontier-weapons", "2-frontier-monsters", "3-frontier-maps",
            "5-mhgu-utilities", "6-mh4u-monsters", "7-mh4u-maps")
# 只列入分目录版参考清单，不是上游原件或随包文件。3G 水战须先于 4G。
OPTIONAL_MONSTERS = ("mh3g-monsters", "mh4g-monsters", "mhxr-monsters")


def recommended(modules, active, folders, *, include_monsters=True):
    """保留经验证的本机顺序。同一组内部按清单排列，新增、撤下和共用目录按成品决定。"""
    additions = set(folders) - set(UPSTREAM)
    custom = list(dict.fromkeys(item["folder"] for key, item in modules.items()
                                if key in active and item.get("folder") in additions))
    require(set(custom) == additions, "实际安装目录与清单不符")

    def priority(folder):
        for i, prefix in enumerate(("Adam-0-", "Adam-1-", "Adam-2-", "Adam-", "10-", "11-")):
            if folder.startswith(prefix):
                return i
        raise ValueError(f"未指定加载组 {folder}")

    ordered = sorted(custom, key=priority)
    sdks = [name for name in ordered if name.startswith("Adam-0-")]
    monsters = OPTIONAL_MONSTERS if include_monsters else ()
    return [UPSTREAM[0], *sdks, UPSTREAM[1], *ordered[len(sdks):], *monsters, *UPSTREAM[2:]]


def destinations(game, modules, owners, active):
    require("accel-axe" not in active, "当前覆盖版不含爆速斧")
    files, stock = {}, {}
    for name, sha in game.items():
        if STOCK.get(name) == sha:
            stock[name] = sha
            continue
        key = owners[name]
        folder = modules[key].get("folder")
        require(isinstance(folder, str) and "/" not in folder, f"请为 {key} 登记独立目录 folder")
        safe(folder)
        require((folder == "0-mhgu-sdk" if name == SDK else folder.startswith(("Adam-", "10-", "11-")))
                and not EXCLUDED.search(folder), f"不允许的目标目录 {key} / {folder}")
        require(sha != "28d2fbe5e96169047bb6fdadc642e69e76bac96989e24a21f51b8a9ffbe0b715",
                "不能将 Z 位测试版磁斩锤放进发布包")
        if key in ("magnet-spike", "tonfa", "frontier-resources"):
            require(folder == SHARED, f"{key} 应放在 {SHARED}")
            # 只在安装合集时覆盖上游装备表。控制器与合并 ARC 始终来自同一目录。
            if name in TABLES and "extended-weapons" in active:
                folder = EXTRA
        files[name] = f"mods/{folder}/romfs/nativeNX/{name}"
    return files, stock


def weapon_packages(modules, active, files):
    """从整包的最终路径取子集，两包交集只能是同一安装路径的前置。"""
    folders = {path.split("/")[1] for path in files.values()}
    if SHARED not in folders:
        return
    shared = {key for key in active if modules[key]["folder"] == SHARED} | (SERVICES & active)
    if "frontier-elements" in active:
        require(SERVICES <= shared, f"新增武器完整功能缺少公共组件 {sorted(SERVICES - shared)}")
    if "extended-weapons" in active:
        require(EXTRA in folders and all(files[k].startswith(f"mods/{EXTRA}/") for k in TABLES),
                "扩充装备表必须随新增武器合集安装")
    for folder in (COMP, EXTRA):
        if folder not in folders:
            continue
        selected = shared | {k for k in active if modules[k]["folder"] == folder}
        for key in selected:
            missing = set(modules[key]["requires"]) - selected
            require(not missing, f"{folder} 缺少 {key} 的前置 {sorted(missing)}")
        allowed = {modules[k]["folder"] for k in selected}
        require(allowed & {COMP, EXTRA} == {folder}, f"公共前置不能装入功能目录 {folder}")
        subset = {k: p for k, p in files.items() if p.split("/")[1] in allowed}
        require(not (folder == COMP and "extended-weapons" in active and TABLES & subset.keys()),
                "配套单装应沿用上游基础装备表")
        yield folder, selected, subset
