"""Replay GU w06 LMT and J HUD with the original PC/Vita inputs and the staged NRO.

The test does not launch the game. We provide a hunter, ARC streams, effect
allocation and the ImGui boundary. It cannot check final GPU or mixer output.
"""
import argparse
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import math
import os
from pathlib import Path
from struct import iter_unpack, pack, unpack_from
import sys
import zlib

from unicorn import arm_const as arm

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
ASSETS = ROOT / "target/assets"
GU = REPO / "mhgu/main.elf"
LIB = ROOT / "target/armv7a-none-eabi/release/liblight_bowgun_extreme.so"
NRO = ROOT / "light_bowgun_extreme.nro"
DIST = ROOT / "dist/light-bowgun-extreme/romfs/nativeNX"
sys.path[:0] = [str(REPO / "tools"), str(ROOT.parent / "mhgu-sdk-runtime/tests"),
                str(ROOT.parent / "forntier-skills/tests")]
from frontier_package import EFFECT, MOTION, SOUND
from gu_replay import Game
from mhfz_dat import load_dat
from skill_hud_render import host
from verify_reflect_impact import ENV, OWNER, Vita

# Use the same GU loader harness as the great sword without shadowing this script.
spec = spec_from_file_location("gs_replay", ROOT.parent / "great-sword-extreme/tests/verify_assets.py")
gs = module_from_spec(spec)
spec.loader.exec_module(gs)


def word(data, offset):
    return unpack_from("<I", data, offset)[0]


def archive(path, kinds, prefix):
    b = (ASSETS / path).read_bytes()
    assert b[:6] == b"ARC\0\x11\0"
    members = {}
    for i in range(unpack_from("<H", b, 6)[0]):
        raw, k, size, n, start = unpack_from("<64s4I", b, 12 + i * 80)
        name = raw.rstrip(b"\0").decode().replace("\\", "/") + "." + kinds[k]
        assert name.startswith(prefix + "/") and ".." not in name and name not in members
        members[name] = zlib.decompress(b[start:start+size])
        assert len(members[name]) == n & 0x1FFFFFFF and members[name]
    return members


def tables(dat):
    db = load_dat(dat / "mhfdat.bin")
    states = (ASSETS / "light_bowgun.flbg").read_bytes()
    count, records = unpack_from("<II", db, word(db, 0x614) + 5 * 8)
    assert count == 66 and unpack_from("<4sHHII", states) == (b"FLBG", 2, 66, 271, 1600)
    assert sha256(states[1600:1600 + 271 * 40]).hexdigest() == (
        "632401e538a3424e18162a42317ca8fcb412dda3f4ae07d79441b0dedb686e5b")
    for i in range(66 * 3):
        n, src = unpack_from("<II", db, records + 8 * i)
        rows, dst = unpack_from("<II", states, 16 + 8 * i)
        length = n * (12, 40, 12)[i % 3]
        assert rows == n and states[dst:dst+length] == db[src:src+length]
    branches = unpack_from("<II", db, word(db, 0x66C))
    params = word(db, 0x72C)
    scale = word(db, 0x660) + 0x90
    raw = b"".join(db[start:start+960] for start in branches)
    raw += b"".join(db[params+32*i:params+32*(i+1)] for i in (0, 1, 2, 137))
    assert (ASSETS / "just.bin").read_bytes() == raw + db[scale:scale+8]
    for state, frame, row, duration, power in [(9, 26, 130, 4, 5), (17, 40, 135, 10, 5), (18, 44, 137, 6, 10)]:
        n, events = unpack_from("<II", states, 32 + 24 * state)
        assert (0, 0, frame, 0, 8, row) in iter_unpack("<6H", states[events:events+12*n])
        assert unpack_from("<3H10xH", states, 1600 + 40 * row) == (0, duration, power, 8)
    shape = (ASSETS / "blade_8.hts").read_bytes()
    assert shape[:4] == b"HTS\0" and unpack_from("<II4xf24xf", shape, 24) == (12, 1, 80., 60.)
    print("PC w05: 66 states, 48 J branches, SDT 0:130/135/137 and HTS 8")


def vita(elf):
    v = Vita(elf.read_bytes())
    v.put(0x82C35D10, "I", ENV)
    v.put(0x82C3B320, "I", ENV)
    v.put(OWNER, "B", 1)
    v.put(OWNER + 3, "B", 5)
    v.put(OWNER + 18, "B", 1)
    v.put(OWNER + 820, "B", 1)
    v.put(0x823D43DC, "I", 0x823D43E0)
    return v


def effects(v, files):
    for fn in (0x81936A7E, 0x81677E1A, 0x811DAF42, 0x81145C44, 0x817C4362, 0x81DC4D42, 0x81818BF8):
        v.replace(fn)
    v.put(0x82BB48C0, "I", 0x110000)
    v.put(0x110660, "I", 0x11B000)
    v.put(OWNER + 3596, "B", 1)
    v.replace(0x817C3E88, lambda *_: ENV + 3000)
    v.replace(0x818DD2DC, lambda a, b, *_: cues.append(b))
    v.replace(0x81FD38F4, lambda p, *_: calls.append(bytes(v.vm.mem_read(p, 88))))
    for perfect, route in enumerate(((4005, 5), (4008, 2))):
        v.put(OWNER + 1564, "I", perfect << 24)
        for flags in (0, 4, 36, 68):
            calls, cues = [], []
            v.run(0x811DB10E, OWNER, 10, flags)
            assert cues == ([1] if flags else []) and len(calls) == len(cues)
            if calls:
                assert unpack_from("<II", calls[0], 64) == route
                assert unpack_from("<3f70xH", calls[0]) == (10., -10., -87., 14)
    v.replace(0x81DBAD70, lambda *_: 0x104000)
    for row in (130, 135, 137):
        v.run(0x811DB10E, OWNER, 8, row)
        assert v.get(0x104004, "HH") == (0, row)
    for mode in (0, 1, 2):
        v.put(OWNER + 2089, "BB", 5, mode)
        assert v.run(0x817C78FE, OWNER) == int(mode == 1)
    assert v.get(0x824EA134, "3f") == (0., 0., -300.)
    # Only heavy bowgun event 13 supplies the charge copied by 8182B2FA
    # for the 4003:16 check at owner +3674.
    for weapon, expected in [(1, 5), (5, 0)]:
        v.put(OWNER + 3, "B", weapon)
        v.put(OWNER + 28, "B", 6)
        v.run(0x811DB10E, OWNER, 13, 0)
        assert v.get(OWNER + 3574, "B") == (expected,)
    routes = list(iter_unpack("<HH", (ASSETS / "effects/routes.bin").read_bytes()))
    assert routes == [(0, 7), (7, 9), (16, 5), (21, 23), (44, 6), (50, 6), (56, 1), (57, 1)]
    pel = files["effect/frontier_lbg/particles.pel"]
    assert pel[:4] == b"PEL\0" and word(pel, 12) == sum(n for _, n in routes)
    assert sum(k.endswith(".efl") for k in files) == 58
    rows = list(iter_unpack("<9H", (ASSETS / "effects/motion_fx.bin").read_bytes()))
    assert Counter(r[2] for r in rows) == {1: 134, 5: 1}
    assert next(r[:5] for r in rows if r[2] == 5) == (1030, 8, 5, 4035, 7)
    print("Vita events 8/10/13, scope and muzzle: 8 PEL routes and 135 motion FX rows")


def motions(v, files):
    m = gs.Machine(GU)
    obj, stream, vt, heap, buf, actor, gear = (
        gs.MEM + off for off in (0x1000, 0x2000, 0x3000, 0x4000, 0x10000, 0x320000, 0x350000))
    for a in (obj, stream, heap):
        m.put(a, vt)
    for offset in (28, 52, 60, 76):
        m.put(vt + offset, gs.MEM + 0x400 + offset)
    m.trap(0x7AA47C, lambda *_: heap)
    m.trap(gs.MEM + 0x400 + 28, lambda *_: buf)
    m.trap(gs.MEM + 0x400 + 60, lambda *_: 0)
    m.put(actor, 0x174C694)
    m.put(actor + 240, gs.MEM + 0x330000)
    m.put(actor + 1188, 1)
    for scoped in (0, 1):
        m.c.mem_write(actor + 10006, bytes([scoped]))
        assert m.call(0x2A1C48, actor) == scoped
    loops, clips = {}, set()
    for group, count in [(0, 15), (2, 3), (4, 46)]:
        lmt = files[f"player/mot/frontier_lbg/{group}.lmt"]
        m.trap(gs.MEM + 0x400 + 76, lambda *_: len(lmt))
        m.trap(gs.MEM + 0x400 + 52, lambda _, addr, size, *__: m.c.mem_write(addr, lmt[:size]))
        assert m.call(0xB49E78, obj, stream) == 1
        slots, = unpack_from("<H", lmt, 6)
        offsets = unpack_from(f"<{slots}I", lmt, 8)
        bank = 12 + group // 2
        m.put(actor + 3844 + 4 * bank, obj)
        assert sum(bool(x) for x in offsets[:128]) == count
        for slot, off in enumerate(offsets):
            p = m.call(0xB49E54, obj, slot)
            assert p == (buf + off if off else 0)
            if not p:
                continue
            clip = 1000 + group * 100 + slot % 128
            tracks, n, frames, loop = unpack_from("<3Ii", m.c.mem_read(p, 16))
            assert frames > 1
            ids = {tuple(m.c.mem_read(tracks + 36*i, 4)[j] for j in (3, 1)) for i in range(n)}
            assert {(255, 4), (0, 0), (0, 1), (8, 0), (12, 0)} <= ids and len(ids) == n
            if loop >= 0:
                loops[clip] = loop
            clips.add(clip)
            for i, value in enumerate((0., 0., 1.)):
                m.c.reg_write(arm.UC_ARM_REG_S0 + i, word(pack("<f", value), 0))
            assert m.call(0x53A06C, actor, 0, 1000 * bank + slot, 0) == 1
            assert unpack_from("<H", m.c.mem_read(actor + 1204, 2)) == (256 * bank + slot,)
            v.put(OWNER + 812, "H", clip)
            edge = {1002: 28, 1010: 22, 1032: 58, 1422: 26, 1423: 24}.get(clip)
            samples = [0, frames - 2] + ([edge - 1, edge] if edge else [])
            for frame in samples:
                v.put(OWNER + 476, "f", frame)
                hand = v.run(0x819070E2, OWNER, 0, 0)
                m.c.mem_write(actor + 1280, pack("<f", frame))
                m.call(0x280984, actor)
                assert m.call(0x2824A8, actor, (1, 3, 2)[hand]) == 1, (clip, frame, hand)
                mode = m.call(0x308834, gear, actor, 0)
                m.put(gear + 5076, mode)
                m.call(0x3084C4, gear, actor, 0)
                joint = word(m.c.mem_read(gear + 5068, 4), 0)
                assert joint == (12, 8, 2)[hand], (clip, frame, hand, mode, joint)
        m.put(actor + 3844 + 4 * bank, 0)
    assert len(clips) == 64 and len(loops) == 11 and loops[1030] == 44 and loops[1446] == 22
    print("GU w06: native LMT load, playback and wrist/back resolver against 819070E2")
    return clips


def just_alert(v):
    # Enter the w05 filter of the normal recoil update. R8 and R10 are
    # the action parameters. Stop before returning into the parent frame.
    rows = (ASSETS / "just.bin").read_bytes()
    v.put(0x82BB48C0, "I", 0x110000)
    v.put(0x110010, "I", 0x111000)
    v.put(0x111254, "H", 24)
    v.put(0x11066C, "I", 0x112000)
    v.put(0x112000, "II", 0x113000, 0x113000 + 960)
    v.vm.mem_write(0x113000, rows[:1920])
    v.replace(0x817C434C, lambda *_: extended)
    # Use the original HUD update and +66C lookup. Substitute the local
    # hunter check, parameter resolver and animation refresh.
    v.replace(0x811D97F4, lambda *_: 1)
    v.replace(0x817334F4)
    v.replace(0x817C3E88, lambda row, *_: 0x113000 + 1920 + 32 * row)
    v.vm.mem_write(0x113000 + 1920, rows[1920:2048])
    for extended in (0, 1):
        for clip, first in ((1401, 50), (1405, 24), (1408, 80)):
            v.put(OWNER + 812, "H", clip)
            for frame in (0, first - 13, first - 12, first, first + 18):
                v.put(ENV + 462, "12x")
                v.put(OWNER + 476, "f", frame)
                v.run(0x8175BAEC, 1)
                v.run(0x8175C782, OWNER)
                assert v.get(ENV + 462, "hh4x4B") == (12, frame - first + 12, 255, 10, 0, 1)
    print("Vita 8175C782: full HUD opacity from frame zero, including all negative cursor times")
    v.replace(0x81816506)
    v.replace(0x81E6FD80, lambda args, *_: events.append(v.get(args, "8I")))
    for extended in (0, 1):
        for scoped in (0, 1):
            v.put(OWNER + 2089, "BB", 5, scoped)
            for clip, first in ((1401, 50), (1405, 24), (1408, 80)):
                for mode, group, valid in [(0, 0, True), (0, 8, True), (1, 0, False), (0, 16, False)]:
                    v.put(OWNER + 790, "H", 0)
                    v.put(OWNER + 812, "H", clip)
                    events = []
                    for delta in (-21, -20, -19, 0):
                        v.put(OWNER + 476, "f", first + delta)
                        for i, val in enumerate((OWNER, mode, 0, group, 0x118000), 7):
                            v.vm.reg_write(arm.UC_ARM_REG_R0 + i, val)
                        v.run(0x811DD754, end=0x811DCDCC)
                        expected = int(delta >= -20 and valid)
                        assert len(events) == expected and v.get(OWNER + 790, "H") == (expected,)
                    if events:
                        assert events == [(OWNER, 0, 4003, 15, 14, 64, 9, 0x824EA134) if scoped
                                          else (OWNER, 0, 4003, 15, 18, 48, 11, 0)]
    print("Vita 4003:15: once at start - 20, both mounts, both J tables, three recoils")


def authored_sound(v, clips):
    # Enter the real 8174B8BE dispatcher, excluding the later PC table pass.
    # Preserve weighted voice alternatives from 818DCF20 (out of eight).
    def equipment(actor, frame, cue, *_):
        assert actor == OWNER
        if cue == 251:
            rows.extend((frame, 2, note, weight) for note, weight in choices)
        else:
            rows.append((frame, 2, cue, 8))

    def contact(bank, cue):
        t = unpack_from("<f", pack("<I", v.vm.reg_read(arm.UC_ARM_REG_S0)))[0]
        assert t.is_integer()
        rows.append((int(t), bank, cue, 8))

    def weighted(a, wa, b, wb):
        choices[:] = [(a, wa), (b, wb)]
        return 251

    for addr in (0x81818BF8, 0x8182B166, 0x818216A2, 0x8114690C, 0x8174B2E6,
                 0x8174B6F4, 0x8174AF9E):
        v.replace(addr)
    v.replace(0x8183B4F2, lambda *_: 1)
    v.replace(0x8174B298, equipment)
    v.replace(0x8174AE7A, lambda a, cue, *_: contact(4, cue))
    v.replace(0x8174AEC6, lambda a, cue, *_: contact(3, cue))
    v.replace(0x8174AF1A, lambda a, t, cue, *_: rows.append((t, 1, cue, 8)))
    v.replace(0x818DCF20, weighted)
    expected = {}
    for line in (REPO / "tools/mhfz2mhgu/src/sound/lbg_native.txt").read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        cid, *events = line.split()
        expected[int(cid)] = [tuple(map(int, e.split("/"))) for e in events]
    v.put(OWNER + 1297, "B", 1)
    for clip in sorted(clips):
        rows, choices = [], []
        v.put(OWNER + 812, "H", clip)
        v.put(OWNER + 1302, "H", clip)
        v.run(0x8174B8BE, OWNER, OWNER + 1296)
        assert sorted(rows) == expected.get(clip, []), (clip, rows)
    print(f"Vita 8174B8BE: {len(expected)} native cue tracks and weighted choices")


def audible(data):
    # Decode Nintendo DSP blocks, checking the predictor and a non-silent sample.
    coeffs = unpack_from("<16h", data, 24)
    n = word(data, 96)
    previous = older = 0
    for start in range(0, n, 14):
        at = 120 + 8 * (start // 14)
        a, b = coeffs[2 * (data[at] >> 4):2 * (data[at] >> 4) + 2]
        for i in range(min(14, n - start)):
            delta = data[at + 1 + i // 2] >> (0 if i % 2 else 4) & 15
            sample = ((a * previous + b * older + 1024) >> 11) + (
                (delta - 16 if delta >= 8 else delta) << (data[at] & 15))
            if abs(sample) > 256:
                return True
            older, previous = previous, sample
    return False


def sounds(files):
    cues, waves = {}, set()
    for key in ("blade", "common", "weapon", "voice_m", "voice_f"):
        name = f"sound/se/pl/frontier_lbg/{key}"
        bank, seq = files[name + ".sbkr"], files[name + ".srqr"]
        assert bank[:4] == b"SBKR" and seq[:4] == b"SRQR"
        offset = 32
        for _ in range(word(bank, 12)):
            end = bank.index(0, offset)
            path = bank[offset:end].decode().replace("\\", "/") + ".adpcm"
            assert path.startswith(name + "/") and audible(files[path]), path
            waves.add(path)
            offset = end + 81
        assert offset == len(bank)
        cues[key] = {unpack_from("<H", seq, 52 + 132*i)[0] - 4096 for i in range(word(seq, 8))}
    assert waves == {p for p in files if p.endswith(".adpcm")}
    assert cues["blade"] == {1} and cues["voice_m"] == cues["voice_f"] == {35, 36, 39, 40}
    assert files["sound/se/pl/frontier_lbg/feedback.vib"].startswith(b"VIB\0")
    timeline = (ASSETS / "frontier_lbg_sound.flse").read_bytes()
    seen = set()
    for clip, (offset, n) in enumerate(iter_unpack("<HH", timeline[:2000]), 1000):
        for frame, bank, count, choices in iter_unpack("<HBB8s", timeline[offset:offset+n*12]):
            assert 1 <= count <= 4 and sum(choices[1:2*count:2]) > 0
            for cue in choices[:2*count:2]:
                if cue == 255:
                    continue
                if bank <= 2:
                    name = ("blade", "common", "weapon")[bank]
                    if bank == 2 and cue >= 32:
                        name = "voice_m"
                    assert cue in cues[name], (clip, name, cue)
                else:
                    assert bank == 3 or (bank == 4 and cue in (0, 3, 4))
                seen.add((clip, frame, bank, cue))
    assert {(1401, 30, 2, 5), (1404, 44, 2, 13), (1404, 66, 2, 14),
            (1413, 24, 2, 35), (1413, 24, 2, 36)} <= seen
    print(f"PC audio: {len(waves)} audible DSP files, five banks, {(len(timeline)-2000)//12} cue records")


def hud_symbol(image):
    elf = LIB.read_bytes()
    start = word(elf, 32)
    stride, count = unpack_from("<HH", elf, 46)
    sections = [unpack_from("<10I", elf, start + i * stride) for i in range(count)]
    address = callback = None
    for _, kind, _, _, pos, n, link, _, _, size in sections:
        if kind != 2:
            continue
        strings = sections[link][4]
        for at in range(pos, pos + n, size):
            offset, value, length, _, _, idx = unpack_from("<IIIBBH", elf, at)
            name = elf[strings+offset:elf.index(0, strings+offset)]
            if b"3hud5GAUGE" in name:
                assert length == 4
                address = value
            if name == b"forge_onImGuiFreeRender":
                addr, loc = sections[idx][3:5]
                p = loc + value - addr
                assert length and elf[p:p+length] == image[value:value+length], "stale HUD ELF"
                callback = value
    assert callback and address
    return address, callback


def gauge(dat):
    raw = (ASSETS / "gauge.bin").read_bytes()
    assert sha256((dat / "mhf.bin").read_bytes()).hexdigest().startswith("da8b99d9439ed324")
    assert sha256(raw).hexdigest() == "a9f6fb0d9a2c73bc869785f80f118f1f84df8d66627cc0e9043fbdefdf9bfa08"
    assert raw[:4] == b"JBG1" and Counter(raw[4::8]) == {0: 424, 1: 4, 2: 4, 3: 50, 4: 50, 5: 50}
    return list(iter_unpack("<4BI", raw[4:]))


def render(nro, art):
    image = nro.read_bytes()
    addr, fn = hud_symbol(image)
    vm = Game(GU.read_bytes())
    base = 0x9200000
    ex = vm.load(nro, base, host(vm))
    assert ex["forge_onImGuiFreeRender"] == base + fn

    def draw(width, height, tick, extended, expert, gap):
        vm.cpu.mem_write(vm.skill_hud_io + 8, pack("<ff", width, height))
        vm.cpu.mem_write(base + addr, bytes([tick + 1, extended, expert, gap]))
        actual = vm.skill_hud_spans
        actual.clear()
        vm.run(base + fn)
        if tick < 0 or tick > 36 or width <= 0 or height <= 0:
            assert not actual
            return
        end = 36 if extended else 28
        right = 60 if extended else 17
        a, b, x0, x1 = (14, 22, -38, -10) if gap else (16, 20, -31, -17)
        cursor = 5 if expert and a <= tick < b else 4 if 12 <= tick < end else 3
        keys = [(0, -75), (12, -45)]
        if expert:
            keys += [(a, x0), (b, x1)]
        keys += [(end, right), (38, 71)]
        x = next(l + (tick - t0) * (r - l) / (t1 - t0)
                 for (t0, l), (t1, r) in zip(keys, keys[1:]) if t0 <= tick < t1)
        layers = {0: (-84, 0, 1), 1: (-45, 5, (right + 45) / 142), cursor: (x - 4, -5, 1)}
        if expert:
            layers[2] = (x0, 5, (x1 - x0) / 142)
        s = min(width / 640, height / 448)
        expected = []
        for layer, y, left, right, color in art:
            if layer not in layers:
                continue
            ox, oy, sx = layers[layer]
            x = width / 2 + (ox - 1) * s
            top = height * 316 / 448 + (oy + y) * s
            expected.append((x + left * sx * s, top, x + right * sx * s, top + s, color))
        assert len(actual) == len(expected), (tick, len(actual), len(expected))
        for got, want in zip(actual, expected):
            assert got[4] == want[4] and math.dist(got[:4], want[:4]) < 0.001, (tick, got, want)

    for width, height in [(1280, 720), (1920, 1080), (2560, 1080), (1024, 768), (2560, 1600)]:
        for flags in [(0, 0, 0), (0, 1, 0), (1, 1, 1)]:
            for tick in (-1, 0, 11, 12, 14, 15, 16, 19, 20, 21, 22, 27, 28, 35, 36, 37):
                draw(width, height, tick, *flags)
    draw(0, 720, 20, 1, 1, 1)
    print("Forge ARM HUD: hidden, ordinary, extended and perfect windows at five resolutions")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dat", type=Path, default=os.environ.get("MHFZ_DAT"))
    parser.add_argument("--vita", type=Path, default=os.environ.get("MHFZ_ELF", REPO / "mhfz/eboot.bin.elf"))
    parser.add_argument("--assets-only", action="store_true")
    args = parser.parse_args()
    if not args.dat:
        parser.error("supply --dat <MHF/dat> or MHFZ_DAT")
    tables(args.dat)
    art = gauge(args.dat)
    v = vita(args.vita)
    motion = archive("motions.arc", MOTION, "player/mot/frontier_lbg")
    fx = archive("effects/geometry.arc", EFFECT, "effect/frontier_lbg")
    audio = archive("sound.arc", SOUND, "sound/se/pl/frontier_lbg")
    clips = motions(v, motion)
    effects(v, fx)
    just_alert(vita(args.vita))
    authored_sound(vita(args.vita), clips)
    sounds(audio)
    if args.assets_only:
        return
    plugin = f"plugins/{NRO.name}"
    files = motion | fx | audio | {plugin: NRO.read_bytes(),
        "player/hit/frontier_lbg/blade_8.hts": (ASSETS / "blade_8.hts").read_bytes()}
    assert {p.relative_to(DIST).as_posix() for p in DIST.rglob("*") if p.is_file()} == set(files)
    for name, data in files.items():
        assert (DIST / name).read_bytes() == data, name
    for name in ("light_bowgun.flbg", "frontier_lbg_sound.flse", "effects/routes.bin",
                 "effects/motion_fx.bin", "gauge.bin"):
        assert (ASSETS / name).read_bytes() in files[plugin], f"stale NRO: {name}"
    render(DIST / plugin, art)
    print(f"Verified all {len(files)} staged files. NRO SHA-256 {sha256(files[plugin]).hexdigest()}")


if __name__ == "__main__":
    main()
