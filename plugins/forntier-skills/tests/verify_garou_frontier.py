"""T116 on the original Vita ELF and PC tables. No generated game data on disk."""
from pathlib import Path
import struct
import sys

from unicorn import arm_const as arm
sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_reflect_impact import (Vita, OWNER, ENV, HIT, FX, BANK, MODELS, RENDER,
                                   launch, impact)
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
from mhfz_dat import load_dat


def tables(path):
    d = load_dat(path)
    u32 = lambda offset: struct.unpack_from("<I", d, offset)[0]
    row = u32(0xec) + 200 * 34
    assert row == 0xc7f090
    assert struct.unpack_from("<17h", d, row) == (
        116, -25, 0, -15, 0, -10, 0, 10, 251, 15, 251, 20, 252, 20, 252, 20, 252)
    count, = struct.unpack_from("<H", d, u32(0x988) + 2)
    assert count == 382
    for i in range(count):
        parent, kind, child = struct.unpack_from("<3I", d, u32(0x594) + i * 28)
        assert kind != 1 or not {parent, child}.intersection((251, 252))


def combat(elf):
    v = Vita(elf)
    v.put(0x82C3B320, "I", ENV)
    # Substitute the equipped bitmap, local scene, song and auxiliary buffs.
    # Run 81838E38, 81843766, the real evasion/crit paths and the affinity add.
    v.replace(0x8114690C, lambda h, e, *_: int(e in skills))
    for pc in (0x816BE94C, 0x820CC61E, 0x8186A038, 0x8101450C, 0x816C7DBA,
               0x819026B2, 0x817CBDC2, 0x8181D906, 0x82018E7E):
        v.replace(pc)
    v.replace(0x8182B03C, lambda *_: 1)
    for skills in [(), (251,), (252,), (251, 178), (252, 177)]:
        for cap, timer in [(75, 0), (76, 0), (75, 1)]:
            v.put(OWNER + 2858, "h", cap)
            v.put(OWNER + 2932, "h", timer)
            active = cap == 75 and not timer
            plus = 252 in skills and active
            first = 251 in skills and active
            assert [v.run(0x81838E38, OWNER, e) for e in (251, 252)] == [first, plus]
            v.vm.reg_write(arm.UC_ARM_REG_R8, OWNER)
            v.vm.reg_write(arm.UC_ARM_REG_R6, 17)
            v.run(0x8192E688, end=0x8192E6A2)
            assert v.vm.reg_read(arm.UC_ARM_REG_R6) == (67 if first or plus else 17)
            v.run(0x817CBF9A, OWNER)
            frames = 12 if plus or 178 in skills else 10 if first or 177 in skills else 7
            assert v.get(OWNER + 1262, "H") == (frames,)
            v.run(0x8166D92E, OWNER)
            assert v.vm.reg_read(arm.UC_ARM_REG_S0) == (0x3faccccd if plus else 0x3fa00000)
            assert v.run(0x8166D9A2, OWNER) == plus


def aura(elf):
    """Distinguish E252 from the independent E458/E459 periodic hunter effects."""
    v = Vita(elf)
    v.put(0x82C3B320, "I", ENV)
    v.put(OWNER + 2858, "h", 75)
    v.replace(0x8114690C, lambda h, e, *_: int(e in skills))
    for pc in (0x816BE94C, 0x820CC61E, 0x8186A038, 0x819026B2, 0x817CBDC2,
               0x8181D906, 0x82018E7E):
        v.replace(pc)
    v.replace(0x8182B03C, lambda *_: 1)
    v.replace(0x8182B5C6, lambda h, flag, *_: int(flag in flags))
    draws = []
    def emit(actor, bank, group, attachment):
        assert actor == OWNER and bank == 3010 and attachment == 10
        draws.append((frame, group))
    v.replace(0x81E703E0, emit)
    for skills, flags, expected in [
        ((252,), (), []),
        ((458,), (), [(0, 8)]),
        ((459,), (), [(30, 6)]),
        ((252, 458, 459), (), [(0, 8), (30, 6)]),
        ((252,), (0x800000, 0x400000), [(0, 9), (0, 8), (30, 7), (30, 6)]),
    ]:
        draws.clear()
        assert v.run(0x81838E38, OWNER, 252) == int(252 in skills)
        for frame in range(60):
            v.put(0x83A8F6E4, "H", frame)
            v.vm.reg_write(arm.UC_ARM_REG_R8, OWNER)
            v.run(0x8181E900, end=0x8181E9FA)
        assert draws == expected, (skills, flags, draws)
    print("Vita periodic 3010:6-9 sources isolated from active E252 over 60 ticks")


def flash(elf, enhanced):
    # Reuse the contact pool fixture. Replace type 44 with a plain positive
    # critical hit, then replay the actual 816EFCC4 selector and model callbacks.
    v = launch(elf)
    v.put(HIT + 132, "B", 129)
    v.put(HIT + 155, "B", enhanced)
    v.replace(0x81818714)
    assert impact(v)[0] == (41, 16)
    assert v.get(FX + 6, "B") == (2 if enhanced else 0,)
    if not enhanced:
        return
    v.put(0x83AB6098, "I", BANK)
    v.put(BANK, "B", 1)
    v.put(BANK + 48, "I", MODELS)
    scratch = 0x11d000
    v.put(FX + 24, "I", scratch)
    objs = iter([RENDER, RENDER + 256])
    angles = iter([100, 300])
    v.replace(0x81919CAE, lambda *_: 1)
    v.replace(0x81919C76, lambda *_: next(objs))
    v.replace(0x818FE0BE, lambda *_: next(angles))
    for pc in (0x81F82270, 0x81919E3C, 0x8100A2D8, 0x8172CB68, 0x810076DE, 0x8172CBEA, 0x818FE3BC):
        v.replace(pc)
    draws = []
    v.replace(0x81F820D0, lambda obj, mat, tint, mode: draws.append((obj, tint, mode)))
    v.run(0x81FCAD84, FX)
    for i in range(5):
        draws.clear()
        v.run(0x81FCAD84, FX)
        for n in range(2):
            v.run(0x81FCADFA, RENDER + n * 256)
            if i < 4:
                x, y, z, factor = v.get(scratch + n * 64 + 20, "4f")
                assert (x, round(y, 2), z, factor) == (3.5 - i, round(1 - .3*i, 2), 1, 1.5)
        assert draws == [(MODELS, 0xffafdfff, 2)] * (2 if i < 4 else 0)


if __name__ == "__main__":
    elf = Path(sys.argv[1]).read_bytes()
    tables(Path(sys.argv[2]))
    combat(elf)
    aura(elf)
    flash(elf, False)
    flash(elf, True)
    print("T116 row 200, E251/252, stamina, affinity, evasion, crit and 41:16:2 model draws passed")
