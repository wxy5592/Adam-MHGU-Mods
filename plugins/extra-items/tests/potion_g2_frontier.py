"""Replay F4358 eligibility, inventory dispatch and healing from the Vita image."""
import hashlib
from pathlib import Path
import struct
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, arm_const as arm

elf = (Path(__file__).resolve().parents[4] / "mhfz主文件.elf").read_bytes()
assert hashlib.sha256(elf).hexdigest() == "a9983efc46ef75bdc0d66e57913da7374d32224f5112ef64580849e4e0cd3be9"
ID = 4358
actor = 0x83a28e70
sp = 0x85001000
u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
u.reg_write(arm.UC_ARM_REG_C1_C0_2, 0xf00000)
u.reg_write(arm.UC_ARM_REG_FPEXC, 0x40000000)
u.mem_map(0x81000000, 0x2000000)
u.mem_write(0x81000000, elf[0xe0:0x1b29fb4])
u.mem_map(0x83104000, 4096)
u.mem_map(0x83a28000, 12288)
u.mem_map(0x85000000, 8192)
u.mem_write(actor + 0xb32, struct.pack("<H", ID))
assert struct.unpack("<II", u.mem_read(0x82590a18, 8)) == (ID, 0)
calls = []


def intercept(c, pc, size, _):
    a, b, d, e = (c.reg_read(arm.UC_ARM_REG_R0+i) for i in range(4))
    if pc == 0x8183ef72:
        assert a == 0xfffffff9 and d == actor
        result = hp
    elif pc == 0x8183efbc:
        assert a == 0xfffffffb and b == 2 and d == actor
        result = limit
    elif pc == 0x8114690c:
        result = int(b == skill)
    elif pc == 0x81841cca:
        assert a == actor and b == ID and d == 0xffffffff
        calls.append("debit")
        result = 0
    elif pc == 0x8183f05c:
        assert a == actor and d == 0
        calls.append(("heal", b))
        result = 0
    elif pc == 0x81f8bf88:
        calls.append(("fx", b, d, e))
        result = 0
    elif pc == 0x8183e574:
        calls.append(("cue", b, d, e))
        result = 0
    elif pc in (0x81901066, 0x815daa22, 0x818211e0, 0x81822c38, 0x81818bf8,
                0x816afa4a, 0x816af94c, 0x8182b03c):
        result = 0
    else:
        return
    c.reg_write(arm.UC_ARM_REG_R0, result)
    c.reg_write(arm.UC_ARM_REG_PC, c.reg_read(arm.UC_ARM_REG_LR))


def run(start, stop):
    u.reg_write(arm.UC_ARM_REG_SP, sp)
    u.emu_start(start | 1, stop, count=2000)
    assert u.reg_read(arm.UC_ARM_REG_PC) == stop


u.hook_add(UC_HOOK_CODE, intercept)
for hp, limit in ((99, 100), (100, 100), (150, 150), (1, 150)):
    u.reg_write(arm.UC_ARM_REG_R4, ID)
    u.reg_write(arm.UC_ARM_REG_R5, actor)
    run(0x817942c6, 0x81794bf0)
    assert u.reg_read(arm.UC_ARM_REG_R0) == (hp < limit)
for skill, amount in ((0, 200), (165, 250), (166, 150)):
    calls.clear()
    u.reg_write(arm.UC_ARM_REG_R6, ID)
    u.reg_write(arm.UC_ARM_REG_R8, actor)
    u.reg_write(arm.UC_ARM_REG_R5, 0)  # no peers
    run(0x81823b1c, 0x8182503a)
    assert calls == ["debit", ("heal", amount), ("fx", 0, 0, 10), ("cue", 407, 4, 0)], calls
print("PASS Vita F4358 HP gate, single debit, 200/250/150, common recovery FX and cue")
