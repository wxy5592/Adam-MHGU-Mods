"""Replay F1548 from Vita selection through the actual stamina setter."""
import hashlib
from pathlib import Path
import struct
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, arm_const as arm

elf = (Path(__file__).resolve().parents[4] / "mhfz主文件.elf").read_bytes()
assert hashlib.sha256(elf).hexdigest() == "a9983efc46ef75bdc0d66e57913da7374d32224f5112ef64580849e4e0cd3be9"
ID = 1548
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
u.mem_map(0x83a8e000, 4096)
u.mem_write(0x82bb48c0, struct.pack("<I", 0x83104000))
u.mem_write(0x831040fc, struct.pack("<I", 0x83104100 - 36 * ID))
u.mem_write(0x83104100, bytes.fromhex(
    "0001040300500400000000000000000032000000000000004c01cf2b0000000000000000"))
u.mem_write(actor + 3530, struct.pack("<H", ID))
calls = []


def intercept(c, pc, size, _):
    a, b, d, e = (c.reg_read(arm.UC_ARM_REG_R0+i) for i in range(4))
    result = 0
    if pc == 0x8182d1ee:
        assert (a, b, d, e) == (actor, 0, 88, 0)
        calls.append("start")
    elif pc == 0x81906ace:
        calls.append("reject")
    elif pc == 0x81841cca:
        assert (a, b, d) == (actor, ID, 0xffffffff)
        calls.append("debit")
    elif pc == 0x81843fdc:
        assert a == actor and b == 0xffffffff - 449
        calls.append("adjust")
        return  # run the original clamp, Dash check and current stamina update
    elif pc == 0x81f8bf88:
        assert (a, b, d, e) == (actor, 0, 4, 10)
        assert c.reg_read(arm.UC_ARM_REG_S0) == 0x40800000
        calls.append("fx")
    elif pc == 0x8182b03c:
        result = 1
    elif pc not in (0x815daa22, 0x818211e0, 0x81822c38, 0x81818bf8, 0x816afa4a,
                    0x816af94c, 0x8114690c, 0x819026b2, 0x817cbdc2, 0x8181d906, 0x82018e7e):
        return
    c.reg_write(arm.UC_ARM_REG_R0, result)
    c.reg_write(arm.UC_ARM_REG_PC, c.reg_read(arm.UC_ARM_REG_LR))


def run(start, stop, **regs):
    calls.clear()
    for name, value in regs.items():
        u.reg_write(getattr(arm, "UC_ARM_REG_" + name.upper()), value)
    u.reg_write(arm.UC_ARM_REG_SP, sp)
    u.emu_start(start | 1, stop, count=2000)
    assert u.reg_read(arm.UC_ARM_REG_PC) == stop


def half(off, value=None):
    if value is not None:
        u.mem_write(actor + off, struct.pack("<H", value))
    return struct.unpack("<H", u.mem_read(actor + off, 2))[0]


u.hook_add(UC_HOOK_CODE, intercept)
for blocked in (True, False):
    half(3194, int(blocked))
    half(2866, 0)
    run(0x817c8674, 0x817c849e, r4=0, r5=ID, r6=actor)
    assert calls == ["reject" if blocked else "start"]
    assert half(2866) == (0 if blocked else ID)
for cap, current, dash in [(450, 450, 0), (300, 30, 0), (76, 76, 0), (75, 0, 0), (300, 300, 1)]:
    half(2858, cap)
    half(2044, current)
    half(2932, dash)
    run(0x81792776, 0x81794bf0, r4=ID, r5=actor)
    assert u.reg_read(arm.UC_ARM_REG_R0) == 1
    run(0x81823b1c, 0x8182503a, r5=0, r6=ID, r8=actor)
    assert calls == ["debit", "adjust", "fx"], calls
    assert half(2858) == (cap if dash else 75)
    assert half(2044) == min(current, half(2858))
print("PASS Vita F1548 action 88, block, debit, -450, 75 floor, current clamp, Dash and FX")
