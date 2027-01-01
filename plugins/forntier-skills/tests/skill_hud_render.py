"""Compare each ImGui draw call in the packaged NRO with the Frontier HUD cells."""
from functools import cache
from hashlib import sha256
from itertools import groupby
from math import isclose
from pathlib import Path
import struct

from unicorn import arm_const as arm


@cache
def _assets():
    target = Path(__file__).resolve().parents[1] / "target"
    page = (target / "skill-hud.bin").read_bytes()
    drum = (target / "encourage.bin").read_bytes()
    # Anchor the reference images to the four PC mhf.bin crops and group 4
    # sequences 17/18, independent of the registration NRO being exercised.
    assert sha256(page).hexdigest() == "65b230cf897e0bbfd59d2d075b80a679a23eb728ba1234e0fd89a621c2928be8"
    assert sha256(drum).hexdigest() == "f3ce183c62606905665ecb315a02ac63d182b96dd1e05337cc6fe9038fd6d8f6"
    assert page[:8] == b"SHD1\x04\0\0\0" and drum[:4] == b"DRM1"
    tiles = dict(struct.iter_unpack("<I1600s", page[8:]))
    assert tuple(tiles) == (1, 3, 22, 23)
    assert drum[3204:] == bytes(min(t, 80 - t) * 255 // 40 for t in range(81))
    return tiles, drum


def host(vm):
    """Import only the ImGui boundary, leaving icon selection and drawing in ARM."""
    io, draw = vm.alloc(2048), vm.alloc(128)
    vm.skill_hud_io = io
    vm.skill_hud_spans = []
    vm.cpu.mem_write(io + 8, struct.pack("<ff", 1280., 720.))

    def rect(ptr, x, y, right):
        assert ptr == draw
        sp = vm.cpu.reg_read(arm.UC_ARM_REG_SP)
        bottom, rgba, radius = struct.unpack("<fIf", vm.cpu.mem_read(sp, 12))
        assert radius == 0. and rgba >> 24, (radius, hex(rgba))
        left, top, right = struct.unpack("<3f", struct.pack("<3I", x, y, right))
        vm.skill_hud_spans.append((left, top, right, bottom, rgba))

    return {"igGetIO_Nil": lambda *_: io, "igGetBackgroundDrawList_Nil": lambda *_: draw,
            "ImDrawList_AddRectFilled": rect}


def _layers(name, status, frame, shield):
    if shield:
        icon = (Path(__file__).resolve().parents[1] / "target/skills-fx/kouryu.rgba").read_bytes()
        assert sha256(icon).hexdigest() == "df0b9a6c5707397625712d962bef8af4b307ddd89565eccf1affa41eb129cd16"
        yield icon, (168, 32, 17, 17), 0, 255
    tiles, drum = _assets()
    # Vita 81788950 draws one entry on the name row. The two drums share
    # the base, and sequence 18 adds the second layer on the 0..80 curve.
    if name in (1, 3):
        rect = (26, 108, 20, 18) if name == 1 else (28, 107, 20, 18)
        yield tiles[name], rect, 0, 255
    elif name in (6, 7) and 1 <= frame <= 82:
        rect = (28, 107, 20, 20)
        yield drum[4:1604], rect, 0, 255
        if name == 7 and frame >= 2:
            yield drum[1604:3204], rect, 0, drum[3204 + frame - 2]
    # The separate 817884D8 gift slot omits the opaque one-texel gutter.
    soul = {22: 22, 82: 22, 23: 23, 83: 23}.get(status)
    if soul is not None:
        yield tiles[soul], (177, 105, 25, 20), 1, 255


def _expected(name, status, frame, size, shield):
    scale = min(size[0] / 1280, size[1] / 720)
    if scale <= 0:
        return
    dx, dy = (size[0] - 1280 * scale) / 2, (size[1] - 720 * scale) / 2
    for tile, (left, top, width, height), inset, opacity in _layers(name, status, frame, shield):
        stride = 17 if len(tile) == 1156 else 20
        side = stride - 2 * inset
        xs = [dx + scale * (left + x * width / side) for x in range(side + 1)]
        ys = [dy + scale * (top + y * height / side) for y in range(side + 1)]
        for y in range(side):
            start = ((y + inset) * stride + inset) * 4
            row = struct.iter_unpack("<4B", tile[start:start + side * 4])
            x = 0
            for (r, g, b, a), run in groupby(row):
                end = x + len(list(run))
                alpha = a * opacity // 255
                if alpha:
                    yield xs[x], ys[y], xs[end], ys[y + 1], r | g << 8 | b << 16 | alpha << 24
                x = end


def check(g, name, status, frame, *, shield=False, size=(1280., 720.)):
    """Render the already published frame without writing either HUD service."""
    g.cpu.mem_write(g.skill_hud_io + 8, struct.pack("<ff", *size))
    spans = g.skill_hud_spans
    spans.clear()
    g.run(g.registration_exports["forge_onImGuiFreeRender"])
    expected = list(_expected(name, status, frame, size, shield))
    case = (name, status, frame, size)
    assert len(spans) == len(expected), (case, len(spans), len(expected))
    # Centering the scaled canvas involves subtraction of screen-sized f32s.
    tolerance = max(size) * 2**-22
    for i, (actual, want) in enumerate(zip(spans, expected)):
        assert actual[4] == want[4] and all(
            isclose(a, b, rel_tol=0., abs_tol=tolerance) for a, b in zip(actual[:4], want[:4])
        ), (case, i, actual, want)
