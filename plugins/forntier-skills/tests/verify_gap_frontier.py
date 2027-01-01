"""T221 / E523. Real Vita stage, power, gauge, charge and presentation calls."""
from pathlib import Path
import struct
import sys

from unicorn import arm_const as arm
sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_reflect_impact import Vita, OWNER, HIT, TARGET, POINT, ENV

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
from mhfz_dat import load_dat

DATA, TABLE, CONST, STATE, PLAYER = 0x110000, 0x111000, 0x112000, 0x113000, 0x114000
GAUGE = 0x82D97A50


def tables(v, db):
    def u(p):
        return struct.unpack_from("<I", db, p)[0]

    def copy(to, p, n):
        v.vm.mem_write(to, db[p:p+n])

    # PC table pointer slots are four bytes later for these two blocks.
    v.put(0x82BB48C0, "I", DATA)
    v.put(DATA + 0xB84, "I", TABLE)
    v.put(TABLE, "I", CONST)
    base = u(u(0xB88))
    assert base == 0xC79CE0
    copy(CONST, base, 48)
    for offset, fmt, expected in (
        (4, "3h", (40, 35, 30)), (8, "2h", (0, 32000)), (12, "3h", (3, 3, 4)),
        (20, "17f", (.4, .35, .35, .35, .3, .25, .5, .5, .45, .45, .6,
                      .45, .4, .4, .4, .3, .3)),
        (24, "2h", (0, 50)), (28, "2h", (100, 120)), (32, "2h", (100, 200)),
        (36, "2h", (100, 300)), (40, "2h", (100, 85)),
    ):
        p = u(base + offset)
        block = struct.pack("<" + fmt, *expected)
        assert db[p:p+len(block)] == block
        v.put(CONST + offset, "I", CONST + p - base)
        copy(CONST + p - base, p, len(block))
    assert v.get(CONST + 44, "h") == (6000,)
    v.put(DATA + 0xA6C, "I", TABLE + 128)
    for offset in range(36, 60, 4):
        p = TABLE + 256 + 8 * offset
        v.put(TABLE + 128 + offset, "I", p)
        copy(p, u(u(0xA70) + offset), 28)
    for offset, into, size in [(0x72C, 0x118000, 138 * 32), (16, 0x11A000, 0x300)]:
        v.put(DATA + offset, "I", into)
        copy(into, u(offset), size)
    assert v.get(0x8270F1DC, "2B") == (11, 60)
    assert v.get(0x8270F1E4, "2B") == (12, 61)
    for off, first, second, final in (
        (20, (0, 0, 0, 8, 8, 8, 5, 5, 5, 0, 0, 0),
         (5, 6, 7, 11, 12, 14, 6, 7, 7, 3, 3, 3),
         (13, 15, 17, 17, 19, 22, 10, 11, 12, 7, 7, 7)),
        (8, (0, 0, 0, 7, 7, 7, 4, 4, 4, 0, 0, 0),
         (6, 8, 10, 11, 13, 17, 6, 7, 8, 4, 4, 4),
         (9, 11, 13, 13, 15, 19, 7, 8, 9, 7, 7, 7)),
    ):
        for index, ammo in enumerate((*range(6), 9, 10, 11, 49, 50, 51)):
            row, = struct.unpack_from("<h", db, u(u(0xA70)) + 36 * ammo + 4)
            at = u(u(u(0xA70) + off) + 4 * row)
            assert struct.unpack_from("<2h2xh", db, at) == (first[index], second[index], final[index])
            if ammo == 0:
                copy(TABLE + 1024 + 16 * off, at, 16)
    for i, values in enumerate(((6, 9, 9, 11), (2, 7, 7, 9), (8, 14, 14, 16))):
        p = u(0x660) + 332 + 16 * i
        assert struct.unpack_from("<4h", db, p) == values
        copy(TABLE + 1024 + i * 16, p, 16)


def verify(elf, db):
    v = Vita(elf.read_bytes())
    tables(v, load_dat(db))
    put, get, run, replace = v.put, v.get, v.run, v.replace
    put(0x82C3B320, "I", ENV)
    put(0x82C35D10, "I", ENV + 0x4000)
    put(ENV + 9208, "B", 7)
    put(OWNER + 12, "H", 7)
    put(HIT + 172, "I4xI", OWNER, TARGET)
    put(HIT + 28, "I", STATE)
    put(TARGET + 16, "B", 1)
    replace(0x8114690C, lambda a, skill, *_: int(a == OWNER and skill in skills))
    replace(0x81818BF8, lambda a, *_: PLAYER if a == OWNER else 0)
    replace(0x8186A038, lambda _, weapon, *_args: int(extra and weapon == 10))
    replace(0x8182C996, lambda *_: 4)
    for addr in (0x816BC64C, 0x8182E052, 0x8182E032, 0x817C434C, 0x8182E6D2, 0x81E2EBAC):
        replace(addr)

    def regs(**values):
        for name, value in values.items():
            v.vm.reg_write(getattr(arm, "UC_ARM_REG_" + name), value)

    extra = False
    for enabled in (False, True):
        skills = {523} if enabled else set()
        for weapon, offset, tick, wanted in (
            (1, 20, 5, 214 if enabled else 200),
            (5, 8, 6, 160 if enabled else 150),
            (10, 0, 9, 160 if enabled else 150),
        ):
            put(OWNER + 3, "B", weapon)
            row = TABLE + 1024 + 16 * offset
            for age in (tick, tick + 1):
                put(HIT + 148, "h", age)
                put(STATE + 1, "B", 0)
                if weapon == 10:
                    regs(R5=HIT, R6=STATE, R8=row, R9=OWNER, R11=POINT, R12=0)
                    run(0x81E31030, end=0x81E312E4)
                    put(HIT + 132, "B", 12)
                    put(STATE + 4, "f", 100.)
                    regs(R4=STATE, R5=get(STATE + 1, "B")[0], R6=HIT)
                    run(0x81E2FDB8, end=0x81E2FF0E)
                    assert get(HIT + 132, "B") == ((61 if enabled and age == tick else 14),)
                else:
                    # Start at the first comparison of boundary[0] with age.
                    regs(R4=STATE, R6=HIT, R7=row, S16=0x3F800000)
                    v.vm.reg_write(arm.UC_ARM_REG_SP, 0x10EFF0)
                    v.vm.reg_write(arm.UC_ARM_REG_LR, 0)
                    v.vm.emu_start(0x81DC861D, 0x81DC86A2, count=150)
                    assert v.vm.reg_read(arm.UC_ARM_REG_PC) == 0x81DC86A2
                    put(STATE + 16, "f", 100.)
                    regs(R4=STATE, R6=HIT)
                    run(0x81DC5D4E, end=0x81DC5DEC)
                assert (get(STATE + 1, "B") == (1,)) == (enabled and age == tick)
                expected = wanted if age == tick else 200 if weapon == 1 else 150
                assert get(HIT + 108, "H") == (expected,), (weapon, age, get(HIT + 108, "H"))
    assert [i for i in range(64) if run(0x8166D8F4, i)] == [*range(6), 9, 10, 11, 49, 50, 51]
    for weapon, ammo, points in [(1, 3, 120), (5, 4, 90), (5, 50, 90), (10, 8, 200), (10, 12, 180)]:
        put(OWNER + 3, "B", weapon)
        put(HIT + 6, "H", ammo)
        put(HIT + 108, "H", 100)
        put(GAUGE, "4I", 0, 0, 0, 60 << 16)
        run(0x8114A6D4, OWNER, HIT, 3, 0)
        assert get(GAUGE + 4, "IIHH") == (0, 0, 60, 60)
        run(0x8114A6D4, OWNER, HIT, 1, 0)
        assert get(GAUGE + 4) == (points,)
    for weapon, seconds in ((1, 40), (5, 35), (10, 30)):
        put(OWNER + 3, "B", weapon)
        put(HIT + 6, "H", 0)
        put(HIT + 108, "H", 2500)
        put(GAUGE, "5I", 0, 0, 0, 60 << 16, 0)
        for window in range(6):
            for _ in range(2):
                run(0x8114A6D4, OWNER, HIT, 1, 0)
            assert get(GAUGE + 4) == ((window + 1) * 6000,)
            if window < 5:
                for _ in range(60):
                    run(0x81149F1E, GAUGE, OWNER)
        for i in range(seconds * 30 + 1):
            run(0x81149F1E, GAUGE, OWNER)
            assert get(GAUGE, "H") == get(PLAYER + 1624) == (int(i < seconds * 30),)
        assert get(GAUGE + 4, "II") == (0, 0)

    for extra, rapid, before, after in (
        (False, False, [30, 36, 60], [24, 28, 48]),
        (False, True, [25, 30, 51], [20, 24, 40]),
        (True, True, [21, 26, 43], [21, 26, 43]),
    ):
        skills = {523, 51} if rapid else {523}
        for level, expected in enumerate((before, after)):
            put(GAUGE, "H", level)
            assert [run(0x81208D24, OWNER, n) for n in range(3)] == expected

    # Capture Vita's particle requests and positional cues before rendering.
    fx, se = [], []
    replace(0x81FFE876, lambda *_: 1)
    replace(0x8182B5C6, lambda *_: 1)
    replace(0x8182E730, lambda *_: int(frame > 0))
    replace(0x81FD38F4, lambda p, *_: fx.append((frame, *get(p + 64, "II"), get(p + 76)[0])))
    replace(0x818DD2DC, lambda actor, cue, flag, p: se.append((actor, cue, flag, p)))
    for frame in range(30):
        run(0x8114A0D0, OWNER)
    assert fx == [(0, 3012, 15, OWNER), (0, 3012, 14, OWNER), (29, 3012, 14, OWNER)]
    assert se == [(OWNER, 47, 0, OWNER + 172)]
    replace(0x81F497FC, lambda bank, cue, p, _: fx.append((bank, cue, p)))
    replace(0x818DCBC2, lambda *args: se.append(args))
    for slot, selector in ((7, 13), (8, 12)):
        put(OWNER + 3, "B", 1)
        put(OWNER + 12, "H", slot)
        regs(R7=POINT, R8=HIT, R9=TARGET, R10=OWNER, R11=1)
        run(0x816F08D0, 61, 0, 0, 61, end=0x816F0934)
        assert fx[-1] == (3012, selector, POINT) and se[-1] == (1, 101, 0, POINT)
    print("E523 Vita distance, raw power, PC corrections, 60-tick cap, 40/35/30 s, bow charge, FX and cues passed")


if __name__ == "__main__":
    verify(*map(Path, sys.argv[1:]))
