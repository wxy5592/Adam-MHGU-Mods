"""Reproduce ordinary sigil rolls 33/38 with PC recipes and the Vita executable."""
from pathlib import Path
import struct
import sys

from unicorn import UC_HOOK_CODE, arm_const as arm

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "plugins/great-sword-extreme/tests")]
from mhfz_dat import load_dat
from verify_assets import Machine, MEM


def replay(elf, dat):
    d = load_dat(dat)

    def word(offset):
        return struct.unpack_from("<I", d, offset)[0]

    recipes, pools, exclusions, costs = struct.unpack_from("<4I", d, 0x620)
    assert (recipes, pools, exclusions, costs) == (0xEACF00, 0xE96900, 0xE9C880, 0xEAA180)
    assert struct.unpack_from("<4H", d, word(16) + 568) == (382, 382, 382, 132)
    # A pool entry has category, weight, flags, inclusive minimum and maximum.
    for kind, maximum, expected in (
        (33, 15, [(1, 5, 5), (6, 10, 7), (11, 15, 10)]),
        (38, 5, [(1, 3, 10), (4, 5, 18)]),
    ):
        row = costs + 88 * kind
        bands = list(struct.iter_unpack("<hhB3x", d[row:row + 64]))
        assert [band for band in bands if band[2]] == expected
        assert word(row + 64) == maximum  # 813601BA fallback for one invalid value.
        ranges = [(lo, hi) for k, _, _, lo, hi in struct.iter_unpack(
            "<HBBhh", d[pools:pools + 382 * 64]) if k == kind]
        assert min(lo for lo, _ in ranges) == 1 and max(hi for _, hi in ranges) == maximum

    m = Machine(elf, thumb=True)
    bank, work, actor, table, owner = [MEM + i * 0x10000 for i in range(1, 6)]
    data, stack, quest, header, status = [MEM + i * 0x10000 for i in range(6, 11)]

    def read(addr, fmt):
        return struct.unpack("<" + fmt, m.c.mem_read(addr, struct.calcsize("<" + fmt)))

    m.put(0x823D43DC, 0x823D43E0)
    m.put(0x82BB48C0, bank)
    m.put(bank + 0x62C, table)
    m.c.mem_write(table, d[costs:costs + 132 * 88])
    m.put(0x82C3B320, owner)
    m.put(0x82C3B324, 0)
    m.trap(0x816D5C58, lambda *_: 3)  # Ordinary three-socket weapon.
    m.trap(0x81902A2C, lambda *_: 0)

    def generate(index, seed, rng):
        # 8141B87E supplies three relocated pointers relative to its +52 work block.
        mask = word(exclusions + index * 4)
        end = next(off + 2 for off in range(mask, mask + 512, 2)
                   if d[off:off + 2] == b"\xff\xff")
        for n, chunk in enumerate((d[recipes + 40 * index:recipes + 40 * (index + 1)],
                                   d[pools + 64 * index:pools + 64 * (index + 1)],
                                   d[mask:end])):
            dest = bank + (n + 1) * 0x1000
            m.put(work + 2148 + n * 4, dest)
            m.c.mem_write(dest, chunk)
        # Leave 816D6156, 818FE0BE, the modulo helpers, the duplicate check
        # 8141A05A, the budget test 81538A0C and random pool 81419F74 intact.
        m.put(0x8419A9A0, seed)
        m.put(0x84369626, rng)
        m.call(0x8141A19C, work, 0, 0, 0)
        return tuple(read(work + off, "3h") for off in (26926, 26986, 27046))

    for kind, maximum, pairs in ((33, 15, ((42, 4), (43, 4), (369, 2))),
                                  (38, 5, ((89, 4), (90, 4), (370, 252)))):
        found = set()
        for index, seed in pairs:
            for rng in range(1, 22):
                kinds, values, _ = generate(index, seed, rng)
                found.update(value for k, value in zip(kinds, values) if k == kind)
        assert found == set(range(1, maximum + 1)), (kind, found)
    print("Vita 8141A19C: generated every single value, 33 = 1..15 and 38 = 1..5")

    def equip(index, seed, rng, kind, maximum, cost):
        m.c.mem_write(actor + 2336, bytes(48))
        kinds, values, spent = generate(index, seed, rng)
        assert (kinds, values, spent) == ((kind,) * 3, (maximum,) * 3, (cost,) * 3)
        # The crafting screen passes three categories followed by three signed
        # values to 8153941C. Use the original inventory copy and load validator.
        entry = bank + 0x4000
        m.c.mem_write(entry, struct.pack("<8h", *kinds, *values, 0, 0))
        for slot in range(3):
            slot_id = m.call(0x8153941C, entry)
            assert slot_id < 300
            stored = 0x8350CE80 + 16 * slot_id
            for j in range(3):
                m.call(0x813601BA, 1, slot_id, stored + 2 * j, stored + 6 + 2 * j)
            assert m.c.mem_read(stored, 16) == m.c.mem_read(entry, 16)
            m.c.mem_write(actor + 2336 + 16 * slot, bytes(m.c.mem_read(stored, 16)))
            assert m.call(0x816D6A40, actor, kind, entry + 32) == 1
            assert read(entry + 32, "h") == (maximum * 3 * (slot + 1),)
        print(f"Vita {kind}: three occurrences per sigil, one/two/three sockets "
              f"{maximum * 3}/{maximum * 6}/{maximum * 9}")

    def run(start, stops):
        hooks = [m.c.hook_add(UC_HOOK_CODE, lambda cpu, *_: cpu.emu_stop(),
                              begin=pc, end=pc) for pc in stops]
        try:
            m.c.reg_write(arm.UC_ARM_REG_SP, stack)
            m.c.emu_start(start | 1, 0, count=30000)
            end = m.c.reg_read(arm.UC_ARM_REG_PC)
            assert end in stops, hex(end)
            return end
        finally:
            for hook in hooks:
                m.c.hook_del(hook)

    equip(369, 2, 41, 33, 15, 10)
    # 8183FFCC rolls 0..99 against 9+p, so a total of 91 already guarantees
    # a reroll of an eligible result. Only substitute the last RNG draw here.
    item = bank + 0x5000
    m.c.mem_write(item, struct.pack("<HH", 30, 45))
    m.put(stack + 8, actor)
    m.put(stack + 4, 0)
    m.trap(0x818FE0BE, lambda *_: 99)
    for p, weight, repeat in ((135, 30, True), (135, 29, False), (91, 30, True), (90, 30, False)):
        if p == 90:
            m.c.mem_write(actor + 2336 + 32, bytes(16))
        elif p == 91:
            m.c.mem_write(actor + 2336 + 32, struct.pack("<8h", 33, 0, 0, p - 90, 0, 0, 0, 0))
        for i, n in ((5, item), (6, weight * 100), (7, 100), (9, 65535), (10, 0), (11, 0)):
            m.c.reg_write(arm.UC_ARM_REG_R0 + i, n)
        end = run(0x8183FF34, (0x8183FEB0, 0x81840056))
        assert end == (0x8183FEB0 if repeat else 0x81840056)
    m.c.hook_del(m.hooks.pop(0x818FE0BE))
    print("Vita 33: 30% eligibility, last failed roll at 90, guaranteed reroll from 91")

    equip(370, 252, 9, 38, 5, 18)
    m.put(data, 10000)
    m.put(stack + 0x498, data + 0x1D00)
    m.put(stack + 0x49C, 0)
    for reg, value in ((0, actor), (1, 38), (2, stack), (10, data + 0x1C00)):
        m.c.reg_write(arm.UC_ARM_REG_R0 + reg, value)
    run(0x818A62EA, (0x818A63DE,))
    for off, num in ((0x1CC0, 29), (0x1DB0, 31)):
        assert read(data + off, "4I2H") == (1, 0, num, 20, 38, 45)

    # Stop after 818A392A has applied the selected row, before unrelated effects.
    m.put(0x82C3B324, quest)
    m.put(quest + 0x50, status)
    m.trap(0x81150618, lambda *_: 0)
    for present in (False, True):
        m.put(quest + 0x80, header if present else 0)
        for disabled in (0, 1):
            m.c.mem_write(owner + 0x23FF, bytes([disabled]))
            for flag in (0, 8):
                m.c.mem_write(header + 0x97, bytes([flag]))
                for rank in range(13):
                    m.c.mem_write(status + 0x5C, bytes([rank]))
                    special = present and not disabled and bool(flag or (rank >= 7 and rank != 8))
                    assert m.call(0x8184A1F4) == special
                    m.c.reg_write(arm.UC_ARM_REG_R0, data)
                    end = run(0x818ABFB0, (0x818ABFF6, 0x818AC1A6))
                    assert end == (0x818ABFF6 if special else 0x818AC1A6)
                    assert read(m.c.reg_read(arm.UC_ARM_REG_SP), "3I") == (
                        10000, 31 if special else 29, 20)
    print("Vita 38: 104 quest/header cases selected and applied 145% or 155% at p=45")


if __name__ == "__main__":
    replay(*map(Path, sys.argv[1:]))
