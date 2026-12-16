"""Read all Adam NROs directly from the verified bundle. No game or save writes."""
import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "plugins/forntier-skills/tests"))
import package_adam as bundle
import verify_runtime as runtime
import adam
import verify_style

LABELS = ("边境技能", "队友技能特效开关", "武器风味强化", "游戏平衡调整")
SKILLS = (
    "饿狼", "状态异常耐性", "豪放", "反射", "激励", "蓄力威力提升", "喝", "剑神",
    "缠雷", "拔纳术", "不退之构", "要塞", "猛进", "熟练", "怪奇", "手练", "狮子奋迅",
)


def skill_list(g, panel, press, text, slot, first):
    groups = (3, 4, 5, 6, 9, 10, 11, 12)
    assert g.half(panel + 96) == len(SKILLS)
    for page in range(3):
        if page:
            press(adam.RIGHT)
        labels = tuple(text[i, 1] for i in groups if text["visible", i])
        assert labels == SKILLS[8 * page:8 * (page + 1)], labels
    press(adam.LEFT)
    press(adam.LEFT)
    assert text[6, 1] == "反射"
    if not first:
        assert text[6, 2] == ("关" if slot else "反射+3 ↑")
        return
    assert text[6, 2] == "关"
    for _ in range(3):
        press(adam.DOWN)
    # The detail page edits base rank. Z020 +1 stays at its default.
    base = "关"
    for expected, summary in (("反射+2", "反射+3"), ("反射+3", "反射+3 ↑")):
        press(adam.A)
        assert text[13, 3] == "反射" and text[3, 2] == base, text
        assert ("反射强化", "反射强化+1") in [
            (text[i, 1], text[i, 2]) for i in groups if text["visible", i]
        ], text
        press(adam.A)
        for _ in range(2 if base == "关" else 1):
            press(adam.RIGHT)
        assert text[3, 2] == expected, text
        press(adam.A)
        press(adam.B)
        assert text[13, 3] == "边境技能"
        assert (text[6, 1], text[6, 2]) == ("反射", summary), text
        base = expected
    # Disabling Z020 clears the marker without lowering the stored base.
    for key, summary in ((adam.LEFT, "反射+3"), (adam.RIGHT, "反射+3 ↑")):
        press(adam.A)
        assert text[3, 2] == base
        for i in groups:
            if text["visible", i] and text[i, 1] == "反射强化":
                break
            press(adam.DOWN)
        else:
            raise AssertionError(text)
        press(adam.A)
        press(key)
        press(adam.A)
        press(adam.B)
        assert text[6, 2] == summary, text


def equipment(g, slot, first):
    g.run(g.equipment_tick)
    assert g.run(0x146408, g.save, 39) == g.stock + 39 * 136
    extra = g.run(0x146408, g.save, 40)
    assert extra and extra != g.stock + 40 * 136
    assert g.run(0x146408, g.save, 65528) == 0
    if first:
        original = bytes(g.cpu.mem_read(g.stock, 40 * 136))
        g.run(0x148044, g.save, 0, 40, runtime.string(g, "Adam"))
        assert g.run(0x147F94, g.save, 0, 40) == 1
        g.cpu.mem_write(extra + 42, b"\x05\x00")
        verify_style.save_character(g, slot)
        assert "savedata:/equipment-vault-0.bin" in g.files
        assert bytes(g.cpu.mem_read(g.stock, 40 * 136)) == original
    elif slot == 1:
        assert g.half(extra + 42) == 65535
    else:
        assert g.half(extra + 42) == 5 and g.cpu.mem_read(extra, 4) == b"Adam"


def weapon_rank(panel, g, press, text, slot, first):
    assert text[3, 1] == "大剑"
    press(adam.A)
    groups = (3, 4, 5, 6, 9, 10, 11, 12)
    count = g.half(panel + 96)
    assert 2 <= count <= len(groups)
    row = groups[count - 1]
    assert text[groups[count - 2], 1] in ("通用纹章", "专用纹章")
    assert text[row, 1] == "秘传"
    assert text[row, 2] == ("关" if first or slot else "剑王")
    for _ in range(count - 1):
        press(adam.DOWN)
    press(adam.A)
    press(adam.RIGHT)
    assert text[13, 3] == "大剑" and g.half(panel + 96) == count
    assert text[row, 2] == ("剑王" if first or slot else "皆传")
    press(adam.A if first else adam.B)
    assert text[row, 2] == ("关" if slot else "剑王")
    press(adam.B)
    assert text[13, 3] == "武器风味强化"


def visit(g, screen, slot, first):
    verify_style.select_character(g, slot)
    equipment(g, slot, first)
    with adam.window(g, slot, screen) as (press, owner, panel, text):
        assert press(adam.A) == 1
        press()
        for i, label in enumerate(LABELS):
            assert text[13, 3] == "Adam模组设置"
            assert tuple(text[n, 1] for n in range(3, 7)) == LABELS
            if i:
                press(adam.DOWN)
            press(adam.A)
            assert text[13, 3] == label, text
            if label == LABELS[0]:
                skill_list(g, panel, press, text, slot, first)
            if label == LABELS[2] and g.has_hiden:
                weapon_rank(panel, g, press, text, slot, first)
            if label == LABELS[-1]:
                if first or slot == 1:
                    assert text[3, 2] == "关"
                    press(adam.A)
                    press(adam.RIGHT)
                    assert (text[3, 2], text[4, 2]) == ("固定值", "400")
                    press(adam.B)
                    assert text[3, 2] == "关"
                    press(adam.A)
                    press(adam.LEFT)
                    assert text[4, 2] == "0%"
                    press(adam.B)
                    assert text[3, 2] == "关"
                    if first:
                        press(adam.A)
                        press(adam.LEFT)
                        press(adam.A)
                        press(adam.DOWN)
                        press(adam.A)
                        press(adam.RIGHT)
                        assert text[4, 2] == "+1%"
                        press(adam.A)
                        assert "savedata:/adam-game-balance-0.bin" in g.files
                else:
                    assert text[4, 2] == "+1%"
            press(adam.B)
            assert text[13, 3] == "Adam模组设置", text
        assert press(adam.B) == 2
        assert g.get(panel) == adam.GAME
        assert press(adam.A) == 1
        press()
        press(adam.A)
        assert text[13, 3] == LABELS[0]
        g.put(runtime.MANAGER + 64, 2)
        assert press() == 2
        assert g.get(panel) == adam.GAME


def run(sdk, paths, reverse, purple_path):
    g = runtime.game()
    g.has_hiden = any(p.name == "frontier-combat.nro" and b"adam::HidenV1" in p.read_bytes()
                      for p in paths)
    # Use both ARM instructions at each Forge site, including SaveData::update.
    g.cpu.hook_del(g.traps.pop(0x3E6434))
    # Exercise the native dispatch and the equipment hook at 0x3E6448.
    for mode in (0, 1, 2, 3, 4, 5, 6, 8, 10, 11):
        addr = (0x3E6458 + g.get(0x3E6458 + mode * 4)) & 0xFFFFFFFF
        if addr not in g.traps:
            g.stub(addr, g.save_update)
    g.defer_creates = True
    g.save = g.alloc(320000)
    g.put(0x1856FE8, g.save)
    g.stock = g.save + 254028
    for i in range(40):
        g.cpu.mem_write(g.stock + i * 136 + 42, b"\xff" * 14)
    hook = g.hook

    def install(ret, addr, dest, orig):
        assert not any(abs(a - addr) < 8 for a in g.hooks), (hex(addr), hex(dest))
        g.grid_hooks = g.grid_hooks | {addr}
        g.inline_hooks = g.inline_hooks | {addr}
        return hook(ret, addr, dest, orig)

    g.hook = install
    if purple_path:
        import purple
        if not reverse:
            purple.install(g, purple_path)
    runtime.nro(g, sdk, 0x9000000)
    order = list(enumerate(paths))
    if reverse:
        order.reverse()
    host = {"mhgu_sdk_runtime_wait_for_host": lambda *_: 0}
    exports = [g.load(path, 0xA000000 + i * 0x200000, host) for i, path in order]
    g.equipment_tick = next(ex["forge_onUpdate"] for (_, path), ex in zip(order, exports)
                            if path.name == "equipment-vault.nro")
    # Defer the first update until all Forge registrations have initialized.
    for callback in ("forge_onLoad", "forge_onInit", "forge_onUpdate"):
        for plugin in exports:
            if callback in plugin:
                g.run(plugin[callback], runtime.MANAGER)
    if purple_path:
        if reverse:
            purple.install(g, purple_path)
        purple.verify(g)
    assert {runtime.HOOK, 0x146408, 0x7182F4, 0x3E6434, 0x3E643C, 0x3E6448} <= g.hooks.keys()
    # Provide a local melee hunter so the skill page allows editing Reflection.
    verify_style.hunters(g)
    visit(g, adam.LOBBY, 0, True)
    visit(g, adam.QUEST, 1, False)
    visit(g, adam.LOBBY, 0, False)
    assert not g.opened and not g.io_mount
    return set(g.hooks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--purple", type=Path)
    args = parser.parse_args()
    bundle.verify_bundle()
    with ZipFile(bundle.OUT) as z, TemporaryDirectory(dir=bundle.OUT.parent) as d:
        paths = []
        # Load in archive order (Adam-0, Adam-1, Adam-2), then in exact reverse.
        entries = [p for p in z.namelist() if p.endswith(".nro")]
        assert entries == sorted(
            f"mods/{comp.folder}/romfs/nativeNX/{file}"
            for comp in bundle.components() for file in bundle.binaries(comp)
        )
        assert entries[0] == "mods/Adam-0-SDK/romfs/nativeNX/plugins/adam-sdk.nro"
        for entry in entries:
            path = Path(d) / Path(entry).name
            path.write_bytes(z.read(entry))
            paths.append(path)
        assert len(paths) == len(set(paths)) == 19
        hooks = run(args.sdk, paths, False, args.purple)
        assert hooks == run(args.sdk, paths, True, args.purple)
    print(f"{len(paths)} NROs, {len(hooks)} hook sites, equipment save and reload, "
          "4 settings pages, 17 skills, Z020, 2 menus, 2 load orders passed")


if __name__ == "__main__":
    main()
