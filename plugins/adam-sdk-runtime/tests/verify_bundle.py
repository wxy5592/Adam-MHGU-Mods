"""Read all Adam NROs directly from the verified bundle. No game or save writes."""
import argparse
import json
import re
import struct
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "plugins/forntier-skills/tests"))
sys.path.append(str(ROOT / "plugins/paired-weapons/tests"))
import package_adam as bundle
import verify_runtime as runtime
import adam
import stock_locate
import verify_style

LABELS = ("边境技能", "队友技能特效开关", "武器风味强化", "游戏平衡调整")
SKILLS = (
    "饿狼", "状态异常耐性", "豪放", "反射", "激励", "蓄力威力提升", "弹丸节约术", "喝",
    "吸血", "适应击", "红焰的威光", "巧流", "稳射", "剑神", "缠雷", "拔纳术",
    "不退之构", "巧击", "要塞", "雌伏", "猛进", "熟练", "幕无", "怪奇",
    "空隙", "手练", "狮子奋迅",
)
STEADY_RANKS = ("稳射+1", "稳射+2", "稳射+3")
CONTROLLERS = tuple(name + ".nro" for name in stock_locate.NAMES)
STOCK_SITES = (("great", 14), ("dual", 6), ("long", 19), ("axe", 10),
               ("sns", 14), ("gunlance", 24), ("magnet", 19), ("tonfa", 24))
BRIDGE = "adam-weapon-hooks.nro"
ITEM_HOOKS = {
    0x72F100, 0x2F815C, 0x2F9240, 0x2FAFE4,  # Shop, actions and drinks.
    0x2D38A0, 0x2D4008, 0x2D6700, 0x2D67A8,  # Return ball and whetstone.
}
BOX_SITES = {
    0x146408, 0x7182F4, 0x146CC0, 0x146568, 0x3E6448,  # Equipment sets.
    0x1990DC, 0x199AEC, 0x199D6C, 0x5B8014, 0x3E643C, 0x3E7608,  # Item box.
}
OLD_SAVES = {
    "savedata:/item-vault-0.bin": b"IV01",
    "savedata:/equipment-vault-0.bin": b"EV01",
    "savedata:/itembox_999.bin": b"IBX2",
}


def expected_skills(z, legacy):
    # T196 has no dedicated particle bank. Its title and all three C labels
    # are in the combat provider, not in the renderer or the ZIP's README.
    combat = z.read(f"mods/{bundle.COMBAT}/romfs/nativeNX/plugins/frontier-combat.nro")
    labels = [label.encode("utf8") + b"\0" in combat for label in ("稳射", *STEADY_RANKS)]
    assert all(labels) or not any(labels), ("Incomplete T196 menu", labels)
    effects = f"mods/{bundle.SKILLS}/romfs/nativeNX/effect/frontier_"
    gap, ammo, vampire = (effects + bank + "/particles.pel" in z.namelist()
                          for bank in ("gap", "ammo_save", "vampire"))
    assert gap == ammo and (not gap or vampire), (gap, ammo, vampire)
    assert vampire or legacy, "Missing vampire bank"
    if all(labels):
        assert gap, "T196 requires the complete preceding 26-skill release"
        return SKILLS
    excluded = {"稳射"}
    if not gap:
        excluded.update(("弹丸节约术", "空隙"))
    if not vampire:
        excluded.add("吸血")
    return tuple(name for name in SKILLS if name not in excluded)


def skill_list(g, panel, press, text, slot, first):
    groups = (3, 4, 5, 6, 9, 10, 11, 12)
    assert g.half(panel + 96) == len(g.skill_labels)
    pages = (len(g.skill_labels) + 7) // 8
    for page in range(pages):
        if page:
            press(adam.RIGHT)
        labels = tuple(text[i, 1] for i in groups if text["visible", i])
        assert labels == g.skill_labels[8 * page:8 * (page + 1)], labels
    for _ in range(pages - 1):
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

    # Preview the adjacent vampire / adaptation ranks. T180 moved both to page two.
    start = g.skill_labels.index("适应击") - int("吸血" in g.skill_labels)
    for index in range(start, g.skill_labels.index("适应击") + 1):
        if index == 8:
            press(adam.RIGHT)
        for _ in range((index - g.cpu.mem_read(panel + 89, 1)[0]) % 8):
            press(adam.DOWN)
        row, label = groups[index % 8], g.skill_labels[index]
        assert (text[row, 1], text[row, 2]) == (label, "关")
        press(adam.A)
        assert text[13, 3] == label and text[3, 2] == "关", text
        assert (label + "强化", label + "强化+1") in [
            (text[i, 1], text[i, 2]) for i in groups if text["visible", i]
        ], text
        press(adam.A)
        press(adam.RIGHT)
        assert text[3, 2] == label + "+1", text
        press(adam.B)
        press(adam.B)
        assert text[13, 3] == "边境技能" and text[row, 2] == "关", text

    if "稳射" in g.skill_labels:
        # The lobby fixture starts with a melee weapon for Reflection.
        # Equip a light bowgun for the T196 preview, then restore the fixture.
        weapon = g.bundle_equipment + 1236
        original = bytes(g.cpu.mem_read(weapon, 1))
        before = dict(g.files)
        g.cpu.mem_write(weapon, b"\x06")
        try:
            for _ in range(g.skill_labels.index("稳射") - g.skill_labels.index("适应击")):
                press(adam.DOWN)
            assert (text[9, 1], text[9, 2]) == ("稳射", "关")
            press(adam.A)
            assert (text[13, 3], text[3, 1], text[3, 2]) == ("稳射", "技能等级", "关")
            press(adam.A)
            for rank in STEADY_RANKS:
                press(adam.RIGHT)
                assert text[3, 2] == rank, text
            press(adam.B)
            press(adam.B)
            assert (text[13, 3], text[9, 2]) == ("边境技能", "关")
            assert g.files == before
        finally:
            g.cpu.mem_write(weapon, original)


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
    verify_style.save_character(g, slot)
    assert {path: data for path, data in g.files.items() if path.startswith(
        ("savedata:/item-vault-", "savedata:/equipment-vault-", "savedata:/itembox_999.")
    )} == OLD_SAVES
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


def verify_native_tables(g, manifests):
    """Project class-local w00/w01/w08/w11 rows through the real GU table pass."""
    from verify_equipment_registry import BASE_FNS, LEVEL_FNS, MSG_FNS, make_table_obj

    assert verify_style.api_for(g, b"mhgu::NativeWeaponRegistry", b"NWP1")
    # GU 1.4 weapon/native.rs and equipment/tables.rs. The sEquipData slot
    # differs from the weapon ID after the missing w05.
    layout = {
        0: (0, 137, BASE_FNS[0], LEVEL_FNS[0], MSG_FNS[0]),
        1: (1, 129, (40, 0xF80F0, 0xF812C, 0xF8158), (20, 0xF9A6C, 0xF9AA8, 0xF9AD4),
            (8, 0xFA640, 0xFA67C, 0xFA6A8)),
        8: (7, 110, (40, 0x112640, 0x11267C, 0x1126A8), (24, 0x114080, 0x1140BC, 0x1140E8),
            (8, 0x114D00, 0x114D3C, 0x114D68)),
        11: (10, 126, BASE_FNS[11], LEVEL_FNS[11], MSG_FNS[11]),
    }
    tables = {}
    for path, data in manifests.items():
        if "/table/equipment/weapon/" in path:
            t = json.loads(data)
            if t["weapon"] < 16:
                tables.setdefault(t["weapon"], []).extend(t["equipments"])
    assert tables.keys() == layout.keys()
    equip = g.alloc(600)
    g.put(0x1856B18, equip)
    objects = {}
    for kind, (slot, count, bf, lf, mf) in layout.items():
        b, lv, msg = (make_table_obj(g, fns, n) for fns, n in ((bf, count), (lf, 0), (mf, count)))
        for i in range(count):
            g.put(g.get(b + 108) + i * 40 + 4, i)
        for offset, obj in ((20, b), (34, lv), (48, msg)):
            g.put(equip + 4 * (offset + slot), obj)
        objects[kind] = b, lv, msg
    g.stub(g.trampolines[0x13CC80], lambda *_: 1)
    for _ in range(2):
        assert g.run(0x13CC80, equip) == 1
        for kind, (b, lv, msg) in objects.items():
            assert g.get(b + 100) == g.get(msg + 100) == 1 + max(w["id"] for w in tables[kind]), kind
            assert g.get(lv + 100) == sum(len(w["levels"]) for w in tables[kind]), kind
    for index in range(14):
        for offset in (20, 34):
            ptr = equip + 4 * (offset + index)
            if not g.get(ptr):
                g.put(ptr, g.alloc(128))
    g.run(0x13DDB0, equip)
    total = rows = 0
    for kind, (b, lv, _) in objects.items():
        stride = layout[kind][3][0]
        for w in tables[kind]:
            total += 1
            wid = w["id"]
            base = g.get(b + 108) + wid * 40
            assert g.get(base + 4) == wid
            # sub_13DDB0 subtracts the limit via vtable +144. The axe
            # explicitly sets 0, while the native relics default to 1.
            limit = w.get("limit_level", 1)
            assert g.cpu.mem_read(base + 13, 2) == bytes([len(w["levels"]) - limit, limit]), (kind, wid)
            assert g.cpu.mem_read(base + 21, 1)[0] == w.get("element", 0)
            if stride == 24:
                assert g.cpu.mem_read(base + 22, 1)[0] == w.get("element2", w.get("bin_type", 0))
            for i, row in enumerate(w["levels"]):
                entry = g.get(lv + 108) + stride * (g.half(base + 38) + i)
                assert g.cpu.mem_read(entry + 8, 2) == bytes([wid, i + 1]), (kind, wid, i)
                stats = struct.unpack("<hBbh", g.cpu.mem_read(entry + 12, 6))
                assert stats == tuple(row.get(k, 0) for k in ("attack", "defense", "affinity", "element_value"))
                if stride == 24:
                    assert g.half(entry + 18) == row.get("element_value2", row.get("bin_element_value", 0))
                assert g.cpu.mem_read(entry + (20 if stride == 24 else 18), 1)[0] == row.get("slots", 0)
                rows += 1
    assert (total, rows) == (17, 29)
    print(total, "native weapons,", rows, "levels verified in GU tables after two loads")


def verify_legacy_box(g, manifests):
    """Load all old levels with the full plugin set. The smithy replay checks costs separately."""
    patch = json.loads(manifests["app:/nativeNX/table/equipment/patches/adam_legacy_levels.json"])
    cases = []
    for row in patch["patches"]:
        wid = row["id"]
        cap = len(row["expect"]["levels"])
        for lv in (*range(1, cap + 1), 10, 11, 12, 13, 14, 15, 16):
            shown = cap - 1 if 11 <= lv <= 14 else min(lv, cap)
            cases.append((wid, lv, shown, cap))
    assert len(cases) == 228  # 88 current, 100 mapped, 40 unknown
    instances = {str(i): {"equipment": w, "upgrade": lv - 1}
                 for i, (w, lv, _, _) in enumerate(cases, 1)}
    box = {"instances": instances, "equipped": 1, "next_id": len(cases) + 1}
    g.files[verify_style.SAVE] = json.dumps({
        "version": 2, "slot": 0, "data": {"equipment_box": box}
    }).encode()
    api = verify_style.api_for(g, b"mhgu::WeaponRegistryV9", b"WPN9")
    upgrade, instance = g.get(api + 12), g.get(api + 16)
    out = g.alloc(8)

    def reload():
        verify_style.select_character(g, 1)
        assert not g.run(instance, 1, out)
        verify_style.select_character(g, 0)
        for i, (w, lv, expected, _) in enumerate(cases, 1):
            assert g.run(instance, i, out), (i, w, lv, g.logs[-4:])
            actual = struct.unpack("<IHH", g.cpu.mem_read(out, 8))
            assert actual == (i, w, expected - 1), (w, lv, expected, actual)

    def check_save():
        verify_style.save_character(g)
        stored = json.loads(g.files[verify_style.SAVE])["data"]["equipment_box"]
        assert stored["next_id"] == box["next_id"] and stored["equipped"] == 1
        assert stored["instances"].keys() == instances.keys()
        for key, row in instances.items():
            saved = stored["instances"][key]
            assert saved["equipment"] == row["equipment"] and saved.get("upgrade", 0) == row["upgrade"], (
                key, row, saved)

    reload()
    check_save()
    reload()
    upgraded = 0
    for i, (w, lv, shown, cap) in enumerate(cases, 1):
        if lv <= cap:
            continue
        allowed = 11 <= lv <= 14
        assert bool(g.run(upgrade, i)) == allowed, (w, lv)
        if allowed:
            upgraded += 1
            instances[str(i)]["upgrade"] = cap - 1
            cases[i - 1] = (w, cap, cap, cap)
        print("Legacy WPN9", w, "raw", lv, "shown", shown, "upgraded", allowed)
    assert upgraded == 80
    check_save()
    reload()
    print("20 weapons, 100 aliases, 88 current, 40 unmapped, 80 upgrades, save/reload and slot isolation verified")


def verify_catalog(g, manifests, *, joint=False):
    api = verify_style.api_for(g, b"mhgu::WeaponRegistryV9", b"WPN9")
    base, level, model = (g.get(api + offset) for offset in (24, 28, 32))
    ids = set()
    rows = 0
    for path, data in manifests.items():
        if "/table/equipment/weapon/" not in path:
            continue
        table = json.loads(data)
        if joint and table["weapon"] < 16:
            # Native IDs are class-local. The NWP1 tables are projected
            # during GU table loading, never queried as global WPN9 IDs.
            continue
        for w in table["equipments"]:
            wid = w["id"]
            ptr = g.run(base, wid)
            assert wid not in ids and ptr and g.half(ptr) == wid, wid
            ids.add(wid)
            assert g.half(ptr + 2) == table["weapon"]
            assert g.cpu.mem_read(ptr + 5, 2) == bytes([w.get("element", 0), w.get("element2", 0)])
            assert g.string(g.run(model, wid, 0)) == w["model"]
            archive = g.string(g.run(model, wid, 1))
            assert archive == w.get("archive", table["archive"]), (wid, archive)
            for i, row in enumerate(w["levels"]):
                entry = g.run(level, wid, i)
                keys = ("attack", "element_value", "element_value2", "defense", "affinity",
                        "slots", "sharpness_type", "sharpness_level")
                assert entry and struct.unpack("<hhhBbBBB", g.cpu.mem_read(entry, 11)) == tuple(
                    row.get(k, 0) for k in keys), (wid, i)
                rows += 1
            assert not g.run(level, wid, len(w["levels"]))
    if joint:
        assert (len(ids), rows) == (115, 451), (len(ids), rows)
        verify_native_tables(g, manifests)
    else:
        assert len(ids) == (114 if len(manifests) == 4 else 110)
    print(len(ids), "registered weapons,", rows, "levels and models verified")


def stock_sites(controllers):
    sites = {}
    pattern = r"Site::new\(\s*(0x[0-9a-f]+),\s*\[\s*(0x[0-9a-f]+),\s*(0x[0-9a-f]+)"
    for path, (source, count) in zip(controllers, STOCK_SITES, strict=True):
        text = (stock_locate.ROOT / "src/stock" / (source + ".rs")).read_text("utf8")
        signatures = re.findall(pattern, text)
        assert len(signatures) == text.count("Site::new(") == count, source
        data = path.read_bytes()
        for offset, first, second in signatures:
            pc = int(offset, 16)
            original = struct.pack("<II", int(first, 16), int(second, 16))
            assert data[pc:pc + 8] == original, (path, offset)
            sites[path.name, pc] = original
    assert len(sites) == 130
    return sites


def verify_stock(g, bases, sites):
    # Only the packaged bridge may claim the eight stock controllers.
    bridge = bases[BRIDGE]
    end = bridge + g.get(bridge + 0x24)
    expected = {bases[name] + offset: code for (name, offset), code in sites.items()}
    owned = {pc: dest for pc, dest in g.hooks.items() if bridge <= dest < end}
    touched = {pc for pc in g.hooks if any(bases[name] <= pc < bases[name] + 0x200000
                                          for name in CONTROLLERS)}
    assert touched == owned.keys() == expected.keys(), (len(touched), len(owned), g.logs[-8:])
    assert len(set(owned.values())) == len(expected)
    for pc, original in expected.items():
        resume = g.trampolines[pc]
        assert g.cpu.mem_read(pc, 8) == original
        assert g.cpu.mem_read(resume, 16) == original + struct.pack("<II", 0xE51FF004, pc + 8)


def run(sdk, paths, reverse, purple_path, manifests=None, *, sites=None, skills=SKILLS,
        integrated=False, joint=False, audit=None):
    g = runtime.game()
    g.skill_labels = skills
    if sites:
        query = stock_locate.install(g)
    if integrated:
        from verify_equipment_registry import install_fake_heap
        install_fake_heap(g)
        stock_locate.install(g)
        lang = g.alloc(512)
        g.put(0x188CA48, lang)
        g.cpu.mem_write(lang + 165, b"\x08")
    if manifests:
        g.romfs.update(manifests)
    g.has_hiden = any(p.name == "frontier-combat.nro" and b"adam::HidenV1" in p.read_bytes()
                      for p in paths)
    # Use both ARM instructions at each Forge site, including SaveData::update.
    g.cpu.hook_del(g.traps.pop(0x3E6434))
    # Exercise the native dispatch through the standard SDK's save hook.
    for mode in (0, 1, 2, 3, 4, 5, 6, 8, 10, 11):
        addr = (0x3E6458 + g.get(0x3E6458 + mode * 4)) & 0xFFFFFFFF
        if addr not in g.traps:
            g.stub(addr, g.save_update)
    g.defer_creates = True
    g.files.update(OLD_SAVES)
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
    bases = {path.name: 0xA000000 + i * 0x200000 for i, path in enumerate(paths)}
    assert len(bases) == len(paths)
    host = {"mhgu_sdk_runtime_wait_for_host": lambda *_: 0}
    standard = g.load(sdk, 0x9000000, host)
    order = reversed(paths) if reverse else paths
    exports = [g.load(path, bases[path.name], host) for path in order]
    # Defer the first update until all Forge registrations have initialized.
    for callback in ("forge_onLoad", "forge_onInit", "forge_onUpdate"):
        if callback in standard:
            g.run(standard[callback], runtime.MANAGER)
        if callback == "forge_onInit":
            sdk_box = {pc: g.hooks.get(pc) for pc in BOX_SITES}
        for plugin in exports:
            if callback in plugin:
                g.run(plugin[callback], runtime.MANAGER)
    if integrated:
        print("Forge messages", g.logs, flush=True)
        assert not [s for _, s in g.logs if any(t in s.lower() for t in
                    ("registration failed", "signature mismatch", "refused event", "rejected", "duplicate"))]
        for name, tag in ((b"mhgu::HunterHitExtensionsV1", b"HXE1"),
                          (b"mhgu::HunterHitResolverV1", b"HXR1"), (b"adam::HidenV1", b"HID1"),
                          (b"frontier::WeaponFlavorV1", b"WFL1"), (b"frontier::SnsWaveV1", b"SNW1"),
                          (b"adam::MagnetStarV1", b"MGS1"), (b"adam::AxeHidenFxV1", b"AXF1")):
            assert verify_style.api_for(g, name, tag)
        if joint:
            assert verify_style.api_for(g, b"mhgu::HunterHitAttributesV1", b"HXA1")
            assert 0x9000000 <= g.hooks[0x16DB68] < 0x9200000
            assert 0x17708C not in g.hooks
            assert not any("patch" in msg.lower() and level > 1 for level, msg in g.logs)
        assert {0x170A98, 0x16DC78, 0x169D44} <= g.hooks.keys()
        assert not {0x170AA4, 0x176AD0, 0x1781E4, 0x16DC80}.intersection(g.hooks)
        for pc in (0x170A98, 0x16DC78, 0x169D44):
            assert 0x9000000 <= g.hooks[pc] < 0x9200000, hex(pc)
    if sites:
        assert query.calls
        verify_stock(g, bases, sites)
    if sites or integrated:
        # Another frame must neither register again nor overwrite earlier hooks.
        before = dict(g.hooks)
        for plugin in [standard, *exports]:
            if "forge_onUpdate" in plugin:
                g.run(plugin["forge_onUpdate"], runtime.MANAGER)
        assert before == g.hooks
    if joint or (manifests and not integrated):
        verify_catalog(g, manifests, joint=joint)
    if purple_path:
        if reverse:
            purple.install(g, purple_path)
        purple.verify(g)
    assert {runtime.HOOK, 0x3E6434} <= g.hooks.keys()
    item_base = bases["extra-items.nro"]
    assert {pc for pc, dst in g.hooks.items() if item_base <= dst < item_base + 0x200000} == ITEM_HOOKS
    # Provide a local melee hunter so the skill page allows editing Reflection.
    _, g.bundle_equipment, _ = verify_style.hunters(g)
    visit(g, adam.LOBBY, 0, True)
    visit(g, adam.QUEST, 1, False)
    visit(g, adam.LOBBY, 0, False)
    if joint:
        verify_legacy_box(g, manifests)
    # Older SDKs leave these sites unclaimed. New SDKs own the expansion.
    assert {pc: g.hooks.get(pc) for pc in BOX_SITES} == sdk_box
    assert not g.opened and not g.io_mount
    if sites:
        verify_stock(g, bases, sites)
    if audit is not None:
        owners = {**bases, "mhgu-sdk.nro": 0x9000000}
        if purple_path:
            owners["purple_lib.nro"] = purple.BASE
        # One Frontier renderer publishes SBT1 and owns all three sites.
        # The first successful publisher changes when controller order is reversed.
        shared_fx = {0xA9A280, 0xA9958C, 0xC90380} if integrated else set()
        if shared_fx:
            service = verify_style.api_for(g, b"mhgu::StyleBladeTrailV1", b"SBT1")
            provider, = [n for n in CONTROLLERS if bases[n] <= service < bases[n] + 0x200000]
            assert all(bases[provider] <= g.hooks[pc] < bases[provider] + 0x200000 for pc in shared_fx)
            print("Single model renderer", provider, "reverse", reverse)
        for pc, dest in sorted(g.hooks.items()):
            owner = next((n for n, b in owners.items() if b <= dest < b + 0x200000), "external")
            audit[f"{pc:08X}"] = "mhfz-sdk (SBT1)" if pc in shared_fx else owner
    return set(g.hooks)


def verify_archive(z, legacy, integrated=None):
    if legacy and not integrated:
        # An archived overlay may predate the current component builds.
        raw = bundle.OUT.read_bytes()
        snapshot = bundle.OUT.parent / "基础合集" / (bundle.digest(raw) + ".zip")
        if snapshot.is_file():
            assert snapshot.read_bytes() == raw
            assert bundle.OUT.with_suffix(".zip.sha256").read_bytes() == bundle.checksum_list(
                {bundle.OUT.name: raw})
            contents = {name: z.read(name) for name in z.namelist() if name != bundle.SUMS}
            assert z.namelist() == sorted([*contents, bundle.SUMS])
            assert z.read(bundle.SUMS) == bundle.checksum_list(contents)
            return
    bundle.verify_bundle(integrated=integrated)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--integrated", type=Path, help="verified source-integrated controller ZIP")
    parser.add_argument("--weapons", type=Path, help="matching weapon overlay from package_adam_linked.py")
    parser.add_argument("--audit", type=Path, help="write the hook owner map after both orders pass")
    parser.add_argument("--stock", type=Path, help="1-frontier-weapons/romfs/nativeNX/plugins")
    parser.add_argument("--purple", type=Path)
    parser.add_argument("--expansion", type=Path, help="PR 2031799 replacement ZIP")
    parser.add_argument("--trial", type=Path, help="optional Adam Zinogre trial ZIP")
    args = parser.parse_args()
    if args.weapons and (not args.integrated or args.expansion or args.trial):
        parser.error("--weapons requires --integrated without historical expansion inputs")
    manifests = {}
    if args.trial and not args.expansion:
        parser.error("--trial requires --expansion")
    for package in filter(None, (args.expansion, args.trial)):
        with ZipFile(package) as source:
            if package == args.expansion:
                assert source.read("mods/0-mhgu-sdk/romfs/nativeNX/plugins/mhgu-sdk.nro") == args.sdk.read_bytes()
            for name in source.namelist():
                if "/table/equipment/weapon/" in name and name.endswith(".json"):
                    key = "app:/" + name.split("/romfs/")[1]
                    assert key not in manifests
                    manifests[key] = source.read(name)
    assert len(manifests) == (4 if args.trial else 2 if args.expansion else 0)
    with ZipFile(bundle.OUT) as z, TemporaryDirectory(dir=ROOT / "target") as d:
        paths = []
        # Load in archive order (Adam-0, Adam-1, Adam-2), then in exact reverse.
        entries = [p for p in z.namelist() if p.endswith(".nro")]
        legacy = not any(p.endswith("/" + BRIDGE) for p in entries)
        verify_archive(z, legacy, args.integrated)
        assert entries == sorted(
            f"mods/{comp.folder}/romfs/nativeNX/{file}"
            for comp in bundle.components()
            for file in (["plugins/" + name for name in CONTROLLERS]
                         if legacy and comp.folder == bundle.COMPANIONS else bundle.binaries(comp))
        )
        assert entries[0] == "mods/Adam-0-SDK/romfs/nativeNX/plugins/adam-sdk.nro"
        for entry in entries:
            path = Path(d) / Path(entry).name
            path.write_bytes(z.read(entry))
            paths.append(path)
        assert len(paths) == len(set(paths)) == (18 if legacy else 11)
        controllers, sites = [], {}
        if not legacy:
            stock = args.stock or args.sdk.resolve().parents[4] / "1-frontier-weapons/romfs/nativeNX/plugins"
            controllers = [stock / name for name in CONTROLLERS]
            for path in controllers:
                if not path.is_file():
                    parser.error(f"Missing upstream controller: {path} (check --stock)")
            sites = stock_sites(controllers)
        skills = expected_skills(z, legacy)
        if args.integrated:
            for name in z.namelist():
                if "/table/item/" in name and name.endswith(".json"):
                    manifests["app:/" + name.split("/romfs/")[1]] = z.read(name)
        if args.weapons:
            import package_adam_linked as linked
            with ZipFile(args.weapons) as weapons:
                assert weapons.testzip() is None
                patches = {linked.DUAL, linked.LEGACY, linked.COMPOUND, linked.ELEMENT_PLUGIN,
                           linked.relics.PATCH, linked.names.PATCH}
                expected = linked.ALLOWED | patches | linked.magnet.SHARDS
                assert set(weapons.namelist()) == {linked.PREFIX + k for k in expected} | {
                    "联调说明.txt", "文件校验.sha256"}
                payload = {p: weapons.read(p) for p in weapons.namelist() if p != "文件校验.sha256"}
                assert len(weapons.namelist()) == len(payload) + 1
                assert weapons.read("文件校验.sha256") == bundle.checksum_list(payload)
                assert bundle.digest(bundle.OUT.read_bytes()).encode() in payload["联调说明.txt"]
                for key in sorted(linked.OUTPUT_PLUGINS):
                    path = Path(d) / Path(key).name
                    assert not path.exists()
                    path.write_bytes(payload[linked.PREFIX + key])
                    paths.append(path)
                data = {k: payload[linked.PREFIX + k] for k in linked.TABLES | (patches - {linked.ELEMENT_PLUGIN})}
                assert data[linked.COMPOUND] == linked.compound_patch(data)
                assert data[linked.relics.PATCH] == linked.relics.build_patch()
                assert data[linked.names.PATCH] == linked.names.build_patch(data)
                linked.verify_dual(data)
                assert data[linked.LEGACY] == linked.build_patch(data)
                for key in data:
                    manifests["app:/nativeNX/" + key] = payload[linked.PREFIX + key]
        options = dict(purple_path=args.purple, manifests=manifests, sites=sites, skills=skills,
                       integrated=bool(args.integrated), joint=bool(args.weapons))
        forward, reverse = {}, {}
        hooks = run(args.sdk, paths + controllers, False, audit=forward, **options)
        assert hooks == run(args.sdk, paths + controllers, True, audit=reverse, **options)
        if args.integrated:
            assert forward == reverse, set(forward.items()) ^ set(reverse.items())
        if args.audit:
            args.audit.write_text(json.dumps(forward, indent=2) + "\n", encoding="utf8")
    print(f"{len(paths)} Adam NROs, {len(controllers)} upstream NROs, {len(sites)} controller hooks, "
          f"{len(hooks)} total hook sites, 8 item hooks, unchanged box hooks and legacy saves, "
          f"4 settings pages, {len(skills)} skills, Z018, Z020, 2 menus, 2 load orders passed")


if __name__ == "__main__":
    main()
