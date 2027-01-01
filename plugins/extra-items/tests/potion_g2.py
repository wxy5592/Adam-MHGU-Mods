"""Replay all release manifests, real shop/pouch and the GU drink event."""
import sys
from pathlib import Path
from unicorn import UC_HOOK_CODE, arm_const as arm

sys.path.insert(0, str(Path(__file__).resolve().parent))
from release_items import fixture, scan
from verify import SAVE, setup, gt, load, stream, save, raw, cells

ID, BALL = 24358, 21537
g = setup(paired=True)
alloc, stub, byte, half, listing, shop = fixture(g)
assert listing(0) == 0
scan(g)
row = g.run(0x194228, g.item, ID)
assert g.get(row + 8) == ID and g.half(row + 16) == 11
assert bytes(g.cpu.mem_read(row + 12, 3)) == bytes([0, 4, 10])
assert bytes(g.cpu.mem_read(row + 18, 8)) == bytes([0, 0, 0, 1, 0, 0, 22, 7])
assert g.get(row + 28) == 0 and g.get(row + 32) == 1000
assert listing(0) == 4 and cells(g.cpu.mem_read(shop + 174, 4)) == [(BALL, ID)]
assert (g.half(shop + 686), g.half(shop + 688)) == (255, 254)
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
blocked = drawn = deny_debit = False


def vf(offset, fn):
    pc = alloc(16)
    g.put(vt + offset, pc)
    stub(pc, fn)


vf(20, lambda *_: 0x1886bb8)
vf(784, lambda *_: int(drawn))
vf(432, lambda a, b, c, d: int(blocked and c == 2048))
vf(1472, lambda a, cue, *_: events.append(("fx", cue)))
vf(940, lambda a, b, c, d: events.append(("free", b, c)))
g.put(vt + 1468, 0x2f9238)
g.put(vt + 864, 0x3015e0)
g.put(vt + 1264, 0x2a451c)
for pc in (0x2a702c, 0x283060, 0x2a98ac, 0x2a80e8, 0x2864d4, 0x283238,
           0x282fd8, 0x2a21d8, 0x950bcc, 0x280e4c):
    stub(pc, lambda *_: 0)
stub(0x2864c4, lambda a, skill, *_: int(skill in skills))
stub(0x3a5ed0, lambda a, mode, *_: int(deny_debit and mode == 5))
if 0x282f58 in g.traps:
    g.cpu.hook_del(g.traps.pop(0x282f58))
adjusted = []
amounts = []
g.cpu.hook_add(UC_HOOK_CODE, lambda c, *_: amounts.append(c.reg_read(arm.UC_ARM_REG_R1)),
               begin=0x2a4804, end=0x2a4804)
g.cpu.hook_add(UC_HOOK_CODE, lambda c, *_: adjusted.append(c.reg_read(arm.UC_ARM_REG_R1)),
               begin=0x2a451c, end=0x2a451c)
vf(608, lambda *_: 0)
stub(0x281998, lambda a, motion, *_: events.append(("motion", motion)))
for a in (player, peer):
    g.put(a, vt)
    g.put(a + 5068, int(a == player))
    half(a + 5078, 1)
    half(a + 5080, 150)
    half(a + 5082, 30)
    half(a + 9504, ID)
args = alloc(64)


def select(item=ID):
    ok = g.run(0x2f80f8, player, args, args+2, args+4, args+8, item, args+12, args+16)
    return ok, g.half(args), g.half(args+2)


def state():
    return g.run(0x28813c, player, ID), g.half(player + 5078), g.half(player + 5080)


def drink():
    g.put(player + 4, 110 if drawn else 87)
    g.run(0x2d5f40, player, int(drawn))


no = (0, 255, 255)
assert select() == no
assert g.run(0x1995b4, g.box, ID, 10)
g.run(0x19b7fc, pouch, ID, 10, 0)
assert state() == (10, 1, 150), state()
g.run(0x19b7fc, pouch, ID, 1, 0)
assert state()[0] == 10
assert select() == (1, 1, 85), select()
blocked = True
assert select() == no
blocked = False
drawn = True
g.put(player + 9488, 0x4000)
half(pouch + 30, 10)
half(pouch + 32, 1)
assert select() == select(10) == (1, 1, 109)
g.put(player + 9488, 0)
half(pouch + 30, 0)
half(pouch + 32, 0)
drawn = False
half(player + 5078, 150)
assert select() == no and g.run(0x2f9238, player, ID, args) == 0
half(player + 5078, 149)
assert select() == (1, 1, 85)
g.put(player + 4, 85)
g.run(0x2d5a2c, player, 0)
assert events == [("motion", 2006)] and state() == (10, 149, 150)
events.clear()
g.run(0x2fafc4, peer)
assert not events and g.half(peer + 5078) == 1 and state()[0] == 10
half(player + 5078, 0)
assert select() == no
g.run(0x2fafc4, player)
assert state() == (10, 0, 150)
half(player + 5078, 149)
g.put(row + 32, 1)
assert select() == no
g.run(0x2fafc4, player)
assert state() == (10, 149, 150)
g.put(row + 32, 1000)
deny_debit = True
drink()
deny_debit = False
assert state() == (10, 149, 150) and not events
print("PASS pouch cap, full HP, blocked, 85/109, interrupted windup, peer and failed debit")
for skill, roll, free in ((0, 0, False), (211, 0, False), (212, 0, False),
                          (230, 24, True), (230, 25, False)):
    skills.clear()
    skills.add(skill)
    half(player + 9506, roll)
    half(player + 5078, 1)
    before = state()[0]
    events.clear()
    drink()
    # Another update of the same action must not replay its initial event.
    g.run(0x2d5f40, player, 0)
    assert state() == (before - int(not free), 150, 150), state()
    assert g.half(player + 5082) == 150
    assert events == ([("free", 1, 92)] if free else []) + [("fx", 11), ("motion", 2007)], events
skills.clear()
drawn = True
g.put(player + 9488, 0x4000)
half(player + 5078, 1)
events.clear()
before = state()[0]
drink()
assert events == [("fx", 11), ("motion", 2174)] and state() == (before - 1, 150, 150)
g.put(player + 9488, 0)
drawn = False
half(player + 5080, 100)
half(player + 5078, 30)
half(pouch + 28, 1)
drink()
assert state() == (0, 100, 100)
half(player + 5078, 1)
events.clear()
g.run(0x2fafc4, player)
assert state() == (0, 1, 100) and not events
native = g.run(0x194228, g.item, 10)
g.put(native + 8, 10)
byte(native + 14, 10)
byte(native + 21, 1)
half(pouch + 26, 10)
half(pouch + 28, 1)
half(player + 9504, 10)
assert select(10) == (1, 1, 85)
drink()
assert state() == (0, 51, 100) and g.run(0x28813c, player, 10) == 0
assert adjusted == [200, 250, 150, 200, 200, 200, 200, 50], adjusted
assert amounts == [200] * 7 + [50], amounts
print("PASS GU event, recovery modifiers, Free Meal, HP cap, last dose, retail Mega Potion")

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
