"""Exercise the game's Options submenu, native list rendering and input in GU 1.4."""

from unicorn import UC_HOOK_CODE, arm_const as arm

LOBBY, QUEST = (0x177E424, 14), (0x177AEB8, 10)
PAD, SAVE, GAME = 0x188C670, 0x188C76C, 0x1772C88
A, B, LEFT, RIGHT, DOWN = 0x2000, 0x4000, 0x80, 0x20, 0x40
sites = set()
NAME_COLOR, VALUE_COLOR, GREY = 0xFFFFFFFF, 0xFF60F0FF, 0xFF808080


GROUPS = (3, 4, 5, 6, 9, 10, 11, 12)
LABELS = (
    "饿狼", "状态异常耐性", "豪放", "反射", "激励", "蓄力威力提升", "弹丸节约术", "喝",
    "吸血", "适应击", "红焰的威光", "巧流", "稳射", "剑神", "缠雷", "拔纳术",
    "不退之构", "巧击", "要塞", "雌伏", "猛进", "熟练", "幕无", "怪奇",
    "空隙", "手练", "狮子奋迅",
)
MAX = {'吸血': '吸血+2', '红焰的威光': '红焰的威光+2', '适应击': '适应击+2', '激励': '激励+2', '要塞': '要塞+2', '饿狼': '饿狼+2', '状态异常耐性': '状态异常无效【多种】', '豪放': '豪放+3', '反射': '反射+3', '蓄力威力提升': '蓄力威力提升+2', '弹丸节约术': '节约达人', '喝': '青魂', '剑神': '剑神+3', '拔纳术': '拔纳术+2', '手练': '手练+2'}

MAX["稳射"] = "稳射+3"

def enabled(g):
    return bool(g.run(g.symbols["skills_reflect_enabled"]))


def window(g, slot, menu=LOBBY):
    import adam
    return adam.window(g, slot, menu)


def open_root(g, press, panel, text):
    assert press(A) == 1
    assert g.get(panel) != GAME and g.get(panel + 128) == 1
    press()
    assert g.get(panel + 116) == 1
    assert text[13, 3] == "Adam模组设置"
    assert (text[3, 1], text[4, 1]) == ("边境技能", "队友技能特效开关")


def leave(press):
    press(B)  # Skill list -> Adam, then Adam -> GU.
    return press(B)


def open_list(g, press, panel, text):
    open_root(g, press, panel, text)
    press(A)
    assert text[13, 3] == "边境技能"


def enter(g, press, panel, text):
    open_list(g, press, panel, text)
    assert tuple(text[i, 1] for i in GROUPS) == LABELS[:8]
    assert "耐力上限" in text["help"]
    press(DOWN)
    assert all(word in text["help"] for word in ("剧毒", "麻痹", "睡眠", "泡沫", "爆破", "伤害"))
    press(DOWN)
    assert "骑乘" in text["help"]
    press(DOWN)
    if "当前无法发动" in text["help"]:
        return
    assert text[6, 2] == ("反射+3 ↑" if enabled(g) else "关"), text[6, 2]
    assert "太刀化解" in text["help"]
    if "reflect_emit" in g.symbols:
        assert "闪光反击" in text["help"] and "命中时溅出火花" in text["help"]


def set_moushin(vm, on=True, slot=0):
    choose(vm, "猛进", on, slot, ("持刀", "130", "三段", "收刀"))


def set_thunder(vm, on=True, slot=0):
    choose(vm, "缠雷", on, slot, ("移动", "回避", "60秒"))


def set_batsunou(vm, on=True, slot=0):
    choose(vm, "拔纳术", on, slot, ("持刀", "回避性能+2", "绝伦", "收刀", "红血", "耐力"))


def set_garou(vm, on=True, slot=0):
    choose(vm, "饿狼", on, slot, ("25", "强走", "会心率+50%", "回避性能+2", "0.10"))


def set_immunity(vm, on=True, slot=0):
    choose(vm, "状态异常耐性", on, slot, ("剧毒", "麻痹", "泡沫"))


def set_gouhou(vm, on=True, slot=0):
    choose(vm, "豪放", on, slot, ("骑乘",))


def set_enabled(vm, on=True, slot=0):
    with window(vm, slot) as (press, _, panel, text):
        enter(vm, press, panel, text)
        if enabled(vm) != on:
            press(A)
            press(A)
            press(LEFT if on else RIGHT)
            press(A)
            press(B)
        assert enabled(vm) == on
        assert leave(press) == 2 and vm.get(panel) == GAME


def select_label(vm, press, panel, text, label):
    # GU preserves the cursor on a page turn and clamps it on the last page.
    # Ignore stale strings in hidden groups, including in graph fixtures.
    pages = (vm.half(panel + 96) + 7) // 8
    for page in range(pages):
        if page:
            previous = vm.half(panel + 92)
            press(RIGHT)
            assert vm.half(panel + 92) == (previous + 1) % pages, label
        if any(text["visible", i] and text[i, 1] == label for i in GROUPS):
            for _ in GROUPS:
                group = GROUPS[vm.cpu.mem_read(panel + 89, 1)[0]]
                if text["visible", group] and text[group, 1] == label:
                    return group
                press(DOWN)
            break
    raise AssertionError((label, text))


def choose(vm, label, on, slot, words):
    with window(vm, slot) as (press, _, panel, text):
        open_list(vm, press, panel, text)
        group = select_label(vm, press, panel, text, label)
        assert text[group, 1] == label and all(word in text["help"] for word in words), text
        expected = MAX.get(label,"开") if on else "关"
        # The editor owns the saved base selection. The overview can report a
        # higher rank or an extra effect, so never use it to select a setting.
        press(A)
        if text[3, 2] != expected:
            press(A)
            press(LEFT if on else RIGHT)
            press(A)
        assert text[3, 2] == expected, (label, expected, text[3, 2])
        press(B)
        assert (text[group, 2] != "关") == on and leave(press) == 2


def set_charge(vm, on=True, slot=0):
    choose(vm, "蓄力威力提升", on, slot, ("动作值", "1.30", "1.10", "异常"))


def set_kenshin(vm, on=True, slot=0):
    choose(vm, "剑神", on, slot, ("剑术+2", "高速磨刀", "20%", "15秒"))


def set_futai(vm, on=True, slot=0):
    choose(vm, "不退之构", on, slot, ("+100", "根性", "失效"))


def set_udeki(vm, on=True, slot=0):
    choose(vm, "熟练", on, slot, ("快吃", "移速", "拔刀", "麻痹", "50"))


def set_kaiki(vm, on=True, slot=0):
    choose(vm, "怪奇", on, slot, ("积蓄", "追击", "睡眠"))
    # Existing E522 fixtures exercise the unboosted Frontier values.
    if on:
        with window(vm, slot) as (press, _, panel, text):
            open_list(vm, press, panel, text)
            select_label(vm,press,panel,text,"怪奇")
            press(A)
            for _ in range(8):
                if text[(3,4,5,6,9,10,11,12)[vm.cpu.mem_read(panel+89,1)[0]],1]=="剧物强化":
                    break
                press(DOWN)
            else:
                raise AssertionError(text)
            index=vm.cpu.mem_read(panel+89,1)[0]
            if text[(3,4,5,6,9,10,11,12)[index],2]!="关":
                press(A);press(RIGHT);press(A)
            press(B);press(B)


def set_shuren(vm, on=True, slot=0):
    choose(vm, "手练", on, slot, ("集中+2", "格斗王", "飞踢", "队友"))


def set_lion(vm, on=True, slot=0):
    choose(vm, "狮子奋迅", on, slot, ("攻击", "会心", "异常"))


def verify_lion(vm, path):
    """Start with the old bit-0-only config. Preview and confirm E529 independently."""
    saved = dict(vm.files)
    with window(vm, 0, QUEST) as (press, _, panel, text):
        enter(vm, press, panel, text)
        press(RIGHT)
        assert tuple(text[i, 1] for i in GROUPS) == LABELS[8:16]
        press(RIGHT)
        assert tuple(text[i, 1] for i in GROUPS) == LABELS[16:24]
        press(RIGHT)
        assert tuple(text[i, 1] for i in GROUPS if text["visible", i]) == LABELS[24:]
        assert select_label(vm, press, panel, text, "狮子奋迅") == 5
        assert text[5, 2] == "关"
        description = text["help"]
        assert all(word in description for word in ("攻击", "会心", "异常"))
        assert len(description.split("\r\n")) <= 3 and len(description.encode()) < 512
        press(A)
        assert text[13, 3] == "狮子奋迅"
        press(A)
        press(RIGHT)
        assert text[3, 2] == "开" and enabled(vm) and vm.files == saved
        press(B)
        assert text[3, 2] == "关" and enabled(vm) and vm.files == saved
        press(A)
        press(LEFT)
        press(A)
        press(B)
        assert text[5, 2] == "开" and enabled(vm) and vm.half(panel + 92) == 3
        assert int.from_bytes(vm.files[path][8:12], "little") == 3
        assert leave(press) == 2
    set_gouhou(vm)
    assert int.from_bytes(vm.files[path][8:12], "little") == 7
    set_immunity(vm)
    assert int.from_bytes(vm.files[path][8:12], "little") == 15
    set_shuren(vm)
    assert int.from_bytes(vm.files[path][8:12], "little") == 31
    set_udeki(vm)
    assert int.from_bytes(vm.files[path][8:12], "little") == 63
    set_kenshin(vm)
    assert int.from_bytes(vm.files[path][8:12], "little") == 127
    set_kaiki(vm)
    assert int.from_bytes(vm.files[path][8:12], "little") == 255
    set_charge(vm)
    assert int.from_bytes(vm.files[path][8:12], "little") == 511
    set_garou(vm)
    assert int.from_bytes(vm.files[path][8:12], "little") == 1023
    set_batsunou(vm)
    assert int.from_bytes(vm.files[path][8:12], "little") == 3071
    set_futai(vm)
    assert int.from_bytes(vm.files[path][8:12], "little") == 7167
    set_thunder(vm)
    assert int.from_bytes(vm.files[path][8:12], "little") == 15359
    set_moushin(vm)
    assert int.from_bytes(vm.files[path][8:12], "little") == 31743
    preference(vm, "猛进", "猛进强化", "猛进强化", "关")
    cold = vm.reboot(vm.files)
    preference(cold, "猛进", "猛进强化", "关")
    preference(cold, "猛进", "猛进强化", "猛进强化", slot=1)
    for slot in (0, 1):
        with window(cold, slot) as (press, _, panel, text):
            enter(cold, press, panel, text)
            for i in (3, 4, 5, 6, 9, 10, 11, 12):
                label = text[i, 1]
                value = "关" if slot or label in ("喝", "激励", "弹丸节约术") else MAX[label]
                if not slot and label == "反射":
                    value += " ↑"
                assert text[i, 2] == value, (slot, label, text[i, 2])
            assert leave(press) == 2
    preference(vm, "猛进", "猛进强化", "关", "猛进强化")
    set_moushin(vm, False)
    set_thunder(vm, False)
    set_futai(vm, False)
    set_batsunou(vm, False)
    set_garou(vm, False)
    set_charge(vm, False)
    set_immunity(vm, False)
    set_gouhou(vm, False)
    set_lion(vm, False)
    set_shuren(vm, False)
    set_udeki(vm, False)
    set_kaiki(vm, False)
    preference(vm,"怪奇","剧物强化","关","剧物强化")
    set_kenshin(vm, False)
    assert enabled(vm) and vm.files == saved
    print("E252/E491/E401/E518/E456/E525/E494/E497/E501/E516/E519/E522/E528/E529 labels, description, simultaneous enable, cancellation and slot reload passed")


def verify_restrictions(g):
    # Keep actual 550354/560E90 palette selection, replace the layout backend.
    normal, grey = NAME_COLOR, GREY
    g.put(0x18993E4, normal)
    g.put(0x18993E4 + 11 * 4, grey)
    set_enabled(g)
    saved = dict(g.files)

    def equip(kind):
        g.cpu.mem_write(g.eq + 1236, bytes([kind]))

    for screen, kind in ((LOBBY, 4), (QUEST, 6), (QUEST, 10)):
        equip(kind)
        with window(g, 0, screen) as (press, owner, panel, text):
            enter(g, press, panel, text)
            assert not enabled(g)
            assert (text[6, 2], text[12, 2]) == ("反射+3", "关")
            for label, value in (("反射", "反射+3"), ("巧流", "关")):
                group = select_label(g, press, panel, text, label)
                assert "当前无法发动" in text["help"]
                assert text["color", group, 1] == text["color", group, 2] == grey
                press(A)
                assert text["color", 3, 2] == grey
                for key in (A, A):
                    press(key)
                    assert g.get(panel + 116) == 1 and g.files == saved
                    assert text[3, 2] == value
                press(B)
                press(DOWN)
                if label == "反射":
                    press(DOWN)
                    assert (text.get(("color", 10, 1), normal) == grey) == (kind != 10)
                    press(DOWN)
                    assert text[11, 1] == "弹丸节约术" and text.get(("color", 11, 1), normal) == normal
                    press(RIGHT)
                    assert select_label(g, press, panel, text, "吸血") == 3
                    assert text.get(("color", 3, 1), normal) == normal
                    press(DOWN)
                    assert text[4, 1] == "适应击"
                    press(DOWN)
                    assert text[5, 1] == "红焰的威光"
            assert text[9, 1] == "稳射" and text.get(("color", 9, 1), normal) == normal
            assert text["color", 10, 1] == grey and text[10, 1] == "剑神"
            group = select_label(g, press, panel, text, "怪奇")
            assert text[group, 1] == "怪奇" and "追击" in text["help"]
            press(A)
            press(A)
            press(RIGHT)
            assert g.get(panel + 116) == 2 and text[3, 2] == "开"
            press(B)
            press(B)
            if screen == LOBBY:
                g.run(g.get(g.get(owner)+120), owner)
            else:
                assert leave(press) == 2
            for group in (6, 10):
                assert text["color", group, 1] == normal
                assert text["color", group, 2] == VALUE_COLOR
            assert g.files == saved

    equip(11)
    with window(g, 0) as (press, _, panel, text):
        enter(g, press, panel, text)
        press(A)
        press(A)
        press(RIGHT)
        assert g.get(panel + 116) == 2 and text[3, 2] == "关"
        equip(10)
        press(A)
        assert g.get(panel + 116) == 1 and text[3, 2] == "反射+3" and not enabled(g)
        assert text["color", 3, 2] == grey and g.files == saved
        for kind in (0, 16, 17, 18):
            equip(kind)
            press()
            assert enabled(g) and text["color", 3, 2] == VALUE_COLOR
        press(B)
        assert leave(press) == 2
    equip(0)
    set_kenshin(g)
    set_enabled(g, False)
    saved = dict(g.files)
    equip(10)
    with window(g, 0) as (press, _, panel, text):
        enter(g, press, panel, text)
        assert (text[6, 2], text[12, 2]) == ("关", "关")
        press(RIGHT)
        assert (text[10, 1], text[10, 2]) == ("剑神", "剑神+3")
        assert leave(press) == 2 and g.files == saved
    print("Grey locked rows keep both saved values, cancel previews, restore colors and allow Kaiki")

    for label, value in (("弹丸节约术", "节约达人"), ("空隙", "开"), ("稳射", "稳射+3")):
        choose(g, label, True, 0, ())
        saved = dict(g.files)
        with window(g, 0, QUEST) as (press, _, panel, text):
            open_list(g, press, panel, text)
            group = select_label(g, press, panel, text, label)
            for kind in ((4, 6, 9, 14, 10) if label == "稳射" else (4, 6, 10)):
                equip(kind)
                press()
                assert "当前无法发动" not in text["help"]
                assert text[group, 2] == value + (" ↑" if label == "弹丸节约术" else "")
            press(A)
            press(A)
            press(RIGHT)
            assert text[3, 2] == "关"
            equip(11)
            press(A)
            assert g.get(panel + 116) == 1 and text[3, 2] == value and g.files == saved
            press(B)
            for kind in (0, 11, 16, 17, 18):
                equip(kind)
                press()
                assert text[group, 2] == value and "当前无法发动" in text["help"]
                assert text["color", group, 1] == text["color", group, 2] == grey
            equip(10)
            press()
            assert text["color", group, 1] == normal and text["color", group, 2] == VALUE_COLOR
            manager = g.get(0x1885B58)
            g.cpu.mem_write(manager + 40028, bytes([1]))
            press()
            assert text["color", group, 1] == grey
            press(A)
            press(A)
            assert g.get(panel + 116) == 1 and text[3, 2] == value and g.files == saved
            g.cpu.mem_write(manager + 40028, bytes([0]))
            press(B)
            assert leave(press) == 2
    print("E453/E454/E523 ranged labels, blocked melee and Prowler, preview cancellation passed")


def verify_details(g):
    groups = GROUPS
    headings = ("技能效果：", "发动条件：", "影响范围：")
    saved = dict(g.files)
    with window(g, 0, QUEST) as (press, _, panel, text):
        open_list(g, press, panel, text)
        assert g.half(panel + 96) == len(LABELS)
        for i, label in enumerate(LABELS):
            if i and i % 8 == 0:
                press(RIGHT)
                assert select_label(g, press, panel, text, label) == groups[0]
            elif i:
                press(DOWN)
            assert text[groups[i % 8], 1] == label
            press(A)
            assert text[13, 3] == label
            last = g.half(panel + 96) - 1
            names = [text[k, 1] for k in groups[:last+1]]
            assert names[0] == ("技能等级" if label in MAX else "技能开关") and names[-1] == "详情"
            assert all(v.endswith("强化") or v in ("显示队友特效", "伤害显示") for v in names[1:-1])
            if label == "弹丸节约术":
                assert names[-2] == "弹丸节约术强化" and text[groups[last-1], 2] == "弹丸节约术强化+1"
            if label == "空隙":
                assert not any(v.endswith("强化") for v in names)
            assert not text["visible", groups[last+1]]
            for _ in range(last):
                press(DOWN)
            for key, page in ((None, 0), (RIGHT, 1), (A, 2), (RIGHT, 0), (LEFT, 2), (A, 0)):
                if key:
                    press(key)
                assert text[groups[last], 2] == f"{page+1}/3", text
                lines = text["help"].split("\r\n")
                assert lines[0] == headings[page] and 2 <= len(lines) <= 3 and all(lines)
                assert len(text["help"].encode()) < 512 and not set("≤≥?") & set(text["help"])
                if label == "饿狼" and page == 1:
                    assert "耐力上限不超过25" in text["help"] and "强走" in text["help"]
                if label == "弹丸节约术" and page == 0:
                    assert "连续8次" in text["help"] and "两次" in text["help"]
                if label == "空隙" and page == 1:
                    assert all(v in text["help"] for v in ("32000", "重弩40秒", "轻弩35秒", "弓30秒"))
                assert g.get(panel + 116) == 1 and g.files == saved
            press(LEFT)
            press(B)
            assert text[13, 3] == "边境技能" and g.half(panel + 92) == i // 8
            assert g.cpu.mem_read(panel + 89, 1)[0] == i % 8
        assert leave(press) == 2 and g.files == saved
    print(f"All {len(LABELS)} single detail rows, {3*len(LABELS)} help pages, wrap, return and read-only navigation passed")


def verify(vm):
    verify_details(vm.reboot(dict(vm.files)))
    if "lion_emit" in vm.symbols:
        verify_preferences(vm.reboot(dict(vm.files)))
    verify_restrictions(vm.reboot(dict(vm.files)))
    verify_render(vm)
    files = dict(vm.files)
    path = "savedata:/05-forntier-skills-0.bin"
    with window(vm, 0) as (press, owner, panel, text):
        assert not enabled(vm)
        vm.put(panel + 24, 1)
        assert press(A) == 5 and vm.get(panel) == GAME  # No stealing a busy window.
        vm.put(panel + 24, 0)
        enter(vm, press, panel, text)
        assert vm.get(owner + 60) & 255 == 1
        press(A)
        press(A)
        press(LEFT)
        assert text[3, 2] == "反射+3" and not enabled(vm)
        press(B)
        assert text[3, 2] == "关" and vm.files == files
        press(A)
        press(RIGHT)
        vm.put(vm.get(SAVE) + 64, 1)
        assert press(A) == 2 and not enabled(vm) and vm.files == files
        vm.put(vm.get(SAVE) + 64, 0)
        vm.defer_creates = True
        enter(vm, press, panel, text)
        press(A)
        press(A)
        press(LEFT)
        press(A)
        press()
        assert enabled(vm) and text[3, 2] == "反射+3" and path in vm.files
        assert {k: v for k, v in vm.files.items() if k != path} == files
        press(A)
        press(RIGHT)
        press(B)
        assert enabled(vm) and text[3, 2] == "反射+3"
        press(A)
        press(RIGHT)
        vm.fs_failures["write"] = 0x302
        press(A)
        assert enabled(vm) and "未保存" in text["help"]
        press(B)
        press(B)
        assert leave(press) == 2 and not vm.get(owner + 60) and vm.get(panel) == GAME

    cold = vm.reboot(dict(vm.files))
    verify_lion(cold, path)
    with window(cold, 0, QUEST) as (press, owner, panel, text):
        enter(cold, press, panel, text)
        press(A)
        press(A)
        press(LEFT)
        cold.run(cold.get(cold.get(owner)+120), owner)  # Forced menu cleanup while editing.
        assert cold.get(panel) == GAME and not cold.get(owner + 60)
        for index, expected in [(0, True), (1, False), (2, False), (3, False)]:
            cold.put(cold.get(SAVE) + 64, index)
            assert enabled(cold) == expected
    set_enabled(cold, False)
    damaged = dict(cold.files)
    damaged[path] = vm.files[path][:-1]
    reboot = vm.reboot(damaged)
    with window(reboot, 0):
        assert not enabled(reboot)
    set_enabled(vm, False)
    print("GU Options list, live preview, cancel, forced exit, slot isolation and cold reload passed")


def verify_render(g):
    """Observe GU's own option renderer through the skill panel's update method."""

    files = dict(g.files)
    draws = []

    def render(cpu, *_):
        panel = cpu.reg_read(arm.UC_ARM_REG_R0)
        draws.append((panel, g.get(panel + 116)))

    handle = g.cpu.hook_add(UC_HOOK_CODE, render, begin=0x5E635C, end=0x5E635C)
    try:
        with window(g, 0) as (press, owner, panel, text):
            before = False  # E252 is off for new slots.

            def repaint(key, state, preview):
                # Require a fresh native title, both columns and the current
                # skill's description, even on return from editing the same row.
                text.clear()
                draws.clear()
                press(key)
                assert (panel, state) in draws, draws
                assert (text[13, 3], text[3, 1]) == ("饿狼", "技能等级")
                assert text[3, 2] == (preview if preview else "关")
                # Native groups 18/19 are the two arrows for the first row.
                assert text["visible", 18] == text["visible", 19] == (state == 2)
                groups = (3, 4, 5, 6, 9, 10, 11, 12)
                for i, group in enumerate(groups):
                    assert text["visible", group] == (i < g.half(panel + 96))
                description = text["help"]
                assert all(word in description for word in (("25","强走","50%","+1") if preview=="饿狼+1" else ("25", "强走", "50%", "+2", "0.10", "超会心")))
                # 65E5BC(4, ...) selects Three_line in window_mainmap.gui.
                # 642B6C formats its %s argument into a 512-byte buffer.
                lines = description.split("\r\n")
                assert 1 <= len(lines) <= 3 and len(description.encode()) < 512
                assert enabled(g) == before and g.files == files

            open_list(g, press, panel, text)
            repaint(A, 1, before)
            repaint(A, 2, before)
            repaint(RIGHT, 2, "饿狼+1")
            repaint(B, 1, before)
            repaint(A, 2, before)
            repaint(LEFT, 2, "饿狼+2")
            repaint(RIGHT, 2, before)
            repaint(A, 1, before)
            press(B)
            assert leave(press) == 2 and g.get(panel) == GAME
    finally:
        g.cpu.hook_del(handle)
    print("Native GU options renderer refreshed the title, skill, toggle and help")


def mode(g, expected, new=None, slot=0, screen=LOBBY):
    with window(g, slot, screen) as (press, owner, panel, text):
        open_root(g, press, panel, text)
        press(DOWN)
        assert "统一显示" in text["help"]
        press(A)
        press()
        assert text[13, 3] == "队友技能特效开关" and text[3, 2] == expected, text
        if new:
            press(A)
            for _ in range(4):
                press(RIGHT)
                if text[3, 2] == new:
                    break
            assert text[3, 2] == new
            press(A)
        assert leave(press) == 2 and g.get(panel) == GAME


def preference(g, label, option, old, new=None, *, locked=False, slot=0):
    label=next((k for k,v in MAX.items() if v==label),label)
    with window(g, slot) as (press, _, panel, text):
        open_list(g, press, panel, text)
        groups = (3, 4, 5, 6, 9, 10, 11, 12)
        index = groups.index(select_label(g, press, panel, text, label))
        press(A)
        assert text[13, 3] == label and text[3, 1] == ("技能等级" if label in MAX else "技能开关")
        if label == "反射":
            assert text[6,1]=="反射强化" and (text[9, 1], text[9, 2]) == ("详情", "1/3") and not text["visible", 10]
        line = next(i for i in range(g.half(panel + 96)) if text[groups[i], 1] == option)
        for _ in range(line):
            press(DOWN)
        group = groups[line]
        assert text[group, 2] == old, text
        saved = dict(g.files)
        if locked:
            assert text["color", group, 1] == text["color", group, 2] == GREY
            assert "强制全开" in text["help"] and "强制全关" in text["help"]
            press(A)
            assert g.get(panel + 116) == 1 and text[group, 2] == old and g.files == saved
        elif new:
            press(A)
            for _ in range(5):
                press(RIGHT)
                if text[group, 2] == new:
                    break
            assert text[group, 2] == new and g.files == saved
            press(A)
        press(B)
        assert text[13, 3] == "边境技能" and g.cpu.mem_read(panel + 89, 1)[0] == index
        if locked:
            # The same layout row can now contain the ranged-only Gap skill.
            restricted = text[group, 1] == "空隙" and g.cpu.mem_read(g.eq + 1236, 1)[0] not in (4, 6, 10)
            assert text["color", group, 1] == (GREY if restricted else NAME_COLOR)
            assert text["color", group, 2] == (GREY if restricted else VALUE_COLOR)
        assert leave(press) == 2


def verify_preferences(g):
    g.put(0x18993E4, 0xffffffff)
    g.put(0x18993E4 + 44, 0xff808080)
    peer = "显示队友特效"
    damage = "伤害显示"
    preference(g, "反射", peer, "跟随默认", "关")
    preference(g, "饿狼", peer, "跟随默认", "开")
    preference(g, "弹丸节约术", peer, "跟随默认", "关")
    preference(g, "空隙", peer, "跟随默认", "开")
    mode(g, "默认开", "强制全开", screen=QUEST)
    preference(g, "反射", peer, "关", locked=True)
    preference(g, "弹丸节约术", peer, "关", locked=True)
    preference(g, "狮子奋迅", peer, "跟随默认", locked=True)
    preference(g, "反射", damage, "开", "关")
    mode(g, "强制全开", "强制全关")
    preference(g, "饿狼", peer, "开", locked=True)
    preference(g, "空隙", peer, "开", locked=True)
    mode(g, "强制全关", "默认关")
    preference(g, "狮子奋迅", peer, "跟随默认", "开")
    preference(g, "剑神", damage, "独立显示", "合并显示")
    preference(g, "怪奇", damage, "独立显示", "合并显示")
    cold = g.reboot(dict(g.files))
    mode(cold, "默认关")
    mode(cold, "默认开", slot=1)
    preference(cold, "反射", peer, "关", "跟随默认")
    preference(cold, "饿狼", peer, "开")
    for label, expected in (("弹丸节约术", "关"), ("空隙", "开")):
        preference(cold, label, peer, expected)
        preference(cold, label, peer, "跟随默认", slot=1)
    preference(cold, "反射", damage, "关")
    preference(cold, "反射", damage, "开", slot=1)
    for label in ("剑神", "怪奇"):
        preference(cold, label, damage, "合并显示", "独立显示")
        preference(cold, label, damage, "独立显示", slot=1)
    print("Two nested pages, four peer modes, grey overrides, independent HUD flags and slot reload passed")
