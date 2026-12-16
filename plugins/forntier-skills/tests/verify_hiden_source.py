"""Replay all 14 weapons against the original Vita code and PC point table."""
from hashlib import sha256
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_lion_frontier import (
    DATA, ELF, HUNTER, STOP, UC_HOOK_CODE, WORLD, arm, load_dat, machine,
)

FULL = (313, 337, 321, 329, 305, 341, 309, 317, 325, 333, 345, 466, 506, 530)


def main(path, dat):
    elf = path.read_bytes()
    assert sha256(elf).hexdigest() == ELF
    raw = load_dat(dat)
    assert sha256(raw).hexdigest().startswith("9331becf8fad1423")
    vm = machine(elf)
    vm.mem_map(0x100000, 0x10000)
    vm.mem_map(DATA, (len(raw) + 4095) & ~4095)
    vm.mem_write(DATA, raw)

    def ptr(offset):
        return struct.unpack_from("<I", raw, offset)[0]

    def put(address, fmt, value):
        vm.mem_write(address, struct.pack("<" + fmt, value))

    def call(entry, *args):
        for i, value in enumerate(args):
            vm.reg_write(arm.UC_ARM_REG_R0 + i, value & 0xFFFFFFFF)
        vm.reg_write(arm.UC_ARM_REG_SP, STOP - 16)
        vm.reg_write(arm.UC_ARM_REG_LR, STOP | 1)
        vm.emu_start(entry | 1, STOP, count=5000)
        assert vm.reg_read(arm.UC_ARM_REG_PC) == STOP
        return vm.reg_read(arm.UC_ARM_REG_R0)

    def stub(pc, fn):
        def hook(cpu, *_):
            cpu.reg_write(arm.UC_ARM_REG_R0, fn(cpu.reg_read(arm.UC_ARM_REG_R1)))
            cpu.reg_write(arm.UC_ARM_REG_PC, cpu.reg_read(arm.UC_ARM_REG_LR))

        vm.hook_add(UC_HOOK_CODE, hook, begin=pc, end=pc)

    # Relocate the PC tables referenced by the Vita routines.
    put(0x82BB48C0, "I", DATA)
    for offset in (0xEC, 0x660, 0x72C, 16):
        put(DATA + offset, "I", DATA + ptr(offset))
    put(0x82C3B320, "I", WORLD)
    assert struct.unpack("<14H", vm.mem_read(0x82C36EE4, 28)) == FULL
    stub(0x8114690C, lambda e: int(e == effect))
    stub(0x816BC05C, lambda _: 0)
    cases = 0
    for row, tree in enumerate((*range(129, 137), 211, 187, 224, 137, 138, 139)):
        t, base = struct.unpack_from("<H22xH", raw, ptr(0xEC) + row * 34)
        assert t == tree
        w = FULL.index(base)
        put(0x82D97028 + t * 2, "H", row)
        put(HUNTER + 3, "B", w)
        for pts in (-30, -25, -15, -10, -9, 0, 9, 10, 19, 20, 29, 30, 40):
            effect = call(0x81145D94, t, pts)
            rank = 1 if pts <= -10 else 0 if pts < 10 else min(4, pts // 10 + 1)
            assert effect == (base + 4 - rank if rank else 0), (w, pts, effect)
            assert call(0x8182C996, HUNTER, w) == rank
            assert call(0x8182C996, HUNTER, (w + 1) % 14) == 0
            cases += 1

    state = 0x109000
    stub(0x812905D8, lambda _: 0)
    stub(0x8121D206, lambda _: state)
    stub(0x8182E052, lambda _: 0)
    for src, dst, field in ((0xB90, 0xB8C, 20), (0xA88, 0xA84, 24)):
        put(DATA + dst, "I", DATA + ptr(src))
        put(DATA + ptr(src) + field, "I", DATA + ptr(ptr(src) + field))

    # Isolate the attack block. No earlier or later modifiers are injected.
    def attack(value, timer=0):
        put(state + 134, "h", timer)
        vm.reg_write(arm.UC_ARM_REG_R8, HUNTER)
        vm.reg_write(arm.UC_ARM_REG_R6, HUNTER + 1024)
        vm.reg_write(arm.UC_ARM_REG_R0, value)
        vm.reg_write(arm.UC_ARM_REG_SP, STOP - 32)
        vm.emu_start(0x81830669, 0x818306D2, count=2000)
        assert vm.reg_read(arm.UC_ARM_REG_PC) == 0x818306D2
        return vm.reg_read(arm.UC_ARM_REG_R5)

    for w, base in enumerate(FULL):
        put(HUNTER + 3, "B", w)
        ranged = w in (1, 5, 10)
        cap = 130 if ranged or w == 4 else 120
        for rank, expected in enumerate((100, 80, 100, 120 if w == 4 else 110, cap)):
            effect = base + 4 - rank if rank else 0
            assert attack(100) == expected, (w, rank)
        # 333 alone cannot distinguish the two truncation orders (both 410).
        for raw in (29, 34, 115, 285, 333):
            first = raw * 103 // 100 if w == 13 else raw
            assert attack(raw, 1) == first * cap // 100, (w, raw)
    print(f"MHF-Z verified {cases} point cases, weapon gates, 14 attack curves through ordinary full rank")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
