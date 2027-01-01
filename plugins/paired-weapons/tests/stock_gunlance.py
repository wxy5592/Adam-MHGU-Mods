"""Style 15 hooks on the retail Frontier NRO, using the unmodified GU regression."""
import importlib.util
import os
from pathlib import Path
import sys
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[3]
GAME = REPO.parent / "MHGURecomp"
PLUGINS = "romfs/nativeNX/plugins"
os.environ.setdefault("MHGU_ROMFS", str(GAME / "data/romfs"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
spec = importlib.util.spec_from_file_location(
    "gunlance_regression", REPO / "plugins/gunlance-extreme/tests/verify_weapon_day.py"
)
regression = importlib.util.module_from_spec(spec)
spec.loader.exec_module(regression)
import verify_gs_db_multiplayer as network
import stock_replay


def day_only(scene, query):
    """Exercise GU Lv5 before loading the optional sigil provider."""
    import struct
    from verify_weapon_day import symbol

    g, _, desc, manager, _, packet, local, peer, _, sender, target = scene
    collision = target[2]
    update = g.style_update(desc)
    inputs = g.alloc(40)
    eq = g.get(local + 5060)
    setter = 0x9400000 + symbol(
        REPO / "plugins/paired-weapons/target/armv7a-none-eabi/release/libpaired_weapons.so",
        b"flavor_set")
    assert not g.run(query, 0x40000000 | 11)  # No sigil component registered.

    def contacts():
        g.put(collision + 8224, 0)
        g.run(g.hooks[0x16ABAC], collision)
        return g.get(collision + 8224)

    def clear():
        for _ in range(15):
            contacts()

    def hit_value():
        hit = contacts()
        assert hit and not g.get(hit + 44)
        return g.half(hit + 56), g.half(hit + 80)

    regression.half(g, eq + 856, 4)
    for day, expected in ((0, (51, 14)), (1, (76, 14)), (0, (51, 14))):
        assert g.run(setter, 8, day)
        assert g.run(0x27C708, local, 28) == 4
        clear()
        g.cpu.mem_write(local + 11138, b"\x01")
        regression.action(g, local, 0x8001)
        g.run(update, local, inputs)
        actual = hit_value()
        assert actual == expected, (day, actual)
        g.exit_controller(update, local)
    regression.half(g, eq + 856, 0)
    # A stale packet can carry more chambers than this family allows.
    # Check both power and cooldown against the old Adam controller.
    peer_eq = g.get(peer + 5060)
    for family, limit, normal, overload in (
            (1, 4, (216, 56), (277, 72)), (2, 5, (288, 72), (370, 92))):
        regression.half(g, peer_eq + 854, family)
        for slot, frame, expected in ((48, 2, normal), (73, 30, overload)):
            for chambers in (limit, 8):
                clear()
                g.put(peer + 13096, 0)
                regression.action(g, sender, 0x8000 + slot)
                g.put(manager + 28, sender)
                g.run(g.hooks[0x1FED90], packet, sender, 0)
                g.put(packet + 16, (g.get(packet + 16) & ~(15 << 16)) | ((7 + chambers) << 16))
                g.put(manager + 28, local)
                g.run(g.hooks[0x1FF308], packet, peer)
                regression.replay_frame(g, peer, 0)
                if slot == 73:
                    g.cpu.mem_write(peer + 1206, b"\x04")
                    regression.replay_frame(g, peer, 58)
                    g.cpu.mem_write(peer + 1206, b"\0")
                regression.replay_frame(g, peer, frame)
                actual = hit_value()
                cooldown, = struct.unpack("<f", g.cpu.mem_read(peer + 13096, 4))
                assert (actual, cooldown) == (expected, 3840.), (family, slot, chambers, actual, cooldown)
    regression.half(g, peer_eq + 854, 0)
    g.put(peer + 13096, 0)
    print("GL without sigils: Lv5 weapon day on/off, peer chamber limits and cooldown passed")


def replay(sdk, controller):
    import components
    original_load = network.load_registered_style
    original_api = regression.api_for
    original_scene = regression.network_scene
    prepare = components.prepare
    installed = False
    scene = None

    def capture(*args, **kwargs):
        nonlocal scene
        scene = original_scene(*args, **kwargs)
        return scene

    def load(g, path, **kwargs):
        assert path.name == controller.name
        return original_load(g, controller, **kwargs)

    def api(g, name, tag):
        nonlocal installed
        result = original_api(g, name, tag)
        if name == b"frontier::WeaponFlavorV1" and not installed:
            additions = stock_replay.activate(g, {15: 0x9200000})
            assert 0x9200000 + 0x15A1C in additions
            installed = True
            day_only(scene, g.get(result))
            components.load(g, [n for n in components.NAMES if n != "weapon-day"])
        return result

    with (patch.object(network, "load_registered_style", load),
          patch.object(regression, "network_scene", capture),
          patch.object(regression, "api_for", api),
          patch.object(components, "prepare", lambda g: prepare(g, ("weapon-day",)))):
        regression.replay(sdk)
    assert installed


def skills(sdk, controller):
    """The release has inlined cooldown and ignition into the local action paths."""
    import struct
    sys.path.insert(0, str(REPO / "plugins/forntier-skills/tests"))
    from verify_fortress import replay as skill, setup, select, write, zetsurin, arm
    from verify_hiden import api

    g = skill.start(sdk)
    a = setup(g)
    peer_eq = g.alloc(1500)
    g.put(g.remote + 5060, peer_eq)
    g.put(peer_eq + 396, g.alloc(1200))
    for eq in (g.eq, peer_eq):
        write(g, eq + 1236, "B", 9)
    _, change, rank = api(g)
    base = 0x9a00000
    exports = g.load(controller, base)
    g.run(exports["forge_onLoad"], skill.MANAGER)
    stock_replay.activate(g, {15: base})
    battle = g.alloc(512)

    def number(addr):
        return struct.unpack("<f", g.cpu.mem_read(addr, 4))[0]

    for fortress in (False, True):
        if fortress:
            select(g, "要塞", "要塞+2")
        write(g, a + 9478, "H2xH", 16, 0x8000 + 109)
        write(g, a + 5, "B", 1)
        write(g, a + 1268, "f", 0.)
        for frame, expected in ((19., 0), (20., 21845 if fortress else 20025), (40., 32768)):
            write(g, a + 1276, "f", frame)
            ptr = g.run(base + 0x6b24, a)
            assert (g.half(ptr) if ptr else 0) == expected, (fortress, frame, ptr)
        for value in range(5):
            assert change(9, value)
            full = rank(9) >= 4
            for expert in (False, True):
                zetsurin.skill(g, 175, expert)
                for actor in (a, g.remote):
                    # The shell table is already decoded. Exercise odd ticks and
                    # the actual calls from Battle::wyvern_fire and tick_ignition.
                    g.cpu.reg_write(arm.UC_ARM_REG_R5, actor)
                    g.cpu.reg_write(arm.UC_ARM_REG_R7, 1203)
                    g.run(base + 0x1298, until=base + 0x1364)
                    fast = actor == a and (full or expert)
                    ticks = 1203 >> fast
                    if actor == a and fortress:
                        ticks = ticks * 4 // 5
                    assert number(actor + 13096) == 2 * ticks, (actor, expert, value, number(actor + 13096), ticks)
                    g.cpu.reg_write(arm.UC_ARM_REG_R4, battle)
                    g.cpu.reg_write(arm.UC_ARM_REG_R5, actor)
                    g.cpu.reg_write(arm.UC_ARM_REG_S20, 0x45160000)
                    g.run(base + 0x187c, until=base + 0x18bc)
                    assert number(battle + 0x10c) == (1200. if fast else 2400.)
                for slot, count, code in ((28, 7, 7 if full or expert else 6),
                                           (30, 8, 0), (31, 8, 0), (30, 7, 7), (6, 7, 6)):
                    write(g, a + 9478, "H2xH", 16, 0x8000 + slot)
                    write(g, a + 11138, "B", count)
                    assert g.run(base + 0x677c, a) == code, (slot, value, expert)
                zetsurin.skill(g, 175, False)
    print("GU: FGB1 shield angles, HID1 cooldown truncation, ignition, artillery and 7/8-round packets passed")


if __name__ == "__main__":
    mods = GAME / "mods"
    sdk = Path(sys.argv[1]) if len(sys.argv) > 1 else mods / "0-mhgu-sdk" / PLUGINS / "mhgu-sdk.nro"
    stock = Path(sys.argv[2]) if len(sys.argv) > 2 else mods / "1-frontier-weapons" / PLUGINS
    controller = stock / "gunlance_extreme.nro" if stock.is_dir() else stock
    replay(sdk, controller)
    skills(sdk, controller)
