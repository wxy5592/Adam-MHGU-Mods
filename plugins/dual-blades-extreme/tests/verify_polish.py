"""Replay blade polish in the Vita event, GU style, 07 settings and peer packets."""
import argparse
from pathlib import Path
import struct
import sys

from unicorn import arm_const as arm

ROOT = Path(__file__).resolve().parents[1]
PLUGINS = ROOT.parent
sys.path[:0] = [str(PLUGINS / p / "tests") for p in
                ("great-sword-extreme", "mhgu-sdk-runtime", "forntier-skills")]
import verify_style as style
from verify_assets import Machine, MEM
from verify_gs_db_multiplayer import network_scene, replay
from verify_skills import symbols
sys.path.append(str(PLUGINS / "paired-weapons/tests"))
from azure_sdk import use_sdk


def source(path):
    m = Machine(path, thumb=True)
    actor = MEM + 0x4000
    m.put(0x82C3B320, MEM + 0x10000)
    m.put(0x82C3B324, 0)
    m.trap(0x816D5C58, lambda *_: 3)  # Number of socket records
    m.trap(0x81902A2C, lambda *_: 0)  # Ordinary equipment path
    for category, value, count in ((0, 0, 0), (56, 2, 1), (55, 3, 1), (56, 3, 1), (56, 3, 3)):
        record = struct.pack("<8H", 0, 0, category, 0, 0, value, 0, 0)
        m.c.mem_write(actor + 2336, (record * count).ljust(48, b"\0"))
        m.c.mem_write(actor + 2856, b"\0")
        stacks = []
        for _ in range(4):
            m.call(0x811EE130, actor, 15, 0)
            stacks.append(m.c.mem_read(actor + 2856, 1)[0])
        expected = [2, 3, 4, 4] if (category, value) == (56, 3) else [1, 2, 3, 4]
        assert stacks == expected, (category, value, count, stacks)
    print("Vita: event 15, category/parameter and non-stacking passed")


def install_flavor(g, index=3, *, adam_loaded=False):
    root = PLUGINS / "paired-weapons"
    base = 0x9400000
    sites = {0x281F00, 0x2B76D4}
    g.inline_hooks = g.inline_hooks | sites
    g.grid_hooks = g.grid_hooks | sites
    g.put(0x188C76C, style.MANAGER)
    style.select_character(g, 0)
    import components
    if adam_loaded:
        components.load(g)
    else:
        components.prepare(g)
    ex = g.load(root / "paired_weapons.nro", base,
                {"mhgu_sdk_runtime_wait_for_host": lambda *_: 0})
    for fn in ("forge_onLoad", "forge_onInit"):
        g.run(ex[fn], style.MANAGER)
    so = root / "target/armv7a-none-eabi/release/libpaired_weapons.so"
    setter = dict(symbols(so, base))["flavor_set"]
    read = g.get(style.api_for(g, b"frontier::WeaponFlavorV1", b"WFL1"))
    assert g.run(read, index) == 0

    def toggle(on):
        assert g.run(setter, index, int(on)), g.logs[-5:]
        assert g.run(read, index) == on

    return toggle


def check():
    g, _, desc, manager, _, packet, actor, peer, second, _, _ = network_scene(
        11, "dual-blades-extreme", 0x174F2B4)
    gear = g.get(actor + 5060)
    g.cpu.mem_write(gear + 1236, bytes([11]))
    controller = g.style_update(desc)
    inputs = g.alloc(40)
    # Switch from the network fixture's remote-only stubs to local controls.
    for pc in (0x282FD8, 0x2A2560, 0x2E9B7C, 0x2864C4, 0x2A2444, 0x53A06C):
        if pc in g.traps:
            g.cpu.hook_del(g.traps.pop(pc))
    set_action = style.setup_controller(g, actor)
    for pc in (0x2B6E5C, 0x2AD288, 0x2864D4, 0xDD4C4):
        g.stub(pc, lambda *_: 0)
    g.stub(0xDF814, lambda *_: gear)

    def tick(frame):
        g.cpu.mem_write(actor + 1276, struct.pack("<2f", frame + 1, frame))
        g.run(controller, actor, inputs)

    def level(owner):
        # All fixtures have 100 base attack, hence +0.05 per active stack.
        levels = []
        for hand in (12320, 12504):
            hit = owner + hand
            g.put(hit + 12, owner)
            g.put(hit + 48, 0x20)
            g.run(0x169548, hit)
            value, = struct.unpack("<f", struct.pack("<I", g.cpu.reg_read(arm.UC_ARM_REG_S0)))
            n = round((value - 1) * 20)
            assert abs(value - (1 + n / 20)) < 1e-5, value
            levels.append(n)
        assert levels[0] == levels[1]
        return levels[0]

    def polish(who=None):
        set_action(16, 0x8018)
        tick(0)
        if who is not None:
            g.run(0x1FED90, packet, actor, 0)
            assert g.get(packet + 16) >> 16 & 15 == 8
            g.run(0x1FF308, packet, who)
            for frame in (0, 28):
                g.cpu.mem_write(who + 1280, struct.pack("<f", frame))
                g.run(0x282DA8, who)
        tick(28)
        tick(28)  # Repeated sampling must not process event 15 twice.
        return level(actor)

    def finish():
        set_action(1, 0)
        tick(0)
        assert level(actor) == 0

    assert [polish() for _ in range(4)] == [1, 2, 3, 4]
    finish()
    toggle = install_flavor(g)
    assert polish() == 1
    toggle(True)
    assert polish() == 2  # Enabling after the first stack adds no extra.
    finish()
    assert [polish() for _ in range(4)] == [2, 3, 4, 4]
    finish()
    g.files["savedata:/mhgu-sdk-1.json"] = style.character_save({11: 11}, slot=1)
    style.select_character(g, 1)
    assert polish() == 1
    finish()
    style.select_character(g, 0)
    print("GU: no 07, late load, both blades, cap, chain reset and character settings passed")

    process, position = g.alloc(48), g.alloc(64)
    g.put(process + 36, 1)
    g.put(0x1897F78, g.alloc(17600))
    g.stub(0x9FBA6C, lambda *_: 0)
    g.stub(g.originals[0x9FC3D8], lambda _, __, payload, ___:
           g.cpu.mem_write(position, bytes(g.cpu.mem_read(payload, 48))) or 1)

    def snapshot():
        g.run(0x200438, process, actor)
        return bytes(g.cpu.mem_read(position, 48))

    def receive(data, who=peer):
        g.cpu.mem_write(position, data)
        g.run(0x1FFFF4, position, who)

    assert polish(peer) == 2 and level(peer) == 1
    delayed = snapshot()
    receive(delayed)
    receive(delayed)
    assert level(peer) == 2
    # Keep the SDK's live action id/serial and both weapon bits intact.
    # 07 places 74/5 in bits 25..26. All four levels must leave bit 24
    # responsible for the current sharpen chain, even on repeated packets.
    flags, = struct.unpack_from("<I", delayed, 44)
    assert flags & 0x49000000 == 0x49000000
    for azure in range(4):
        for bonus in (0, 1):
            bits = flags & ~0x07000000 | azure << 25 | bonus << 24
            receive(delayed[:44] + struct.pack("<I", bits))
            assert level(peer) == 1 + bonus, (azure, bonus, level(peer))
    toggle(False)
    assert polish(peer) == 3
    receive(snapshot())
    assert level(peer) == 3
    finish()
    assert polish(second) == 1 and level(second) == 1
    receive(snapshot(), second)
    assert level(second) == 1 and level(peer) == 3
    finish()
    # Remove the old occupant and reuse the same actor address.
    g.put(manager + 32, 0)
    g.stub(g.originals[0x282DA8], lambda *_: 0)
    g.run(g.hooks[0x282DA8], actor)
    g.cpu.hook_del(g.traps.pop(g.originals[0x282DA8]))
    g.put(manager + 32, peer)
    assert level(peer) == 0
    toggle(True)
    assert polish(peer) == 2 and level(peer) == 1
    receive(delayed)
    assert level(peer) == 1
    receive(snapshot())
    assert level(peer) == 2
    print("GU: delayed and repeated positions, stale actions, separate peers and slot reuse passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("vita", type=Path)
    parser.add_argument("--great-sword", type=Path, help="also run DB deflection and FX regression")
    args = parser.parse_args()
    use_sdk(style, args.sdk)
    source(args.vita)
    check()
    replay(11, "dual-blades-extreme", 0x174F2B4)
    if args.great_sword:
        import verify_deflection
        style.CONTENT = args.great_sword
        verify_deflection.replay(11, "dual-blades-extreme", 11, 1408)
