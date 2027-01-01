"""Run w17's built contact submission, the installed SDK and GU's attribute rolls."""
from pathlib import Path
import itertools
import json
from hashlib import sha256
import struct
import sys

from unicorn import UC_HOOK_CODE, arm_const as arm

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
ZIN = ROOT.parent / "zin-weapons"
BASE = 0x9200000
sys.path[:0] = [str(ZIN / "tests"), str(ROOT.parent / "switch-axe-extreme/tests"),
                str(REPO / "tools/tests")]
from standard import use_sdk
from verify_weapon_day import symbol
from verify_packed_release import assets


def shapes():
    archive = assets(ROOT / "dist/tonfa/romfs/nativeNX/arc/frontier/tonfa.arc")
    actions = (ROOT / "target/assets/tonfa.ftfa").read_bytes()
    start, = struct.unpack_from("<I", actions, 12)
    left = set()
    examples = {}
    for shape in range(1, 12):
        blob = archive[rf"player\hit\frontier_tf\melee_{shape}", 0x5653C1B0]
        assert struct.unpack_from("<I", blob, 8)[0] == 3
        for reach in range(3):
            n, p = struct.unpack_from("<2I", blob, 16 + reach * 8)
            joints = [struct.unpack_from("<H", blob, p + 48 * i)[0] for i in range(n)]
            if all(j >> 8 == 0x41 for j in joints):
                left.add(shape)
            assert (shape in (2, 4, 11)) == all(j >> 8 == 0x41 for j in joints)
        for i in range(117):
            if struct.unpack_from("<H", actions, start + 40 * i + 16)[0] == shape:
                examples[shape] = i
                break
    assert left == {2, 4, 11}
    assert set(examples) == {1, 2, 3, 4, 5, 6, 8, 10, 11}
    return examples, left


def replay(sdk, *, dual_patch=None):
    style = use_sdk(sdk)
    examples, _ = shapes()
    g = style.boot((REPO / "mhgu/main.elf").read_bytes(), None, order=())
    # damage_target stubs GU hitstop, not the SDK's shared settlement entry.
    g.inline_hooks |= {0x16DB68}
    g.grid_hooks |= {0x16DB68}
    path = "app:/nativeNX/table/equipment/weapon/w17/"
    g.romfs[path + "tonfa.json"] = (ROOT / "equipment.json").read_bytes()
    g.romfs[path + "adam_zin_tf.json"] = (ZIN / "w17.json").read_bytes()
    if dual_patch is not None:
        g.romfs["app:/nativeNX/table/equipment/patches/adam_dual_attributes.json"] = dual_patch
    for plugin, addr in ((Path(sdk), style.PROVIDER_BASE), (ROOT / "tonfa.nro", BASE)):
        exports = g.load(plugin, addr)
        for cb in ("forge_onLoad", "forge_onInit"):
            g.run(exports[cb], style.MANAGER)
    assert not any("registration failed" in msg.lower() for _, msg in g.logs), g.logs
    strike = BASE + symbol(ROOT / "target/armv7a-none-eabi/release/libtonfa.so",
                           b"5tonfa5media6strike")
    manager, actor, vt = g.alloc(40032), g.alloc(14000), g.alloc(2232)
    eq = manager + 124
    g.put(0x1885B58, manager)
    g.put(manager + 28, actor)
    g.put(actor, vt)
    g.cpu.mem_write(vt, bytes(g.cpu.mem_read(0x174D838, 2232)))
    g.put(actor + 5060, eq)
    g.put(actor + 5068, 1)
    g.put(actor + 5104, 1)
    g.put(actor + 13104, 0x3F800000)
    g.cpu.mem_write(actor + 5078, struct.pack("<2h", 100, 100))
    style.setup_controller(g, actor)
    for addr in (0x3F8398, 0xDF824, 0x887648, 0x887660, 0x2AD288, 0x283060):
        g.stub(addr, lambda *_: 0)
    for addr in (0x13EFD7C, 0x13EFDC4):
        g.stub(addr, lambda dst, n, *_: g.cpu.mem_write(dst, bytes(n)))
    serial = itertools.count(1)
    g.stub(0x16B920, lambda *_: next(serial))
    resource, rvt, load, svt, lookup, group = (g.alloc(n) for n in (32, 64, 4, 72, 4, 16))
    g.put(0x2126A64, resource)
    g.put(resource, rvt)
    g.put(rvt + 48, load)
    g.put(svt + 68, lookup)
    g.put(group + 4, 1)
    g.put(group + 8, g.alloc(4))
    g.put(g.get(group + 8), g.alloc(48))
    g.stub(lookup, lambda *_: group)
    loaded = {}

    def load_hts(_, kind, name, flags):
        assert kind == 0x1857810
        part = g.alloc(112)
        g.put(part, svt)
        g.put(part + 80, 1)
        loaded[part] = int(g.string(name).rsplit("_", 1)[1])
        return part

    g.stub(load, load_hts)
    hits = []

    def observe(cpu, *_):
        owner = cpu.reg_read(arm.UC_ARM_REG_R0)
        snapshot = g.get(owner + 5060)
        hits.append((cpu.reg_read(arm.UC_ARM_REG_R1), loaded[g.get(owner + 12700)],
                     g.get(snapshot + 834), g.get(snapshot + 804)))

    g.cpu.hook_add(UC_HOOK_CODE, observe, begin=0x2B76CC, end=0x2B76CC)
    blades = (actor + 12320, actor + 12504)
    for hit in blades:
        g.run(0x1687A8, hit)

    def equip(eid, upgrade=0):
        saved = json.loads(style.character_save({}))
        saved["data"]["inventory"] = {
            "instances": {"1": {"equipment": eid, "upgrade": upgrade}},
            "equipped": 1, "sets": {},
        }
        g.files[style.SAVE] = json.dumps(saved).encode()
        style.select_character(g, 0)
        g.cpu.mem_write(eq + 28, bytes([7, 0, 1, 0]))
        g.run(0xDEE34, eq + 4)
        g.run(0xE1FE4, eq + 4, actor, 0, 0, 0)
        g.run(0xE6890, eq + 4, actor)
        return tuple(g.run(0x27C708, actor, field) for field in (17, 18, 2, 3))

    table = bytes(g.cpu.mem_read(0x1629CD0, 30))
    assert table.count(1) == 10

    def check(shape, reach, seed, slot, expected, who=actor):
        here = g.get(who + 5060)
        blades = (who + 12320, who + 12504)
        g.cpu.mem_write(who + 9478, struct.pack("<H2xH", 16, 0x8005))
        for i, blade in enumerate(blades):
            g.cpu.mem_write(blade + 5, bytes([int(i != slot)]))
            g.cpu.mem_write(blade + 96, struct.pack("<f", 20. if i != slot else 0.))
        g.cpu.mem_write(who + 9506, struct.pack("<HB", *divmod(seed, 10)))
        old = bytes(g.cpu.mem_read(here + 800, 44))
        g.run(strike, who, examples[shape], 0, 0, 0, reach, 0, 0)
        kinds, values = (struct.unpack_from("<I", old, i)[0] for i in (34, 4))
        assert hits == [(blades[slot], shape, kinds, values)], (hits, shape, slot, kinds, values)
        h = hits.pop()[0]
        actual = g.get(h + 72), g.half(h + 80)
        assert actual == expected, (shape, reach, seed, slot, actual, expected)
        assert g.cpu.mem_read(who + 9508, 1)[0] == seed % 10 + 1
        assert bytes(g.cpu.mem_read(here + 800, 44)) == old
        return h

    assert equip(4356, 6) == (3, 7, 28, 12)
    settle(g, vt, check, table)

    for lv, thunder in enumerate((20, 22, 23, 24, 26, 27, 28)):
        para = 6 + lv
        stats = equip(4356, lv)
        assert stats == (3, 7, thunder, para), (stats, lv, g.logs[-8:])
        for shape in examples:
            for reach in (0, 2):
                for seed in (table.index(0), table.index(1)):
                    check(shape, reach, seed, reach // 2, (68, para) if table[seed] else (64, thunder))
    for slot in (0, 1):
        for seed, proc in enumerate(table):
            for shape in (1, 2):
                check(shape, 0, seed, slot, (68, 12) if proc else (64, 28))
    # A live attack snapshot can differ from the base stats due to skills.
    g.put(eq + 804, 31 | (14 << 16))
    check(1, 2, table.index(1), 1, (68, 14))
    check(4, 2, table.index(1), 0, (68, 14))
    # The SDK rejects a strike after exiting the private action. No leakage.
    g.put(actor + 9478, 1)
    old = bytes(g.cpu.mem_read(eq + 800, 44))
    g.run(strike, actor, examples[2], 0, 0, 0, 2, 0, 0)
    assert not hits and bytes(g.cpu.mem_read(eq + 800, 44)) == old
    # A synthetic two-attribute weapon without the template stays untouched.
    # Only the two old opt-out-free builds combine unmarked equipment.
    both = sha256(Path(sdk).read_bytes()).hexdigest() in {
        "3caad5386dc273f50f74680ef0b975d2e7ac8d6107f2777aa5606cdf30c27024",
        "5b2ca4bbee1aaa161948f91a9460a61dbb09a1b90ab15ee3f87e3d17dbb38f3f",
    }
    for eid in (4353, 4354, 4355):
        assert equip(eid) == (0, 0, 0, 0)
        g.put(eq + 834, 3 | (7 << 16))
        g.put(eq + 804, 30 | (15 << 16))
        for shape in (1, 2):
            check(shape, 2, table.index(1), 0, (68, 15) if both else (64, 30))
    profile(g, manager, vt, check, table)
    print("Tonfa 4356: 7 levels, both forms and contact slots, 30 native rolls, 4353–55 isolated")


def settle(g, vt, check, table):
    from damage_target import damage_target

    monster, status, virtuals, _, collision, credit = damage_target(g, vt)
    for ptr in (monster + 46585, monster + 30290, status + 416):
        g.cpu.mem_write(ptr, b"\1")
    receiver = g.alloc(4)
    g.put(virtuals + 1036, receiver)
    attrs = []
    g.stub(receiver, lambda _, part, kind, raw: attrs.append(
        (kind, g.get(g.cpu.reg_read(arm.UC_ARM_REG_SP)))))
    zone = g.run(0xBAB60, monster, 0)
    g.cpu.hook_del(g.traps.pop(0x173944))
    sphere = struct.pack("<B3x7f", 1, 5., 0., 0., 0., 0., 0., 0.)
    g.cpu.mem_write(collision + 28, sphere)
    g.cpu.mem_write(collision + 8240, sphere)

    def hit(shape, proc, thunder_zone):
        attrs.clear()
        g.cpu.mem_write(zone, bytes([45, 60, 35, 0, 0, 0, thunder_zone, 0]))
        blade = check(shape, 0, table.index(proc), 0,
                      (68, 12) if proc else (64, 28))
        g.put(blade + 28, 0)
        g.run(0x16C0C0, collision, blade, monster)
        damage = g.half(status + 1160)
        assert damage > 0 and credit[-1] == (0, 0, damage), (damage, credit)
        before = g.get(status + 880)
        g.run(0x97DDC, monster)
        assert g.get(status + 880) == before - damage
        g.run(0x9D67C, monster)
        return damage, [(kind, amount) for kind, amount in attrs if kind >= 5]

    for shape in (1, 2):
        for proc in (0, 1):
            normal = hit(shape, proc, 100)
            resisted = hit(shape, proc, 0)
            print("GU hit resolution", shape, proc, normal, resisted)
            assert normal[0] - resisted[0] == 28
            assert [a for a in normal[1] if a[0] == 13] == ([(13, 12)] if proc else [])


def profile(g, manager, vt, check, table):
    # Keep local 4355 equipped and change the independently received profile.
    peer, packet = g.alloc(14000), g.alloc(1472)
    eq = manager + 7004 + 1376
    g.put(peer, vt)
    g.put(peer + 5060, eq)
    g.put(peer + 5068, 1)
    g.put(peer + 5104, 1)
    g.cpu.mem_write(peer + 4177, b"\1")
    g.put(peer + 13104, 0x3F800000)
    g.cpu.mem_write(peer + 5078, struct.pack("<2h", 100, 100))
    for offset in (12320, 12504):
        g.run(0x1687A8, peer + offset)
    g.put(0x18843F0, g.alloc(0x16280))
    g.put(packet + 8 + 28, 7)
    g.stub(0x22D8B4, lambda _, slot, *_rest: slot == 1)
    g.stub(g.originals[0x26E600], lambda dst, src, *_:
           g.cpu.mem_write(dst, bytes(g.cpu.mem_read(src, 1376))))
    g.stub(0x13EFE3C, lambda dst, src, n, *_: g.cpu.mem_write(dst, bytes(g.cpu.mem_read(src, n))))
    for addr in (0x26E580, 0x4D31E8, 0x4D399C, 0x26FC24, 0xE174C, 0x561F44, 0x2861C4):
        g.stub(addr, lambda *_: 0)
    for eid in (4356, 4355):
        g.put(manager + 32, 0)
        g.put(packet + 1400, 0x98000000 | (eid << 1))
        g.run(0x202894, 0, packet, 1)
        g.put(manager + 32, peer)
        g.cpu.mem_write(eq + 28, bytes([7, 0, 1, 0]))
        g.run(0xDEE34, eq + 4)
        g.run(0xE1FE4, eq + 4, peer, 0, 0, 0)
        g.run(0xE6890, eq + 4, peer)
        if eid == 4356:
            assert g.get(eq + 834) == 3 | (7 << 16)
            check(1, 0, table.index(1), 1, (68, 6), peer)
            check(2, 2, table.index(1), 0, (68, 6), peer)
        else:
            assert g.get(eq + 834) == 0
            check(2, 2, table.index(1), 0, (0, 0), peer)
    print("Peer profile 4356 -> 4355 passed with the local player on 4355")


if __name__ == "__main__":
    replay(sys.argv[1], dual_patch=Path(sys.argv[2]).read_bytes() if len(sys.argv) > 2 else None)
