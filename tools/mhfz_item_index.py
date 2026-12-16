"""Read MHF-Z PC items. Optional local translations are search hints only."""
import argparse
from collections import defaultdict
import csv
import ctypes
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mhfz_dat import load_dat, ROOT

HOME = ROOT.parent
DAT = HOME / "MHF/dat/mhfdat.bin"
IDA = HOME / "mhfz反编译文件/decompiled.c"
COUNT = 16701
STRIDE = 36
ALIASES = {
    7: "回复药 恢复药", 8: "回复药G 恢复药G 大回复药",
    10: "营养剂G", 14: "强走药G", 16: "鬼人药G", 19: "硬化药G",
    28: "古代秘药 远古秘药", 33: "生命之粉", 34: "生命粉尘 生命之粉尘",
    1313: "飞龙种之翼", 1546: "根性札 毅力符", 1547: "剧药绿 剧毒绿",
    1548: "剧药黄 剧毒黄", 4360: "根性札G 毅力符G", 4392: "补给用根性札 支给用根性札",
    4750: "高级高速磨刀石 高级高速砥石",
}
U32 = struct.Struct("<I")


def word(b, offset):
    return U32.unpack_from(b, offset)[0]


def text_at(b, offset):
    if not 0 <= offset < len(b):
        raise ValueError(f"invalid string pointer {offset:#x}")
    return b[offset:b.index(0, offset)].decode("cp932")


def chinese(path, dat):
    """Read the optional local tool's parallel translation, never run its executable."""
    if not path:
        return None
    ja, zh, ptr = ((path / lang / "mhfdat.bin").read_bytes() for lang in ("ja", "zh", "ptr"))
    if (dat[0xbe0:0xbe0+len(ja)] != ja or len(ja) != 3325472
        or sha256(zh).hexdigest() != "54db496a943824e6602e40782c615f81562b09aa601506808e4ca4b354742241"
        or sha256(ptr).hexdigest() != "e100fe2d1a74af2a6badd574edfc3ba084f5133f7ead4162255e68ee690178f6"):
        raise ValueError("中文表版本不匹配")
    names = [text_at(zh, word(ptr, 0x1daad0 + i*4)-1) for i in range(COUNT)]
    if [names[i] for i in (7, 1313, 1546)] != ["回復藥", "飛龍種的翅膀", "毅力符"]:
        raise ValueError("中文表定位错误")
    return names


def simplified(s):
    if sys.platform == "win32" and s:
        buf = ctypes.create_unicode_buffer(len(s)*2+1)
        if ctypes.windll.kernel32.LCMapStringEx("zh-CN", 0x02000000, s, -1, buf, len(buf), None, None, 0):
            return buf.value
    return s


def norm(s):
    s = unicodedata.normalize("NFKC", s).casefold().replace("グレート", "g")
    s = s.translate(str.maketrans("薬竜緑撃気剣黒発獣増効", "药龙绿击气剑黑发兽增效"))
    return "".join(c for c in s if c.isalnum())


def rows(dat, translations):
    base, names, helptext = word(dat, 0xfc), word(dat, 0x100), word(dat, 0x12c)+24*4
    if (base, names, helptext) != (0xbac5a0, 0xb9c0a0, 0xb8bba0):
        raise ValueError("unexpected MHF-Z item directories")
    if word(dat, 0xa70) - (base + COUNT * STRIDE) != 12:
        raise ValueError("unexpected parameter boundary")
    for table in (names, helptext):
        if dat[table+4*COUNT:table+4*COUNT+12] != bytes(12):
            raise ValueError("unexpected text boundary")
    for i in range(COUNT):
        at = base + STRIDE * i
        name_at, desc_at = word(dat, names + 4*i), word(dat, helptext + 4*i)
        if not name_at or not desc_at:
            raise ValueError(f"empty pointer F{i}")
        name, desc = text_at(dat, name_at), text_at(dat, desc_at)
        t = translations[i] if translations else ""
        raw = dat[at:at+STRIDE]
        status = ("空槽" if not i else "占位候选" if re.search(
            r"ダミー|dummy|使用予定|^Z\d+P_|^未使用", name, re.I) or "使用予定枠" in desc else "")
        yield dict(fz=i, gu=i+20000 if i else "", jp=name, zh_hint=simplified(t),
                   cht_hint=t, alias=ALIASES.get(i, ""), status=status,
                   offset=hex(at), name_offset=hex(name_at), desc_offset=hex(desc_at),
                   rarity_raw=raw[2], carry_raw=raw[3], icon_raw=raw[5], color_raw=raw[6],
                   buy_raw=word(raw, 12), sell_raw=word(raw, 16), raw=raw.hex(), desc=desc)


def callers(path):
    # Only direct literal a2 arguments, never arbitrary integers elsewhere.
    refs = defaultdict(set)
    owner = None
    pattern = rb"func-address: 0x([a-fA-F0-9]+)|sub_(818412EE|81841CCA)\([^,\n;]*,\s*a2:\s*(0x[0-9A-Fa-f]+|\d+)u?\s*[,)]"
    for m in re.finditer(pattern, path.read_bytes()):
        if m[1]:
            owner = m[1].decode().upper()
        elif owner:
            refs[int(m[3], 0)].add((m[2].decode(), owner))
    for item, function in ((1546, "81742C8C"), (4360, "81742EF4")):
        if not all((target, function) in refs[item] for target in ("818412EE", "81841CCA")):
            raise ValueError("IDA export does not match the expected item callers")
    return refs


def providers(mods):
    found = defaultdict(list)
    paths = list((ROOT / "plugins").glob("*/materials.json"))
    paths += list((ROOT / "plugins/extra-items/src/items").glob("*/item.json"))
    paths += list(mods.glob("*/romfs/nativeNX/table/item/**/*.json"))
    for p in paths:
        doc = json.loads(p.read_text("utf-8-sig"))
        for row in doc if isinstance(doc, list) else doc["items"]:
            found[row["id"]].append(str(p.relative_to(HOME) if p.is_relative_to(HOME) else p))
    return found


def search(items, query):
    q = unicodedata.normalize("NFKC", query).strip()
    m = re.fullmatch(r"(GU|F)?(0x[0-9a-f]+|\d+)", q, re.I)
    if m:
        number = int(m[2], 16 if m[2].lower().startswith("0x") else 10)
        key = "gu" if (m[1] or "").upper() == "GU" else "fz"
        return [(0, r) for r in items if r[key] == number]
    keys = {norm(q), norm(simplified(q))} - {""}
    if not keys:
        return []
    hits = []
    for r in items:
        words = [norm(s) for s in [r["jp"], r["zh_hint"], r["cht_hint"], *r["alias"].split()]]
        if any(key in name for name in words for key in keys):
            hits.append((0 if keys.intersection(words) else 1, r))
    return sorted(hits, key=lambda x: (x[0], x[1]["fz"]))


def check(items):
    if len(items) != COUNT or len({r["jp"] for r in items}) != 16501:
        raise ValueError("unexpected MHF-Z table count")
    for i, name in [(7, "回復薬"), (1313, "飛竜種の翼"), (1546, "根性札"),
                    (4360, "根性札グレート"), (16700, "ダミー１６７００")]:
        if items[i]["jp"] != name:
            raise ValueError(f"wrong item F{i}")
    r = items[7]
    if (r["carry_raw"], r["buy_raw"], r["sell_raw"], r["desc"]) != (10, 66, 7, "体力を少量回復する薬。"):
        raise ValueError("item parameter or description offset mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", nargs="?", help="中文、日文、F1546、1546、0x60A 或 GU21546")
    parser.add_argument("--dat", type=Path, default=DAT)
    parser.add_argument("--translation", type=Path, help="含 ja/zh/ptr 的本地目录")
    parser.add_argument("--mods", type=Path, default=HOME/"MHGURecomp/mods")
    parser.add_argument("--refs", type=Path, nargs="?", const=IDA, help="检查持有和增减的常量调用者")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--export", action="store_true", help="生成本机 .build/mhfz-items.tsv")
    parser.add_argument("--limit", type=int, default=15)
    args = parser.parse_args()
    if not (args.query or args.check or args.export or args.refs) or args.limit <= 0:
        parser.error("需要检索词或 --check / --export，--limit 必须为正")
    dat = load_dat(args.dat)
    path = args.translation or next(args.dat.parent.parent.glob("MHF External tool 5.39d-0822"), None)
    try:
        cn = chinese(path, dat)
    except (ValueError, OSError) as exc:
        if args.translation:
            raise
        print(f"跳过未核验的中文表 {exc}", file=sys.stderr)
        cn = None
    items = list(rows(dat, cn))
    check(items)
    refs = callers(args.refs) if args.refs else {}
    if args.check or args.refs:
        print(f"核对通过，共 {len(items)} 槽，{len(set(r['jp'] for r in items))} 个不同原名，"
              f"中文辅助表{'已核对' if cn else '未使用'}")
        if args.refs:
            print(f"IDA 直接常量参数涉及 {len(refs)} 个编号，动态传参及其他入口需另查")
    if args.export:
        dest = HOME / ".build/mhfz-items.tsv"
        dest.parent.mkdir(exist_ok=True)
        with dest.open("w", encoding="utf-8-sig", newline="") as out:
            writer = csv.DictWriter(out, fieldnames=list(items[0]), delimiter="\t")
            writer.writeheader()
            for row in items:
                writer.writerow(dict(row, desc=row["desc"].replace("\n", "\\n")))
        print(dest)
    if args.query:
        matches = search(items, args.query)
        if not matches:
            parser.error("没有匹配项，请改用原名、短词或 F 编号")
        manifests = providers(args.mods)
        print(f"{len(matches)} 条候选，精确 {sum(rank==0 for rank,_ in matches)} 条，最多显示 {args.limit} 条")
        for rank, r in matches[:args.limit]:
            i = r["fz"]
            print(f"{'精确' if not rank else '相关'} F{i} (0x{i:X}) → {('GU'+str(r['gu'])) if i else '无'} "
                  f"{r['jp']}  {r['zh_hint']}  {r['status']}")
            print(f"  {r['offset']}  携带原值 {r['carry_raw']}  稀有度原值 {r['rarity_raw']}  "
                  f"买/卖 {r['buy_raw']}/{r['sell_raw']}  图标/色 {r['icon_raw']}/{r['color_raw']}")
            print(f"  名称 {r['name_offset']}  说明 {r['desc_offset']}  {r['desc'].replace(chr(10), ' ')}")
            print("  行", r["raw"])
            for file in manifests.get(r["gu"], []):
                print("  同号清单，核查是否已注册", file)
            for callee, owner in sorted(refs.get(i, ())):
                print(f"  调用 0x{owner} → 0x{callee}")


if __name__ == "__main__":
    main()
