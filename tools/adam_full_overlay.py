"""Adam 分目录覆盖版。默认用于上游标准全套，--merged 仅生成旧版两目录布局。"""
import argparse
from copy import copy
from datetime import datetime
import hashlib
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from zipfile import BadZipFile, ZipFile, ZipInfo, ZIP_DEFLATED
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import adam_incremental as inc
import adam_split_layout as split
from adam_incremental import NX, ORDER, ROOT, SDK, digest, require

WEAPONS = "mods/1-frontier-weapons/romfs/nativeNX/"
OUTPUT = "Adam-上游标准全套覆盖版.zip"
LAYOUT = "0f76432-sdk-weapons-v2"
LAST = ROOT / "tools/adam_full_overlay_release.json"
RETAIN = "plugins/frontier_equipment.nro"
# 仅 SDK 版的名剑资源来自较早上游，全套保留 0f76432 带特效的原表、ARC 和对应插件。
HOST = {
    "arc/frontier/relics.arc": "dc4da2c8f2dc9626f4743a58a1abcc6346f299267618d90a14872e5f1a0cc8bb",
    "table/equipment/weapon/w00/frontier_relics.json": "12fa74692e2aa8e1075cc18404f6194cd4f5854a2b030e7b3995d8d905d596c9",
    "table/equipment/weapon/w01/frontier_relics.json": "d6012e091d9cbecebb333bee7ce6632a67e4d5cdcb0c973212fe1fbbb0e47063",
    "table/equipment/weapon/w11/frontier_relics.json": "e1f50809671e7d749492e37f89256d28e8b60621ee268c086adad9c40e5167bf",
}
VANILLA = {
    SDK,
    *(f"plugins/{name}_extreme.nro" for name in (
        "great_sword", "dual_blades", "long_sword", "switch_axe", "sword_shield", "gunlance")),
    *(f"arc/frontier/{name}.arc" for name in ("common", "gs", "db", "ls", "sa", "sns", "gl", "relics")),
    *(f"table/equipment/weapon/w{kind}/frontier_relics.json" for kind in ("00", "01", "11")),
    *(entry for kind, name in (("16", "magnet_spike"), ("17", "tonfa")) for entry in (
        f"plugins/{name}.nro", f"arc/frontier/{name}.arc", f"GUI/frontier_{name}/icon.tex",
        f"table/equipment/weapon/w{kind}/{name}.json")),
}


def location(name):
    inc.check_game(name)
    require(name.casefold() != RETAIN.casefold(), f"保留官方独立插件 {name}")
    require(not any(name.casefold() == k.casefold() and name != k for k in HOST),
            f"文件名与官方保留资源大小写冲突 {name}")
    return (NX if name == SDK else WEAPONS) + name


def compressed(z, info):
    """Read exactly the compressed stream. Never interpret an untrusted source path."""
    require(info.compress_type in (0, ZIP_DEFLATED) and not (info.flag_bits & ~0x800)
            and not info.extra and info.file_size < 2**31, f"不支持的基线 ZIP 记录 {info.filename}")
    z.fp.seek(info.header_offset)
    header = z.fp.read(30)
    signature, _, flags, method, _, _, crc, size, original, m, n = struct.unpack("<4s5H3I2H", header)
    require(signature == b"PK\x03\x04" and flags == info.flag_bits and method == info.compress_type
            and n == 0 and z.fp.read(m) == info.filename.encode("utf8")
            and (crc, size, original) == (info.CRC, info.compress_size, info.file_size),
            f"ZIP 本地记录与中央目录不符 {info.filename}")
    data = z.fp.read(size)
    require(len(data) == size, f"压缩流不完整 {info.filename}")
    return data


def emit(source, path, names, fresh):
    # ZIP 本地头和中央目录都要写新名称。只复制已核验内容的压缩流。
    with ZipFile(path, "x") as output:
        output.comment = inc.license_bytes(source)
        for filename in sorted(names.keys() | fresh.keys()):
            if filename in fresh:
                item = ZipInfo(filename)
                item.create_system, item.external_attr = 0, 32
                output.writestr(item, fresh[filename], compress_type=ZIP_DEFLATED, compresslevel=6)
                continue
            item = copy(source.getinfo(names[filename]))
            data = compressed(source, item)
            item.filename = item.orig_filename = filename
            item.header_offset = output.fp.tell()
            output.fp.write(item.FileHeader())
            output.fp.write(data)
            output.filelist.append(item)
            output.NameToInfo[filename] = item
            output.start_dir = output.fp.tell()


def verify(source, path, names, fresh):
    require(set(fresh) == {ORDER} and all(k.startswith("mods/") for k in names),
            "交付包仅允许 mods 和推荐加载顺序")
    with ZipFile(path) as result:
        require(result.comment == inc.license_bytes(source), "ZIP 注释中的许可不符")
        require(set(inc.names_in(result)) == names.keys() | fresh.keys(), "输出路径不符合覆盖清单")
        for k, data in fresh.items():
            require(result.read(k) == data, f"加载顺序不符 {k}")
        for k, previous in names.items():
            a, b = source.getinfo(previous), result.getinfo(k)
            require((a.CRC, a.file_size, a.compress_type) == (b.CRC, b.file_size, b.compress_type)
                    and compressed(source, a) == compressed(result, b), f"基线压缩数据有差异 {k}")


def trusted(path, expected):
    with path.open("rb") as stream:
        inc.pinned(stream, expected)


def plan(modules, active, destinations, stock, game, owners, license_sha, path, expected, merged, package):
    """复用已校验的基线压缩流，逐文件校验信息留在本地。"""
    filename = package + ".zip" if package else (OUTPUT if merged else split.OUTPUT)
    count = sum(n.endswith(".nro") for n in destinations)
    folders = sorted({p.split("/")[1] for p in destinations.values()})
    sequence = split.recommended(modules, active, folders, include_monsters=not merged)
    order = inc.order_bytes(sequence)
    files = {p: dict(source=NX+k, sha256=game[k], module=owners[k]) for k, p in destinations.items()}
    names = {p: item["source"] for p, item in files.items()}
    checks = {p: item["sha256"] for p, item in files.items()}
    checks[ORDER] = digest(order)
    sums = "".join(f"{sha}  {k}\n" for k, sha in sorted(checks.items())).encode()
    fresh = {ORDER: order}
    key = dict(layout=LAYOUT if merged else split.LAYOUT, base_sha256=expected,
               manifest_sha256=digest(sums), order_sha256=digest(order), license_sha256=license_sha)
    report = dict(release=key, source=path.name, plugins=count, game_files=len(files),
                  folders=folders, load_order=sequence, modules=sorted(active), files=dict(sorted(files.items())),
                  retained=sorted(WEAPONS+k for k in [*HOST, RETAIN, *stock]),
                  overwrite=sorted(location(k) for k in VANILLA & game.keys()) if merged else [NX+SDK],
                  stock=stock)
    print(f"{filename}  {len(folders)} 个目录，{len(files)} 个游戏文件，{count} 个插件")
    return filename, names, fresh, report


def reuse(source, plans, last, check):
    records = last.get("standalone", {})
    if records.keys() != plans.keys() - {""}:
        return False
    for folder, (_, _, _, report) in plans.items():
        entry = records[folder] if folder else last
        if any(entry.get(k) != v for k, v in report["release"].items()):
            return False
    for folder, (_, names, fresh, _) in plans.items():
        entry = records[folder] if folder else last
        archive = ROOT / entry["archive"]
        trusted(archive, entry["sha256"])
        require(inc.reference_matches(archive, fresh[ORDER]), f"{archive} 旁的 {ORDER} 缺失或不符")
        if check:
            verify(source, archive, names, fresh)
        print("无变化，复用正式覆盖版", archive, entry["sha256"])
    return True


def write_plans(source, plans, directory):
    require(not directory.exists(), f"拒绝覆盖既有目录 {directory}")
    directory.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=directory.parent) as scratch:
        stage = Path(scratch) / "candidate"
        # 一次性交付整包和两个独立包。先完成子包校验，再把它们登记到整包报告。
        children = {}
        for folder, (filename, names, fresh, report) in plans.items():
            output = stage / folder
            output.mkdir(exist_ok=True, parents=True)
            dest = output / filename
            emit(source, dest, names, fresh)
            verify(source, dest, names, fresh)
            with dest.open("rb") as stream:
                sha = hashlib.file_digest(stream, "sha256").hexdigest()
            release = report["release"]
            release.update(archive=(directory / folder / filename).relative_to(ROOT).as_posix(), sha256=sha)
            if folder:
                children[folder] = release
            elif children:
                release["standalone"] = children
            (output / ORDER).write_bytes(fresh[ORDER])
            (output / (filename + ".sha256")).write_bytes(f"{sha}  {filename}\n".encode())
            (output / "版本与逐文件对照.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2)+"\n", "utf8")
        require(not directory.exists(), f"拒绝覆盖既有目录 {directory}")
        stage.rename(directory)
    print("候选覆盖版已通过路径与压缩流校验。验收后再登记", directory / "版本与逐文件对照.json")


def layout(args, cfg, active, directory, path, expected):
    record = LAST if args.merged else split.LAST
    with path.open("rb") as stream:
        inc.pinned(stream, expected)
        with ZipFile(stream) as source:
            game, license_sha = inc.baseline(source, temporary=args.base is not None)
            modules = cfg["modules"]
            _, changed, owners, _ = inc.changes(game, modules, active, [])
            require(not changed and all(owners[k] in active for k in game), "内容基线未完成状态更新")
            for k in HOST.keys() & game.keys():
                require(game.pop(k) == HOST[k], f"原版保留文件 {k} 已更新，先核对是否需要调整全套覆盖范围")
            if args.merged:
                destinations, stock = {k: location(k) for k in game}, {}
                editions = []
            else:
                destinations, stock = split.destinations(game, modules, owners, active)
                editions = list(split.weapon_packages(modules, active, destinations))
            editions.append(("", active, destinations))
            plans = {folder: plan(modules, selected, files, stock, game, owners, license_sha,
                                  path, expected, args.merged, folder)
                     for folder, selected, files in editions}
            if record.is_file():
                last = json.loads(record.read_text("utf-8-sig"), object_pairs_hook=inc.unique)
                if reuse(source, plans, last, args.check):
                    return
            require(not args.check, "登记的覆盖版与内容基线或布局不一致")
            if args.plan:
                print("待生成", directory)
                return
            write_plans(source, plans, directory)


def package(args):
    cfg = inc.catalog(args.catalog)
    if args.list:
        inc.package(args)
        return
    require((args.base is None) == (args.sha256 is None), "--base 和 --sha256 必须成对提供")
    path = (args.base or ROOT / cfg["base"]["archive"]).resolve()
    expected = args.sha256 if args.base is not None else cfg["base"]["sha256"]
    active = inc.selected(cfg["modules"])
    pattern = "Adam-全套覆盖-%Y%m%d-%H%M%S" if args.merged else "Adam-分目录覆盖-%Y%m%d-%H%M%S"
    directory = (args.out or ROOT/"dist/候选"/datetime.now().strftime(pattern)).resolve()
    require(directory.is_relative_to(ROOT) and not directory.is_relative_to(path.parent),
            f"请指定独立仓库内的新输出目录 {directory}")
    with path.open("rb") as stream:
        inc.pinned(stream, expected)
        with ZipFile(stream) as source:
            old,_ = inc.baseline(source, temporary=args.base is not None)
            legacy = inc.SUMS in source.NameToInfo
            current,_,owners,_ = inc.changes(old,cfg["modules"],active,args.update)
            for name in current:
                location(name)
                if name in HOST:
                    require(current[name] == HOST[name], f"原版保留文件 {name} 有变化，先核对全套覆盖范围")
            if not args.merged:
                split.destinations(current, cfg["modules"], owners, active)
    if current != old or legacy:
        require(not args.check, "存在尚未更新的发布文件或旧格式基线")
        require(args.plan or not directory.exists(), f"拒绝覆盖既有目录 {directory}")
        # 只由既有增量器维护单一内容基线，覆盖版是其派生布局。
        update = copy(args)
        update.out = directory.with_name(directory.name+"-内容基线")
        inc.package(update)
        if args.plan:
            return
        path = update.out/inc.OUTPUT
        expected = json.loads((update.out/"版本与逐文件对照.json").read_bytes())["sha256"]
    layout(args,cfg,active,directory,path,expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--merged",action="store_true",help="显式生成旧 0 / 1 双目录合并版")
    parser.add_argument("--catalog",type=Path,default=inc.CATALOG)
    parser.add_argument("--base",type=Path,help="仅指定可信单目录内容基线，另传 --sha256")
    parser.add_argument("--sha256")
    parser.add_argument("--update",action="append",default=[],metavar="ID=FILE")
    parser.add_argument("--out",type=Path,help="独立仓库内新目录")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--list",action="store_true")
    mode.add_argument("--plan",action="store_true")
    mode.add_argument("--check",action="store_true",help="核对末次正式覆盖版，不生成新文件")
    start = perf_counter()
    try:
        package(parser.parse_args())
    except (ValueError, OSError, KeyError, TypeError, AttributeError, BadZipFile, struct.error, zlib.error) as err:
        parser.error(str(err))
    print(f"耗时 {perf_counter()-start:.3f} 秒")


if __name__ == "__main__":
    main()
