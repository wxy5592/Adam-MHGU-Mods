"""E494 drawn travel through GU's walk selector and motion layer integrator."""
import math
import os
import struct
import zlib
from unicorn import arm_const as arm

import menu
import udeki
from lion import tick, write
from verify_hiden import api
from verify_skills import ROOT, TRAVEL, symbols
from verify_style import quest_entries


# GU 275B18 dispatches the retail constructors. No hunter type uses ID 5.
VTABLE = {
    0: 0x1749A88, 1: 0x174A354, 2: 0x174AC20, 3: 0x174B4F0, 4: 0x174BDC4,
    6: 0x174C694, 7: 0x174CF64, 8: 0x174D838, 9: 0x174E110, 10: 0x174E9E0,
    11: 0x174F2B4, 12: 0x174FB80, 13: 0x1750450, 14: 0x1750D20,
}
WALK_SLOTS = (0, 16, 30)
SAMPLE_FRAMES = 8


# Ground sprints are separate FZ states. See verify_sprint_restart.py and
# tonfa/src/program.rs. They must not inherit the ordinary walk bonus.
SPRINTS = {
    0: (200,), 1: (53,), 7: (85,), 8: (103, 148), 9: (82,),
    11: (89,), 16: (40, 41, 44, 45), 17: (200,),
}


def fixture(g):
    assert TRAVEL in g.hooks
    # Provide a constant format-1 raw translation track. GU 951168 -> 954A68
    # samples it via AFE6D4, subtracts the previous pose, rotates and scales
    # the delta, and updates both the world position and the raw root delta.
    track = g.alloc(36)
    write(g, track, "B", 1)
    write(g, track + 16, "4f", 10, 7, -5, 0)
    for address in (0x191EA70, 0x191EA80):
        write(g, address, "4f", 0, 0, 0, 1)
    for actor in (g.actor, g.remote):
        assert g.get(g.get(actor) + 180) == 0x281EF8
        write(g, actor + 28, "f", 1)
        write(g, actor + 96, "3f", 1, 1, 1)
        write(g, actor + 3792, "3f", 1, 1, 1)
        g.put(actor + 240, g.alloc(128))
        g.put(actor + 1188, 1)
        write(g, actor + 1195, "B", 0x20)
        write(g, actor + 1204, "H", 1)
        write(g, actor + 1328, "4f", 0, 0, 0, 1)
        write(g, actor + 1344, "4f", 0, 0, 0, 1)
        g.put(actor + 1424, track)
    for address, fn in ((0x13EFDE8, math.sin), (0x13EFDF4, math.cos)):
        def trig(*_, fn=fn):
            angle, = struct.unpack("<f", struct.pack("<I", g.cpu.reg_read(arm.UC_ARM_REG_S0)))
            g.cpu.reg_write(arm.UC_ARM_REG_S0, struct.unpack("<I", struct.pack("<f", fn(angle)))[0])
        g.stub(address, trig)

    # Skip the post-motion event table lookup. Observe GU's own coordinates
    # at this point, before TRV1 adds its bonus to the world displacement.
    steps = []
    def position(actor):
        return struct.unpack("<3f", g.cpu.mem_read(actor + 64, 12))
    g.stub(0x280984, lambda a, *_: steps.append((a, position(a))))

    def frame(extra, slot=30, group=2, drawn=1, actor=g.actor):
        write(g, actor + 9478, "H2xH", group, slot)
        write(g, actor + 10057, "B", drawn)
        write(g, actor + 64, "3f", 11, 19, 32)
        write(g, actor + 1376, "3f", 0, 0, 0)
        write(g, actor + 1276, "5f", 1, 0, 40, 0, 1)
        steps.clear()
        g.cpu.reg_write(arm.UC_ARM_REG_R4, actor)
        g.run(0x29C034, until=0x29C044)
        assert steps == [(actor, (21, 26, 27))], steps
        actual = position(actor)
        assert actual == (21 + extra, 26, 27 - extra / 2), (group, slot, extra, actual)

    def retail(weapon, clip):
        from thunder import state
        # Relocate the retail 4:4 root translation once. Restart the same
        # clip in each slot, keeping the actual E494 collision timer running.
        tag = f"w{weapon:02}"
        lmt = next(zlib.decompress(raw) for name, kind, raw in quest_entries(tag + ".arc")
                   if kind == 0x76820D81 and name.endswith(b"\\" + tag.encode()))
        header, = struct.unpack_from("<I", lmt, 8 + 4 * (clip - 5000))
        table, count, frames = struct.unpack_from("<3I", lmt, header)
        row, = (r for r in range(table, table + count * 36, 36)
                if lmt[r:r + 4] == bytes((4, 4, 0, 255)))
        size, source = struct.unpack_from("<II", lmt, row + 8)
        bounds, = struct.unpack_from("<I", lmt, row + 32)
        raw, keys, scale = (g.alloc(n) for n in (36, size, 32))
        g.cpu.mem_write(raw, lmt[row:row + 36])
        g.cpu.mem_write(keys, lmt[source:source + size])
        g.cpu.mem_write(scale, lmt[bounds:bounds + 32])
        g.put(raw + 12, keys)
        g.put(raw + 32, scale)
        a = g.actor
        write(g, a + 10057, "B", 1)
        write(g, a + 1204, "H", clip)
        baseline = []
        for index, slot in enumerate(WALK_SLOTS):
            write(g, a + 1424, "3I", raw, 0, keys)
            write(g, a + 9478, "H2xH", 2, slot)
            write(g, a + 64, "3f", 0, 0, 0)
            write(g, a + 1376, "3f", 0, 0, 0)
            write(g, a + 1276, "5f", 1, 0, frames - 1, 0, 1)
            for sample in range(SAMPLE_FRAMES):
                g.cpu.reg_write(arm.UC_ARM_REG_R4, a)
                g.run(0x29C034, until=0x29C044)
                tick(g, 1)
                root_z, = struct.unpack("<f", g.cpu.mem_read(a + 1384, 4))
                if index == 0:
                    baseline.append(root_z)
                assert root_z == baseline[sample] and root_z > 0, (
                    weapon, slot, clip, sample + 1, root_z, baseline[sample])
                assert math.isclose(position(a)[2], 1.5 * root_z, rel_tol=1e-5), (
                    weapon, slot, clip, sample + 1, root_z, position(a))
            remaining = 2400 - (index + 1) * SAMPLE_FRAMES // 2
            assert state(g) == (250000, remaining), (weapon, slot, state(g))
        write(g, a + 1424, "3I", track, 0, 0)
        write(g, a + 1204, "H", 1)

    return frame, retail


def walk_requests(g, weapon):
    # Exercise the weapon switch at 2E5810 up to the clip setter. Slot 16
    # shares slot 0's request on every carrier, including both bowguns.
    actor = g.actor
    vt = VTABLE.get(weapon, VTABLE[8 if weapon == 18 else 0])
    g.put(actor, vt)
    # As in verify_style.boot, populate the missing startup MtDTI parent.
    g.put(g.run(g.get(vt + 20)) + 16, 0x1886BB8)
    assert g.get(vt + 180) == 0x281EF8
    write(g, actor + 10057, "B", 1)
    expected = {4: 5042, 6: 5034, 14: 5024}.get(weapon, 5004)
    for slot in WALK_SLOTS:
        write(g, actor + 9478, "H2xH", 2, slot)
        write(g, actor + 5, "B", 0)
        setter = 0x281C30 if weapon == 14 else 0x281D08 if slot == 30 else 0x281B4C
        assert g.run(0x2E5810, actor, until=setter) == actor
        assert g.cpu.reg_read(arm.UC_ARM_REG_R1) == expected, (weapon, slot)
    return expected


def verify(g, paired):
    from thunder import activate, dodge, state
    frame, retail = fixture(g)
    use_romfs = bool(os.environ.get("MHGU_ROMFS"))
    retail_weapons = set()
    if paired:
        path = ROOT.parent / "paired-weapons/target/armv7a-none-eabi/release/libpaired_weapons.so"
        setter = dict(symbols(path, 0x9400000))["flavor_set"]

    for w in (0, 7, 11, 2, 12, 3, 9, 8, 14, 13, 6, 4, 10, 16, 17, 18, 1):
        write(g, g.eq + 1236, "B", w)
        clip = walk_requests(g, w)
        tick(g)
        assert state(g)[1] == 0
        frame(0)
        frame(0, 16)
        if paired:
            assert g.run(setter, 64 + w, 1)
            frame(2)
            frame(2, 16)
        dodge(g, 4 if w in (4, 6) else 5)
        tick(g, 1)
        assert state(g) == (250000, 0)
        frame(2 if paired else 0)
        tick(g, 1)
        assert state(g) == (250000, 2400)
        assert udeki.rate(g, (2, 0)) == 1.
        frame(5, 0)
        frame(5)
        frame(5, 16)
        frame(0, drawn=0)
        frame(0, actor=g.remote)
        for sprint in SPRINTS.get(w, ()):
            frame(0, 0x8000 | sprint, 16)
        if paired:
            assert g.run(setter, 64 + w, 0)
            frame(5)
            frame(5, 16)
        if use_romfs and w in VTABLE:
            retail(w, clip)
            retail_weapons.add(w)
        if w == 2:
            write(g, g.actor + 5, "B", 2)
            frame(5, 7, 16)
            write(g, g.actor + 5, "B", 0)
            frame(0, 7, 16)

    if use_romfs:
        assert retail_weapons == VTABLE.keys(), retail_weapons
    # SnS: max(0.5, 0.2) + 0.2, check the threshold at rank 4.
    if paired:
        _, change, rank = api(g)
        for raw in (3, 4):
            assert change(1, raw)
            assert rank(1) == raw
            for enabled in (0, 1):
                assert g.run(setter, 65, enabled)
                for slot in WALK_SLOTS:
                    frame(5 if raw == 3 else 7, slot)
    for group, slot in ((2, 1), (2, 2), (1, 1), (32, 0), (16, 13), (16, 0x8002)):
        frame(0, slot, group)
    for _ in range(39):
        tick(g, 120)
    tick(g, 118 - (SAMPLE_FRAMES * len(WALK_SLOTS) if use_romfs else 0))
    assert state(g)[1] == 1
    frame(7 if paired else 5)
    tick(g)
    assert state(g) == (0, 0)
    frame(4 if paired else 0)
    activate(g)
    # Crossing an area keeps the same timer. A faint or a new quest must
    # remove E494 while leaving the two independent movement sources intact.
    for area, left in ((8, 2399), (7, 2398)):
        write(g, g.actor + 4180, "B", area)
        tick(g)
        assert state(g) == (250000, left)
        frame(7 if paired else 5, 16)
    write(g, g.actor + 5078, "h", 0)
    tick(g)
    write(g, g.actor + 5078, "h", 100)
    tick(g)
    assert state(g) == (0, 0)
    frame(4 if paired else 0, 16)
    activate(g)
    g.put(g.quest + 164, g.alloc(4096))
    tick(g)
    assert state(g) == (0, 0)
    frame(4 if paired else 0, 16)
    activate(g)
    frame(7 if paired else 5, 16)
    menu.set_thunder(g, False)
    frame(4 if paired else 0, 16)
    print("E494: 17 weapons, GU walk and root delta, sprint exclusions, timer, area, "
          f"faint, quest, peer, SnS and sigil passed, paired={bool(paired)}, retail={use_romfs}, "
          f"retail frames={len(retail_weapons) * len(WALK_SLOTS) * SAMPLE_FRAMES}")
