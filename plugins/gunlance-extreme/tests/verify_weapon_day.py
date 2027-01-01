"""Vita type-38 multiplier, GU local shell and remote shell snapshots."""
import struct
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT.parent / p / "tests") for p in
                ("mhgu-sdk-runtime", "great-sword-extreme", "switch-axe-extreme")]
import verify_style
from verify_style import MANAGER, api_for
from verify_assets import Machine, MEM, arm
from verify_sns_gl_multiplayer import action, replay_frame, configure_target, half, number, network_scene


def reference(path):
    m = Machine(path, True)
    c = m.c
    fp, actor, table = MEM + 0x10000, MEM + 0x20000, MEM + 0x30000
    assert struct.unpack("<I", c.mem_read(0x825916BC + 4 * 9, 4)) == (7,)
    m.put(0x82C3B324, actor)
    m.put(actor + 128, actor)
    m.put(fp + 0x20c, actor)
    c.mem_write(actor + 3, b"\x09")
    m.trap(0x81869E3A, lambda *_: table if day else 0)
    m.put(table + 36, 7)
    for day in (0, 1):
        c.reg_write(arm.UC_ARM_REG_SP, MEM + 0x3ff000)
        c.reg_write(arm.UC_ARM_REG_R11, fp)
        c.reg_write(arm.UC_ARM_REG_R4, actor)
        c.mem_write(fp + 32, struct.pack("<6Q", 27, 13, 10, 5, 11, 10))
        c.emu_start(0x81E48839, 0x81E488F4, count=200)
        assert c.reg_read(arm.UC_ARM_REG_PC) == 0x81E488F4
        assert struct.unpack("<6Q", c.mem_read(fp + 32, 48)) == (
            27, 39 if day else 13, 20 if day else 10, 5, 11, 10)
    print("Vita 81E48838 physical fraction only passed")


def blade_reference(path, source):
    sys.path.insert(0, str(ROOT.parents[1] / "tools"))
    from mhfz_dat import load_dat
    data = load_dat(source)
    params, = struct.unpack_from("<I", data, 0x72c)
    m = Machine(path, True)
    actor, hit, work, table = (MEM + n * 0x10000 for n in range(1, 5))
    m.c.mem_write(table, data[params:params + 198*32])
    m.put(work + 996, 1)
    m.trap(0x81818BF8, lambda *_: work)
    m.trap(0x817C3E88, lambda index, *_: table + 32 * index)
    m.trap(0x81817886, lambda *_: int(draw))
    m.trap(0x816D6482, lambda _, kind, value, __: int((kind, value) in flags))
    expected = [(50, 60, 1, 0), (51, 60, 2, 0), (150, 92, 1, 4), (151, 92, 1, 4)]
    assert [row for row in struct.iter_unpack("<4H", m.c.mem_read(0x82585A86, 61*8))
            if row[1] in (60, 92)] == expected
    for row, raw, parameter in ((70, 38, 1), (150, 34, 2)):
        for draw in (0, 1):
            for flags in (set(), {(92, 1)}, {(60, parameter)}, {(60, parameter), (92, 1)}):
                m.put(hit + 4, row << 16)
                m.put(hit + 108, raw)
                m.c.mem_write(hit + 137, bytes([15]))
                m.put(hit + 344, 0)
                m.call(0x816D82B4, actor, hit)
                boosted = (60, parameter) in flags or draw and (92, 1) in flags
                assert struct.unpack("<H", m.c.mem_read(hit + 108, 2))[0] == (raw * 3 // 2 if boosted else raw)
                assert m.c.mem_read(hit + 137, 1)[0] == 15
                assert bool(struct.unpack("<I", m.c.mem_read(hit + 344, 4))[0] & 0x80000) == boosted
    print("Vita w09 60/1, 60/2 and 92/1: matching, draw condition and dedup passed")

    def stack_count(owner, who, kind, value):
        assert (owner, who, kind) == (table, actor, 81)
        m.c.mem_write(value, struct.pack("<h", stacks))
        return int(stacks != 0)

    sizes, = struct.unpack_from("<I", data, 16)
    m.put(0x82BB48C0, work)
    m.put(work + 16, work + 2048)
    m.c.mem_write(work + 2048 + 604, data[sizes + 604:sizes + 606])
    m.trap(0x816D6592, stack_count)
    for basis in (0, 1, 7, 8):
        for stacks in range(5):
            assert m.call(0x816D8640, basis, actor, table) == min(8, basis + min(3, stacks))
    print("Vita w09 81: 0..4 stacks, 27 PC shell rows and nine-level cap passed")
    assert struct.unpack("<6H", m.c.mem_read(0x825909C0, 12)) == (5, 2, 3, 7, 3, 4)
    assert m.c.mem_read(0x824F02FC, 3) == bytes((0, 2, 1))
    for family, limit in enumerate((8, 4, 5)):
        assert struct.unpack("<I", m.c.mem_read(0x824F0594 + 8 * family, 4)) == (limit,)
        for directory in (1676, 1680, 1688, 1692):
            table_at, = struct.unpack_from("<I", data, directory)
            values = struct.unpack_from("<8f", data, table_at + 32 * family)
            assert all(v > 0 for v in values[:limit]) and not any(values[limit:]), values
    print("Vita 75: capacity, burst limits, fire routes and PC power/cooling rows passed")


def detail(g, actor, setter):
    # GU 57F468 builds the page list, 586CE0 draws original family/level,
    # then the real 07 tail can update the two widgets.
    panel, cursor = g.alloc(300), g.alloc(48)
    eq = g.get(actor + 5060)
    g.put(panel + 36, g.alloc(688))
    g.put(panel + 76, cursor)
    g.put(panel + 84, 9)
    g.put(eq + 28, 16 | (3 << 16))
    for pc in (0x57E94C, 0xDB070, 0x54533C, g.originals[0x553B5C], 0x56E530, 0xDC7BC):
        g.stub(pc, lambda *_: 0)
    g.stub(0xDAF18, lambda *_: 1)
    g.stub(0xDC80C, lambda *_: base)
    g.stub(0x55BC4C, lambda _, group, msg, __: msg)
    g.stub(0x560E90, lambda _, color, *__: color)
    widgets = {}
    for pc in (0x56EA08, 0x56FE88, 0x56E6FC):
        g.stub(pc, lambda _, group, part, value, pc=pc: widgets.update({(pc, group, part): value}))
    # Skip unrelated melee widgets, retaining the page dispatcher.
    g.cpu.mem_write(0x57F9BC, struct.pack("<I", 0xEA000000 | ((0x586CE0 - 0x57F9C4) >> 2)))
    g.stub(0x57FF24, lambda *_: 0)
    before = bytes(g.cpu.mem_read(eq, 1000))
    for row, tier, label, base in (
        (313, 1, 279, 4), (314, 2, 281, 4), (315, 3, 280, 4),
        (315, 3, 280, 7), (315, 3, 280, 8), (0, 0, 279, 4)
    ):
        assert g.run(setter, row or 315, int(bool(row)))
        assert g.run(setter, 41 + tier if tier else 44, int(bool(tier)))
        for page in (0, 1):
            widgets.clear()
            g.cpu.mem_write(cursor + 13, bytes([page, 2]))
            g.run(0x57F468, panel, eq + 24, 0, eq, 0, 0x18000, 0, 0)
            if page:
                assert not widgets
                continue
            assert widgets[0x56EA08, 2, 40] == label, widgets
            assert widgets[0x56FE88, 2, 52] == min(9, 1 + base + tier), widgets
            assert widgets[0x56E6FC, 2, 52] == (10 if tier and base < 8 else 0), widgets
        assert before == bytes(g.cpu.mem_read(eq, 1000))
    print("GL detail: three families, Lv5 to Lv8, tint, reset, page isolation and unchanged record passed")


def replay(sdk):
    from verify_weapon_day import symbol
    sys.path.insert(0, str(ROOT.parent / "paired-weapons/tests"))
    from azure_sdk import selected_styles, use_sdk
    use_sdk(verify_style, sdk)
    vt = 0x174E110
    resources = {}
    with patch("verify_gs_db_multiplayer.character_save", selected_styles):
        g, _, desc, manager, _, packet, local, peer, other, sender, target = network_scene(
            9, "gunlance-extreme", vt, resources=resources)
    configure_target(g, target)
    collision = target[2]
    matrix, clock, inputs, process, position = (g.alloc(n) for n in (64, 108, 40, 48, 64))
    g.cpu.mem_write(matrix, struct.pack("<16f", *(float(i % 5 == 0) for i in range(16))))
    g.stub(0xC1628, lambda *_: matrix)
    g.stub(0x53A058, lambda *_: 5001)
    g.stub(0x27E608, lambda who, *_: g.get(who + 5136))
    for pc in (g.get(vt + 508), 0x27C708, 0x2864C4):
        g.cpu.hook_del(g.traps.pop(pc))
    grade, artillery = 4, 0
    g.stub(g.get(vt + 508), lambda *_: grade)
    g.stub(0x2864C4, lambda _, skill, *__: int(artillery == skill))
    g.stub(g.get(vt + 440), lambda *_: 0)
    for actor in (sender, peer, other, local):
        eq = g.get(actor + 5060)
        half(g, eq + 336, 100)
        half(g, eq + 856, 0)
        g.cpu.mem_write(eq + 1236, b"\x09")
        g.cpu.mem_write(actor + 11140, b"\x06")
        g.put(actor + 12, 1)
        g.put(actor + 1172, matrix)
        g.put(actor + 1176, matrix)
    g.put(local + 5068, 1)
    g.put(0x2126764, clock)
    number(g, clock + 104, 2)
    g.stub(g.originals[0x16ABAC], lambda *_: 0)
    g.put(process + 36, 1)
    g.put(0x1897F78, g.alloc(17600))
    g.stub(0x9FBA6C, lambda *_: 0)
    g.stub(g.originals[0x9FC3D8], lambda _, __, data, ___:
           g.cpu.mem_write(position, bytes(g.cpu.mem_read(data, 48))) or 1)
    g.stub(0x65FA04, lambda *_: 0x800)

    def contacts():
        g.put(collision + 8224, 0)
        g.run(g.hooks[0x16ABAC], collision)
        hit, values = g.get(collision + 8224), []
        while hit:
            values.append((g.half(hit + 56), g.half(hit + 80)))
            hit = g.get(hit + 44)
        return sorted(values)

    def fire(actor, slot, rounds, frame=0, chambers=2):
        for _ in range(15):
            contacts()
        if actor == local:
            update = g.style_update(desc)
            g.cpu.mem_write(local + 11138, bytes([rounds]))
            action(g, local, 0x8000 + slot)
            g.run(update, local, inputs)
            hits = contacts()
            g.exit_controller(update, local)
            return hits
        action(g, sender, 0x8000 + slot)
        g.cpu.mem_write(sender + 11138, bytes([rounds]))
        g.put(manager + 28, sender)
        g.run(g.hooks[0x1FED90], packet, sender, 0)
        if slot in (48, 73):
            g.put(packet + 16, (g.get(packet + 16) & ~(15 << 16)) | ((7 + chambers) << 16))
        g.put(manager + 28, local)
        g.run(g.hooks[0x1FF308], packet, actor)
        replay_frame(g, actor, 0)
        if slot == 73:
            g.cpu.mem_write(actor + 1206, b"\x04")
            replay_frame(g, actor, 58)
            g.cpu.mem_write(actor + 1206, b"\0")
        if frame:
            replay_frame(g, actor, frame)
        return contacts()

    g.put(0x188C76C, MANAGER)
    folder = ROOT.parent / "paired-weapons"
    sites = {0x5B91E8, 0x1781E4, 0x71808C, 0x2AD290, 0x16C0C8, 0x178864,
             0x178038, 0x1748B0, 0x29B8D4, 0x27A864, 0x57F558, 0x307F20,
             0x281F00, 0x2B76D4, 0x3015F0, 0x2E0874, 0x2B8F98}
    g.inline_hooks |= sites
    g.grid_hooks = g.grid_hooks | sites | {0x2AD288, 0x16C0C0, 0x17885C}
    g.stub(0x2AD288, lambda *_: 0)
    baseline = fire(local, 1, 1)
    assert baseline == [(27, 5)], baseline
    g.cpu.hook_del(g.traps.pop(0x2AD288))
    base = 0x9400000
    sys.path.append(str(Path(__file__).resolve().parents[2] / "paired-weapons/tests"))
    import components
    components.prepare(g)
    exports = g.load(folder / "paired_weapons.nro", base, {"mhgu_sdk_runtime_wait_for_host": lambda *_: 0})
    for cb in ("forge_onLoad", "forge_onInit", "forge_onUpdate"):
        if cb in exports:
            g.run(exports[cb], MANAGER)
    query = g.get(api_for(g, b"frontier::WeaponFlavorV1", b"WFL1"))
    setter = base + symbol(folder / "target/armv7a-none-eabi/release/libpaired_weapons.so", b"flavor_set")
    g.stub(g.originals[0x2AD288], lambda *_: 0)

    def snapshot(day, receiver=peer):
        assert g.run(setter, 8, day)
        g.put(manager + 28, sender)
        g.run(0x200438, process, sender)
        g.put(manager + 28, local)
        g.run(0x1FFFF4, position, receiver)

    assert not g.run(query, 8)
    snapshot(1)
    assert fire(local, 1, 1) == [(40, 5)]
    assert fire(other, 1, 1) == [(27, 5)]
    assert g.run(setter, 8, 0)
    assert fire(peer, 1, 1) == [(40, 5)]
    assert fire(peer, 30, 5, 50) == [(36, 4)] * 5
    # 30 has no empty variant. The three-bit zero means a full Hiden
    # magazine (8), even when the receiver has stock capacity 6.
    for rounds in (7, 8):
        assert fire(peer, 30, rounds, 50) == [(36, 4)] * rounds
        assert g.cpu.mem_read(peer + 11138, 1)[0] == 0

    assert fire(peer, 34, 2, 50) == [(21, 0), (31, 0)]
    eq = g.get(peer + 5060)
    half(g, eq + 834, 1)
    half(g, eq + 804, 20)
    assert fire(peer, 34, 2, 50) == [(1, 60), (31, 0)]
    assert fire(peer, 59, 3, 2) == [(84, 12)]
    assert fire(peer, 48, 0, 2) == [(285, 40)]
    assert fire(peer, 73, 0, 30) == [(367, 52)]
    grade, artillery = 1, 175
    assert fire(peer, 1, 1) == [(39, 3)]
    snapshot(0)
    assert fire(peer, 1, 1) == [(26, 3)]
    # Use the real shell profiles, with a peer-only FLM1 provider. The previous
    # shots also cover a controller installed without any skill provider.
    lock = g.get(api_for(g, b"adam::GunlanceIgnitionV1", b"GLI1"))
    assert not g.run(lock, local) and not g.run(lock, peer)
    dti, name, api, query_rank = (g.alloc(size) for size in (40, 32, 4, 4))
    g.cpu.mem_write(name, b"adam::FlameV1\0")
    g.cpu.mem_write(dti + 32, b"FLM1")
    g.put(dti + 36, api)
    g.put(api, query_rank)
    rank = 0
    g.stub(query_rank, lambda who, *_: rank if who == peer else 0)
    g.run(0x7AEDCC, dti, name, 0, 0, 0, 0, 0)
    grade, artillery = 4, 0
    # Lv1 raw 40 + floor(100 * .11 * 1.5) = 56. Apply artillery before
    # multiplying by the PC +1676 two-round factor of 3.4, truncating twice.
    for rank, shell, wyvern in ((0, (27, 5), (190, 40)), (1, (32, 5), (244, 40)),
                                (2, (35, 6), (265, 40)), (3, (27, 5), (190, 40))):
        actual = fire(peer, 1, 1), fire(peer, 48, 0, 2)
        assert actual == ([shell], [wyvern]), (rank, actual)
        assert fire(local, 1, 1) == [(27, 5)]
    # A higher native tier survives. Equal bonuses do not multiply twice.
    for rank in (1, 2):
        artillery = 175
        assert fire(peer, 1, 1) == [(35, 5 if rank == 1 else 6)]
        artillery = 61
        assert fire(peer, 1, 1) == [(32 if rank == 1 else 35, 6)]
    rank = 0
    print("GL FLM1 + GLI1: peer shelling, Wyvern Fire, native priority, missing and unknown rank passed")
    print("GL 07: local/peer, skill, sharpness, charged impact/element, burst and three discharges passed")

    g.cpu.hook_del(g.traps.pop(0x2B76CC))
    from unicorn import UC_HOOK_CODE
    flash = g.get(api_for(g, b"frontier::SigilFxV1", b"SFX1")) & ~1
    calls = []
    g.cpu.hook_add(UC_HOOK_CODE, lambda cpu, *_: calls.append(cpu.reg_read(arm.UC_ARM_REG_R0)),
                   begin=flash, end=flash)
    grade, artillery = 4, 0
    for bits in ((), (21,), (22,), (23,), (21, 22, 23), ()):
        for bit in (21, 22, 23):
            assert g.run(setter, bit, int(bit in bits))
        for state, row, raw in ((6, 70, 38), (20, 70, 38), (29, 150, 34),
                                (46, 150, 34), (52, 70, 38), (76, 150, 34)):
            boosted = (21 if row == 70 else 22) in bits or (state in (20, 29) and 23 in bits)
            action(g, sender, 0x8000 + state)
            g.cpu.mem_write(sender + 11138, b"\x03")
            g.put(manager + 28, sender)
            g.run(g.hooks[0x1FED90], packet, sender, 0)
            assert g.get(packet + 16) >> 16 & 15 == (15 if boosted else 11)
            g.put(manager + 28, local)
            g.run(g.hooks[0x1FF308], packet, peer)
            g.put(peer + 12320 + 56, 0)
            calls.clear()
            replay_frame(g, peer, 0)
            if state in (20, 29, 46, 76):
                g.cpu.mem_write(peer + 1206, b"\x04")
                replay_frame(g, peer, 90)
                g.cpu.mem_write(peer + 1206, b"\0")
            actual = g.half(peer + 12320 + 56)
            assert actual == (raw * 3 // 2 if boosted else raw), (bits, state, actual)
            assert set(calls) == ({peer} if boosted else set()), (bits, state, calls)
    print("GL six melee actions: real GU packets and physical contact values passed")

    g.put(0x18843F0, g.alloc(64))
    g.cpu.mem_write(process + 16, bytes([1]))
    g.cpu.hook_del(g.traps.pop(0x227B3C))
    g.stub(0x227B3C, lambda _, kind, *__: process if kind == 6 else 0)
    eq = g.get(local + 5060)
    for bit, expected in ((42, (34, 8)), (43, (41, 10)), (44, (46, 12))):
        assert g.run(setter, bit, 1)
        assert [g.run(query, i) for i in range(42, 45)] == [int(i == bit) for i in range(42, 45)]
        hits = fire(local, 1, 1)
        assert hits == [expected], (bit, hits)
        assert g.run(0x27C708, local, 28) == g.half(eq + 856) == 0
    assert g.get(position + 44) >> 31
    tier_event = g.get(position + 44)
    g.run(0x1FFFF4, position, peer)
    snapshot(1)
    assert g.run(setter, 8, 0)
    # GU's last actual row 4 plus three reaches FZ level 8, then
    # exercise the nine-level cap with an extended equipment fixture.
    half(g, eq + 856, 4)
    max_native = fire(local, 1, 1)
    assert g.run(0x27C708, local, 28) == 4
    half(g, eq + 856, 8)
    assert max_native != [(110, 22)],max_native
    assert fire(local, 1, 1) == [(110, 22)]
    assert g.run(0x27C708, local, 28) == g.half(eq + 856) == 8
    half(g, eq + 856, 0)
    assert g.run(setter, 44, 0)
    assert fire(local, 1, 1) == [(27, 5)]
    assert fire(peer, 1, 1) == [(69, 12)]
    assert fire(other, 1, 1) == [(27, 5)]
    snapshot(0)
    assert fire(peer, 1, 1) == [(27, 5)]
    # Replay the same tier-three timer with Heat Blade active.
    def ignition_element():
        g.put(peer + 12504 + 80, 0)
        fire(peer, 6, 1)
        return g.half(peer + 12504 + 80)
    g.put(position + 44, (tier_event & ~(63 << 25)) | ((((tier_event >> 25) + 4) & 63) << 25) | 15)
    g.run(0x1FFFF4, position, peer)
    base_element = ignition_element()
    assert base_element > 0, base_element
    assert g.run(setter, 44, 1)
    snapshot(0)
    assert ignition_element() == base_element + 6
    assert g.run(setter, 44, 0)
    snapshot(0)
    assert ignition_element() == base_element
    print("GL 81: tiers, day stacking, sender flags, cache isolation, cap, ignition and reset passed")

    # A peer may have a different original family or a stale chamber count.
    # PC +1676/+1688 have zero padding after 8/4/5 valid multipliers.
    eq = g.get(peer + 5060)
    for family, limit in enumerate((8, 4, 5)):
        half(g, eq + 854, family)
        half(g, eq + 856, 7)
        normal = fire(peer, 59, 0, 2)
        assert normal[0][0] > 100, normal
        for slot, frame in ((48, 2), (73, 30)):
            last = fire(peer, slot, 0, frame, limit)
            assert last[0][0] > normal[0][0]
            overflow = fire(peer, slot, 0, frame, 8)
            assert overflow == last, (family, slot, last, overflow)
    print("GL: high-level Wyvern Fire, chamber and overload table limits passed")

    # Change the actual 07 choices on a normal Lv5 gunlance. Retain GU's
    # reload, custom action selection, ammo debit, PEL selectors and damage.
    eq = g.get(local + 5060)
    g.cpu.mem_write(eq + 854, struct.pack("<3h", 0, 4, 5))
    g.cpu.mem_write(local + 11140, bytes([5]))
    g.cpu.mem_write(0x281F08, struct.pack("<II", 0xECBD8B04, 0xE8BD88F0))
    g.cpu.ctl_remove_cache(0x281EF8, 0x281F10)
    for addr in (0x188A0D4, 0x2126F48, 0x1896F5C):
        g.put(addr, g.alloc(128))
    for kind in (0x1889FDC, 0x2125BEC):
        resources[kind] = g.alloc(176)
        g.put(resources[kind] + 80, 1)
    handle = g.alloc(16)
    g.stub(0x3268D8, lambda *_: handle)
    g.stub(0x326C78, lambda *_: 0)
    g.stub(0x3288C4, lambda *_: g.alloc(416))
    visuals = []
    g.stub(0x3267D0, lambda *_: visuals.append(g.get(g.cpu.reg_read(arm.UC_ARM_REG_SP))) or 1)
    routes = list(struct.iter_unpack("<2H", (ROOT / "target/assets/effects/routes.bin").read_bytes()))
    update = g.style_update(desc)
    def transition(*_):
        entry = g.get(g.get(g.get(local + 9384) + 20))
        command = g.get(entry + 8) + 100
        assert g.half(command) == 16
        action(g, local, g.half(command + 2))
        g.cpu.mem_write(local + 5, bytes(1))
        return 1
    g.stub(0x2E9D54, transition)
    def tick(frame, end=0, command=0):
        for offset in (1276, 1280):
            number(g, local + offset, frame)
        g.cpu.mem_write(local + 1206, bytes([4 * end]))
        g.put(inputs + 16, command)
        g.run(update, local, inputs)
    def start(slot):
        action(g, local, 0x8000 + slot)
        g.cpu.mem_write(local + 5, bytes(1))
        tick(0)
    for family, rounds, state, frame, trail, hit in (
        (1, 2, 42, 50, 66, (113, 37)), (2, 3, 43, 40, 68, (81, 23)), (0, 5, 30, 50, 67, (86, 18))
    ):
        assert g.run(setter, 313 + family, 1) and g.run(setter, 44, 1)
        g.run(0x281EF8, local)
        assert struct.unpack("<3h", g.cpu.mem_read(eq + 854, 6)) == (family, 4, rounds)
        assert g.cpu.mem_read(local + 11140, 1)[0] == rounds
        for _ in range(15):
            contacts()
        start(5)
        assert g.cpu.mem_read(local + 11138, 1)[0] == rounds
        start(29)
        tick(39, 1, 4)
        tick(66)
        assert g.half(local + 9482) == 0x8000 + state, (family, g.half(local + 9482))
        visuals.clear()
        tick(frame)
        hits = contacts()
        assert hits == [hit] * rounds, (family, hits)
        assert g.cpu.mem_read(local + 11138, 1)[0] == 0
        first, layers = routes[trail]
        assert all(visuals.count(i) == rounds for i in range(first, first + layers)), visuals
        # Match the actor's real family event to a peer with a two-round
        # base magazine and a different original family.
        assert g.get(position + 44) >> 31
        g.run(0x1FFFF4, position, other)
        snapshot(0, other)
        half(g, g.get(other + 5060) + 856, 4)
        g.cpu.mem_write(other + 11140, bytes([2]))
        remote_burst = fire(other, state, rounds, frame)
        assert remote_burst == [hit] * rounds, (family, remote_burst)
        local_shot = (96, 20), (142, 47), (116, 33)
        remote_shot = fire(other, 1, 1)
        assert remote_shot == [local_shot[family]], (family, remote_shot)
    assert g.run(setter, 313, 0) and g.run(setter, 44, 0)
    g.run(0x281EF8, local)
    print("GL 75 + 81: local sweep, actual ammo, burst damage, PEL layers and peer override passed")
    # GLI1 must describe the current actor and equipment, only while actual
    # ignition owns the edge. A different weapon cannot inherit this lock.
    g.stub(0x29CDFC, lambda _, points, *__: 4 if points == 350 else 2)
    g.put(local + 10100, 250)
    g.put(local + 10104, 350)
    start(28)
    for _ in range(2):
        assert not g.run(lock, local)
        tick(147, 1)
        tick(0)
    assert g.run(lock, local) and not g.run(lock, peer)
    assert g.get(local + 10100) == 350
    g.put(local + 5060, g.get(peer + 5060))
    assert not g.run(lock, local)
    g.put(local + 5060, eq)
    assert g.run(lock, local)
    number(g, local + 28, 7200)
    tick(1)
    assert not g.run(lock, local) and g.get(local + 10100) == 150
    print("GLI1 actual ignition, owner/equipment isolation and expiration cost passed")
    detail(g, local, setter)


if __name__ == "__main__":
    reference(Path(sys.argv[2]))
    if len(sys.argv) > 3:
        blade_reference(Path(sys.argv[2]), Path(sys.argv[3]))
    replay(Path(sys.argv[1]))
