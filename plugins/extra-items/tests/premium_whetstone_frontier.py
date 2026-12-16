"""Replay F4750 and the adjacent whetstone variants from the Vita image."""
import hashlib
import sys
from pathlib import Path
import struct
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, arm_const as arm

elf = (Path(__file__).resolve().parents[4] / "mhfz主文件.elf").read_bytes()
assert hashlib.sha256(elf).hexdigest() == "a9983efc46ef75bdc0d66e57913da7374d32224f5112ef64580849e4e0cd3be9"
actor = 0x83a28e70
sp = 0x85001000
u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
u.reg_write(arm.UC_ARM_REG_C1_C0_2, 0xf00000)
u.reg_write(arm.UC_ARM_REG_FPEXC, 0x40000000)
u.mem_map(0x81000000, 0x2000000)
u.mem_write(0x81000000, elf[0xe0:0x1b29fb4])
# Read the PC weapon flags and use the original Vita category routine.
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
import mhfz_item_index as idx
dat = idx.load_dat(idx.DAT)
table = idx.word(dat, 0x65c)
assert table == 0xe57c20
u.mem_map(0x83104000, 8192)
u.mem_write(0x82bb48c0, struct.pack("<I", 0x83104000))
u.mem_write(0x8310465c, struct.pack("<I", 0x83105000))
u.mem_write(0x83105000, dat[table:table+228*14])
u.mem_map(0x83a28000, 12288)
u.mem_map(0x85000000, 8192)
stop = 0x81000000
calls = []


def intercept(c, pc, size, _):
    a, b, d, e = (c.reg_read(arm.UC_ARM_REG_R0+i) for i in range(4))
    result = 0
    if pc == 0x8114690c:
        result = int(b == skill)
    elif pc == 0x817330ba:
        result = int(event)
    elif pc == 0x81901066:
        result = int(blocked)
    elif pc == 0x8182d1ee:
        assert (a, b, d, e) == (actor, 0, 97, 0)
        calls.append("start")
    elif pc == 0x81906ace:
        assert a == 1
        calls.append("reject")
    elif pc == 0x81841cca:
        assert (a, b, d) == (actor, item, 0xffffffff)
        calls.append("debit")
    elif pc == 0x8184344c:
        calls.append(("points", b))
    elif pc == 0x8183e574:
        calls.append(("motion", b, d, e))
    elif pc not in (0x8182dfb6, 0x818211e0, 0x815daa22, 0x818d287e, 0x81818bf8,
                    0x818195cc, 0x816c83f6, 0x816c8424):
        return
    c.reg_write(arm.UC_ARM_REG_R0, result)
    c.reg_write(arm.UC_ARM_REG_PC, c.reg_read(arm.UC_ARM_REG_LR))


def run(phase):
    calls.clear()
    u.mem_write(actor+5, bytes([phase]))
    u.mem_write(actor+468, struct.pack("<I", 1))
    u.mem_write(actor+2860, struct.pack("<H", 425))
    u.mem_write(actor+2866, struct.pack("<H", item))
    u.reg_write(arm.UC_ARM_REG_R0, actor)
    u.reg_write(arm.UC_ARM_REG_SP, sp)
    u.reg_write(arm.UC_ARM_REG_LR, stop | 1)
    u.emu_start(0x817e09cf, stop, count=2000)
    assert u.reg_read(arm.UC_ARM_REG_PC) == stop


u.hook_add(UC_HOOK_CODE, intercept)
u.reg_write(arm.UC_ARM_REG_SP, sp)
u.mem_write(actor+3530, struct.pack("<H", 4750))
u.mem_write(actor+2860, struct.pack("<H", 425))
for kind in range(14):
    for current, blocked in ((424, False), (425, False), (426, False), (0, True)):
        ok = kind not in (1, 5, 10) and current < 425 and not blocked
        u.mem_write(actor+3, bytes([kind]))
        u.mem_write(actor+2854, struct.pack("<H", current))
        u.mem_write(actor+2866, bytes(2))
        u.reg_write(arm.UC_ARM_REG_R4, 4750)
        u.reg_write(arm.UC_ARM_REG_R5, actor)
        u.emu_start(0x817940db, 0x81794bf0, count=200)
        assert u.reg_read(arm.UC_ARM_REG_R0) == int(ok)
        calls.clear()
        u.reg_write(arm.UC_ARM_REG_R4, 0)
        u.reg_write(arm.UC_ARM_REG_R5, 4750)
        u.reg_write(arm.UC_ARM_REG_R6, actor)
        u.emu_start(0x817ca3cb, 0x817c849e, count=200)
        assert calls == ["start" if ok else "reject"], calls
        assert struct.unpack("<H", u.mem_read(actor+2866, 2))[0] == (4750 if ok else 0)
print("PASS F4750 selection and action 97, 14 weapon flags, full cap, blocked status")
u.mem_write(actor+3, bytes(1))
event, blocked = True, False
fast = [("motion", 413, 0, 238)]
for item, skill, points, quick in ((172, 0, 150, False), (172, 38, 150, True),
                                   (1501, 0, 75, True), (1785, 0, 425, False),
                                   (4750, 0, 850, True), (4750, 39, 425, True),
                                   (4750, 398, 425, True), (4750, 525, 425, True)):
    run(0)
    assert calls == [("motion", 413, 4, 0)], calls
    run(1)
    assert calls == (fast if quick else []) + ["debit", ("points", points)], calls
skill = 0
event = False
run(1)
assert not calls
event, blocked = True, True
run(1)
assert calls == fast
print("PASS Vita F4750 speed, 2x cap, E39/398/525, blocked or interrupted, F172/1501/1785")
