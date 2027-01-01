"""Execute GU 1.4 guard settlement with real success/failure branch targets."""
import re
import struct

import menu

from gu_replay import STACK, STOP
from unicorn import arm_const as arm
from verify_style import MANAGER, SAVE, api_for, style_descriptor

sites = {0x2EE5B8, 0x2EE9C4}


def verify(g):
    menu.set_gouhou(g)
    actor, remote, eq = g.actor, g.remote, g.eq
    seen, reactions, commands, bonuses, points = [], [], [], [], []
    original = {p: bytes(g.cpu.mem_read(p, n)) for p, n in
                ((actor, 14000), (remote, 14000), (eq, 1500))}
    old_traps = set(g.traps)
    vt = g.alloc(2240)
    g.cpu.mem_write(vt, bytes(g.cpu.mem_read(g.get(actor), 2240)))

    def virtual(offset, callback):
        fn = g.alloc(4)
        g.put(vt + offset, fn)
        g.stub(fn, callback)

    # Run 2EE508, 2F0670 and 2F2BA0. Replace the virtual recoil/cost effects,
    # the command buffer, and the skill consumer so trigger counts are visible.
    g.stub(g.symbols["skills_on_guard"], lambda owner, *_: seen.append(owner))
    virtual(1412, lambda *_: 0)
    virtual(1416, lambda *_: 12)
    virtual(1420, lambda *_: in_place)
    virtual(1424, lambda a, tier, hit, dmg: reactions.append((a, g.get(dmg))))
    virtual(1428, lambda *_: 0)
    virtual(2164, lambda *_: 7)
    virtual(1140, lambda a, b, c, *_: points.append((a, b, c)))
    g.stub(0x2A609C, lambda *_: 0)
    g.stub(0x2864C4, lambda *_: 1)
    g.stub(0x2EE144, lambda *_: 1)
    g.stub(0x2EDD2C, lambda a, cmd, test, commit:
           commands.append((cmd, test, commit)) or command_success)
    g.stub(0x2A2720, lambda a, bonus, *_: bonuses.append(bonus))
    g.stub(0x17B9C4, lambda *_: 0)
    for a in (actor, remote):
        g.put(a, vt)
        g.put(a + 5068, 1)
        g.cpu.mem_write(a + 5088, struct.pack("<f", 900))
        g.put(a + 12768, 1)

    def incoming(owner=actor, *, kind=1, damage=25, source=0, style=0, guard=True,
                 angle=0, flags=0, weapon=1, until=STOP, expected=1):
        g.cpu.mem_write(eq + 1236, bytes([weapon]))
        g.cpu.mem_write(eq + 1241, bytes([style]))
        g.put(owner + 9488, 16 if guard else 0)
        g.cpu.mem_write(owner + 12820,
                        struct.pack("<HBBHHh", flags, kind, 0, angle, source, damage))
        before = len(seen)
        result = g.run(0x2EE508, owner, until=until)
        if until == STOP:
            assert g.cpu.reg_read(arm.UC_ARM_REG_SP) == STACK and result == expected
        return seen[before:]

    try:
        in_place, command_success = 0, 1
        assert incoming() == [actor]
        # 2EE508 maps types 37/42 and 38/43 to roar reactions 64:80/12.
        for kind in (37, 38, 42, 43):
            assert incoming(kind=kind, damage=0) == [actor]
        assert reactions == [(actor, 25)] + [(actor, 0)] * 4
        assert incoming(remote) == []
        assert incoming(source=0xFFFF) == []
        assert incoming(guard=False, until=0x2EEA2C) == []
        assert incoming(angle=0x8000, until=0x2EEA2C) == []
        assert incoming(flags=0x100, until=0x2EEA2C) == []
        assert incoming(kind=25, until=0x2EEA2C) == []
        in_place = 1
        count = len(reactions)
        assert incoming() == [actor] and len(reactions) == count
        in_place = 0
        assert incoming(style=3, weapon=3) == [actor]
        assert commands == [(77, 1, 1)] and bonuses == [25]
        # Use GU's actual Charge Blade guard point from 11DDDF0, including
        # the 11DDD34 virtual that bypasses ordinary recoil on small hits.
        g.put(vt + 1424, g.get(0x1750D20 + 1424))
        g.put(actor + 13120, 0x20)
        assert incoming(weapon=14, damage=0) == [actor]
        assert points == [(actor, 7, 0xFFFFFFFF)]
        # Adept dodge, Valor sheathe and the Valor dual blades counter
        # share command 71. Only the last skips chip through 11C273C.
        assert incoming(style=3, guard=False, until=0x2EECFC) == []
        assert incoming(style=5, guard=False, flags=0x40, until=0x2EE9D0) == []
        g.put(vt + 1784, g.get(0x174F2B4 + 1784))
        assert incoming(style=5, weapon=11, guard=False, flags=0x40, until=0x2EE9D0) == []
        g.cpu.mem_write(actor + 9478, struct.pack("<H2xH", 16, 82))
        assert incoming(style=5, weapon=11, guard=False, flags=0x40, expected=0) == [actor]
        assert incoming(style=5, weapon=11, guard=False, flags=0x40,
                        source=0xFFFF, expected=0) == []
        command_success = 0
        assert incoming(style=5, weapon=11, guard=False, flags=0x40, until=0x2EEA2C) == []
        assert commands[1:] == [(71, 1, 1)] * 6
        # Keep the real lance's guard methods including recoil. Supply the
        # parent DTI normally linked at game initialization and stub feedback.
        parent = 0x1886DD8 + 16
        old_parent = g.get(parent)
        g.put(actor, 0x174B4F0)
        g.put(parent, 0x1886BB8)
        g.stub(0x19148, lambda *_: 0)
        g.stub(0x53B55C, lambda *_: 0)  # Scene effects during ordinary guard recoil.
        command_success = 1
        try:
            for style in (0, 1, 2, 4, 5):
                for kind, damage in ((1, 25), (37, 0), (38, 0), (42, 0), (43, 0)):
                    for group, slot in ((32, 0), (16, 22)):
                        g.cpu.mem_write(actor + 9478, struct.pack("<H2xH", group, slot))
                        assert incoming(weapon=3, style=style, kind=kind, damage=damage,
                                        source=17) == [actor]
        finally:
            g.put(parent, old_parent)
        print("GU native lance held guard and four roar types passed")
        print("GU guard, zero-damage roars, CB/DB points, Just Guard and exclusions passed")
    finally:
        for addr in set(g.traps) - old_traps:
            g.cpu.hook_del(g.traps.pop(addr))
        for addr, data in original.items():
            g.cpu.mem_write(addr, data)
    if 0x2F0670 in g.hooks:
        verify_parry(g)


def verify_parry(g, long_sword=None):
    """Run with the SDK's real InPlace settlement. No external assets required.

    Pass a matching long_sword_extreme.nro Path for the full guard policy.
    """
    from verify_skills import selected_styles
    g = g.reboot({SAVE: selected_styles(g, {7: 12})})
    menu.set_gouhou(g)
    actor, eq = g.actor, g.eq
    seen = []
    g.stub(g.symbols["skills_on_guard"], lambda owner, *_: seen.append(("reflect", owner)))
    try:
        registry = api_for(g, b"mhgu::StyleRegistryV4", b"SRG4")
        service = api_for(g, b"mhgu::StyleRulesV4", b"SRL4")
        version = 4
    except AssertionError:
        registry = api_for(g, b"mhgu::StyleRegistryV3", b"SRG3")
        service = api_for(g, b"mhgu::StyleRulesV3", b"SRL3")
        version = 3
    if long_sword is None:
        # V3 and V4 both store Style.guard at +60. Model long sword's
        # parry at slot 78 with a 90-degree cone and an on_block callback.
        policy, block, rules = g.alloc(4), g.alloc(4), g.alloc(32)

        def parry(owner, out, *_):
            if g.get(owner + 9488) & 16 == 0:
                return 1
            g.cpu.mem_write(out, struct.pack("<f3I", 8.0, 0, 0, block))
            return 3  # Decision::InPlace

        g.stub(policy, parry)
        g.stub(block, lambda owner, *_: seen.append(("block", owner)))
        desc = style_descriptor(g, 12, 7)
        g.put(desc + 60, policy)
        g.put(rules, 0x4000)
        assert g.run(g.get(registry), desc, 0, 0) == 0
        assert g.run(g.get(service), 12, rules) == 1
    else:
        # The older RegistryV3 + RulesV2 build takes GU's Precise recoil
        # branch, which cannot exercise this InPlace guard replay.
        found = {name.decode() for name in re.findall(
            rb"mhgu::(Style(?:Registry|Rules)V\d+)\x00", long_sword.read_bytes())}
        expected = {f"StyleRegistryV{version}", f"StyleRulesV{version}"}
        assert expected <= found, (
            f"{long_sword.name} uses {sorted(found)}. "
            f"The loaded SDK requires {sorted(expected)} for the InPlace parry replay.")
        ex = g.load(long_sword, 0x9600000)
        for callback in ("forge_onLoad", "forge_onInit"):
            g.run(ex[callback], MANAGER)
    assert g.run(g.get(registry + 4), 7) == 12
    g.put(eq + 1236, 7)
    g.cpu.mem_write(eq + 1241, b"\0")
    g.put(actor, 0x174CF64)
    g.put(actor + 5068, 1)
    import lion
    lion.prepare(g)
    g.put(actor + 12768, 1)
    g.put(actor + 9488, 16)
    g.cpu.mem_write(actor + 9478, struct.pack("<H2xH", 16, 0x804E))
    lion.tick(g)
    g.cpu.mem_write(actor + 12820, struct.pack("<HBBHHh", 0, 37, 0, 0, 1, 0))
    for _ in range(2):
        assert g.run(0x2F2BA0, actor, 0) == 1
    assert not seen
    assert g.run(0x2EE508, actor) == 1
    expected = [("block", actor)] if long_sword is None else []
    assert seen == expected + [("reflect", actor)]
    assert lion.state(g) == (0, 12000, 0)
    assert g.get(actor + 11072) == 0x41000000  # eight units of invulnerability
    assert g.half(actor + 9482) == 0x804E
    print("SDK InPlace parry, repeated probe isolation and one reflection passed")
