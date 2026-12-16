"""PC T217 and actual E519 expansion, item windows, minimum rate and E232 gates."""
from argparse import ArgumentParser
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from frontier_resistance import setup, arm, UC_HOOK_CODE
from verify_lion_frontier import DATA, HUNTER, WORLD, QUEST


def main(elf, dat):
    # Keep the real action and flag tests. Supply unrelated quest/party, item,
    # monster, buff and owner services, current HP and a secondary record.
    vm, data, put, run, effects = setup(elf, dat, (
        0x8182B4AA, 0x818216A2, 0x817695EC, 0x81849E08, 0x816AD9F0, 0x8182FD72,
        0x8184A1C2, 0x818DAB7A, 0x818D287E, 0x8184C4F0, 0x8158C9AE, 0x81849B60,
        0x81868698, 0x8190216E,
    ))
    assert struct.unpack_from("<H12x10H", data, 0xC7D600 + 42 * 34) == (217,) + (15, 519) * 5
    vm.mem_write(0x82D97028 + 434, struct.pack("<H", 42))
    assert [run(0x81145D94, 217, x) for x in (10, 14, 15, 20, 30)] == [0, 0, 519, 519, 519]
    children = (190, 452, 353, 232)
    for row, effect in enumerate(children, 364):
        assert struct.unpack_from("<7I", data, 0xC7A760 + row * 28) == (519, 1, effect, 0, 0, 0, 0)
    scratch, record, output = 0x101000, 0x103000, 0x105000
    put(scratch + 4 * 519, 364)
    put(scratch + 4 * 519 + 2140, 4)
    assert run(0x8102B1AE, scratch, 519, output, 16) == 4
    assert struct.unpack("<4H", vm.mem_read(output, 8)) == children
    effects.update(children)
    pointer, = struct.unpack_from("<I", data, 1268)
    assert pointer == 0x138FE00
    put(DATA + 1268, DATA + pointer)
    for base in (1., 1.3, 1.6):
        vm.mem_write(HUNTER + 3108, struct.pack("<f", base))
        run(0x818177E0, HUNTER)
        assert vm.mem_read(HUNTER + 3108, 4) == struct.pack("<f", max(base, 1.333))

    put(0x82C3B324, WORLD)
    put(WORLD + 128, QUEST)

    def value(cpu, address, *_):
        cpu.reg_write(arm.UC_ARM_REG_R0, record if address == 0x81818BF8 else hp)
        cpu.reg_write(arm.UC_ARM_REG_PC, cpu.reg_read(arm.UC_ARM_REG_LR))

    for address in (0x81818BF8, 0x8183EF72):
        vm.hook_add(UC_HOOK_CODE, value, begin=address, end=address)
    for hp, cap, hit, expected in ((49, 300, 99, 99), (50, 149, 99, 99), (50, 150, 50, 49),
                                   (50, 150, 99, 49), (71, 300, 101, 70), (71, 300, 69, 69)):
        put(HUNTER + 2858, cap)
        assert run(0x81742C8C, HUNTER, hit) == expected
    for base, offset, mask in ((HUNTER, 1564, 4), (HUNTER, 1568, 0x200000),
                               (HUNTER, 1568, 0x800000), (record, 1812, 128),
                               (record, 1812, 2048), (record, 1724, 2)):
        put(base + offset, mask)
        assert run(0x81742C8C, HUNTER, 99) == 99
        put(base + offset, 0)
        assert run(0x81742C8C, HUNTER, 99) == hp - 1
    for slot in (164, 165, 166, 170, 171, 172):
        put(HUNTER + 20, 512 + slot)
        assert run(0x81742C8C, HUNTER, 99) == (99 if slot in (165, 171) else hp - 1)
    vm.mem_write(HUNTER + 5, bytes([1]))
    put(HUNTER + 468, 1)
    for kind in (0, 1):
        for frame in (0, 37, 38, 179, 180):
            vm.mem_write(HUNTER + 476, struct.pack("<f", frame))
            speed = (2., 1.8)[kind] if (0, 38)[kind] <= frame < 180 else 1.
            for fn, ratio in ((0x817E0DA0, speed), (0x817DFF66, 1.5)):
                run(fn, HUNTER, kind)
                for offset in (480, 560):
                    assert vm.mem_read(HUNTER + offset, 4) == struct.pack("<f", 2 * ratio)
    print("PC T217, Vita E519 expansion, E190 windows, E353 floor, E232 thresholds and blocks passed")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("elf", type=Path)
    parser.add_argument("dat", type=Path)
    args = parser.parse_args()
    main(args.elf, args.dat)
