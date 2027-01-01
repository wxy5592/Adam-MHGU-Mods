"""Replay F4750 through the GU shop, pouch, action 90 and native sharpness update."""
import struct
import sys
from pathlib import Path
from unicorn import UC_HOOK_CODE, arm_const as arm

sys.path.insert(0, str(Path(__file__).resolve().parent))
from release_items import fixture, scan
from verify import SAVE, setup, gt, load, stream, save, raw, cells

ID, BALL = 24750, 21537
g = setup()
alloc, stub, byte, half, listing, shop = fixture(g)
assert listing(0) == 0
scan(g)
row = g.run(0x194228, g.item, ID)
assert g.get(row + 8) == ID and g.half(row + 16) == 57
assert bytes(g.cpu.mem_read(row + 12, 3)) == bytes([0, 4, 10])
assert bytes(g.cpu.mem_read(row + 18, 8)) == bytes([0, 0, 0, 1, 0, 0, 42, 8])
assert g.get(row + 28) == 0 and g.get(row + 32) == 1000
assert listing(0) == 4 and struct.unpack("<3H", g.cpu.mem_read(shop + 174, 6)) == (BALL, 24358, ID)
assert g.half(shop + 690) == 253
assert listing(4) == 4 and listing(256) == 256
g.put(row + 32, 1)
assert listing(0) == 3
g.put(row + 32, 1000)
stub(0x561460, lambda *_: 0)
assert g.run(0x72fa18, shop, ID, 0, 0) == 1000
load(g, bytes(9200))
wallet = g.get(0x1897f78)
g.put(wallet + 36, 15000)
half(shop + 166, ID)
half(shop + 1662, 10)
byte(shop + 132, 1)
g.run(0x72f888, shop)
assert g.get(wallet + 36) == 5000 and g.run(0x199048, g.box, ID) == 10
assert g.run(0x1990dc, g.box, ID, 9990, 0) == 0
assert g.run(0x1990dc, g.box, BALL, 1, 0) == 0
gt(g, 0x199d6c, g.box)
assert cells(raw(g)[:12]) == [(ID, 9999), (ID, 1), (BALL, 1)], cells(raw(g)[:12])
assert stream(g) == bytes(9200)
save(g)
print("PASS ZIP, ITM1, shop coexistence, price, payment, conflict, sort and split")

mgr, quest, pouch, vt = alloc(41000), alloc(1000), alloc(4096), alloc(2000)
player, peer = alloc(16384), alloc(16384)
g.put(0x1885b58, mgr)
g.put(0x188ad90, quest)
g.put(0x18584b8, pouch)
g.put(mgr + 28, player)
g.put(mgr + 32, peer)
skills, events = set(), []
deny_debit = False


def vf(offset, fn):
    pc = alloc(16)
    g.put(vt + offset, pc)
    stub(pc, fn)


vf(20, lambda *_: 0x1886bb8)
vf(784, lambda *_: 0)
vf(508, lambda a, *_: g.get(a + 5104))
vf(940, lambda a, b, cue, *_: events.append(("cue", cue)))
vf(1132, lambda *_: 0)
vf(924, lambda a, key, *_: events.append(("fx", key)))
g.put(vt + 1468, 0x2f9238)
g.put(vt + 864, 0x3015e0)
for pc in (0x2a702c, 0x283060, 0x2a98ac, 0x2a80e8, 0x2864d4, 0x283238,
           0x282fd8, 0x2a21d8, 0x950bcc, 0x280e4c):
    stub(pc, lambda *_: 0)
stub(0x2864c4, lambda a, skill, *_: int(skill in skills))
stub(0x3a5ed0, lambda a, mode, *_: int(deny_debit and mode == 5))
stub(0x29cdfc, lambda a, points, *_: int(points >= 300))
stub(0x2fd67c, lambda *_: events.append("polish"))
stub(0x281998, lambda a, motion, *_: events.append((motion, g.cpu.reg_read(arm.UC_ARM_REG_S0),
                                                       g.cpu.reg_read(arm.UC_ARM_REG_S1))))
for pc in (0x27c7ec, 0x280c1c, 0x27bcd0, 0x27b918, 0x2ad288):
    if pc in g.traps:
        g.cpu.hook_del(g.traps.pop(pc))
amounts, commits = [], []
g.cpu.hook_add(UC_HOOK_CODE, lambda c, *_: amounts.append(c.reg_read(arm.UC_ARM_REG_R1)),
               begin=0x2ad288, end=0x2ad288)
g.cpu.hook_add(UC_HOOK_CODE, lambda *_: commits.append(g.get(player + 10100)),
               begin=0x2d6898, end=0x2d6898)
eq = alloc(4096)
for a in (player, peer):
    g.put(a, vt)
    g.put(a + 5060, eq)
    g.put(a + 5068, int(a == player))
    half(a + 5078, 100)
    half(a + 9504, ID)
    g.put(a + 10104, 425)
    g.put(a + 1284, 0x43fa0000)  # end at 500
args = alloc(64)


def select(item=ID):
    ok = g.run(0x2f80f8, player, args, args+2, args+4, args+8, item, args+12, args+16)
    return ok, g.half(args), g.half(args+2)


def state():
    return g.run(0x28813c, player, ID), g.get(player + 10100)


def frame(at, actor=player):
    # Real 280C1C tests the interval [at, at+1] against motion events.
    g.cpu.mem_write(actor + 5328, struct.pack("<ff", at, 1))
    g.run(0x2d6634, actor)


def bits(n):
    return struct.unpack("<I", struct.pack("<f", n))[0]


no, yes = (0, 255, 255), (1, 1, 90)
assert select() == no
assert g.run(0x1995b4, g.box, ID, 10)
g.run(0x19b7fc, pouch, ID, 11, 0)
assert state() == (10, 0), state()
assert select() == yes, select()
for weapon in (4, 5, 6, 10):
    byte(eq + 1236, weapon)
    assert select() == no
    skills.add(89)
    assert select() == yes
    skills.clear()
byte(eq + 1236, 0)
for flags in (0, 5, 9):
    g.put(player + 5068, flags)
    assert select() == no
g.put(player + 5068, 1)
half(player + 9478, 128)
assert select() == no
half(player + 9478, 0)
g.put(player + 4, 90)
frame(0)
assert events == [(5255, bits(4), 0)] and state() == (10, 0), events
events.clear()
frame(94)
assert not events
frame(95)
assert events == [(5255, 0, bits(238))] and state() == (10, 0), events
frame(258)
assert state() == (10, 0)
g.put(peer + 4, 90 | (1 << 8))
frame(259, peer)
assert g.get(peer + 10100) == 0
half(player + 5078, 0)
assert select() == no
frame(259)
half(player + 5078, 100)
g.put(row + 32, 1)
assert select() == no
frame(259)
g.put(row + 32, 1000)
deny_debit = True
frame(259)
deny_debit = False
vf(864, lambda *_: 0)
frame(259)
g.put(vt + 864, 0x3015e0)
assert state() == (10, 0) and not amounts and not commits
print("PASS action 90, motion 5255, interruption, peer, faint, row mismatch, rejected debit")
for start, cap, skill in ((0, 425, 0), (1, 450, 82), (424, 425, 81), (425, 425, 89),
                          (0, 180, 230)):
    skills.clear()
    skills.add(skill)
    events.clear()
    g.put(player + 10100, start)
    g.put(player + 10104, cap)
    g.put(player + 10704, 99)
    assert select() == yes
    old, n = state()[0], len(commits)
    frame(95)
    frame(259)
    frame(260)
    frame(273)
    assert state() == (old-1, cap), state()
    assert amounts[-1] == max(cap * 2, 450) and len(commits) == n+1 and commits[-1] == cap
    assert g.get(player + 5104) == int(cap >= 300)
    assert events[0] == (5255, 0, bits(238)) and events[-1] == ("fx", 5), events
    assert ("polish" in events) == (skill == 89)
    assert g.get(player + 10704) == 0
    if skill == 89:
        assert g.get(player + 10108) == bits(3600)
skills.clear()
print("PASS speed, cap, grade, single debit, skill 81/82/89/230, native commit and FX")
# GU lets gunners polish with skill 89. Do not manufacture melee points.
byte(eq + 1236, 10)
skills.add(89)
g.put(player + 10100, 0)
g.put(player + 10104, 0)
g.put(player + 10108, 0)
events.clear()
before = state()[0]
assert select() == yes
frame(259)
assert state() == (before - 1, 0) and g.get(player + 10108) == bits(3600)
assert events.count("polish") == 1
byte(eq + 1236, 0)
skills.clear()
print("PASS ranged Protective Polish without adding melee sharpness")
native = g.run(0x194228, g.item, 56)
g.put(native + 8, 56)
byte(native + 14, 20)
byte(native + 21, 1)
half(pouch + 30, 56)
half(pouch + 32, 3)
for cheat in (False, True):
    if cheat:
        # Installed added.txt writes this instruction before the secondary speed check.
        g.put(0x2d6708, 0xe3a00001)
        g.cpu.ctl_remove_cache(0x2d6700, 0x2d6714)
    for item in (56, ID):
        half(player + 9504, item)
        g.put(player + 4, 90 | (1 << 8))
        g.put(player + 10100, 0)
        g.put(player + 10104, 425)
        assert select(item) == yes
        events.clear()
        frame(95)
        assert bool(events) == (item == ID or cheat), events
        frame(259)
        assert state()[1] == (425 if item == ID else 150)
assert g.run(0x28813c, player, 56) == 1
half(pouch + 28, 1)
frame(259)
assert state() == (0, 425)
g.put(player + 10100, 0)
frame(259)
assert state() == (0, 0) and select() == no
print("PASS GU56 vs F4750 with and without 2D6708 cheat, last stone, empty pouch")
assert g.next < 0x7000000
g = setup({SAVE: g.files[SAVE]})
load(g, bytes(9200))
assert g.run(0x199048, g.box, ID) == 10000
assert stream(g) == bytes(9200)
save(g)
g = setup({SAVE: g.files[SAVE]})
scan(g)
load(g, bytes(9200))
assert g.run(0x199048, g.box, ID) == 10000
assert g.run(0x199048, g.box, BALL) == 1
print("PASS placeholder inventory, SDK JSON save without definition and restore with all rows")
