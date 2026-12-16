"""Run the F1537 target-selection block from the original MHF-Z Vita ELF."""
from pathlib import Path
import hashlib
import struct
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, arm_const as arm

root = Path(__file__).resolve().parents[4]
elf = (root / "mhfz主文件.elf").read_bytes()
assert hashlib.sha256(elf).hexdigest() == "a9983efc46ef75bdc0d66e57913da7374d32224f5112ef64580849e4e0cd3be9"


def choose(areas, fighting=(), excluded=(), draw=0):
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    actor, team, sp = 0x83a28e70, 0x85000000, 0x85004000
    u.mem_map(0x817d6000, 0x1000)
    u.mem_write(0x817d6000, elf[0x7d60e0:0x7d70e0])
    u.mem_map(0x82c3b000, 0x1000)
    u.mem_map(0x83a28000, 0x6000)
    u.mem_map(team, 0x5000)
    u.mem_write(0x82c3b320, struct.pack("<I", team))
    u.mem_write(team + 20, struct.pack("<H", areas[0]))
    u.mem_write(team + 9210, bytes([len(areas)]))
    u.mem_write(team + 9672, bytes([1] * len(areas)))
    for i, area in enumerate(areas):
        u.mem_write(actor + 4176*i + 2040, struct.pack("<H", area))
    u.mem_write(sp + 0x58, struct.pack("<I", actor))
    u.reg_write(arm.UC_ARM_REG_SP, sp)
    u.reg_write(arm.UC_ARM_REG_R1, 1537)
    result = []
    # Stop at spawn resolution, or the original no-target position fallback.
    def intercept(c, pc, size, user):
        r0 = c.reg_read(arm.UC_ARM_REG_R0)
        slot = (r0 - actor) // 4176
        if pc in (0x818f70e2, 0x817d6256):
            result.append(None if pc == 0x817d6256 else r0)
            c.emu_stop()
            return
        if pc == 0x8182b4aa:
            value = int(slot in excluded)
        elif pc == 0x81776f80:
            value = int(slot in fighting)
        elif pc == 0x81f19fca:
            value = 0
        elif pc == 0x818fe0be:
            value = draw
        elif pc == 0x8239dfbe:
            value = r0 % c.reg_read(arm.UC_ARM_REG_R1)
        else:
            return
        c.reg_write(arm.UC_ARM_REG_R0, value)
        c.reg_write(arm.UC_ARM_REG_PC, c.reg_read(arm.UC_ARM_REG_LR))
    for page in (0x8182b000, 0x81776000, 0x81f19000, 0x818fe000, 0x8239d000, 0x818f7000):
        u.mem_map(page, 4096)
    u.hook_add(UC_HOOK_CODE, intercept)
    u.emu_start(0x817d604b, 0x817d629a, count=3000)
    assert len(result) == 1
    return result[0]


assert choose([1]) is None
assert choose([1, 1]) == 1
assert choose([1, 1, 2]) == 2
assert choose([1, 2, 3], fighting=[2]) == 3
assert choose([1, 2, 3], fighting=[1], excluded=[1]) == 3
assert choose([1, 2, 3], draw=1) == 3
print("PASS original F1537 peer selection, priority, exclusions, tie and solo fallback")
