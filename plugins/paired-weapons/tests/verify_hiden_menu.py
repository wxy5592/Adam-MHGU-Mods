"""GU ARM replay of HID1/FSK1 in the weapon menu. No real save writes."""
import argparse
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_menu import (
    A, B, BASE, DOWN, LEFT, LOBBY, MANAGER, PATH, PLUGIN, QUEST, RIGHT, SAVE, SITES,
    adam, api_for, boot, browse, components, skills, window,
)

FSK = "savedata:/05-forntier-skills-0.bin"
GROUPS = (3, 4, 5, 6, 9, 10, 11, 12)
ROWS = [
    ("大剑", 0, "大剑技", "剑王"),
    ("太刀", 7, "太刀技", "刀神"),
    ("片手剑", 1, "片手剑技", "剑圣"),
    ("双刀", 11, "双剑技", "双龙"),
    ("大锤", 2, "锤技", "钝器兽"),
    ("狩猎笛", 12, "狩猎笛技", "奏帝"),
    ("长枪", 3, "枪技", "天枪"),
    ("铳枪", 9, "铳枪技", "炮皇"),
    ("斩斧 F", 8, "剑斧技", "斩将"),
    ("盾斧", 14, None, None),
    ("操虫棍", 13, None, None),
    ("轻弩", 6, "轻弩技", "铳杰"),
    ("重弩", 4, "重弩技", "铳仙"),
    ("弓", 10, "弓技", "弓鬼"),
    ("磁斩锤", 16, "磁斩锤技", "磁星"),
    ("穿龙棍", 17, "穿龙棍技", "穿凰"),
    ("爆速斧", 18, None, None),
]


def start(args, reverse, flavor, files=None, full=True, initialize=None):
    g = boot(skills.ELF, None, order=())
    g.put(SAVE, MANAGER)
    g.files.update(files or {})
    g.inline_hooks |= SITES | skills.SITES | {0x2AD288}
    g.grid_hooks |= g.inline_hooks | {0x16C0C0, 0x17885C}
    clients = [(args.skills, skills.BASE), (args.plugin, BASE)]
    if full:
        clients.insert(0, (skills.REGISTRATION, 0x9D00000))
    if flavor:
        for i, name in enumerate(components.NAMES):
            clients.append((components.ROOT.parent / name / (name.replace("-", "_") + ".nro"),
                            0xA000000 + i * 0x100000))
    order = [(args.sdk, 0x9000000), (adam.PLUGIN, adam.BASE)]
    order.extend(reversed(clients) if reverse else clients)
    updates = []
    for path, base in order:
        exports = g.load(path, base, {"mhgu_sdk_runtime_wait_for_host": lambda *_: 0})
        for name in ("forge_onLoad", "forge_onInit"):
            if name in exports:
                g.run(exports[name], MANAGER)
        if "forge_onUpdate" in exports:
            updates.append(exports["forge_onUpdate"])
    if initialize:
        initialize(g)
    for update in updates:
        g.run(update, MANAGER)
    if not flavor:
        expected = {0x281F00} if full else set()
        assert SITES.intersection(g.hooks) - (skills.SITES - {skills.TRAVEL}) == expected
    g.labels = (["边境技能", "队友技能特效开关"] if full else []) + ["武器风味强化"]
    if full:
        read = g.get(api_for(g, b"adam::HidenV1", b"HID1"))
        g.hiden = lambda w: g.run(read, w)
    return g


def count(g, panel):
    return g.run(g.get(g.get(panel) + 96), panel)


def verify(args, reverse, flavor):
    g = start(args, reverse, flavor)
    initial = dict(g.files)
    rows = [entry for entry in ROWS if flavor or entry[2]]
    with window(g, 0, QUEST if reverse else LOBBY) as (press, _, panel, text):
        browse(g, press, panel, text, g.labels[-1])
        assert count(g, panel) == len(rows)
        for i, (name, w, system, top) in enumerate(rows):
            page, line = divmod(i, 8)
            if line:
                press(DOWN)
            elif page:
                press(RIGHT)
                for _ in range(g.cpu.mem_read(panel + 89, 1)[0]):
                    press(0x10)  # up
            assert text[GROUPS[line], 1] == name, (name, text)
            press(A)
            assert text[13, 3] == name
            last = count(g, panel) - 1
            labels = [text[j, 1] for j in GROUPS[:last + 1]]
            if not system:
                assert "秘传" not in labels and g.hiden(w) == 0xFFFFFFFF
                press(B)
                continue
            assert labels[-1] == "秘传" and labels.count("秘传") == 1
            if flavor:
                assert labels[-2] in ("通用纹章", "专用纹章")
            else:
                assert last == 0
            for _ in range(last):
                press(DOWN)
            value = GROUPS[last], 2
            assert text[value] == "关" and g.hiden(w) == 0
            press(A)
            assert text[13, 3] == name and count(g, panel) == last + 1
            press(LEFT)
            assert text[value] == "未熟" and g.hiden(w) == 0
            press(B)
            assert text[value] == "关" and g.hiden(w) == 0
            press(A)
            press(RIGHT)
            assert text[value] == top and g.hiden(w) == 0
            if i == 0:
                assert initial == g.files
                g.fs_failures["write"] = 0x302
                press(A)
                assert "未保存" in text["help"] and g.hiden(w) == 0
            press(A)
            assert text[value] == top and g.hiden(w) == 4
            for rank, title in [(3, "皆传"), (2, "达人"), (1, "未熟"), (0, "关"), (4, top)]:
                press(A)
                press(RIGHT)
                press(A)
                assert g.hiden(w) == rank, (w, rank, text)
                assert text[value] == title
                assert text[13, 3] == name and g.cpu.mem_read(panel + 89, 1)[0] == last
            press(B)
            assert g.half(panel + 92) == page and g.cpu.mem_read(panel + 89, 1)[0] == line
        press(B)
        assert text[13, 3] == "Adam模组设置"
        assert press(B) == 2
    assert g.files[FSK][:4] == b"FSK1" and PATH not in g.files
    assert initial == {p: data for p, data in g.files.items() if p != FSK}
    cold = start(args, not reverse, flavor, dict(g.files))
    for slot in (0, 1, 2):
        with window(cold, slot, LOBBY) as (press, _, panel, text):
            browse(cold, press, panel, text, cold.labels[-1])
            assert all(cold.hiden(w) == (4 if slot == 0 else 0) for _, w, system, _ in rows if system)
            press(A)
            for _ in range(count(cold, panel) - 1):
                press(DOWN)
            assert text[GROUPS[count(cold, panel) - 1], 2] == ("剑王" if slot == 0 else "关")
            press(A)
            press(LEFT)
            if slot == 1:
                cold.put(cold.get(SAVE) + 64, 0)
                assert press(A) == 2
            # Remaining slots force close without accepting the preview.
    assert cold.files == g.files
    print(f"14 HID1 families, FSK1 and navigation, reverse={reverse}, WFL1={flavor} passed", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("sdk", type=Path)
    parser.add_argument("--plugin", type=Path, default=PLUGIN)
    parser.add_argument("--skills", type=Path, default=skills.PLUGIN)
    parser.add_argument("--adam-sdk", type=Path, default=adam.PLUGIN)
    args = parser.parse_args()
    adam.PLUGIN = args.adam_sdk
    for reverse in (False, True):
        for flavor in (False, True):
            g = start(args, reverse, flavor, full=False)
            if flavor:
                with window(g, 0, LOBBY) as (press, _, panel, text):
                    browse(g, press, panel, text, g.labels[-1])
                    press(A)
                    assert "秘传" not in [text[j, 1] for j in GROUPS[:count(g, panel)]]
            else:
                assert g.get(LOBBY[0] + 104) == 0x790414
            verify(args, reverse, flavor)


if __name__ == "__main__":
    main()
