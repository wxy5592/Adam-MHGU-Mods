"""GU 1.4 skill list labels from legacy FSK1, with real labels in both editors."""
from itertools import product
from pathlib import Path
from struct import pack, unpack, iter_unpack
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_skills as skills
import menu
from menu import A, B, RIGHT, DOWN

GROUPS = menu.GROUPS
PATH = "savedata:/05-forntier-skills-{}.bin"
MARK = " ↑"


def record(slot, bits):
    raw = bits.to_bytes(128, "little")
    checksum = int.from_bytes(b"FSK1", "little") ^ slot
    for word in unpack("<32I", raw):
        checksum = ((checksum << 5 | checksum >> 27) & 0xFFFFFFFF) ^ word
    return pack("<4sI128sI", b"FSK1", slot, raw, checksum)


def cases(i):
    # Give each modifier every legal value, including when the source is off.
    bits, expected = 0, {}

    def rank(bit, maximum, level):
        nonlocal bits
        if level:
            field = {16: 500, 17: 504, 34: 472, 35: 462, 38: 402, 39: 398, 41: 396}.get(bit, 448 + bit * 2)
            bits |= (1 << bit) | ((maximum - level) << field)

    rank(41, 3, i % 4)
    expected["稳射"] = ("关", "稳射+1", "稳射+2", "稳射+3")[i % 4]

    def boost(field, n):
        nonlocal bits
        bits |= (n ^ 1) << field

    for name, bit, maximum, field, count in (
        ("反射", 0, 3, 496, 4), ("激励", 17, 2, 505, 3), ("要塞", 16, 2, 502, 3),
        ("吸血", 38, 2, 404, 3), ("适应击", 34, 2, 474, 3)
    ):
        base, z = i // count % (maximum + 1), i % count
        rank(bit, maximum, base)
        boost(field, z)
        display = base if bit == 16 else min(base + z, maximum)
        expected[name] = "关" if not base else name + f"+{display}" + MARK * (
            z > 0 if bit == 16 else base + z > maximum)

    for name, bit, field, count in (
        ("缠雷", 13, 480, 3), ("猛进", 14, 498, 2), ("怪奇", 7, 495, 2), ("喝", 15, 499, 2),
        ("雌伏", 36, 476, 2), ("幕无", 37, 477, 2)
    ):
        maximum = 2 if name == "喝" else 1
        base, z = i // count % (maximum + 1), i % count
        rank(bit, maximum, base)
        boost(field, z)
        title = ("关", "赤魂", "青魂")[base] if name == "喝" else "开"
        expected[name] = title + MARK * bool(z) if base else "关"

    base = (i // 6) % 3
    rank(35, 2, base)
    expected["红焰的威光"] = f"红焰的威光+{base}" + MARK * (i % 2) if base else "关"

    # A lance keeps the stored rank on grey ranged rows, regardless of Z016.
    base = i // 3 % 3
    rank(39, 2, base)
    boost(400, i % 3)
    rank(40, 1, i % 2)
    expected["弹丸节约术"] = ("关", "节约名人", "节约达人")[base]
    expected["空隙"] = ("关", "开")[i % 2]

    base, ear, wind, tremor = list(product(range(4), range(4), range(5), range(3)))[i]
    rank(2, 3, base)
    for field, z in ((482, ear), (484, wind), (487, tremor)):
        boost(field, z)
    # +1 and +2 have the same tremor child. All three children must match.
    tiers = (None, (1, 1, 1), (2, 2, 1), (3, 3, 2))
    if base:
        actual = min(3, base + ear), min(3, base + wind), min(2, tiers[base][2] + tremor)
        expected["豪放"] = (f"豪放+{tiers.index(actual)}" if actual in tiers
                          else f"豪放+{base}" + MARK)
    else:
        expected["豪放"] = "关"

    base, *resist = list(product(range(4), range(3), range(3), range(3)))[i % 108]
    rank(3, 3, base)
    for field, z in zip((489, 491, 493), resist):
        boost(field, z)
    label = ("关", "状态异常减半", "状态异常无效", "状态异常无效【多种】")[base]
    if base == 1 and any(resist):
        label = "状态异常无效" if all(resist) else label + MARK
    expected["状态异常耐性"] = label
    return bits, expected


def matrix(sdk):
    seen = set()
    for batch in range(0, 240, 3):
        rows = [cases(batch + i) for i in range(3)]
        files = {PATH.format(i): record(i, bits) for i, (bits, _) in enumerate(rows)}
        g = skills.start(sdk, files, reverse=bool(batch % 2))
        g.cpu.mem_write(g.eq + 1236, b"\x03")  # Lance
        for slot, (_, expected) in enumerate(rows):
            with menu.window(g, slot) as (press, _, panel, text):
                menu.open_list(g, press, panel, text)
                for page in range(4):
                    if page:
                        press(RIGHT)
                    assert tuple(text[k, 1] for k in GROUPS if text["visible", k]) == menu.LABELS[page*8:page*8+8]
                    for group in GROUPS:
                        if not text["visible", group]:
                            continue
                        name, value = text[group, 1], text[group, 2]
                        assert value == expected.get(name, "关"), (batch+slot, name, value, expected)
                        seen.add(value)
                assert menu.leave(press) == 2
        assert g.files == files
    print("240 original FSK1 records, 27 rows each, all legal Z combinations and 3 slots passed")
    assert {"节约名人", "节约达人"} <= seen
    assert {"吸血+1", "吸血+2", "吸血+2 ↑"} <= seen
    assert {"适应击+1", "适应击+2", "适应击+2 ↑"} <= seen
    return seen


def changes(sdk):
    # Existing saves on two different slots: base +2 and +3; both have Z020+1.
    files = {PATH.format(0): record(0, 1 | (1 << 448)), PATH.format(1): record(1, 1)}
    g = skills.start(sdk, files)
    with menu.window(g, 0) as (press, _, panel, text):
        menu.open_list(g, press, panel, text)
        group = menu.select_label(g, press, panel, text, "反射")
        assert text[group, 2] == "反射+3"
        press(A)
        assert text[3, 2] == "反射+2" and text[6, 2] == "反射强化+1"
        press(A)
        press(RIGHT)
        press(B)
        press(B)
        assert text[group, 2] == "反射+3" and g.files == files
        press(A)
        press(A)
        press(RIGHT)
        press(A)
        press(B)
        assert text[group, 2] == "反射+3 ↑"
        press(A)
        for _ in range(3):
            press(DOWN)
        press(A)
        press(menu.LEFT)
        press(A)
        press(B)
        assert text[group, 2] == "反射+3"
        assert menu.leave(press) == 2
    cold = g.reboot(g.files)
    for slot, expected in enumerate(("反射+3", "反射+3 ↑", "关")):
        with menu.window(cold, slot, menu.QUEST) as (press, _, panel, text):
            menu.open_list(cold, press, panel, text)
            assert text[group, 2] == expected
            assert menu.leave(press) == 2
    # A weapon change can alter Fortress Z017 without greying the whole row.
    g = skills.start(sdk, {PATH.format(0): record(0, 1 << 16)})
    with menu.window(g, 0) as (press, _, panel, text):
        menu.open_list(g, press, panel, text)
        group = menu.select_label(g, press, panel, text, "要塞")
        for kind in (0, 4, 6, 9, 10, 13, 14, 16, 17, 18):
            g.cpu.mem_write(g.eq + 1236, bytes([kind]))
            press()
            assert text[group, 2] == "要塞+2" + MARK * (kind in (0, 9, 14, 16, 17, 18))
        assert menu.leave(press) == 2
    g = skills.start(sdk, files, missing=0x17C11C)
    with menu.window(g, 1) as (press, _, panel, text):
        menu.open_list(g, press, panel, text)
        assert text[6, 2] == "反射+3" and menu.leave(press) == 2
    # A rejected ammo debit hook must not promote the list label, even when
    # the saved rank and Z016 selection would normally produce the cap.
    files = {PATH.format(0): record(0, 1 << 39)}
    labels = set()
    for missing in (None, 0x2AD4F4):
        g = skills.start(sdk, dict(files), missing=missing)
        with menu.window(g, 0) as (press, _, panel, text):
            menu.open_list(g, press, panel, text)
            group = menu.select_label(g, press, panel, text, "弹丸节约术")
            for kind in (4, 3, 6, 16, 10):
                g.cpu.mem_write(g.eq + 1236, bytes([kind]))
                press()
                expected = "节约达人" + MARK * (not missing and kind in (4, 6, 10))
                assert text[group, 2] == expected, (missing, kind, text[group, 2])
                labels.add(text[group, 2])
            assert menu.leave(press) == 2 and g.files == files
    print("Base +2/+3, preview, cancel, save, disable, reload, weapon swap and missing hook passed")
    return labels


def widths(path, labels):
    # GFD records use 24-unit advances, scaled by Mes_list to 22. The game's
    # original longest label is a ceiling, not a claim about GPU clipping.
    data = path.read_bytes()
    size, _, count = unpack("<III", data[20:32])
    advance = {chr(code): width for code, width in iter_unpack("<I8xB7x", data[-20*count:])}
    width = lambda s: sum(advance[c] for c in s) * 22 / size
    assert width("反射+3 ↑") <= 110
    assert all(width(s) <= width("状态异常无效【多种】") for s in labels)
    print("GU font advances at size 22, reflection", width("反射+3 ↑"),
          "widest marker", max(width(s) for s in labels if s.endswith(MARK)))


if __name__ == "__main__":
    labels = changes(Path(sys.argv[1])) | matrix(Path(sys.argv[1]))
    if len(sys.argv) > 2:
        widths(Path(sys.argv[2]), labels)
