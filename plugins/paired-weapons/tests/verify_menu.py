"""GU 1.4 Adam menu, character persistence, skills and Purple interoperability.
Only the save files and backend widgets are simulated. No user writes.
"""
import argparse
from contextlib import contextmanager
from pathlib import Path
import sys



ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "forntier-skills/tests"))
import verify_skills as skills
sys.path.append(str(ROOT / "tests"))
import components
from components import adam
from verify_style import MANAGER, api_for, boot
from menu import LOBBY, QUEST, PAD, SAVE, GAME, A, B, LEFT, RIGHT, DOWN

BASE = 0x9400000
PLUGIN = ROOT / "dist/Adam-1-武器公共组件/romfs/nativeNX/plugins/paired-weapons.nro"
PATH = "savedata:/07-forntier-weapons-0.bin"
SITES = {0x5B91E8, 0x1781E4, 0x71808C, 0x2AD290, 0x16C0C8, 0x178864,
         0x178038, 0x1748B0, 0x29B8D4, 0x27A864, 0x57F558, 0x307F20, 0x2B76D4, 0x281F00, 0x2E0874, 0x38AAF8, 0x177508, 0x6343C0, 0x47B5A0, 0x119AA68, 0x2B8F98, 0x3015F0, 0x169704, 0x200510, 0x1FFFFC, 0x470E70, 0x178684, 0x4A30DC, 0x4A3164}
VT = (176, 156, 104, 140)


def active_sites(g):
    physical = components.physical_sites(g)
    if physical == components.HXE1:
        assert not (components.LEGACY & set(g.hooks))
    return (SITES - components.LEGACY) | physical


def start(args, files=None, combo=False, reverse=False, purple=None):
    g = boot(skills.ELF, None, order=())
    g.put(SAVE, MANAGER)
    g.inline_hooks |= SITES | skills.SITES | {0x2AD288}
    g.grid_hooks |= g.inline_hooks | {0x16C0C0, 0x17885C}
    if files:
        g.files.update(files)
    if purple:
        import purple as purple_lib
        if not reverse:
            purple_lib.install(g, purple)
    components.prepare(g)
    order = [(args.sdk, 0x9000000)]
    if combo:
        skills.load_registration(g)
        order.append((args.skills, skills.BASE))
    order.append((args.plugin, BASE))
    for path, base in reversed(order) if reverse else order:
        before = set(g.hooks)
        ex = g.load(path, base, {"mhgu_sdk_runtime_wait_for_host": lambda *_: 0})
        for fn in ("forge_onLoad", "forge_onInit", "forge_onUpdate"):
            if fn in ex:
                g.run(ex[fn], MANAGER)
        if base == BASE:
            physical = components.LEGACY
            if b"mhgu::HunterHitExtensionsV1" in args.plugin.read_bytes():
                physical = components.physical_sites(g)
            expected = (SITES - components.LEGACY) | physical
            assert set(g.hooks) - before == expected - before
    if purple and reverse:
        purple_lib.install(g, purple)
    for table,_ in (LOBBY,QUEST):
        for offset in (72,148,104,120,132):
            actual=g.get(table+offset)
            assert adam.BASE <= actual < adam.BASE + adam.PLUGIN.stat().st_size, (hex(actual), g.logs)
    query = g.get(api_for(g, b"frontier::WeaponFlavorV1", b"WFL1"))
    g.current = lambda: tuple(g.run(query, i) for i in range(4))
    g.labels=["边境技能","队友技能特效开关"] if combo else []
    g.labels.append("武器风味强化")
    return g


@contextmanager
def window(g,slot,menu,selected="武器风味强化"):
    with adam.window(g,slot,menu) as (press,owner,panel,text):
        assert press(A)==1
        press()
        assert text[13,3]=="Adam模组设置",text
        for _ in range(g.labels.index(selected)):
            press(DOWN)
        yield press,owner,panel,text

def browse(g, press, panel, text, expected):
    press(A)
    assert g.get(panel)!=GAME and g.get(panel + 116) == 1 and text[13, 3] == expected, text

def open_dual_blades(press, text):
    assert [text[i, 1] for i in (3, 4, 5, 6, 9, 10, 11, 12)] == [
        "大剑", "太刀", "片手剑", "双刀", "大锤", "狩猎笛", "长枪", "铳枪"
    ]
    for _ in range(3):
        press(DOWN)
    press(A)
    assert text[13, 3] == "双刀" and "鬼人" in text["help"]


def verify(g):
    assert g.current() == (1, 1, 0, 0)
    old = dict(g.files)
    with window(g, 0, LOBBY) as (press, owner, panel, text):
        browse(g, press, panel, text, g.labels[-1])
        open_dual_blades(press, text)
        assert [text[i, 1] for i in (3, 4, 5, 6, 9, 10)] == [
            "武器日", "【专属强化】双刀双持", "【专属强化】双刀省斩", "【专属强化】刹那之守护", "通用纹章", "专用纹章"
        ]
        assert [text[i, 2] for i in (3, 4, 5, 6, 9, 10)] == ["关", "开", "开", "刹那之守护【大】", "设置", "设置"]
        press(DOWN)
        press()
        assert "解除配对" in text["help"]
        press(A)
        press(LEFT)
        assert text[4, 2] == "关" and old == g.files and g.current()[0]
        press(B)
        assert text[4, 2] == "开" and old == g.files
        g.defer_creates = True
        press(A)
        press(RIGHT)
        press(A)
        assert g.current() == (0, 1, 0, 0) and len(g.files[PATH]) == 140
        assert g.files[PATH][:4] == b"FWP1"
        press(DOWN)
        press(DOWN)
        press(DOWN)
        press(DOWN)
        press(A)
        assert text[13, 3] == "专用纹章" and text[3, 1] == "刃打术"
        press(A)
        press(RIGHT)
        g.fs_failures["write"] = 0x302
        press(A)
        assert "未保存" in text["help"] and g.current() == (0, 1, 0, 0)
        press(A)
        assert g.current() == (0, 1, 0, 1)
        press(B)
        assert text[13, 3] == "双刀" and g.cpu.mem_read(panel + 89, 1)[0] == 5
        press(B)
        assert g.half(panel + 92) == 0 and g.cpu.mem_read(panel + 89, 1)[0] == 3
        press(RIGHT)
        assert g.half(panel + 92) == 1
        for _ in range(7 - g.cpu.mem_read(panel + 89, 1)[0]):
            press(DOWN)
        press(A)
        assert text[13, 3] == "穿龙棍" and text[4, 1] == "【专属强化】短棍肉质反转"
        press(DOWN)
        press(A)
        press(RIGHT)
        press(A)
        assert g.current() == (0, 0, 0, 1)
        press(DOWN)
        assert text[6, 1] == "【专属强化】刹那之守护" and text[6, 2] == "刹那之守护【大】"
        press(DOWN)
        press(A)
        press(LEFT)
        press(B)
        assert text[6, 2] == "刹那之守护【大】"
        press(A)
        press(RIGHT)
        press(A)
        assert text[6, 2] == "关" and g.current() == (0, 0, 0, 1)
        for label in ("刹那之守护【小】","刹那之守护【中】","刹那之守护【大】","关"):
            press(A)
            press(RIGHT)
            press(A)
            assert text[6,2] == label and g.current() == (0, 0, 0, 1)
        press(B)
        assert g.half(panel + 92) == 1 and g.cpu.mem_read(panel + 89, 1)[0] == 7
        press(DOWN)
        press(A)
        assert text[13, 3] == "斩斧 F" and "翻倍" in text["help"]
        press(A)
        press(LEFT)
        press(A)
        assert g.current() == (0, 0, 1, 1)
        press(B)
        press(B)
        assert text[13,3]=="Adam模组设置"
        assert press(B) == 2 and g.get(panel) == GAME
    assert old == {p: b for p, b in g.files.items() if p != PATH}
    snapshot = dict(g.files)
    with window(g, 0, QUEST) as (press, _, panel, text):
        browse(g, press, panel, text, g.labels[-1])
        open_dual_blades(press, text)
        assert text[4, 2] == "关"
        for _ in range(5):
            press(DOWN)
        press(A)
        assert text[3, 1] == "刃打术" and text[3, 2] == "开"
        press(A)
        press(RIGHT)
        g.put(g.get(SAVE) + 64, 1)
        assert press(A) == 2 and g.current() == (1, 1, 0, 0) and snapshot == g.files
    with window(g, 2, QUEST) as (press, _, panel, text):
        browse(g, press, panel, text, g.labels[-1])
        open_dual_blades(press, text)
        assert text[4, 2] == "开"
        for _ in range(5):
            press(DOWN)
        press(A)
        assert text[3, 1] == "刃打术" and text[3, 2] == "关"
        # force closure during preview
        press(A)
        press(RIGHT)
    assert snapshot == g.files


def with_weapons(args, reverse):
    """Existing packed weapon set, with the eight companion NROs replaced."""
    from verify_style import SAVE as style_path, select_character, service
    from azure_sdk import selected_styles
    selected = {0: 10, 11: 11, 7: 12, 8: 13, 1: 14, 9: 15}
    # Use the actual packaged NROs. The base pack supplies assets only.
    paths = {p.name: p for p in (ROOT / "dist/Adam-1-边境武器配套/romfs/nativeNX/plugins").glob("*.nro")}
    expected = {
        "dual_blades_extreme.nro", "switch_axe_extreme.nro", "tonfa.nro", "magnet_spike.nro",
        "long_sword_extreme.nro", "great_sword_extreme.nro", "gunlance_extreme.nro",
        "sword_shield_extreme.nro",
    }
    assert paths.keys() == expected, paths
    assert all((args.weapons / name).is_file() for name in expected)
    g = start(args, {style_path: selected_styles(selected)}, combo=True,
              reverse=reverse, purple=args.purple)
    for i, path in enumerate(sorted(paths.values(), key=lambda p: p.name, reverse=reverse)):
        exports = g.load(path, 0xB000000 + i * 0x400000)
        for fn in ("forge_onLoad", "forge_onInit"):
            g.run(exports[fn], MANAGER)
    assert not [msg for _, msg in g.logs if "registration failed" in msg.lower()], g.logs
    select_character(g, 0)
    query = service(g)[1]
    assert all(g.run(query, weapon) == style for weapon, style in selected.items())
    verify(g)
    print(f"Weapons + eight controllers + skills, reverse={reverse} passed")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("sdk", type=Path)
    parser.add_argument("--plugin", type=Path, default=PLUGIN)
    parser.add_argument("--skills", type=Path, default=skills.PLUGIN)
    parser.add_argument("--purple", type=Path)
    parser.add_argument("--weapons", type=Path, help="installed 1-frontier-weapons NRO directory")
    args = parser.parse_args()
    g = start(args)
    verify(g)
    cold = start(args, dict(g.files))
    assert cold.current() == (0, 0, 1, 1)
    query = cold.get(api_for(cold, b"frontier::WeaponFlavorV1", b"WFL1"))
    assert not cold.run(query, 753) and cold.run(query, 752)
    cold.put(cold.get(SAVE) + 64, 1)
    assert cold.run(query, 753) and cold.run(query, 752)
    closed = start(args, {PATH: b"corrupt"})
    with window(closed, 0, LOBBY) as (press, _, panel, text):
        browse(closed, press, panel, text, closed.labels[-1])
        press(A)
        press(A)
        press(LEFT)
        press(A)
        assert "未保存" in text["help"] and closed.files[PATH] == b"corrupt"
    print("Adam weapon menu: switches, previews, retries, three slots, startup reads, invalid records passed")
    if args.purple:
        import purple as purple_lib
        verify(start(args, purple=args.purple))
        print("Weapons + Purple without skills passed")
    for purple in ([None, args.purple] if args.purple else [None]):
        for reverse in (False, True):
            g = start(args, combo=True, reverse=reverse, purple=purple)
            verify(g)
            for menu in (LOBBY, QUEST):
                for label in ("边境技能", "队友技能特效开关"):
                    with window(g, 0, menu, label) as (press, owner, panel, text):
                        browse(g, press, panel, text, label)
                        press(B)
                        assert text[13,3]=="Adam模组设置"
                        assert press(B)==2 and g.get(panel)==GAME
            print(f"Skill and weapon menus, reverse={reverse}, Purple={bool(purple)} passed")
    if args.weapons:
        for reverse in (False, True):
            with_weapons(args, reverse)


if __name__ == "__main__":
    main()
