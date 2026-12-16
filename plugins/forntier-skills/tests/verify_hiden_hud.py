"""The removed Hiden indicator must not replace or disturb the drum HUD."""
from pathlib import Path
import struct
import sys
from unicorn import arm_const as arm

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_skills import REGISTRATION, start
from verify_hiden import WEAPONS, api
from verify_style import api_for
from lion import write
import kenshin


def verify(sdk):
    assert b"adam::HidenHudV1" not in REGISTRATION.read_bytes()
    spans = []

    def host(vm):
        io, draw = vm.alloc(2048), vm.alloc(128)
        write(vm, io + 8, "ff", 1280., 720.)

        def rect(ptr, x, y, right):
            assert ptr == draw
            sp = vm.cpu.reg_read(arm.UC_ARM_REG_SP)
            bottom, rgba = struct.unpack("<fI", vm.cpu.mem_read(sp, 8))
            left, top, right = struct.unpack("<3f", struct.pack("<3I", x, y, right))
            spans.append((left, top, right, bottom, rgba))
        return {"igGetIO_Nil": lambda *_: io, "igGetBackgroundDrawList_Nil": lambda *_: draw,
                "ImDrawList_AddRectFilled": rect}

    g = start(sdk, registration_host=host)
    kenshin.setup(g)
    _, change, rank = api(g)
    name = g.alloc(32)
    g.cpu.mem_write(name, b"adam::HidenHudV1\0")
    assert g.run(0x7AEF68, g.run(0x7CBDB4, name, 0xFFFFFFFF) & 0x7FFFFFFF) == 0
    drum = api_for(g, b"adam::DrumV1", b"DRM1")
    registry = api_for(g, b"mhgu::WeaponRegistryV9", b"WPN9")
    custom = 0
    g.stub(g.get(registry + 4), lambda *_: custom)

    def equip(w):
        nonlocal custom
        custom = 0x10000 + w if w >= 16 else 0
        write(g, g.eq + 1236, "B", 0 if custom else w)

    def draw(frame):
        spans.clear()
        g.put(drum, frame)
        g.run(g.registration_exports["forge_onImGuiFreeRender"])
        return list(spans)

    assert not draw(0)
    base = draw(42)
    assert base and all(28 <= x < r <= 48 for x, _, r, _, _ in base)
    for w in WEAPONS:
        equip(w)
        assert change(w, 4) and rank(w) == 4
        assert not change(w, 12) and rank(w) == 4
        g.run(g.skill_exports["forge_onUpdate"])
        assert not draw(0) and draw(42) == base
    print("No HDH1 or Hiden indicator, 14 HID1 families and DRM1 passed")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
