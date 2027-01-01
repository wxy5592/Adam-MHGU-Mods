"""Trace the confirmed GU shot through native stick projection to the LMT.

Reuse verify_aim's launcher/transition harness, restore 27E608/27F5D0,
provide the camera, skill and stamina sinks, and inspect both sexes' root
tracks in the actual staged motions. No world collision or renderer.
"""
import argparse
from functools import lru_cache
import math
from pathlib import Path
from struct import unpack_from
import sys

from unicorn import arm_const as arm
sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_aim import setup, j
from verify_fire import float32


@lru_cache
def motion(clip):
    bank, slot = divmod(clip - 1000, 100)
    lmt = j.ROOT / f"dist/light-bowgun-extreme/romfs/nativeNX/player/mot/frontier_lbg/{bank}.lmt"
    data = lmt.read_bytes()
    roots = []
    for index in (slot, slot + 128):
        pos, = unpack_from("<I", data, 8 + 4 * index)
        # MotionBanks uses the shared base slot if there is no variant.
        if index >= 128 and not pos:
            pos, = unpack_from("<I", data, 8 + 4 * slot)
        assert pos
        tracks, count, frames, loop, x, y, z = unpack_from("<3Ii3f", data, pos)
        root, = [i for i in range(tracks, tracks + 36 * count, 36) if data[i+3] == 255]
        kind, axis, _, joint, _, size, offset, bounds = unpack_from("<4BfII16xI", data, root)
        assert (kind, axis, joint, size) == (4, 4, 255, 8 * frames)
        scales = unpack_from("<8f", data, bounds)
        samples = [unpack_from("<3H", data, i) for i in range(offset, offset + size, 8)]
        for i, value in enumerate((x, y, z)):
            last = samples[-1][i] * scales[i] / 65535 + scales[i+4]
            assert math.isclose(last, value, abs_tol=.02), (clip, last, value)
            if value == 0:
                assert all(abs(row[i] * scales[i] / 65535 + scales[i+4]) < .02
                           for row in samples), (clip, i)
        roots.append((frames, loop, x, z))
    assert roots[0] == roots[1]
    return roots[0]


def run(sdk, baseline):
    t, select, _ = setup(sdk)
    a, g = t.actor, t.g
    camera = level = extended = 0
    charges, finished = [], []

    def replace(pc, fn=None):
        if pc in g.traps:
            g.cpu.hook_del(g.traps.pop(pc))
        if fn:
            g.stub(pc, fn)

    replace(0x27E608)
    replace(0x27F5D0)
    replace(g.get(g.get(a) + 652), lambda *_: 1)
    replace(g.get(g.get(a) + 656), lambda *_: camera)
    replace(0x2A69DC, lambda *_: level)
    replace(0x2B6E5C, lambda who, *_: finished.append(who))
    replace(0x2A5EBC, lambda *_: charges.append(float32(g.cpu.reg_read(arm.UC_ARM_REG_S0))))

    def fire(mode=2, direction=1, delta=0, band=0, loaded=3):
        nonlocal camera
        camera = (0x3100 + delta) & 65535
        select(40., mode, recoil=(8, 9, 11)[band], loaded=loaded)
        t.put(a + 9482, "H", 100 + band)
        g.put(a + 5280, 0x3100)
        g.put(a + 9536, direction)
        t.put(a + 5136, "h", 0)
        t.put(a + 5088, "ff", 1000., 1000.)
        t.put(a + 11072, "f", 0.)
        lock = t.aim()
        assert t.tick() == j.PASS
        t.frame(4)
        t.check(lock, 1.)
        assert t.tick() == 0
        charges.clear()
        finished.clear()
        t.empty()
        return lock

    def press(frame, stick, strength=100, shoot=False):
        t.put(a + 5132, "H2xh", stick, strength)
        assert t.tick(frame, 16 if shoot else 0, stick, 0 if shoot else 8, strength=strength) == 0

    def check(slot, clip, n=1):
        t.state(slot)
        assert g.half(a + 1204) == clip, (slot, g.half(a + 1204), clip)
        assert charges == [-150.] * n, charges
        assert t.counters() == (2, 8)
        t.empty()

    for mode in (1, 2):
        for direction in (0, 1):
            for stick, slot in ((0x8000, 42), (0, 43)):
                fire(mode, direction)
                press(24, stick)
                check(slot, (1213 if slot == 42 else 1212) if baseline else 1437 + slot - 42)
                _, _, x, z = motion(g.half(a + 1204))
                assert t.get(a + 11072, "f") == ((78. if baseline else 14.),)
                if baseline:
                    assert x == 0 and z == (314 if slot == 42 else -251.9375)
                else:
                    assert z == 0 and x == (191 if slot == 42 else -184.3125)
    if baseline:
        print("PASS old LBG reproduced: left/right selected Z +314/-251.9375, both X=0")
        return

    for mode in (1, 2):
        for direction in (0, 1):
            for delta in (0, 0x3100):
                for raw, slot, clip in ((0, 43, 1438), (0x2000, 43, 1438), (0xE000, 43, 1438),
                                        (0x6000, 42, 1437), (0x8000, 42, 1437), (0xA000, 42, 1437),
                                        (0x4000, 1, 1405), (0x2001, 1, 1405), (0x5FFF, 1, 1405),
                                        (0xA001, 45, 1436), (0xC000, 45, 1436), (0xDFFF, 45, 1436)):
                    lock = fire(mode, direction, delta)
                    stick = raw if direction else (raw - delta) & 65535
                    press(24, stick)
                    check(slot, clip, int(slot != 1))
                    if slot == 1:
                        # A forward B neither starts a roll nor consumes the J shot.
                        t.tick(25, 16)
                        t.state(26)
                        t.check(lock, 1.3)
                    if slot == 45:
                        press(30, 0x8000)
                        check(slot, clip)
                        t.tick(41)
                        assert not finished
                        t.tick(0)
                        assert finished == [a]
                fire(mode, direction, delta)
                press(24, 0x4000, 0)
                check(45, 1436)
                press(30, 0, 0)
                check(45, 1436)
            for raw, clip, slot in ((0x8000, 1454, 50), (0, 1457, 51)):
                lock = fire(mode, direction)
                press(24, raw, shoot=True)
                t.state(slot)
                assert g.half(a + 1204) == clip and not charges
                assert motion(clip)[2:] == ((354.625, 0) if slot == 50 else (-354., 0))
                t.check((0, lock[1], 0), .78)
                assert t.counters() == (1, 7)
    frames, loop, x, z = motion(1436)
    assert (frames, loop, x) == (43, 0, 0) and abs(z + 279.0294) < .001
    for level, strength, slot in ((0, 0, 45), (1, 49, 45), (2, 50, 42)):
        fire()
        press(24, 0x8000, strength)
        check(slot, 1436 if slot == 45 else 1437)
        assert t.get(a + 11072, "f") == ((14, 20, 24)[level],)
    print("PASS GU aim 1/2, camera/fixed direction, 45-degree edges, both sexes' roots, back wrap, dodge shots")

    for first in (0, 0x8000):
        fire()
        press(24, first)
        t.put(a + 1284, "f", 44.)
        t.tick(43)
        assert not finished
        t.tick(44)
        assert finished == [a]
        for second, slot in ((0, 75), (0x8000, 74), (0xC000, 0), (0x4000, 0)):
            for frame in (21, 22, 29, 30, 43, 44):
                fire()
                press(24, first)
                press(frame, second)
                if frame < 30:
                    t.state(42 if first else 43)
                    t.tick(30)
                if slot and 22 <= frame < 44:
                    check(slot, 1437 + slot - 74, 2)
                    press(30, first)
                    check(slot, 1437 + slot - 74, 2)
                    t.put(a + 1284, "f", 44.)
                    t.tick(44)
                    assert finished == [a]
                else:
                    check(42 if first else 43, 1437 if first else 1438)
    fire()
    t.put(a + 5088, "f", 0.)
    press(24, 0)
    check(1, 1405, 0)
    fire(loaded=1)
    press(24, 0x8000)
    t.state(42)
    assert t.counters() == (0, 8)
    t.put(a + 5088, "f", 0.)
    press(30, 0)
    t.state(42)
    assert charges == [-150.]
    t.provide(b"frontier::WeaponFlavorV1", b"WFL1", lambda i, *_: extended if i == 758 else 0)
    for extended in (0, 1):
        for band, (start, state, clip) in enumerate(((24, 1, 1405), (50, 0, 1401), (80, 2, 1408))):
            end = start + (24 if extended else 16)
            for frame in (0, start - 1, start, end - 1, end, start + 24, start + 25):
                fire(band=band)
                press(frame, 0x8000)
                if frame >= start + 25:
                    assert t.get(a + 9478, "H2xH") == (1, 6)
                elif start <= frame < end:
                    check(42, 1437)
                else:
                    check(state, clip, 0)
    print("PASS one extra side step, stamina, last round, normal and extended recoil windows, roll outside HUD")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("sdk", type=Path)
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    if args.baseline:
        j.NRO = args.baseline
    run(args.sdk, bool(args.baseline))
