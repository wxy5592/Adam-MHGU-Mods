"""Exercise the per-character, in-memory switches in the real GU options window."""
import menu
from verify_skills import start
from verify_overview import PATH, record


DIRECT = {
    "饿狼", "弹丸节约术", "喝", "吸血", "适应击", "红焰的威光", "巧流", "剑神",
    "缠雷", "不退之构", "巧击", "雌伏", "猛进", "幕无", "空隙", "狮子奋迅",
}


def direct(g, label, on, slot=0):
    saved = dict(g.files)
    with menu.window(g, slot) as (press, _, panel, text):
        menu.open_list(g, press, panel, text)
        group = menu.select_label(g, press, panel, text, label)
        press(menu.A)
        count = g.half(panel + 96)
        assert 3 <= count <= len(menu.GROUPS)
        for _ in range(count - 2):
            press(menu.DOWN)
        line = menu.GROUPS[count - 2]
        assert text[line, 1] == "直接发动" and text[menu.GROUPS[count - 1], 1] == "详情"
        assert "测试" in text["help"] and len(text["help"].split("\r\n")) <= 3
        target = "开" if on else "关"
        if text[line, 2] != target:
            press(menu.A)
            press(menu.RIGHT)
            assert text[line, 2] == target
            press(menu.A)
        assert text[line, 2] == target and g.get(panel + 116) == 1
        press(menu.B)
        assert text[group, 1] == label and menu.leave(press) == 2
    assert g.files == saved


def verify(sdk):
    # Three old FSK1 saves. Include unrelated high bits and a lower base rank.
    files = {PATH.format(i): record(i, 1 << 1009 | 1 << 9 | (i % 2) << 466) for i in range(3)}
    g = start(sdk, files, reverse=True)
    for name in menu.LABELS:
        with menu.window(g, 0, menu.QUEST) as (press, owner, panel, text):
            menu.open_list(g, press, panel, text)
            group = menu.select_label(g, press, panel, text, name)
            old = text[group, 2]
            press(menu.A)
            rows = [(text[i, 1], text[i, 2]) for i in menu.GROUPS if text["visible", i]]
            assert len(rows) == g.half(panel + 96) <= 8
            assert rows[-1] == ("详情", "1/3")
            assert sum(k == "直接发动" for k, _ in rows) == int(name in DIRECT)
            if name in DIRECT:
                assert rows[-2] == ("直接发动", "关")
                for _ in range(len(rows) - 2):
                    press(menu.DOWN)
                line = menu.GROUPS[len(rows) - 2]
                press(menu.A)
                press(menu.LEFT)
                assert text[line, 2] == "开"
                press(menu.B)
                assert text[line, 2] == "关"
                if name == "狮子奋迅":
                    press(menu.A)
                    press(menu.RIGHT)
                    g.run(g.get(g.get(owner) + 120), owner)
                    assert g.get(panel) == menu.GAME and not g.get(owner + 60)
                    continue
                press(menu.DOWN)
                press(menu.RIGHT)
                assert text[menu.GROUPS[len(rows)-1], 2] == "2/3"
            press(menu.B)
            assert (text[group, 1], text[group, 2]) == (name, old)
            assert menu.leave(press) == 2
    menu.preference(g, "狮子奋迅", "直接发动", "关")
    for name in sorted(DIRECT):
        direct(g, name, True)
        menu.preference(g, name, "直接发动", "开")
    for slot in (1, 2):
        menu.preference(g, "饿狼", "直接发动", "关", slot=slot)
        menu.preference(g, "猛进", "直接发动", "关", slot=slot)
    direct(g, "饿狼", True, slot=2)
    direct(g, "饿狼", False, slot=0)
    menu.preference(g, "饿狼", "直接发动", "开", slot=2)
    menu.preference(g, "猛进", "直接发动", "开", slot=0)
    assert files == g.files
    cold = g.reboot(g.files)
    for name in sorted(DIRECT):
        menu.preference(cold, name, "直接发动", "关")
    menu.preference(cold, "饿狼", "直接发动", "关", slot=2)
    assert files == cold.files
    print("27 menu entries, 16 previews, cancel, forced exit, three slots and cold restart passed")
