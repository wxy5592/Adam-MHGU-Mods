"""Vita's name-row tint and GU quest member panels, with the stock 0 SDK."""
import argparse
import json
from pathlib import Path
import struct
import sys
from unicorn import arm_const as arm

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_menu import BASE, ROOT, MANAGER, SITES, skills
from verify_skills import symbols
from azure_source import Machine, MEM
import verify_style as style
from azure_sdk import selected_styles

# GU weapon, setting, style plugin
CASES = ((0, 9, 'great-sword-extreme'), (1, 6, 'sword-shield-extreme'),
         (2, 759, 'hammer-extreme'),
         (6, 757, 'light-bowgun-extreme'),
         (7, 7, 'long-sword-extreme'), (8, 2, 'switch-axe-extreme'),
         (9, 8, 'gunlance-extreme'), (11, 4, 'dual-blades-extreme'),
         (16, 10, 'magnet-spike'), (17, 5, 'tonfa'))


def pulse(color, tick):
    channels = struct.pack('<I', color)
    amount = abs((tick % 32)-16)
    rgb = bytes(c + (255-c)*amount//16 for c in channels[:3])
    return int.from_bytes(rgb+channels[3:], 'little')


def source(path):
    m = Machine(path, True)
    actor, sp = MEM+65536, MEM+0x3FF000
    m.trap(0x81869E3A, lambda a, k, *_: int(on and (a, k) == (actor, 1)))
    m.trap(0x8114FC34, lambda *_: blocked)
    draws = []

    def draw(*args):
        frame = m.c.reg_read(arm.UC_ARM_REG_SP)
        draws.append(args + struct.unpack("<7I", m.c.mem_read(frame, 28)))
    m.trap(0x81790534, draw)
    colors = struct.unpack('<4I', m.c.mem_read(0x8258C3D8, 16))
    for weapon in range(14):
        m.c.mem_write(actor+3, bytes([weapon]))
        slot = weapon % 4
        m.put(actor+12, slot)
        for on, blocked in ((False, False), (True, True), (True, False)):
            for tick in range(32):
                m.put(0x83A8F6E4, tick)
                for reg, val in ((arm.UC_ARM_REG_SP, sp), (arm.UC_ARM_REG_R8, actor),
                                 (arm.UC_ARM_REG_R9, 43), (arm.UC_ARM_REG_R4, 19)):
                    m.c.reg_write(reg, val)
                m.c.emu_start(0x81788B2F, 0x81788B64, count=500)
                color = colors[slot]
                if on and not blocked:
                    color = pulse(color, tick)
                assert draws.pop() == (3, 129, weapon, 19, 43, 0, 20, 18, 0, 0, color)
    print("Vita 81788950/817B1ABC: fourteen atlas 3:129 frames, 20x18, four player colors, 32 ticks passed")


def replay(args, weapon, bit, name):
    g = style.boot(skills.ELF, None, order=())
    g.grid_hooks |= SITES | {0x6343B8, 0x16C0C0, 0x2AD288, 0x17885C}
    g.inline_hooks |= SITES | {0x56E6A8, 0x634314, 0x634124, 0x2AD288}
    g.put(0x188C76C, MANAGER)
    plugin = next((ROOT.parent / name / "dist" / name / "romfs/nativeNX/plugins").glob("*.nro"))
    # Enhanced SDK plus BSS now exceeds 2 MiB.
    order = [(args.sdk, 0x9000000), (plugin, 0x9500000)]
    if args.live:
        sys.path.append(str(ROOT / "tests"))
        import components
        components.prepare(g)
        order.append((ROOT / "paired_weapons.nro", BASE))
    for path, offset in order:
        api = g.load(path, offset, {"mhgu_sdk_runtime_wait_for_host": lambda *_: 0})
        for cb in ("forge_onLoad", "forge_onInit"):
            if cb in api:
                g.run(api[cb], MANAGER)
        if offset == BASE and "forge_onUpdate" in api:
            g.run(api["forge_onUpdate"], MANAGER)
    if args.live:
        assert 0x6343C0 in g.hooks
        setter = dict(symbols(ROOT / "target/armv7a-none-eabi/release/libpaired_weapons.so", BASE))["flavor_set"]

    def select(extreme):
        if extreme and weapon < 16:
            style_id = {2: 20, 6: 19}.get(weapon) or style.STYLE_IDS[name]
            saved = json.loads(selected_styles({weapon: style_id}))
        else:
            saved = json.loads(style.character_save({}))
        if extreme and weapon >= 16:
            saved['data']['inventory'] = {'instances': {'1': {'equipment': weapon*256+1, 'upgrade': 0}},
                                          'equipped': 1, 'sets': {}}
        g.files[style.SAVE] = json.dumps(saved).encode()
        style.select_character(g, 0)
        if args.live:
            assert g.run(setter, bit, 1)

    actor, eq, peer = style.hunters(g)
    mgr = g.get(0x1885B58)
    eq = mgr + 124
    g.put(actor+5060, eq)
    for a in (actor, peer):
        g.put(a+5068, 1)
        g.put(a+5078, 100)
        g.put(a+28, 0x40000000)  # two GU scene frames per Vita tick
        g.put(a+10116, 2)
    g.put(mgr+32, peer)
    g.cpu.mem_write(eq+1236, bytes([weapon if weapon < 16 else 0]))
    panel, layout, groups, group, nodes, sprite = [
        g.alloc(n) for n in (300, 680, 32, 240, 64, 360)
    ]
    g.put(panel+36, layout)
    g.put(layout+248, groups)
    g.put(layout+664, 7)
    g.put(groups+24, group)
    g.put(group+216, nodes)
    g.put(panel+88, 6)
    g.put(panel+108, 2)
    g.put(0x189FE2C, 2)
    g.put(0x189FE2C+32, 3)
    g.put(nodes+8, sprite)
    g.put(nodes+12, sprite)
    vt, dti, fn, ret = [g.alloc(n) for n in (84, 40, 4, 4)]
    g.put(sprite, vt)
    g.put(vt+20, fn)
    g.put(vt+80, ret)
    g.stub(fn, lambda *_: dti)
    g.stub(ret, lambda *_: 0)
    g.put(dti+28, 0x13)
    g.put(0x21234C4, 0x13)
    stock = g.alloc(64)
    g.put(stock, 12)
    g.put(sprite+120, layout)
    g.put(sprite+256, 12)
    g.put(sprite+260, stock)
    manager, table, load, texture = [g.alloc(n) for n in (4, 56, 4, 240)]
    g.put(0x2126A64, manager)
    g.put(manager, table)
    g.put(table+48, load)
    g.put(texture+80, 1)
    g.put(texture+220, 64)
    g.put(texture+224, 64)
    g.stub(load, lambda *_: texture)
    g.stub(g.originals[0x56E6A8], lambda *_: g.put(sprite+260, stock))
    # Keep the native color writer through A4E0B8. Stub renderer invalidation,
    # HP bar, chat and status overlays. Both SDK equipment hooks remain active.
    for pc in (0xA4DF54, 0x54533C, 0x56E530, 0x63487C, 0x5453BC,
               0x54E344, 0x54E38C, 0x2F7AD8):
        g.stub(pc, lambda *_: 0)
    chat = g.alloc(8)
    g.stub(0x666D08, lambda *_: chat)
    base = 0xA52D649A
    g.put(0x18994E0+8, base)

    def color():
        values = struct.unpack("<4I", g.cpu.mem_read(sprite+164, 16))
        assert len(set(values)) == 1, values
        return values[0]

    def tick(expected):
        g.run(g.hooks[0x634314], panel)
        assert color() == expected, (weapon, hex(color()), hex(expected))

    select(False)
    g.run(g.hooks[0x634124], panel)
    assert color() == base
    tick(base)
    select(True)
    g.run(g.hooks[0x634124], panel)
    descriptor = g.get(sprite+260)
    assert (descriptor != stock) == (weapon >= 16), (weapon, hex(descriptor))
    for i in range(34):
        tick(pulse(base, i) if args.live else base)
        assert g.get(sprite+260) == descriptor
    if args.live:
        assert g.run(setter, bit, 0)
        tick(base)
        assert g.run(setter, bit, 1)
        tick(pulse(base, 0))
        g.put(panel+76, 1)
        tick(base)
        g.put(panel+76, 0)
        tick(pulse(base, 0))
        g.put(mgr+28, 0)
        tick(base)
        g.put(mgr+28, actor)
        tick(pulse(base, 0))
        g.put(actor+5068, 5)
        tick(base)
        g.put(actor+5068, 1)
        tick(pulse(base, 0))
        # A live model may replace the tint or the entire panel sprite.
        # Verify that 07 never restores stale colors to a fresh row.
        original = base
        for base in (0xFFFFFFFF, 0x80FFFFFF, 0x00112233, 0xFF5AB4D0):
            g.put(0x18994E0+8, base)
            g.run(g.hooks[0x634124], panel)
            assert color() == base
            tick(pulse(base, 0))
            tick(pulse(base, 1))
            assert g.run(setter, bit, 0)
            tick(base)
            assert g.run(setter, bit, 1)
        tick(pulse(base, 0))
        gradient = struct.pack("<4I", 0xFF01FF01, 0x774A0000, 0xAAEE6611, 0x654321)
        g.cpu.mem_write(sprite+164, gradient)
        for on in (1, 0, 1):
            assert g.run(setter, bit, on)
            g.run(g.hooks[0x634314], panel)
            assert bytes(g.cpu.mem_read(sprite+164, 16)) == gradient
        g.run(g.hooks[0x634124], panel)
        tick(pulse(base, 0))
        old = sprite
        sprite = g.alloc(360)
        g.cpu.mem_write(sprite, bytes(g.cpu.mem_read(old, 360)))
        g.put(nodes+8, sprite)
        g.put(0x18994E0+8, original)
        g.run(g.hooks[0x634124], panel)
        base = original
        assert color() == base
        tick(pulse(base, 0))
        tick(pulse(base, 1))
        assert g.get(old+164) == 0xFFFFFFFF
    select(False)
    tick(base)
    assert g.get(sprite+260) == stock
    print(f"GU w{weapon:02} {name}: native row, color and SDK binding passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("vita", type=Path)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    source(args.vita)
    for case in CASES:
        replay(args, *case)
