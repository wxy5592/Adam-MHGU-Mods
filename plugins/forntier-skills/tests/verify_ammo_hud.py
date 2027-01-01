"""Check AMH1 in the registration NRO against the PC HUD texture and alpha tracks."""
from hashlib import sha256
from itertools import groupby
from math import isclose
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_skills import REGISTRATION, ROOT, start
from verify_style import api_for
import skill_hud_render as renderer

ART = (ROOT / "target/ammo-hud.bin").read_bytes()
assert len(ART) == 6814 and ART[:4] == b"AMH1"
assert sha256(ART).hexdigest() == "6ac15aee8e33863ebecafe43bc41d08534a1bba7f53df519574b082ffb44c177"
CELLS = {27: (4, 21, 26), 28: (2188, 27, 26), 29: (4996, 17, 25), 30: (4996, 17, 25)}


def alpha(seq, t):
    # PC mhf.bin[20], group 4. The long version holds its first peak for 52 frames.
    if seq == 30 and t > 4:
        t = max(4, t - 52)
    keys = (0, 255, 32, 255, 32, 255, 32, 255, 0)
    k, f = divmod(t, 4)
    return ((4 - f) * keys[k] + f * keys[k + 1]) // 4 if k < 8 else 0


def expected(snapshot, size):
    seq, age, count, reserved = snapshot
    if seq not in CELLS or reserved or (seq == 30 and not 1 <= count <= 13):
        return
    opacity = alpha(seq, age)
    s = min(size[0] / 1280, size[1] / 720)
    if s <= 0 or not opacity:
        return
    x0 = (size[0] - 1280 * s) / 2 + 168 * s
    y0 = (size[1] - 720 * s) / 2 + 28 * s
    offset, width, height = CELLS[seq]
    for y in range(height):
        base = offset + 4 * y * width
        row = struct.iter_unpack("4B", ART[base:base + 4 * width])
        x = 0
        for (r, g, b, a), group in groupby(row):
            end = x + len(list(group))
            a = a * opacity // 255
            if a:
                for index in range(count if seq == 30 else 1):
                    left = x0 + index * width * s
                    yield (left + x * s, y0 + y * s, left + end * s, y0 + (y + 1) * s,
                           r | g << 8 | b << 16 | a << 24)
            x = end


def verify(sdk, reverse):
    g = start(sdk, reverse=reverse, registration_host=renderer.host)
    ptr = api_for(g, b"adam::AmmoHudV1", b"AMH1")
    icons = api_for(g, b"adam::SkillHudV1", b"SHD1")
    assert ptr != icons and g.get(ptr) == 0

    def check(snapshot, size=(1280., 720.), name=0):
        g.cpu.mem_write(g.skill_hud_io + 8, struct.pack("<ff", *size))
        g.put(icons, name)
        g.put(ptr, int.from_bytes(bytes(snapshot), "little"))
        g.skill_hud_spans.clear()
        g.run(g.registration_exports["forge_onImGuiFreeRender"])
        spans = g.skill_hud_spans
        want = list(expected(snapshot, size))
        if name:
            want.extend(renderer._expected(name, 0, 0, size, False))
        assert len(spans) == len(want), (snapshot, len(spans), len(want))
        for actual, target in zip(spans, want):
            assert actual[4] == target[4] and all(
                isclose(x, y, abs_tol=max(size) * 2**-22)
                for x, y in zip(actual[:4], target[:4])
            ), (snapshot, actual, target)
        assert bytes(g.cpu.mem_read(ptr, 4)) == bytes(snapshot)

    for seq in CELLS:
        for age in (0, 1, 4, 8, 13, 28, 31, 32, 33, 56, 60, 80, 83, 84, 85):
            check((seq, age, 3, 0))
        check((seq, 4, 1, 0), (2560., 1080.), name=1)
        check((seq, 4, 1, 0), (0., 0.))
    for invalid in ((0, 0, 0, 0), (26, 4, 1, 0), (30, 4, 0, 0),
                    (30, 4, 14, 0), (29, 4, 0, 1), (31, 4, 1, 0)):
        check(invalid)


if __name__ == "__main__":
    assert ART in REGISTRATION.read_bytes()
    assert ART[6696:6729] == bytes(alpha(27, age) for age in range(33))
    assert ART[6729:] == bytes(alpha(30, age) for age in range(85))
    for order in (False, True):
        verify(Path(sys.argv[1]), order)
    print("AMH1: registration, four PC sequences, both orders, scaled ImGui draws and isolation passed")
