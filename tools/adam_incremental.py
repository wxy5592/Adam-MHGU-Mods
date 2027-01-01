"""按登记表增量组装 Adam 单目录直装版。默认仅打包发布状态，不构建或安装。"""

import argparse
from collections import Counter
from copy import copy
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import stat
import struct
from tempfile import TemporaryDirectory
from time import perf_counter
from zipfile import BadZipFile, ZipFile, ZipInfo, ZIP_DEFLATED
import zlib

ROOT = Path(__file__).resolve().parents[1]
NX = "mods/0-mhgu-sdk/romfs/nativeNX/"
GUIDE = "Adam安装说明.txt"
ORDER = "推荐加载顺序.txt"
REPORT = "版本与逐文件对照.json"
LICENSE = "Adam说明/LICENSE-mhgu-mods.txt"
SUMS = "Adam说明/SHA256SUMS.txt"
CATALOG = ROOT / "tools/adam_modules.json"
OUTPUT = "Adam-全功能单目录直装版.zip"
SDK = "plugins/mhgu-sdk.nro"
RELEASE = "发布"
STATES = ("开发", "测试", RELEASE)
ALLOWED = ".adpcm .arc .efl .hts .json .kad .lmt .mod .mrl .nro .pel .sbkr .srqr .tex .vib".split()
EXCLUDED = re.compile(r"zenith|harudomerugu|em112|z[-_]?(?:rank|trial)|q11999|司银龙|Z位"
                      r"|load_order|(?:^|/)(?:quest|save|backup|logs?)(?:/|$)", re.I)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"重复登记 {key}")
        result[key] = value
    return result


def safe(name):
    require(name and not re.search(r'[<>:"\\|?*\x00-\x1f]', name), f"非法路径 {name!r}")
    for part in name.split("/"):
        require(part and not part.endswith((" ", ".")) and not re.fullmatch(
            r"(?:aux|con|prn|nul|com[1-9]|lpt[1-9])(?:\..*)?", part, re.I), f"非法路径 {name!r}")


def order_bytes(folders):
    """包外和包内使用同一份纯目录名清单。绝不读取或写入玩家的加载配置。"""
    require(folders and len({f.casefold() for f in folders}) == len(folders), "推荐顺序中有重复目录")
    for folder in folders:
        safe(folder)
        require("/" not in folder and not folder.startswith("#") and not EXCLUDED.search(folder),
                f"非法推荐目录 {folder}")
    return "".join(f"{name}\r\n" for name in folders).encode("utf-8-sig")


def reference_matches(path, data):
    copy = path.parent / ORDER
    return copy.is_file() and copy.read_bytes() == data


def check_game(name):
    safe(name)
    require(not EXCLUDED.search(name), f"禁止 Z 位或非发行路径 {name}")
    require(Path(name).suffix in ALLOWED, f"不支持的成品类型 {name}")
    require(name.endswith(".nro") == name.startswith("plugins/") and
            (not name.endswith(".nro") or name.count("/") == 1), f"非法插件路径 {name}")


def catalog(path):
    cfg = json.loads(path.read_text("utf-8-sig"), object_pairs_hook=unique)
    require(isinstance(cfg, dict) and set(cfg) <= {"base", "modules"}, "请核对登记表字段")
    modules = cfg["modules"]
    require(isinstance(modules, dict) and "mhgu-sdk" in modules, "未登记标准 SDK")
    rules = {}
    for key, item in modules.items():
        require(re.fullmatch("[a-z0-9]+(?:-[a-z0-9]+)*", key), f"非法模块名 {key}")
        require(isinstance(item, dict) and set(item) <= {"label", "source", "status", "requires", "files", "folder"},
                f"请核对 {key} 的登记字段")
        item.setdefault("status", "开发")
        item.setdefault("label", key)
        require(isinstance(item["label"], str) and len(item["label"].splitlines()) == 1, f"名称错误 {key}")
        require(item["status"] in STATES, f"{key} 状态只允许 开发 / 测试 / 发布")
        for field in ("files", "requires"):
            values = item.setdefault(field, [])
            require(isinstance(values, list) and all(isinstance(v, str) for v in values) and
                    len(values) == len(set(values)), f"请核对 {key}.{field}")
        for name in item["files"]:
            safe(name.removesuffix("/"))
            if name.endswith("/"):
                require(name != "plugins/", "插件必须按 NRO 文件名逐一登记")
            low = name.casefold()
            for prior, owner in rules.items():
                if (low == prior or (low.endswith("/") and prior.startswith(low))
                        or (prior.endswith("/") and low.startswith(prior))):
                    raise ValueError(f"路径归属冲突 {key}:{name} 与 {owner}:{prior}")
            rules[low] = key
    require(SDK in modules["mhgu-sdk"]["files"], f"{SDK} 必须由 mhgu-sdk 登记")
    return cfg


def selected(modules):
    active = {k for k, m in modules.items() if m["status"] == RELEASE}
    require("mhgu-sdk" in active, "标准 SDK 必须为发布状态")
    for key in sorted(active):
        item = modules[key]
        require(item["files"] and not EXCLUDED.search(key), f"{key} 无成品或属于 Z 位，不能发布")
        for dep in item["requires"]:
            require(dep in active, f"发布模块 {key} 依赖 {dep}，其状态为 {modules.get(dep, {}).get('status', '未登记')}")
        for rule in item["files"]:
            if not rule.endswith("/"):
                check_game(rule)
    return active


def owner_index(modules):
    rules = {rule: k for k, m in modules.items() for rule in m["files"]}

    def owner(name):
        check_game(name)
        rule = name
        while rule:
            if rule in rules:
                return rules[rule]
            rule = rule.rstrip("/").rpartition("/")[0]
            if rule:
                rule += "/"
        raise ValueError(f"文件未登记归属 {name}，请补齐清单或明确将原模块降为测试/开发")

    return owner


def names_in(z, *, component=False):
    seen = set()
    for info in z.infolist():
        name = info.filename.removesuffix("/")
        safe(name)
        require(info.orig_filename == info.filename and not stat.S_ISLNK(info.external_attr >> 16)
                and not info.flag_bits & 1, f"非法 ZIP 成员 {info.orig_filename}")
        require(name.casefold() not in seen, f"ZIP 内重名 {name}")
        seen.add(name.casefold())
        if info.is_dir() and component:
            continue
        require(not info.is_dir(), f"基线含多余目录 {name}")
        yield name


def check_sidecar(filename, expected):
    require(isinstance(expected, str) and re.fullmatch("[0-9a-f]{64}", expected), "基线必须指定完整 SHA-256")
    sidecar = filename.with_suffix(".zip.sha256").read_text("utf-8-sig").strip()
    require(filename.suffix == ".zip" and sidecar == f"{expected}  {filename.name}", "基线旁的 .zip.sha256 不符")


def pinned(file, expected):
    check_sidecar(Path(file.name), expected)
    require(hashlib.file_digest(file, "sha256").hexdigest() == expected, "基线 ZIP 的 SHA-256 不符")
    file.seek(0)


def license_bytes(z):
    """迁移旧包时逐字保留许可，后续直接沿用整包注释。"""
    data = z.read(LICENSE) if LICENSE in z.NameToInfo else z.comment
    require(0 < len(data) <= 65535, "基线许可为空或超出 ZIP 注释长度")
    return data


def manifest_digest(checks):
    """排序文件的成员注释只记录一个总摘要，绑定旁置清单的路径和文件哈希。"""
    lines = "".join(f"{sha}  {name}\n" for name, sha in sorted(checks.items()))
    return digest(lines.encode()).encode("ascii")


def baseline(z, temporary):
    """整包 SHA 已固定。读取中央目录和清单，无需逐项解压历史资源。"""
    names = set(names_in(z))
    docs = {n for n in names if not n.startswith(NX)}
    if SUMS in names:
        require(docs in ({SUMS, GUIDE, LICENSE}, {SUMS, GUIDE, LICENSE, ORDER}), "旧基线单目录结构不符")
        checks = {}
        for line in z.read(SUMS).decode("utf-8").splitlines():
            sha, sep, name = line.partition("  ")
            require(sep and re.fullmatch("[0-9a-f]{64}", sha) and name not in checks, f"校验表格式错误 {line}")
            checks[name] = sha
        require(checks.keys() == names - {SUMS}, "旧基线校验表与成员不符")
        license_hash = checks[LICENSE]
    else:
        require(docs == {ORDER}, "基线只允许 mods 和推荐加载顺序")
        path = Path(z.filename)
        report = json.loads(path.with_name(REPORT).read_bytes(), object_pairs_hook=unique)
        require(report["archive"] == path.name, "基线清单的 ZIP 名称不符")
        check_sidecar(path, report["sha256"])
        checks = {name: row["after"] for name, row in report["files"].items()}
        require(checks.keys() == names - {ORDER} and len(checks) == report["game_files"], "基线逐文件清单与成员不符")
        order = z.read(ORDER)
        checks[ORDER] = report["order_sha256"]
        require(digest(order) == checks[ORDER] and order.decode("utf-8-sig").splitlines() == report["load_order"],
                "基线排序校验值不符")
        require(all(re.fullmatch("[0-9a-f]{64}", sha) for sha in checks.values()) and
                z.getinfo(ORDER).comment == manifest_digest(checks), "基线逐文件校验值不符")
        license_hash = report["license_sha256"]
    require(digest(license_bytes(z)) == license_hash, "基线许可校验值不符")
    game = {n.removeprefix(NX): v for n, v in checks.items() if n.startswith(NX)}
    require(SDK in game, "基线缺少标准 SDK")
    if temporary:
        data = z.read(NX + SDK)
        require(digest(data) == game[SDK], "临时基线 SDK 校验值不符")
        validate(SDK, data)
    return game, license_hash


def validate(name, data):
    require(data, f"成品为空 {name}")
    if name.endswith((".json", ".nro")):
        lower = data.lower()
        for marker in (b"zenith", b"harudomerugu", b"em112", b"z-rank", b"z-trial",
                       b"mhgu::questranks", b"mhgu::questrewards", b"q11999"):
            require(marker not in lower, f"禁止 Z 位内容 {name} {marker!r}")
    if name.endswith(".nro"):
        require(data[16:20] == b"NRO0" and int.from_bytes(data[24:28], "little") == len(data),
                f"NRO 头或长度错误 {name}")
        if name == SDK:
            for marker in (b"WeaponDetailDrawV1", b"HunterElementsV1", b"HunterHitExtensionsV1",
                           b"HunterHitAttributesV1", b"HunterHitResolverV1", b"WeaponRegistryV9"):
                require(b"mhgu::" + marker in data, f"标准 SDK 缺少 {marker!r}")
            require(all(t not in data for t in (b"QXR1", b"QXS1", b"QRW1")), "禁止 Z 位 SDK")
        if name == "plugins/paired-weapons.nro":
            require(b"mhgu::WeaponDetailDrawV1" in data, "武器公共组件缺少 WDD1")
    elif name.endswith(".json"):
        json.loads(data)
    elif name.endswith(".arc"):
        tag, version, count, reserved = struct.unpack_from("<4sHHI", data)
        require((tag, version, reserved) == (b"ARC\0", 17, 0) and count, f"ARC 头错误 {name}")
        start = 12 + count * 80
        entries = set()
        for row in range(count):
            raw, kind, size, flags, pos = struct.unpack_from("<64s4I", data, 12 + row * 80)
            entry = raw.split(b"\0")[0].decode("ascii").replace("\\", "/")
            safe(entry)
            require((entry, kind) not in entries and not EXCLUDED.search(entry) and start <= pos <= len(data) - size
                    and len(zlib.decompress(data[pos:pos + size])) == flags & 0x1fffffff,
                    f"ARC 成员非法 {name} / {entry}")
            entries.add((entry, kind))
        return entries


def expansion_switch(current, changed, arcs, enabled):
    """扩充实际启停时，保留的控制器须同时切换两种共用成品。基础两把见 companion_models.py。"""
    mod, mrl, tex = 0x58A15856, 0x2749C8A8, 0x241F5DEB
    for weapon, tag, base in ((16, "magnet_spike", {4097: "wk400", 4098: "wk451"}),
                              (17, "tonfa", {4353: "wi010", 4354: "wk007"})):
        bank = f"arc/frontier/{tag}"
        arc = bank + ".arc"
        table = f"table/equipment/weapon/w{weapon}/{tag}.json"
        if arc not in current and table not in current:
            continue
        require(arc in arcs and NX + table in changed,
                f"切换 extended-weapons 须同时替换 {arc} 与 {table}，请提交对应控制器完整 ZIP")
        entries = arcs[arc]
        doc = json.loads(changed[NX + table])
        require(doc["weapon"] == weapon and doc["archive"].replace("\\", "/") == bank, f"装备表归档不符 {table}")
        original = {i: f"weapon/frontier/{tag}/{stem}" for i, stem in base.items()}
        rows = doc["equipments"]
        models = {r["id"]: r["model"].replace("\\", "/") for r in rows}
        require(len(rows) == len(models) and original.items() <= models.items(), f"基础武器缺失或重复 {table}")
        require((len(models) > len(original)) == enabled, f"装备表与扩充状态不符 {table}")
        used = {models[r["id"]] for r in rows if r.get("archive", doc["archive"]).replace("\\", "/") == bank}
        require(set(original.values()) <= used and (len(used) > len(base)) == enabled, f"武器模型引用不符 {table}")
        meshes = used | {s + "_off" for s in used if weapon == 17}
        required = {(s, kind) for s in meshes for kind in (mod, mrl)}
        required.update((s + tail, tex) for s in original.values() for tail in ("_BM000", "_spec"))
        require(required <= entries, f"共用归档缺少装备表对应的模型或材质 {arc}")
        if not enabled:
            for entry, kind in entries - required:
                require(not (entry.startswith("weapon/") and kind in (mod, mrl, tex))
                        and not entry.startswith("effect/frontier_ms/ecl4198"), f"仍有扩充资源 {arc} / {entry}")


def component(path, key, owner):
    """ZIP 提交完整组件，单 NRO 表示只更换指定插件并保留资源。"""
    if path.suffix == ".nro":
        name = "plugins/" + path.name
        require(owner(name) == key, f"{name} 不属于 {key}")
        return {name: path.read_bytes()}
    require(path.suffix == ".zip", f"需提供单组件 ZIP 或同名单件 NRO {path}")
    files = {}
    with ZipFile(path) as z:
        for name in names_in(z, component=True):
            require(not EXCLUDED.search(name), f"禁止 Z 位或非发行路径 {name}")
            match = re.fullmatch(r"(?:(?:mods/)?[^/]+/)?romfs/nativeNX/(.+)", name)
            if not match:
                require("/" not in name and name.endswith((".txt", ".md", ".sha256")),
                        f"组件有未识别文件 {name}")
                continue
            rel = match[1]
            require(rel not in files and owner(rel) == key, f"重复文件或归属不匹配 {key} / {rel}")
            files[rel] = z.read(name)
    require(files, f"{path} 没有可用组件")
    return files


def changes(old, modules, active, updates):
    owner = owner_index(modules)
    owners = {n: owner(n) for n in old}
    current = {n: sha for n, sha in old.items() if owners[n] in active}
    changed, inputs, arcs = {}, {}, {}
    expanded = "extended-weapons" in active
    switched = ("extended-weapons" in owners.values()) != expanded
    for option in updates:
        key, sep, filename = option.partition("=")
        require(sep and filename and key in active, f"--update 只能指定已登记的发布模块 {option}")
        require(key not in inputs, f"{key} 不能重复更新")
        path = Path(filename)
        files = component(path, key, owner)
        if path.suffix == ".zip":
            missing = sorted(n for n in current if owners[n] == key and n not in files)
            require(not missing, f"{key} 组件包遗漏旧文件 {missing[:3]}，应提交完整组件或单独 NRO")
        inputs[key] = path.name
        for name, data in files.items():
            sha = digest(data)
            if current.get(name) != sha:
                entries = validate(name, data)
                if entries is not None:
                    arcs[name] = entries
                changed[NX + name] = data
                current[name] = sha
                owners[name] = key
    paths = {n.casefold() for n in current}
    require(len(paths) == len(current), "合包后路径大小写冲突")
    for name in paths:
        parent = name.rpartition("/")[0]
        while parent:
            require(parent not in paths, f"文件与目录冲突 {parent} / {name}")
            parent = parent.rpartition("/")[0]
    for key in sorted(active):
        for rule in modules[key]["files"]:
            found = any(n.startswith(rule) for n in current) if rule.endswith("/") else rule in current
            require(found, f"发布模块 {key} 缺少 {rule}，请提供 --update {key}=成品")
    plugins = [sha for n, sha in current.items() if n.endswith(".nro")]
    require(len(set(plugins)) == len(plugins), "不同名称的 NRO 内容重复")
    if switched:
        expansion_switch(current, changed, arcs, expanded)
    return current, changed, owners, inputs


def write_archive(z, path, checks, fresh):
    """只为变更成员压缩数据。原位替换保留旧顺序，新成员按原包的路径顺序插入。"""
    records = sorted(z.infolist(), key=lambda i: i.header_offset)
    ends = [i.header_offset for i in records[1:]] + [z.start_dir]
    offsets = {i.filename: end for i, end in zip(records, ends)}
    pending = sorted(checks.keys() - offsets.keys(), reverse=True)
    order = []
    for name in z.namelist():
        while pending and pending[-1] < name:
            order.append(pending.pop())
        if name in checks:
            order.append(name)
    order.extend(reversed(pending))
    license_data = license_bytes(z)
    manifest = manifest_digest(checks)
    with ZipFile(path, "x") as output:
        output.comment = license_data
        for name in order:
            if name in fresh:
                info = ZipInfo(name)
                info.create_system, info.external_attr = 0, 32
                if name == ORDER:
                    info.comment = manifest
                output.writestr(info, fresh[name], compress_type=ZIP_DEFLATED, compresslevel=6)
                continue
            # zipfile 没有原样导入压缩流的接口。保留旧记录及描述符，按新位置登记 ZipInfo。
            old = z.getinfo(name)
            size = offsets[name] - old.header_offset
            require(size >= 30 + old.compress_size, f"基线 ZIP 偏移错误 {old.filename}")
            info = copy(old)
            info.header_offset = output.fp.tell()
            z.fp.seek(old.header_offset)
            raw = z.fp.read(size)
            require(len(raw) == size, f"读取旧包失败 {old.filename}")
            output.fp.write(raw)
            output.filelist.append(info)
            output.NameToInfo[info.filename] = info
            output.start_dir = output.fp.tell()
    with ZipFile(path) as result:
        require(result.namelist() == order and set(order) == checks.keys(), "输出 ZIP 成员或顺序不符")
        require(result.comment == license_data and result.getinfo(ORDER).comment == manifest, "输出许可或清单摘要不符")
        for name, data in fresh.items():
            require(result.read(name) == data, f"输出变更文件不符 {name}")
        for name in checks.keys() - fresh.keys():
            old, new = z.getinfo(name), result.getinfo(name)
            require((old.CRC, old.file_size, old.compress_size) == (new.CRC, new.file_size, new.compress_size),
                    f"原样复用失败 {name}")


def emit(z, directory, report, changeset, license_hash, order):
    historic = Path(z.filename).parent
    require(directory.is_relative_to(ROOT) and not (
            historic.is_relative_to(ROOT / "dist") and directory.is_relative_to(historic)),
            f"需在独立仓库另选新目录 {directory}")
    require(not directory.exists(), f"拒绝覆盖已有目录 {directory}")
    directory.parent.mkdir(parents=True, exist_ok=True)
    checks = {n: row["after"] for n, row in report["files"].items()}
    checks[ORDER] = digest(order)
    with TemporaryDirectory(dir=directory.parent) as tmp:
        stage = Path(tmp) / "candidate"
        stage.mkdir()
        path = stage / OUTPUT
        write_archive(z, path, checks, {**changeset, ORDER: order})
        with path.open("rb") as f:
            sha = hashlib.file_digest(f, "sha256").hexdigest()
        report.update(archive=OUTPUT, sha256=sha, load_order=order.decode("utf-8-sig").splitlines(),
                      order_sha256=checks[ORDER], license_sha256=license_hash)
        (stage / ORDER).write_bytes(order)
        (stage / (OUTPUT + ".sha256")).write_bytes(f"{sha}  {OUTPUT}\n".encode())
        (stage / REPORT).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", "utf-8")
        stage.rename(directory)
    base = {"archive": (directory / OUTPUT).relative_to(ROOT).as_posix(), "sha256": sha}
    print("候选包已生成。验收通过后再登记基线", json.dumps({"base": base}, ensure_ascii=False))


def package(args):
    cfg = catalog(args.catalog)
    modules = cfg["modules"]
    print("登记状态", dict(Counter(m["status"] for m in modules.values())))
    if args.list:
        for key, m in modules.items():
            print(m["status"], key, m["label"])
        return
    active = selected(modules)
    require((args.base is None) == (args.sha256 is None), "--base 和 --sha256 必须同时指定")
    path = args.base if args.base is not None else ROOT / cfg["base"]["archive"]
    expected = args.sha256 if args.base is not None else cfg["base"]["sha256"]
    with path.resolve().open("rb") as stream:
        pinned(stream, expected)
        with ZipFile(stream) as z:
            old, license_hash = baseline(z, temporary=args.base is not None)
            current, fresh, owners, inputs = changes(old, modules, active, args.update)
            removed = old.keys() - current.keys()
            added = current.keys() - old.keys()
            touched = {n.removeprefix(NX) for n in fresh} | removed
            counts = dict(game_files=len(current), plugins=sum(n.endswith(".nro") for n in current),
                          added=len(added), changed=len(fresh) - len(added), removed=len(removed),
                          unchanged=len(current) - len(fresh))
            print("发布包", counts)
            order = order_bytes([NX.split("/")[1]])
            current_layout = SUMS not in z.NameToInfo and z.read(ORDER) == order and reference_matches(path, order)
            if not touched and current_layout:
                print("登记内容无变化，复用基线", path, expected)
                return
            require(not args.check, "发布内容、单目录布局或推荐加载顺序待更新")
            if not current_layout:
                print("本次将更新单目录布局和推荐加载顺序")
            updated = {owners[n] for n in touched}
            affected = updated.copy()
            while True:
                dependents = {k for k in active if affected.intersection(modules[k]["requires"])}
                if dependents <= affected:
                    break
                affected.update(dependents)
            print("变动模块", sorted(updated), "受影响的依赖方", sorted(affected - updated))
            if removed:
                print("旧整合包升级前须完整移走旧目录，避免残留", len(removed), "项")
            if args.plan:
                return
            files = {NX + n: dict(before=old.get(n), after=sha, module=owners[n],
                                  source=inputs[owners[n]] if NX + n in fresh else path.name)
                     for n, sha in sorted(current.items())}
            report = dict(base_sha256=expected, inputs=inputs, modules=sorted(active),
                          affected=sorted(affected), removed_files={NX + n: owners[n] for n in sorted(removed)},
                          files=files, **counts)
            directory = args.out or ROOT / "dist/候选" / datetime.now().strftime("Adam-直装-%Y%m%d-%H%M%S")
            emit(z, directory.resolve(), report, fresh, license_hash, order)


def main(epilog=None):
    parser = argparse.ArgumentParser(description=__doc__, epilog=epilog)
    parser.add_argument("--catalog", type=Path, default=CATALOG, help="模块状态、归属与基线登记表")
    parser.add_argument("--base", type=Path, help="临时指定已验收的单目录 ZIP，配套 .zip.sha256")
    parser.add_argument("--sha256", help="与 --base 成对指定的基线 SHA-256")
    parser.add_argument("--update", action="append", default=[], metavar="ID=FILE", help="完整组件 ZIP 或单个同名 NRO，可多次指定")
    parser.add_argument("--out", type=Path, help="新目录，默认 dist/候选/Adam-直装-时间，未变化时不创建")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--list", action="store_true", help="只列登记状态，不读取成品")
    mode.add_argument("--plan", action="store_true", help="预览变化，不生成文件")
    mode.add_argument("--check", action="store_true", help="只核对已登记的单目录版和排序参考文件")
    start = perf_counter()
    try:
        package(parser.parse_args())
    except (ValueError, OSError, KeyError, TypeError, AttributeError, BadZipFile, struct.error, zlib.error) as error:
        parser.error(str(error))
    print(f"耗时 {perf_counter() - start:.3f} 秒")


if __name__ == "__main__":
    main()
