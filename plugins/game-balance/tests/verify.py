"""Run the released balance NRO through the GU 1.4 menu and actual stat entry."""
from contextlib import contextmanager
from pathlib import Path
from zipfile import ZipFile
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "forntier-skills/tests"))
import verify_skills as skills
import adam
import menu
import lion
import lion_stats as stats
from menu import A, B, DOWN, LEFT, RIGHT

SDK = Path(sys.argv[1])
PLUGIN = ROOT / "dist/Adam-2-游戏平衡调整/romfs/nativeNX/plugins/game-balance.nro"
SAVE = "savedata:/adam-game-balance-0.bin"


def install(g):
    ex = g.load(PLUGIN, 0x9A00000)
    for name in ("forge_onLoad", "forge_onInit"):
        g.run(ex[name], skills.MANAGER)


def start(first, files=None):
    g = skills.boot(skills.ELF, None, order=())
    g.files.update(files or {})
    g.put(0x188C76C, skills.MANAGER)
    ex = g.load(SDK, 0x9000000, {"mhgu_sdk_runtime_wait_for_host": lambda *_: 0})
    for name in ("forge_onLoad", "forge_onInit"):
        g.run(ex[name], skills.MANAGER)
    if first:
        install(g)
        assert 0xE3FF8 not in g.hooks
        adam.load(g)
    else:
        adam.load(g)
        assert 0xE3FF8 not in g.hooks
        install(g)
    assert 0xE3FF8 in g.hooks
    skills.select_character(g, 0)
    g.actor, g.eq, g.remote = skills.hunters(g)
    stats.prepare(g)
    return g


@contextmanager
def page(g, slot=0, screen=adam.QUEST):
    with adam.window(g, slot, screen) as (press, owner, panel, text):
        assert press(A) == 1
        press()
        menu.select_label(g, press, panel, text, "游戏平衡调整")
        press(A)
        assert text[13, 3] == "游戏平衡调整"
        yield press, text
        press(B)
        assert text[13, 3] == "Adam模组设置" and press(B) == 2


def standalone():
    g = start(True)
    for n, raw in ((0, 1), (1700, 1600), (241, 241)):
        stats._base(g, g.eq, n)
        g.run(0xE1FE4, g.eq+4, g.actor, 0, 0, 0)
        assert stats._panel(g, g.eq)[0] == raw
    with page(g, screen=adam.LOBBY) as (press, text):
        assert text[3, 2] == "关" and text[5, 2] == "241"
        press(A)
        press(LEFT)
        assert text[4, 2] == "0%" and text[6, 2] == "241"
        press(B)
        assert SAVE not in g.files
        press(A)
        press(LEFT)
        press(A)
        press(DOWN)
        press(A)
        press(LEFT)
        assert text[4, 2] == "-1%" and text[6, 2] == "238"
        for _ in range(80):
            press(0, LEFT)
        assert text[4, 2] == "-100%" and text[6, 2] == "0"
        for _ in range(80):
            press(0, RIGHT)
        assert text[4, 2] == "+1000%" and text[6, 2] == "2651"
        press(LEFT)
        assert text[4, 2] == "+999%"
        press(B)
        assert text[4, 2] == "0%"
        press(A)
        press(LEFT)
        g.fs_failures["write"] = 0x302
        press(A)
        assert "未保存" in text["help"]
        press(A)
    g = start(False, g.files)
    g.run(0xE1FE4, g.eq+4, g.actor, 0, 0, 0)
    assert stats._panel(g, g.eq)[0] == 237 and g.get(g.eq+948) == 2
    with page(g, 1) as (_, text):
        assert text[3, 2] == "关"
    with page(g) as (press, text):
        assert text[4, 2] == "-1%"
        press(A)
        press(LEFT)
        press(A)
        assert text[4, 2] == "400"
        press(DOWN)
        press(A)
        for direction, expected in [(LEFT, "0"), (RIGHT, "1600")]:
            for _ in range(80):
                press(0, direction)
            assert text[4, 2] == expected
        press(B)
    print("Two load orders, stock limits, numeric bounds, failure/retry, cancel and slots passed")


def defaults_and_upgrade():
    # Exact ACF1 record from the previous release after choosing Fixed and
    # confirming 300 in slot 0. Reuse the original checksum to catch ABI changes.
    old = struct.pack("<4s34I", b"ACF1", 0, 1, 1, 300, *([0] * 29), 0x3B5E4341)
    g = start(False, {SAVE: old})
    stats._base(g, g.eq, 520)
    g.run(0xE1FE4, g.eq+4, g.actor, 0, 0, 0)
    assert stats._panel(g, g.eq)[0] == 300
    with page(g) as (_, text):
        assert text[3, 2] == "固定值" and text[4, 2] == "300"
    with page(g, 1) as (press, text):
        assert text[3, 2] == "关"
        press(A)
        press(RIGHT)
        assert text[4, 2] == "400"
        press(RIGHT)
        assert text[4, 2] == "0%"
        press(B)
    assert g.files[SAVE] == old and "savedata:/adam-game-balance-1.bin" not in g.files
    print("Legacy fixed 300 preserved, clean slot starts Off with fixed 400 and relative 0%")


def combined():
    g = skills.start(SDK, paired=ROOT.parent / "paired-weapons/paired_weapons.nro")
    before = dict(g.hooks)
    install(g)
    assert g.hooks == before
    peer = skills.start(SDK)
    stats.prepare(peer)
    stats._refresh(peer)
    send = stats._transport(g)
    lion.prepare(g)
    lion.set_level(g, 3)

    def check(raw):
        expected = (raw, 30, 44, 26)
        assert stats._snapshot(g, g.actor) == stats._panel(g, g.eq) == expected
        assert g.half(g.eq+336) == 240
        send(peer, expected)

    assert stats._refresh(g)[0] == 420
    with page(g) as (press, text):
        press(A)
        press(LEFT)
        check(420)
        press(A)
        check(240)
        press(DOWN)
        press(A)
        for _ in range(80):
            press(0, LEFT)
        press(A)
        check(0)
        g.run(0xE1FE4, g.lion_remote_eq+4, g.remote, 0, 0, 0)
        assert stats._panel(g, g.lion_remote_eq)[0] == 240
        copy = g.alloc(1500)
        g.cpu.mem_write(copy, bytes(g.cpu.mem_read(g.eq, 1500)))
        g.run(0xE1FE4, copy+4, g.actor, 0, 0, 0)
        assert stats._panel(g, copy)[0] == 420
    with page(g) as (press, text):
        press(A)
        press(RIGHT)
        press(A)
        check(420)
        press(A)
        press(RIGHT)
        press(A)
        check(400)
        press(A)
        press(RIGHT)
        press(A)
        check(0)
        press(DOWN)
        press(A)
        for _ in range(50):
            press(RIGHT)
        press(A)
        check(120)
    import kaiki
    sym, _, _ = kaiki.equip_dual(g)
    g.put(g.actor+5104, 3)
    g.put(g.actor+9506, 2)
    hit = g.actor+12320
    g.run(sym["paired_contact"], g.actor, 11, hit, 1)
    assert g.half(g.eq+800) == 110  # (240/2 + 200/2) / 2
    g.run(sym["paired_contact"], g.actor, 11, hit, 0)
    assert g.half(g.eq+800) == 120
    print("420 -> 240 -> 0 -> 420, native packets, isolated previews and separate hand caps passed")


if __name__ == "__main__":
    with ZipFile(ROOT / "dist/Adam-2-游戏平衡调整.zip") as z:
        assert z.read("mods/" + PLUGIN.relative_to(ROOT / "dist").as_posix()) == PLUGIN.read_bytes()
    standalone()
    defaults_and_upgrade()
    combined()
