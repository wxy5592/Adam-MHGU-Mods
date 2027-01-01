"""Replay the Vita hunter name rows and the two independent icon rotations."""
from pathlib import Path
import struct
import sys

from unicorn import UC_HOOK_CODE, arm_const as arm
sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_reflect_impact import ENV, OWNER, STOP, Vita


CLOCK = 0x83A8F6E4
SP = STOP - 16
CROPS = {1: (80, 256), 2: (100, 256), 3: (160, 256), 4: (140, 276), 5: (220, 276)}


def scalar(v):
    return struct.unpack("<f", struct.pack("<I", v.vm.reg_read(arm.UC_ARM_REG_S0)))[0]


def primary(v):
    reg = v.vm.reg_write
    # Replay the increment that feeds the global animation phase, including wrap.
    for last in (0, 28, 29, 59, 65535):
        v.put(CLOCK, "H", last)
        v.run(0x81730260, end=0x81730276)
        assert v.get(CLOCK, "H") == ((last + 1) & 65535,)

    # Supply the upstream roster after sorting. Keep 817899CA's actual
    # per-row iteration, hunter stride and position arguments.
    rows = []
    v.replace(0x81788F4C, lambda a, y, _, i: rows.append((a, scalar(v), y, i)))
    v.replace(0x81F46550)
    v.replace(0x8182B03C, lambda a, *_: int(a == OWNER))
    v.replace(0x810146DA)
    for order in ((), (0,), (0, 2, 3, 1)):
        rows.clear()
        v.put(SP + 0x24, "4I", *(order + (0,) * (4 - len(order))))
        v.put(SP + 0x44, "2I", OWNER, 0)
        reg(arm.UC_ARM_REG_R10, len(order))
        v.run(0x81789C18, end=0x81789D20)
        assert rows == [(OWNER + 4176 * n, 3., 103 + i * 34, i) for i, n in enumerate(order)]

    # Run the caller's visibility gate, 81788950, the real signed remainder,
    # weapon sprite selection, HP boundary, and the E251/E252 cap / Dash check.
    v.put(0x82C3B320, "I", ENV)
    for pc in (0x816BE94C, 0x820CC61E, 0x8186A038, 0x819026B2, 0x817CBDC2,
               0x8181D906, 0x82018E7E, 0x816BB51C, 0x816BB474, 0x818386E8,
               0x81869F40, 0x82017C46):
        v.replace(pc)
    flags = set()
    v.replace(0x816DD2CA, lambda *_: int("name" in flags))
    v.replace(0x81741C0C, lambda *_: int("mode" in flags))
    v.replace(0x8114FC34, lambda *_: int("hidden" in flags))
    v.replace(0x8183EF72, lambda *_: 40 if "low" in flags else 41)
    v.replace(0x8114690C, lambda a, e, *_: int(e in flags))
    v.replace(0x816BB5C4, lambda *_: int("armor" in flags))
    v.replace(0x8182C996, lambda *_: 4 if "rank4" in flags else 0)
    v.replace(0x812905D8, lambda *_: int("gear" in flags))
    v.replace(0x816C7DBA, lambda a, tag, *_: int(tag in flags))
    v.replace(0x818131E2, lambda *_: int(489 in flags) + 2 * int(490 in flags))
    v.replace(0x8182B166, lambda *_: int("special" in flags))
    v.replace(0x8182FB3E, lambda a, code, *_: int(code in flags))

    # Inspect the actual list at the remainder call. Intercept texture bind
    # and draw calls before the GPU; group 4 sequence lengths follow mhf.bin.
    lists, draws, textures = [], [], []

    def observe(cpu, *_):
        n = cpu.reg_read(arm.UC_ARM_REG_R1)
        lists.append(v.get(cpu.reg_read(arm.UC_ARM_REG_SP) + 0x24, f"{n}I"))

    v.vm.hook_add(UC_HOOK_CODE, observe, begin=0x81788AEA, end=0x81788AEA)
    v.replace(0x81716DF6, lambda a, b, *_: textures.append((a, b)))
    v.replace(0x818FE3FC, lambda a, *_: textures.append(a))
    v.replace(0x8100ECE8, lambda p, *_: draws.append(v.get(p, "4hI4h")))

    def weapon(group, seq, kind, x):
        y, _, w, h = v.get(v.vm.reg_read(arm.UC_ARM_REG_SP), "4I")
        draws.append((group, seq, kind, x, y, w, h))

    v.replace(0x81790534, weapon)
    v.replace(0x81790D0E, lambda g, seq, *_: {17: 0, 18: 80}[seq])
    v.replace(0x81790C9A, lambda *args: draws.append((*args, scalar(v))))
    v.replace(0x8179070C, lambda *args: draws.append(args))

    def check(t, expected, row=0, weapon=7, cap=75, dash=0):
        lists.clear()
        textures.clear()
        draws.clear()
        a, x, y, _ = rows[row]
        v.put(CLOCK, "H", t)
        v.put(a + 3, "B", weapon)
        v.put(a + 12, "H", (a - OWNER) // 4176)
        v.put(a + 2858, "h", cap)
        v.put(a + 2932, "h", dash)
        reg(arm.UC_ARM_REG_S18, struct.unpack("<I", struct.pack("<f", x))[0])
        reg(arm.UC_ARM_REG_R10, a)
        reg(arm.UC_ARM_REG_R9, y)
        v.run(0x81789066, end=0x81789088)
        if not expected:
            assert not lists and not draws
            return
        assert lists == [expected], (t, flags, lists)
        current = expected[t // 30 % len(expected)]
        if current == 0:
            seq, kind = (130, 0) if "special" in flags else (129, weapon)
            draw = (3, seq, kind, 26, y + 5, 20, 18)
        elif current in CROPS:
            u, top = CROPS[current]
            dx, dy = (26, 5) if current < 3 else (28, 4)
            assert textures == [(1, 2008), 2008]
            draw = (dx, y + dy, 20, 18, 0xFFFFFFFF, u, top, u + 20, top + 20)
        elif current in (6, 7):
            draw = (4, 11 + current, 28, y + 4, 0 if current == 6 else (2 * t) % 81)
        else:
            draw = (4, 69, 28, y + 4)
        assert draws == [draw], (t, current, draw, draws)

    for w in range(14):
        check(30, (0,), weapon=w)
    for effect in (453, 454, 460, 461, 523):
        flags = {effect}
        check(30, (0,))
    flags = {"low", 179, 181, 252, "armor", "rank4", "gear", 23, 24, 489}
    full = (0, 1, 3, 4, 5, 6, 7, 8)
    for i in range(9):
        for t in (30 * i, 30 * i + 29):
            check(t, full)
    check(65535, full)
    flags = {251, 25}
    for row in range(4):
        check(30, (0, 3, 7), row=row)
        check(60, (0, 3, 7), row=row)
    check(60, (0, 7), dash=1)
    check(60, (0, 7), cap=76)
    flags = {"low", 181, "rank4", 490}
    check(30, (0, 2, 8))
    flags = {180, 181}
    check(30, (0,))
    flags.update({"mode", "low"})
    check(30, (0, 1))
    flags = {"special", 23, 105, 106}
    check(0, (0, 6, 7))
    flags.remove(106)
    check(60, (0, 6, 6))
    flags = {"hidden", 251, 23}
    check(30, (0,))
    flags = {"mode", "name"}
    check(30, ())
    flags = {494, 516, 529}
    check(30, (0,))
    print("Vita 81788950: clock wrap, four rows, list rebuild, 30-tick rotation, crops and sequences passed")

    # E494 is in a separate local-only branch, prior to the list selector.
    # Feed C7A204's maximum and replace only the animated color and final draw.
    state = 0x110000
    v.put(0x82BB48C0, "I", ENV)
    v.put(ENV + 0x9AC, "I", ENV + 0x1000)
    v.put(ENV + 0x1000, "I", ENV + 0x1100)
    v.put(ENV + 0x1104, "I", 250000)
    v.replace(0x81818BF8, lambda *_: state)
    v.replace(0x8182B4AA)
    v.replace(0x8182C992)
    v.replace(0x81817BAE, lambda *_: 0xFFAABBCC)
    v.replace(0x8100EA40, lambda p, *_: draws.append(v.get(p, "4hI")))
    for amount, active, width in ((0, 0, 0), (125000, 0, 58), (300000, 0, 116), (1, 1, 116)):
        draws.clear()
        v.put(state + 1348, "ih", amount, active)
        v.run(0x817895BA, end=0x81789610)
        color = 0xFFAABBCC if active else 0xFFF0F000
        assert draws == ([(31, 126, 31 + width, 128, color)] if width else [])
    draws.clear()
    flags.clear()
    v.run(0x817895BA, end=0x81789610)
    assert not draws
    flags.add(494)
    reg(arm.UC_ARM_REG_R10, rows[1][0])
    # This target was previously translated as the start of a longer block.
    v.vm.ctl_remove_cache(0x81789066, 0x81789088)
    v.run(0x817895BA, end=0x81789066)
    assert not draws
    print("Vita 81815832: separate local E494 gauge, width clamp and full active state passed")


def secondary(v):
    # The second position is driven by per-hunter countdowns and status bits,
    # not by the first position's global clock. Supply only the scene state.
    hunter, state = 0x83A28E70, 0x110000
    v.put(0x82C35D10, "I", ENV)
    v.replace(0x81818BF8, lambda a, *_: state + (a - hunter) // 4176 * 2048)
    for pc in (0x81898A2C, 0x818FE2EA, 0x818FE4CA, 0x818FE3BC, 0x81716DF6, 0x818FE3FC,
               0x817C47C4, 0x817C46F6, 0x817422C0):
        v.replace(pc)
    v.replace(0x817422AA, lambda *_: 1)
    v.replace(0x817C3EBE, lambda *_: 0x119000)  # only for 4:80's transform
    draws = []
    v.replace(0x8100ECE8, lambda p, *_: draws.append(v.get(p, "4hI4h")))
    v.replace(0x817904A2, lambda g, s, k, *_: draws.append((g, s, k)))

    # 816ADD52 reads five live timers. Each of the three variants
    # produces a different row in the same 90-bit table.
    for i in range(5):
        for rank, start in enumerate((46, 40, 60)):
            v.put(hunter + 1564, "2I", 0, 0)
            v.put(state + 1812, "I", 0)
            v.put(state + 1672 + i * 8, "h2xI", 1, rank)
            v.run(0x816ADD52, hunter)
            bit = start + i
            banks = [0] * 3
            banks[bit // 30] = 1 << (bit % 30)
            assert (*v.get(hunter + 1564, "2I"), *v.get(state + 1812)) == tuple(banks)
            v.put(state + 1672 + i * 8, "h", 0)

    def update(active, slot=0):
        actor = hunter + slot * 4176
        v.put(actor + 12, "H", slot)
        v.put(actor + 1564, "2I", 0, 0)
        v.put(state + slot * 2048 + 1812, "I", 0)
        for n in active:
            mask = ((n // 30) << 30) | (1 << (n % 30))
            v.run(0x8182E6D2, actor, mask, 1)
            assert v.run(0x8182B5C6, actor, mask)
        draws.clear()
        v.vm.reg_write(arm.UC_ARM_REG_S18, struct.unpack("<I", struct.pack("<f", 3.))[0])
        v.vm.reg_write(arm.UC_ARM_REG_R9, 103 + 34 * slot)
        v.vm.reg_write(arm.UC_ARM_REG_R10, actor)
        v.run(0x817897F8, end=0x81789814)
        return v.get(ENV + 36 + slot, "B")[0], v.get(ENV + 16 + 2 * slot, "h")[0]

    def rect(n, slot=0):
        xy = (209 if n == 72 else 177, 105 + 34 * slot)
        return (*xy, 25, 20, 0xFFFFFFFF, *v.get(0x8258C406 + 8 * n, "4h"))

    # Force each of the 90 bits alone and compare the actual selector to
    # its eligibility table. 72 is drawn independently; 76/77/86/87/88 skip.
    assert v.get(0x8258C406 + 8 * 84, "4h") == (-1, -1, -1, -1)
    for n in range(90):
        result = update([n])
        if n == 72:
            assert result == (0, -1) and draws == [rect(n)]
        elif v.get(0x8258C406 + 8 * n, "h")[0] < 0:
            assert result == (0, -1) and not draws, n
        elif n in (*range(40, 45), *range(46, 51), 53):
            assert result == (n, 20) and len(draws) == 1 and draws[0][:2] == (4, 80)
        else:
            assert result == (n, 20) and draws == [rect(n)], (n, result, draws)
        assert update([]) == (0, -1) and not draws
    for n in (76, 77, 86, 87, 88):
        assert v.get(0x8258C406 + 8 * n, "4h") == (-1,) * 4
    for n, x in ((22, 21), (23, 1), (82, 21), (83, 1)):
        assert v.get(0x8258C406 + 8 * n, "4h") == (x, 317, x + 18, 335)

    # One new entry every twenty calls, skipping unavailable and blank rows.
    # No reset when other effects change; immediate reselection on expiry.
    for i in range(81):
        n = (22, 23, 82, 83)[i // 20 % 4]
        assert update([22, 23, 72, 76, 82, 83, 88]) == (n, 20 - i % 20)
        assert draws == [rect(n), rect(72)]
    assert update([22, 23], 1) == (22, 20) and draws == [rect(22, 1)]
    assert update([22]) == (22, 19)
    assert update([23, 82]) == (23, 20) and draws == [rect(23)]
    assert update([82]) == (82, 20) and draws == [rect(82)]
    assert update([22, 23], 1) == (22, 19)
    assert update([]) == (0, -1)
    assert update([0, 22]) == (22, 20)
    assert update([0]) == (0, 20) and draws == [rect(0)]
    print("Vita 817886C2: 90 flags, 20-call rotation, independent rows, expiry and extra slot 72 passed")


def verify(path):
    elf = path.read_bytes()
    primary(Vita(elf))
    secondary(Vita(elf))


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
