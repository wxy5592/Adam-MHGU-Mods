"""Replay E252/E525/E529 with GU 1.4, the installed SDK and XR Accel Axe in memory."""
import argparse
import json
from pathlib import Path
import struct
import sys

from unicorn import UC_HOOK_CODE, arm_const as arm

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_skills import ROOT, start
from verify_style import (
    CHANGE_ACTION, INIT_HUNTER, MANAGER, SAVE, WEAPON_DISPATCH,
    api_for, character_save, select_character, setup_controller,
)
from damage_target import damage_target
import kenshin
import lion
from lion import settle_body, state, tick, write
import menu

sys.path[:0] = [str(ROOT.parent / "magnet-spike/tests"), str(ROOT.parents[1] / "tools/tests")]
from verify_inputs import NativePad
from verify_packed_release import KINDS, assets


def preload(g, actor, arc):
    # Parse the real HTS data in GU and emulate the resource manager's
    # rMotionList headers, request tables and ready flags.
    for addr in (0x7AF37C, 0x7AF3A0):
        g.stub(addr, g.alloc)
    getter = g.alloc(4)
    g.stub(getter, lambda shape, index, *_: g.get(g.get(shape + 104) + 4 * index))
    shapes = {}
    for (name, kind), data in arc.items():
        if kind == KINDS[".hts"]:
            obj, raw, vt = (g.alloc(n) for n in (112, len(data), 72))
            g.cpu.mem_write(raw, data)
            g.put(obj, vt)
            g.put(vt + 68, getter)
            g.put(obj + 80, 1)
            g.put(obj + 100, raw)
            assert g.run(0x16A1D8, obj) == 1
            shapes[name] = obj
    manager, vt, load, release = (g.alloc(n) for n in (128, 64, 4, 4))
    g.put(manager, vt)
    g.put(vt + 48, load)
    g.put(vt + 60, release)
    g.stub(release, lambda *_: 0)
    g.put(0x2126A64, manager)

    def resource(_, kind, path, flags):
        name = g.string(path)
        assert flags == (1 if kind in (0x2125210, 0x1857810) else 2)
        if kind == 0x1857810:
            return shapes[name]
        obj = g.alloc(228)
        g.put(obj + 80, 1)
        if kind == 0x2124DF0:
            assert name == r"arc\xr\accel_axe"
        elif kind == 0x2125210:
            data = arc[name, KINDS[".lmt"]]
            count, = struct.unpack_from("<H", data, 6)
            header = g.alloc(8 + 4 * count)
            g.cpu.mem_write(header, data[:8 + 4 * count])
            g.put(obj + 100, header)
        elif kind == 0x2125BEC:
            data = arc[name, KINDS[".srqr"]]
            count, = struct.unpack_from("<I", data, 8)
            rows = g.alloc(132 * count)
            g.cpu.mem_write(rows, data[52:52 + 132 * count])
            g.put(obj + 104, count)
            g.put(obj + 108, rows)
        elif kind == 0x21255D0:
            assert (name, KINDS[".tex"]) in arc
            g.put(obj + 220, 1280)
            g.put(obj + 224, 1024)
        else:
            assert kind == 0x1889FDC and (name, KINDS[".pel"]) in arc
        return obj

    g.stub(load, resource)
    g.put(0x1896F5C, g.alloc(512))
    g.stub(0x4EEAA4, lambda *_: 1)
    assert g.run(g.hooks[INIT_HUNTER], actor) == 7
    return shapes


def equip_axe(g, weapon=4865, upgrade=0):
    save = json.loads(character_save({}))
    save["data"]["inventory"] = {"instances": {"1": {"equipment": weapon, "upgrade": upgrade}},
                                 "equipped": 1, "sets": {}}
    g.files[SAVE] = json.dumps(save).encode()
    select_character(g, 0)
    registry = api_for(g, b"mhgu::WeaponRegistryV9", b"WPN9")
    assert g.run(g.get(registry + 4)) == 0x10012
    g.eq = g.get(0x1885B58) + 124
    g.put(g.actor + 5060, g.eq)


def sharpness_panel(g):
    # Run GU's complete pause-detail caller and the SDK's replacement widget.
    # Supply a unit-scale strip, intercept the +N text and the seven endpoints.
    panel, layout, parent = g.alloc(320), g.alloc(720), g.alloc(600)
    g.put(panel + 36, layout)
    g.put(panel + 80, 0x8000)
    g.put(panel + 84, 9)
    write(g, panel + 192, "f", 450.)
    g.put(0x1899220, g.alloc(120))
    tables, row = g.alloc(320), g.alloc(24)
    g.put(0x1856B18, tables)
    g.put(tables + 252, row)
    write(g, row + 4, "7H", 50, 90, 150, 220, 300, 390, 450)
    g.stub(0x13F290, lambda *_: row)
    g.stub(0x13EFDD0, lambda dst, src, size, *_: g.cpu.mem_write(dst, bytes(g.cpu.mem_read(src, size))) or dst)
    g.stub(0x65CB48, lambda *_: panel)
    g.stub(0x57F5AC, lambda *_: g.put(panel + 248, 1) or 55)
    for addr in (0x55BC4C, 0x56E808, 0x56E530, 0x545CE8, 0x545C78, 0x56E6FC):
        g.stub(addr, lambda *_: layout)
    for addr in (0x552988, 0x26E580, 0x26E50C, 0x56EDB0, 0x54533C, 0xE1964, 0xE1BBC, 0xE1E7C,
                 0xE1FE4, 0x4D0720, 0x57EE34, 0x553B5C, 0x56E528, 0x56EA08, 0x56FE88, 0x56E6A8,
                 0x56FDE0, 0x586398, 0x586574, 0x56E538, 0x560E5C):
        g.stub(addr, lambda *_: 0)
    marker, widths = [], []
    g.stub(0x56FFAC, lambda *_: marker.append(g.get(g.cpu.reg_read(arm.UC_ARM_REG_SP))))
    g.stub(0x546AFC, lambda *_: widths.append(struct.unpack("<f", struct.pack("<I", g.cpu.reg_read(arm.UC_ARM_REG_S0)))[0]))

    def check(expected, label):
        marker.clear()
        widths.clear()
        g.run(0x674880, parent)
        assert marker == label and len(widths) == 7 and widths[-1] == expected, (marker, widths)

    return check


def handicraft(sdk, axe, carrier, weapon=4865, upgrade=0):
    g = start(sdk)
    ex = g.load(axe, 0x9500000)
    for name in ("forge_onLoad", "forge_onInit"):
        g.run(ex[name], MANAGER)
    equip_axe(g, weapon, upgrade)
    a, eq = g.actor, g.eq
    vt, town = g.alloc(2240), g.alloc(4)
    g.cpu.mem_write(vt, bytes(g.cpu.mem_read(0x174D838, 2240)))
    g.put(a, vt)
    dti = g.get(vt + 20)
    g.stub(town, lambda *_: 0)
    for addr in (0x13EFDC4, 0x13EFD7C):
        g.stub(addr, lambda dst, size, *_: g.cpu.mem_write(dst, bytes(size)))
    write(g, eq + 1236, "B", carrier)
    g.run(0x26FD90, eq, a)
    check = sharpness_panel(g)
    g.put(a + 5068, 1)
    write(g, a + 4, "B", 1)
    write(g, a + 5078, "h", 100)
    g.stub(0x27B918, lambda *_: 0)

    def initialize(expected):
        # 26FC24 loads the XR stats, then GU writes max, current and color.
        g.cpu.reg_write(arm.UC_ARM_REG_R4, a)
        g.run(0x29B830, until=0x29B8C0)
        assert g.get(a + 10104) == g.get(a + 10100) == expected

    capped = weapon != 4865
    initialize(450 if capped else 375)
    # Village confirmation updates cEquip and its detail without a quest gauge.
    g.put(vt + 20, town)
    g.put(a + 5068, 0)
    g.put(a + 10104, 0)
    g.put(a + 10100, 0)
    menu.set_kenshin(g)
    assert g.get(a + 10104) == g.get(a + 10100) == 0
    maximum = 450 if capped else 425
    check(maximum, [] if capped else [2])
    g.put(vt + 20, dti)
    g.put(a + 5068, 1)
    initialize(maximum)
    assert kenshin.wear(g, -3, 1) == -3 and g.get(a + 10100) == maximum - 3
    check(maximum, [] if capped else [2])
    g.put(eq + 1292, g.remote)
    check(450 if capped else 375, [])
    print(f"XR {weapon} carrier {carrier}: E525 max {maximum}, debit and pause detail passed")


def hunt(sdk, axe):
    g = start(sdk)
    # Observe the weapon's own HUD service. Leave its melee observer and
    # the SDK's contact submission in place for the native damage replay.
    meters = []
    register = g.get(api_for(g, b"mhgu::WeaponMeter", b"WMTR"))
    probe = g.cpu.hook_add(UC_HOOK_CODE, lambda c, *_: meters.append(c.reg_read(arm.UC_ARM_REG_R1)),
                           begin=register, end=register)
    ex = g.load(axe, 0x9500000)
    for name in ("forge_onLoad", "forge_onInit"):
        g.run(ex[name], MANAGER)
    g.cpu.hook_del(probe)
    assert len(meters) == 1
    sample = g.alloc(400)

    def meter():
        g.run(meters[0], sample, g.actor)
        return g.half(sample), g.cpu.mem_read(sample + 8, 1)[0]

    equip_axe(g)
    a = g.actor
    g.put(a + 240, g.alloc(128))
    g.put(a + 5104, 1)
    g.put(a + 10068, 3)
    vt = g.alloc(2224)
    g.cpu.mem_write(vt, bytes(g.cpu.mem_read(0x174D838, 2224)))
    g.put(a, vt)
    menu.set_enabled(g, True)
    menu.set_gouhou(g)
    lion.prepare(g)
    assert g.run(0x2F1918, a, 43, 1, 1) == 1

    # Supply the scene, action change, renderer, libc and audio facilities.
    g.stub(0x65FA04, lambda *_: 0x800)
    set_action = setup_controller(g, a)
    for addr in (0x2A8B34, 0x27D5C4, 0x3A5ED0, 0x5584A0, 0x27FE18, 0x27DB78, 0x887648, 0x887660):
        g.stub(addr, lambda *_: 0)
    idle = g.alloc(4)
    g.put(vt + 792, idle)
    g.stub(idle, lambda *_: 0)
    g.put(0x188C670, g.alloc(27704))
    g.stub(g.originals[CHANGE_ACTION], lambda _, group, slot, flags: set_action(group, slot) or 1)
    for addr in (0x2B6E94, 0x2B6E5C):
        g.stub(addr, lambda *_: set_action(1, 0))
    for addr in (0x13EFDC4, 0x13EFD7C):
        g.stub(addr, lambda dst, size, *_: g.cpu.mem_write(dst, bytes(size)))
    g.stub(g.originals[INIT_HUNTER], lambda *_: 7)
    set_action(1, 0)
    shapes = preload(g, a, assets(axe.parents[1] / "arc/xr/accel_axe.arc"))
    # GU and the actual SDK fill the cEquip base from the installed w18 table.
    g.run(0xDEE34, g.eq + 4)
    assert struct.unpack("<7h", g.cpu.mem_read(g.eq + 336, 14)) == (220, 20, 9, 5, 0, 30, 0)
    g.run(g.symbols["lion_refresh"], a)
    dti = g.run(g.get(vt + 20))
    g.put(0x1898674, g.get(dti + 4))
    for hit in (a + 12320, a + 12504):
        g.run(0x1687A8, hit)
    pad = NativePad(g, a)

    def action(held, expected, clip):
        if held is None:
            # Start at the registered action boundary without the meter/input prerequisite.
            set_action(16, 0x8000 + expected)
        else:
            set_action(1, 0)
            g.put(a + 10057, 1)
            # R+A is recognized on the second held sample by the XR build.
            for key in ((0, held, held) if held == 0x140 else (0, held)):
                pad.poll(key)
                pad.dispatch()
        assert (g.half(a + 9478), g.half(a + 9482)) == (16, 0x8000 + expected)
        g.run(WEAPON_DISPATCH, a)
        assert g.half(a + 1204) == clip

    return g, shapes, action, meter


def evade(g, shapes, duration):
    # One live, intersecting monster strike throughout the invulnerable frames.
    a, scene, body = g.actor, g.collision, g.alloc(184)
    assert struct.unpack("<f", g.cpu.mem_read(a + 11072, 4)) == (duration,)
    write(g, scene + 28, "B3x7f", 2, 10, 0, 0, 0, 0, 30, 0)
    g.put(scene + 8224, body)
    write(g, scene + 8240, "B3x7f", 1, 10, 0, 0, 0, 0, 0, 0)
    g.put(scene + 10288, 1)
    write(g, body + 5, "BxBB", 1, 7, 1)
    write(g, body + 16, "B", 1)
    write(g, body + 52, "H2xHB", 77, 25, 1)
    g.put(body + 12, g.enemy)
    write(g, body + 96, "f", 40)
    write(g, body + 109, "B", 2)
    g.put(body + 132, shapes[r"player\hit\xr_ax\melee_1"])
    tick(g)
    tick(g)
    assert state(g)[1] == 0
    write(g, a + 11072, "f", 0.)
    tick(g)
    assert state(g)[1] == 12000
    return body


def guard(sdk, axe):
    g, shapes, action, _ = hunt(sdk, axe)
    a = g.actor
    action(0x140, 13, 1421)
    body = evade(g, shapes, 28.)
    action(None, 12, 1420)
    write(g, a + 1280, "ff", 50., 200.)
    g.run(WEAPON_DISPATCH, a)
    assert g.get(a + 11072) == 0
    point, damage, special = (g.alloc(n) for n in (16, 4, 4))
    g.stub(0x16DA88, lambda *_: 0)  # fixed incoming direction
    write(g, g.get(g.enemy + 5160) + 438, "H", 1)
    reflected = []
    g.stub(g.symbols["frontier_reflect"], lambda actor, *_: reflected.append(actor))
    write(g, a + 1280, "f", 164.)
    assert not (g.get(a + 9488) & 16)
    g.put(damage, 25)
    g.put(special, 1)
    for angle in (0, 0x8000):
        assert g.run(0x2F2BA0, a, angle) == 1
    assert g.run(0x2F0670, a, 1, damage, special) == 1
    assert (g.get(damage), g.get(special)) == (5, 0)
    assert state(g) == (0, 12000, 0) and not reflected

    # Serial 77 already counted as a dodge. The next serial pays once even
    # if GU accepts it twice. Count actual guard events independently.
    for i, (serial, expected) in enumerate(((77, 12000), (78, 24000), (78, 24000), (79, 36000))):
        write(g, body + 52, "H", serial)
        tick(g)
        before = state(g)
        settle_body(g, g.collision, body, a, point)
        assert g.half(a + 12826) == 1 and state(g) == before and len(reflected) == i
        assert g.run(0x2EE508, a) == 1
        assert state(g) == (0, expected, 0) and reflected == [a] * (i + 1)
    write(g, a + 1280, "f", 165.)
    assert g.run(0x2F2BA0, a, 0) == 0
    print("XR 1420: in-place guards, reflection events, dodge/guard serials and frame 165 cutoff passed")


def battle(sdk, axe, charged=False, garou=False):
    g, shapes, action, meter = hunt(sdk, axe)
    a = g.actor
    if charged:
        menu.set_charge(g)
    # Neutral physical factors, deterministic noncritical hits and ice zone
    # 100. GU still computes raw and elemental damage and commits HP/credit.
    monster, status, _, part, g.collision, credit = damage_target(g, g.get(a))
    g.clock = g.get(0x2126764)
    for off, val in ((46585, 1), (30290, 1), (4180, 7)):
        write(g, monster + off, "B", val)
    write(g, status + 416, "B", 1)
    write(g, monster + 46576, "H", 0x1001)
    g.put(g.get(0x1851FE0) + 28, monster)
    g.enemy = monster
    g.cpu.hook_del(g.traps.pop(0x173944))
    g.stub(0x173944, lambda *_: 100)
    point, shape = g.alloc(16), g.alloc(64)

    def panel(attack, affinity, ice):
        stats = struct.unpack("<6h", g.cpu.mem_read(g.eq + 830, 12))
        assert stats == (attack, affinity, 5, 0, ice, 0)
        assert struct.unpack("<4h", g.cpu.mem_read(g.eq + 800, 8)) == (attack, affinity, ice, 0)

    def strike(frame, resource, motion, kind, ko, ice, damage, bonus=0):
        for hit in (a + 12320, a + 12504):
            g.run(0x1687A8, hit)
        write(g, a + 1280, "ff", frame, 200.)
        g.run(WEAPON_DISPATCH, a)
        h = a + 12320
        assert g.get(h + 12) == a and g.get(h + 132) == shapes[rf"player\hit\xr_ax\{resource}"]
        assert (g.half(h + 56), g.get(h + 64) & 3, g.half(h + 86)) == (motion, kind, ko)
        assert (g.get(h + 72), g.half(h + 80)) == (0x200, ice)
        previous, hp = state(g)[0], g.get(status + 880)
        g.put(status + 1160, 0)  # next frame's pending HP loss
        g.run(0x170968, g.collision, h, monster, point, point, point, part, shape)
        assert g.get(h + 176) == monster and g.half(h + 180) & 1
        assert state(g)[0] == previous + 90 * (motion + bonus), (state(g), previous, motion, bonus)
        assert (g.half(h + 56), g.half(h + 80)) == (motion, ice)
        assert g.half(status + 1160) == damage and credit[-1] == (0, 0, damage)
        g.run(0x97DDC, monster, until=0x9A828)
        assert g.get(status + 880) == hp - damage

    panel(220, 20, 30)
    action(0x20, 0, 1401)
    strike(26, "melee_1", 18, 2, 0, 30, 69)
    if garou:
        # setup_controller stubs all skill queries. Restore GU and the skill hook.
        g.cpu.hook_del(g.traps.pop(0x2864C4))
        write(g, a + 5092, "f", 150.)
        menu.set_garou(g)
        panel(220, 70, 30)
        assert g.run(0x2A69DC, a) == 2
    action(0x140, 13, 1421)
    if garou:
        frames, = struct.unpack("<f", g.cpu.mem_read(a + 11072, 4))
        assert frames == 48., frames
        print("E252 XR 4865 affinity 20 -> 70, backflip Evasion +2 passed")
        return
    evade(g, shapes, 28.)
    g.put(g.collision + 8224, 0)
    action(None, 12, 1420)
    if charged:
        strike(18, "melee_1", 25, 2, 10, 30, 96, 4)
        strike(98, "melee_3", 50, 2, 25, 30, 160, 8)
        strike(104, "crescent", 67, 1, 35, 30, 198, 8)
        assert state(g)[0] == 16200
        print("E456 XR: unchanged basic slash, full burst 96+160+198 and E529 passed")
        return
    strike(18, "melee_1", 25, 2, 10, 30, 85)
    strike(98, "melee_3", 50, 2, 25, 30, 140)
    strike(104, "crescent", 67, 1, 35, 30, 177)
    assert meter() == (100, 30) and state(g) == (14400, 12000, 0)
    tick(g)
    assert state(g) == (38000, 38000, 1)
    if "lion_emit" in g.symbols:
        assert g.cues == [(a, 1, 1)]
    panel(290, 30, 31)
    action(0x20, 0, 1401)
    strike(26, "melee_1", 18, 2, 0, 31, 83)

    # Seed the top tier separately to check the A burst and its own meter.
    lion.set_level(g, 3)
    g.run(g.symbols["lion_refresh"], a)
    panel(400, 60, 36)
    action(0x100, 4, 1404)
    assert meter() == (90, 30)
    strike(26, "shot", 21, 1, 15, 36, 120)
    assert meter() == (92, 33) and g.get(status + 880) == 326
    print("XR 4865: native X, A, Full Burst, backflip, promotion cue, ice/HP and weapon meter passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("accel_axe", type=Path, help="accel_axe.nro in its nativeNX/plugins folder")
    args = parser.parse_args()
    for carrier in (0, 4, 6, 10):
        handicraft(args.sdk, args.accel_axe, carrier)
    for weapon in (4866, 4867):
        handicraft(args.sdk, args.accel_axe, 0, weapon, 1)
    battle(args.sdk, args.accel_axe, garou=True)
    guard(args.sdk, args.accel_axe)
    battle(args.sdk, args.accel_axe)
    battle(args.sdk, args.accel_axe, charged=True)
