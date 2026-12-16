"""Replay the Vita guard, counter, particle and sound, then read the attack geometry."""
from hashlib import sha256
import math
from pathlib import Path
import struct
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, arm_const as arm

ELF = "a9983efc46ef75bdc0d66e57913da7374d32224f5112ef64580849e4e0cd3be9"
HUNTER, CONTACT, SOURCE = 0x101000, 0x103000, 0x104000
STOP = 0x10F000


def main(path):
    elf = path.read_bytes()
    assert sha256(elf).hexdigest() == ELF, "unexpected MHF-Z Vita executable"
    vm = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    vm.mem_map(0x100000, 0x10000)
    vm.mem_map(0x81000000, 0x4000000)
    start, = struct.unpack_from("<I", elf, 28)
    stride, count = struct.unpack_from("<HH", elf, 42)
    for i in range(count):
        kind, offset, base, _, size, *_ = struct.unpack_from("<8I", elf, start + i * stride)
        if kind == 1:
            vm.mem_write(base, elf[offset:offset + size])
    vm.reg_write(arm.UC_ARM_REG_C1_C0_2, 0xF00000)
    vm.reg_write(arm.UC_ARM_REG_FPEXC, 0x40000000)

    def put(addr, fmt, *data):
        vm.mem_write(addr, struct.pack("<" + fmt, *data))

    def get(addr, fmt):
        return struct.unpack("<" + fmt, vm.mem_read(addr, struct.calcsize("<" + fmt)))

    def replace(addr, action, argc=3):
        def call(cpu, *_):
            args = [cpu.reg_read(arm.UC_ARM_REG_R0 + i) for i in range(min(argc, 4))]
            if argc > 4:
                args.extend(get(cpu.reg_read(arm.UC_ARM_REG_SP), f"{argc - 4}I"))
            cpu.reg_write(arm.UC_ARM_REG_R0, action(*args) or 0)
            cpu.reg_write(arm.UC_ARM_REG_PC, cpu.reg_read(arm.UC_ARM_REG_LR))
        vm.hook_add(UC_HOOK_CODE, call, begin=addr, end=addr)

    def run(entry, end):
        vm.reg_write(arm.UC_ARM_REG_SP, STOP - 16)
        vm.reg_write(arm.UC_ARM_REG_LR, STOP | 1)
        vm.reg_write(arm.UC_ARM_REG_R0, HUNTER)
        vm.reg_write(arm.UC_ARM_REG_R1, 0)
        vm.emu_start(entry | 1, end, count=10000)
        assert vm.reg_read(arm.UC_ARM_REG_PC) == end

    # The ordinary facing check and guard reaction have already succeeded.
    # Run 818DABC8, the style helpers and the source/flags/skill checks.
    for addr in (0x817423E4, 0x817CD87A, 0x81744DA0, 0x818184E8, 0x8183EF72,
                 0x81733B20, 0x8186A038, 0x8134EC6C):
        replace(addr, lambda *_: 0)
    replace(0x81813350, lambda *_: 1)
    replace(0x8182B54E, lambda *_: 1)
    replace(0x8114690C, lambda _, effect, __: int(effect == active))
    active = 518

    def accepted(weapon, style=0, power=1, flags=0, source_type=1):
        put(HUNTER + 3, "B", weapon)
        put(HUNTER + 3394, "B", style)
        put(HUNTER + 1048, "I", flags)
        put(HUNTER + 2248, "I", CONTACT)
        put(HUNTER + 3669, "B", 0)
        put(CONTACT + 108, "H", power)
        put(CONTACT + 172, "I", SOURCE)
        put(SOURCE + 16, "B", source_type)
        run(0x81745C1E, 0x81745D8C)
        return get(HUNTER + 3669, "B")[0]

    for style in range(4):
        actual = {w for w in range(14) if accepted(w, style)}
        assert actual == {0, 3, 4, 9, 11, 13} | ({7} if style == 3 else set()) | (
            {12} if style in (2, 3) else set()
        ), (style, actual)
    assert not accepted(0, power=0) and not accepted(0, flags=32)
    assert not accepted(0, source_type=0)
    active = 0
    assert not accepted(0)
    print("Vita 81745C1E guard gates and 818DABC8 weapon/style matrix passed")

    # Supply a known joint position. Keep the original VFP rotation and
    # translation through 8100BFC8, 8100C134 and 8171A74E.
    origin = (10., 80., 20.)
    joints = []

    def joint(actor, node, out):
        assert actor == HUNTER and node == 12
        joints.append(out)
        put(out, "3f", *origin)

    # Copy the vectors during the calls while the Vita stack is still live.
    # Returning zero from object creation also rules out any hit requirement.
    events = []

    def launch(actor, pos, obj):
        assert actor == HUNTER and len(joints) == 2 and pos == joints[1] != joints[0]
        events.append((obj, get(pos, "3f")))

    def particle(bank, selector, pos, offset, scale, rotation):
        assert pos == joints[0]
        events.append((bank, selector, *(get(p, "3f") for p in (pos, offset, scale, rotation))))

    def sound(group, sample, mode, pos, a, b):
        assert pos == joints[0]
        events.append((group, sample, mode, get(pos, "3f"), a, b))

    replace(0x8168CA9C, joint)
    replace(0x81DDB6A2, launch)
    replace(0x81F49976, particle, 6)
    replace(0x818DCBC2, sound, 6)

    # Run the real pending-guard consumer twice. The area check (8183B4F2)
    # precedes 817CF8E6, and even an off-area event must be consumed once.
    world = 0x105000
    put(0x82C3B320, "I", world)
    put(world + 20, "H", 7)
    put(HUNTER, "B", 1)

    def consume(area):
        joints.clear()
        events.clear()
        assert accepted(3)
        put(HUNTER + 2040, "H", area)
        for _ in range(2):
            vm.reg_write(arm.UC_ARM_REG_R7, HUNTER)
            run(0x8180DABA, 0x8180DADE)
            assert get(HUNTER + 3669, "B") == (0,)
            assert len(joints) == (2 if area == 7 else 0)
            assert len(events) == (3 if area == 7 else 0)

    attacks, = get(0x827152E0, "I")
    for level, active in enumerate((402, 403, 404, 518), 1):
        forward = 260 if level == 4 else 150
        selector = 32 if level == 4 else 3
        consume(8)
        for yaw in (0, 16384, -16384, 32768, -8192, 49152):
            put(HUNTER + 164, "i", yaw)
            consume(7)
            (obj, center), fx, audio = events
            assert obj == 100 + level
            theta = yaw * math.tau / 65536
            dx, dz = forward * math.sin(theta), forward * math.cos(theta)
            target = (origin[0] + dx, origin[1], origin[2] + dz)
            assert all(abs(a - b) < 0.001 for a, b in zip(center, target)), center
            assert fx[:-1] == (3010, selector, origin, (0, 0, 0), (1, 1, 1)), fx
            rx, ry, rz = fx[-1]
            assert rx == rz == 0 and abs(ry - theta) < 1e-6, fx
            assert audio == (1, 247, 0, origin, 1, 0), audio
        row = attacks + 40 * (obj + 1)
        motion, shape = get(row + 4, "H10xH")
        ptr, = get(0x82C77E64 + 4 * shape, "I")
        radius, *ends = get(ptr + 12, "7f")
        assert get(ptr, "H")[0] == 127 and not any(ends) and get(ptr + 40, "H")[0] == 65535
        assert motion == (24, 36, 48, 68)[level - 1]
        assert (shape, radius) == ((53, 300) if level == 4 else (52, 200))
        print(f"{active} -> {obj}, row {row:08X}, MV {motion}, shape {shape} at {ptr:08X}, "
              f"radius {radius:g}, forward {forward}, 3010:{selector} and sound 247 once at joint 12")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[3] / "mhfz/eboot.bin.elf")
