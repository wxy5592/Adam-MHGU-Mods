"""Vita retail w05 day 9 with PC distance data. No client data is written."""
from pathlib import Path
import sys

from unicorn import arm_const as arm

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "forntier-skills/tests"))
from verify_gap_frontier import Vita, OWNER, HIT, ENV, STATE, TABLE, tables, load_dat


def verify(elf, db):
    v = Vita(elf.read_bytes())
    tables(v, load_dat(db))
    put, get, run, replace = v.put, v.get, v.run, v.replace
    put(0x82C3B320, "I", ENV)
    put(0x82C35D10, "I", ENV + 0x4000)
    put(ENV + 9208, "B", 7)
    put(ENV + 9215, "B", 1)
    put(OWNER + 12, "H", 7)
    put(OWNER + 3, "B", 5)
    put(HIT + 172, "I", OWNER)
    put(HIT + 28, "I", STATE)
    # Replace the event calendar, skill lookup and unrelated passive effects.
    # The weapon/day assignment, band selection and status gates remain retail.
    for addr in (0x816BC64C, 0x8182E052, 0x8182E032, 0x817C434C, 0x8182E6D2,
                 0x81E2EBAC, 0x8182B4AA, 0x816BC05C):
        replace(addr)
    replace(0x81869DAA, lambda *_: (1 << 5) if day else 0)
    replace(0x81869D1A, lambda *_: 0)
    replace(0x8114690C, lambda actor, skill, *_: int(gap and actor == OWNER and skill == 523))

    def power():
        put(STATE + 16, "f", 100.)
        v.vm.reg_write(arm.UC_ARM_REG_R4, STATE)
        v.vm.reg_write(arm.UC_ARM_REG_R6, HIT)
        run(0x81DC5D4E, end=0x81DC5DEC)
        return get(HIT + 108, "H")[0]

    gap = False
    for day, expected in ((False, [100, 160, 150, 150, 100, 80, 50]),
                          (True, [100, 214, 200, 170, 100, 80, 50])):
        assert run(0x81869F40, OWNER) == run(0x8186A038, OWNER, 9) == day
        assert not run(0x8186A038, OWNER, 0)
        for band, wanted in enumerate(expected):
            put(STATE + 1, "B", band)
            assert power() == wanted
        # Actual first-row boundary. Row 2 exists but is skipped for w05.
        for gap in (False, True):
            for age in (6, 7):
                put(HIT + 148, "h", age)
                put(STATE + 1, "B", 0)
                for reg, value in ((arm.UC_ARM_REG_R4, STATE), (arm.UC_ARM_REG_R6, HIT),
                                   (arm.UC_ARM_REG_R7, TABLE + 1024 + 16 * 8),
                                   (arm.UC_ARM_REG_S16, 0x3F800000),
                                   (arm.UC_ARM_REG_SP, 0x10EFF0), (arm.UC_ARM_REG_LR, 0)):
                    v.vm.reg_write(reg, value)
                v.vm.emu_start(0x81DC861D, 0x81DC86A2, count=150)
                assert v.vm.reg_read(arm.UC_ARM_REG_PC) == 0x81DC86A2
                band = 1 if gap and age == 6 else 3
                assert get(STATE + 1, "B") == (band,)
                assert power() == expected[band]
        for kind in (0, 6, 9):
            put(HIT + 4, "H", kind)
            run(0x816F9D22, OWNER, HIT)
            assert v.vm.reg_read(arm.UC_ARM_REG_S0) == (
                0x3F99999A if day and kind != 9 else 0x3F800000
            )
    print("Vita w05 event 9, status 1.20 and ordinary/precise bands 1.50/1.60 -> 1.70/2.14 passed")


if __name__ == "__main__":
    verify(*map(Path, sys.argv[1:]))
