"""从登记的分目录整包或带内部校验表的旧联调武器包生成离线派生表。"""
import argparse
from hashlib import file_digest
import json
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import adam_legacy_levels as legacy
import package_adam_linked as linked
import manifest as compound  # package_adam_linked loads frontier-elements/manifest.py

TITLES = {16: "磁斩锤", 17: "穿龙棍", 0: "大剑", 1: "片手剑", 11: "双刀", 8: "斩斧"}
PAGES = {"新增武器": None, "穿龙棍": 17, "磁斩锤": 16}
TEMPLATE = HERE / "adam_weapon_tree.html.in"
ARCHIVE = "新增武器派生表.zip"
SPLIT_RELEASE = HERE / "adam_split_release.json"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_archive(path):
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
        stream.seek(0)
        with ZipFile(stream) as z:
            names = z.namelist()
            require(len(set(names)) == len(names), "Duplicate ZIP entries")
            # Only legacy weapon-only packages carry their own checksum list.
            legacy_zip = ("文件校验.sha256" in names and "推荐加载顺序.txt" not in names
                          and all(k.startswith(linked.PREFIX) for k in names if k.startswith("mods/")))
            if legacy_zip:
                raw = {k: z.read(k) for k in names if k != "文件校验.sha256"}
                require(z.read("文件校验.sha256") == linked.adam.checksum_list(raw),
                        "Release checksum mismatch")
            else:
                release = json.loads(SPLIT_RELEASE.read_text(encoding="utf-8-sig"))
                require(digest == release["sha256"], "分目录整包 SHA-256 与登记值不符")
                # Only the catalogue data and the compound provider are needed.
                raw = {k: z.read(k) for k in names
                       if k.startswith(linked.PREFIX + "table/equipment/")
                       or k == linked.PREFIX + linked.ELEMENT_PLUGIN}
    files = {k[len(linked.PREFIX):]: v for k, v in raw.items() if k.startswith(linked.PREFIX)}
    return files, digest


def validate(files):
    require({k for k in files if k.startswith("table/equipment/weapon/")} == linked.TABLES,
            "Expected the eight linked weapon tables")
    require({k for k in files if k.startswith("table/equipment/patches/")} ==
            {linked.DUAL, legacy.PATCH, compound.PATCH, linked.names.PATCH, linked.relics.PATCH},
            "Check the equipment patch set")
    require(files[linked.names.PATCH] == linked.names.build_patch(files), "Wrong linked names")
    require(files[linked.relics.PATCH] == linked.relics.build_patch(), "Wrong high-ID compatibility")
    require(files[legacy.PATCH] == legacy.build_patch(files), "Wrong legacy aliases")
    require(files[compound.PATCH] == compound.build_patch(files), "Wrong compound bindings")
    require(b"adam:compound" in files[linked.ELEMENT_PLUGIN], "Missing compound provider")
    linked.verify_dual(files)
    return files


def load(path):
    files, _ = read_archive(path)
    return validate(files)


def catalogue(files):
    records = {}
    for key in sorted(linked.TABLES):
        table = json.loads(files[key])
        for row in table["equipments"]:
            k = table["weapon"], row["id"]
            require(k not in records, f"Duplicate weapon {k}")
            records[k] = row

    def fields(key):
        return {(p["weapon"], p["id"]): p["set"] for p in json.loads(files[key])["patches"]}

    aliases, dual = fields(legacy.PATCH), fields(linked.DUAL)
    names = fields(linked.names.PATCH)
    sub = {(spec["weapon"], spec["id"]): list(compound.levels(spec, row))
           for spec, row in compound.select(files)}
    nodes = {}
    for k, w in records.items():
        kind, wid = k
        name = w["name"] if isinstance(w["name"], str) else w["name"]["default"]
        old = aliases.get(k, {})
        templates = [q if isinstance(q, str) else q["template"] for q in w.get("effects", [])]
        require("adam:stygian_alternate" not in templates, f"Obsolete alternating effect {k}")
        direct = "adam:eclipse_simultaneous" in templates
        require(direct == (k == (16, 4198)), f"Unexpected direct binding {k}")
        levels = []
        for n, row in enumerate(w["levels"]):
            panel = {compound.NAMES[w["element" + s]]: row["element_value" + s]
                     for s in ("", "2") if w.get("element" + s)}
            data = sub[k][n] if k in sub else {}
            levels.append(dict(attack=row["attack"], affinity=row.get("affinity", 0), slots=row["slots"],
                               defense=row.get("defense", 0), upgrade=bool(row.get("upgrade_recipe")),
                               reachable=False, panel=panel, compound=data.get("compound", ""),
                               base=data.get("base", 0),
                               parts={compound.NAMES[i]: v for i, v in data.get("parts", [])}))
        nodes[k] = dict(weapon=kind, id=wid, name=names.get(k, {}).get("name", name),
                        previous=name if k in names else "", rarity=w["rarity"],
                        forge=bool(w.get("forge_recipe")), shop=bool(w.get("shop")),
                        parents=[], children=[], dual=direct or bool(dual.get(k, {}).get("dual_attributes")),
                        legacy=old.get("legacy_levels", []), final_price=old.get("final_upgrade_price"),
                        levels=levels)

    def connect(a, b, edge):
        for step in [edge, *edge.get("steps", [])]:
            src, dst = step["level"], step.get("target_level", 1)
            require(1 <= src <= len(nodes[a]["levels"]) and 1 <= dst <= len(nodes[b]["levels"]),
                    f"Out-of-range branch {a} -> {b}")
            if [b[1], src, dst] not in nodes[a]["children"]:
                nodes[a]["children"].append([b[1], src, dst])
                nodes[b]["parents"].append([a[1], src, dst])

    for k, w in records.items():
        incoming = w.get("derived_from", [])
        for edge in incoming if isinstance(incoming, list) else [incoming]:
            connect((k[0], edge["from"]), k, edge)
        for edge in w.get("derivations", []):
            connect(k, (k[0], edge["target"]), edge)

    todo = [(k, 1) for k, v in nodes.items() if v["forge"] or v["shop"]]
    while todo:
        k, n = todo.pop()
        lv = nodes[k]["levels"][n - 1]
        if lv["reachable"]:
            continue
        lv["reachable"] = True
        if lv["upgrade"]:
            todo.append((k, n + 1))
        todo.extend(((k[0], wid), end) for wid, start, end in nodes[k]["children"] if start == n)

    levels = [lv for v in nodes.values() for lv in v["levels"]]
    require((len(nodes), len(levels), sum(lv["reachable"] for lv in levels),
             sum(lv["upgrade"] for lv in levels), sum(len(v["children"]) for v in nodes.values()),
             len(sub), sum(map(len, sub.values())), len(aliases), len(dual))
            == (132, 480, 432, 300, 127, 21, 57, 20, 18), "Unexpected linked catalogue")
    require([lv["panel"] for lv in nodes[16, 4198]["levels"]] ==
            [{"龙": d, "毒": p} for d,p in ((20,12), (23,15), (25,16), (27,18))],
            "Wrong Eclipse channels")
    require([(lv["compound"], lv["base"], lv["parts"]) for lv in nodes[16, 4194]["levels"]]
            == [("雷极", base, {"雷": n, "龙": n}) for base, n in ((24,19), (27,21), (29,23))],
            "Wrong wolf components")
    for k, v in nodes.items():
        require(any(lv["reachable"] for lv in v["levels"]), f"Unreachable weapon {k}")
        for child, start, _ in v["children"]:
            require(v["levels"][start - 1]["reachable"], f"Unusable branch {k} -> {child}")
        v["children"].sort(key=lambda x: (x[1], x[0]))
    return sorted(nodes.values(), key=lambda v: (list(TITLES).index(v["weapon"]), v["id"]))


def page(name, kind, nodes, digest):
    chosen = [v for v in nodes if kind is None or v["weapon"] == kind]
    counts = {k: sum(v["weapon"] == k for v in chosen) for k in TITLES}
    options = "".join(f'<option value="{k}">{t} · {counts[k]}</option>'
                      for k, t in TITLES.items() if counts[k])
    data = json.dumps(chosen, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    values = dict(title=name + "派生表", options=options, digest=digest, short=digest[:12],
                  count=len(chosen), levels=sum(len(v["levels"]) for v in chosen),
                  edges=sum(len(v["children"]) for v in chosen),
                  featured=sum(bool(v["legacy"] if kind == 16 else v["levels"][0]["compound"])
                               for v in chosen),
                  feature="款二名" if kind == 16 else "款复合",
                  types=json.dumps(TITLES, ensure_ascii=False), data=data,
                  kind=kind if kind is not None else "", default="w17-4472" if kind == 17 else "w16-4194")
    text = TEMPLATE.read_text(encoding="utf-8")
    for token, value in values.items():
        text = text.replace("@@" + token + "@@", str(value))
    require("@@" not in text, "Unexpanded HTML template")
    return text.encode()


def build(package, output, check=False):
    files, digest = read_archive(package)
    nodes = catalogue(validate(files))
    pages = {name + "派生表.html": page(name, kind, nodes, digest) for name, kind in PAGES.items()}
    archive = output / ARCHIVE
    checksum = archive.with_suffix(".zip.sha256")
    contents = {**pages, "文件校验.sha256": linked.adam.checksum_list(pages)}
    if not check:
        output.mkdir(parents=True, exist_ok=True)
        require(not any(output.iterdir()), "Use an empty output directory")
        for name, body in pages.items():
            (output / name).write_bytes(body)
        with ZipFile(archive, "x") as z:
            for name, body in contents.items():
                z.writestr(ZipInfo(name), body, compress_type=ZIP_DEFLATED)
        checksum.write_bytes(linked.adam.checksum_list({ARCHIVE: archive.read_bytes()}))
    for name, body in pages.items():
        require((output / name).read_bytes() == body, f"Stale guide {name}")
    with ZipFile(archive) as z:
        require(z.namelist() == list(contents) and all(z.read(n) == b for n, b in contents.items()),
                "Unexpected archived guide")
    require(checksum.read_bytes() == linked.adam.checksum_list({ARCHIVE: archive.read_bytes()}),
            "Archive SHA-256 mismatch")
    print("132 weapons, 480 levels, 432 reachable, 127 branches, 57 compound levels")
    print(digest, package.name)
    print(checksum.read_text(encoding="utf-8").strip())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="分目录整包按 adam_split_release.json 校验，旧联调武器包按内附校验表核对")
    parser.add_argument("output", type=Path, help="写入派生表的独立空目录")
    parser.add_argument("--check", action="store_true", help="只核对已生成的页面和压缩包")
    args = parser.parse_args()
    build(args.package, args.output, args.check)
