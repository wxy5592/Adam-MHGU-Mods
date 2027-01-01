"""F1548 shop, inventory, drink event and GU's own stamina clamp."""
import struct
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from unicorn import UC_HOOK_CODE, arm_const as arm
from release_items import fixture, scan
from verify import SAVE, setup, gt, load, stream, save, raw, cells

ID = 21548
g = setup(paired=True)
alloc, stub, byte, half, listing, shop = fixture(g)
assert listing(0) == 0
scan(g)
row = g.run(0x194228, g.item, ID)
assert g.get(row + 8) == ID and g.half(row + 16) == 17
assert bytes(g.cpu.mem_read(row + 12, 3)) == bytes([0, 4, 3])
assert bytes(g.cpu.mem_read(row + 18, 8)) == bytes([0, 0, 0, 1, 0, 0, 22, 4])
assert g.get(row + 28) == 0 and g.get(row + 32) == 500
assert listing(0) == listing(4) == 4 and listing(256) == 256
assert struct.unpack("<4H", g.cpu.mem_read(shop + 174, 8)) == (21537, 24358, 24750, ID)
assert g.half(shop + 692) == 252
stub(0x561460, lambda *_: 0)
assert g.run(0x72fa18, shop, ID, 0, 0) == 500
load(g, bytes(9200))
wallet = g.get(0x1897f78)
g.put(wallet + 36, 1500)
half(shop + 166, ID)
half(shop + 1662, 3)
byte(shop + 132, 1)
g.run(0x72f888, shop)
assert g.get(wallet + 36) == 0 and g.run(0x199048, g.box, ID) == 3
assert g.run(0x1990dc, g.box, ID, 9997, 0) == 0
assert g.run(0x1990dc, g.box, 24358, 1, 0) == 0
gt(g, 0x199d6c, g.box)
assert cells(raw(g)[:12]) == [(24358, 1), (ID, 9999), (ID, 1)]
assert stream(g) == bytes(9200)
save(g)
print("PASS ZIP, ITM1, 4 items, 3 x 500z, sale 0, sorting, split and native exclusion")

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
vf(604, lambda *_: 1)  # keep the drawn action in its update phase
vf(608, lambda *_: 0)
g.put(vt + 1468, 0x2f9238)
g.put(vt + 864, 0x3015e0)
for pc in (0x2a702c, 0x283060, 0x2a98ac, 0x2a80e8, 0x2864d4, 0x283238,
           0x282fd8, 0x2a21d8, 0x950bcc, 0x280e4c):
    stub(pc, lambda *_: 0)
stub(0x2864c4, lambda a, skill, *_: int(skill in skills))
stub(0x3a5ed0, lambda a, mode, *_: int(deny_debit and mode == 5))
stub(0x281998, lambda a, motion, *_: events.append(("motion", motion)))
if 0x282f58 in g.traps:
    g.cpu.hook_del(g.traps.pop(0x282f58))
g.cpu.hook_add(UC_HOOK_CODE, lambda c, *_: events.append(("delta", c.reg_read(arm.UC_ARM_REG_R1))),
               begin=0x2a5c2c, end=0x2a5c2c)
for a in (player, peer):
    g.put(a, vt)
    g.put(a + 5068, int(a == player))
    half(a + 5078, 150)
    half(a + 5080, 150)
    half(a + 9504, ID)
    g.cpu.mem_write(a + 5088, struct.pack("<3f", 600, 600, 321))
args = alloc(64)


def select(item=ID):
    ok = g.run(0x2f80f8, player, args, args+2, args+4, args+8, item, args+12, args+16)
    return ok, g.half(args), g.half(args+2)


def state():
    return (g.run(0x28813c, player, ID), *struct.unpack("<3f", g.cpu.mem_read(player + 5088, 12)))


def drink():
    g.put(player + 4, 110 if drawn else 87)
    g.run(0x2d5f40, player, int(drawn))
    g.run(0x2d5f40, player, int(drawn))  # next update must not repeat the event


no = (0, 255, 255)
assert select() == no
assert g.run(0x1995b4, g.box, ID, 3)
g.run(0x19b7fc, pouch, ID, 3, 0)
g.run(0x19b7fc, pouch, ID, 1, 0)
assert state() == (3, 600, 600, 321)
assert select() == (1, 1, 85), select()
blocked = True
assert select() == no
blocked = False
g.put(player + 4, 85)
g.run(0x2d5a2c, player, 0)
assert events == [("motion", 2006)] and state() == (3, 600, 600, 321)
events.clear()
g.run(0x2fafc4, peer)
assert struct.unpack("<2f", g.cpu.mem_read(peer + 5088, 8)) == (600, 600)
g.put(0x188ad90, 0)
g.run(0x2fafc4, player)
g.put(0x188ad90, quest)
g.put(player + 5068, 5)
assert select() == no
g.run(0x2fafc4, player)
g.put(player + 5068, 1)
half(player + 5078, 0)
assert select() == no
g.run(0x2fafc4, player)
half(player + 5078, 150)
g.put(row + 32, 1)
assert listing(0) == 3 and select() == no
g.run(0x2fafc4, player)
g.put(row + 32, 500)
deny_debit = True
drink()
deny_debit = False
assert state() == (3, 600, 600, 321) and not events
print("PASS full HP, cap 3, block, interruption, peer, faint, row mismatch and failed debit")

for current, cap, dash, roll, drawn in (
        (900, 900, 0, 24, False), (149, 151, 0, 24, True),
        (600, 600, 10500, 24, False), (600, 600, 10768, 25, False),
        (600, 600, 0, None, True), (0, 150, 0, None, False)):
    events.clear()
    skills = {230} if roll is not None else set()
    free = roll == 24
    half(player + 9506, roll or 0)
    g.put(player + 9488, 0x4000 if drawn else 0)
    g.cpu.mem_write(player + 5088, struct.pack("<2f", current, cap))
    for off in (10500, 10768):
        g.cpu.mem_write(player + off, struct.pack("<f", float(off == dash)))
    timers = [g.get(player + off) for off in (10500, 10768)]
    before = state()[0]
    assert select() == (1, 1, 109 if drawn else 85)
    drink()
    assert [g.get(player + off) for off in (10500, 10768)] == timers
    limit = cap if dash else 150
    assert state() == (before - int(not free), min(current, limit), limit, 321), state()
    assert g.half(player + 5078) == g.half(player + 5080) == 150
    expected = [("free", 1, 92)] if free else []
    if not dash:
        expected.append(("delta", 2**32-900))
    assert events == expected + [("fx", 15), ("motion", 2174 if drawn else 2007)], events
assert state()[0] == 0 and select() == no
events.clear()
g.run(0x2fafc4, player)
assert not events
print("PASS native clamp, 85/109, 24/25, both Dash timers, floor, single event and last dose")

# The retail drink still raises stamina and sets its own Dash timer.
native = g.run(0x194228, g.item, 15)
g.put(native + 8, 15)
byte(native + 14, 5)
byte(native + 21, 1)
half(pouch + 26, 15)
half(pouch + 28, 1)
half(player + 9504, 15)
stub(0x2fd67c, lambda *_: 0)
assert select(15) == (1, 1, 85)
drink()
assert state()[2] == 300 and g.get(player + 10500) > 0
assert g.run(0x28813c, player, 15) == 0
print("PASS unmodified retail Dash Juice")

g = setup({SAVE: g.files[SAVE]})
load(g, bytes(9200))
assert g.run(0x199048, g.box, ID) == 10000 and stream(g) == bytes(9200)
save(g)
g = setup({SAVE: g.files[SAVE]})
scan(g)
load(g, bytes(9200))
assert g.run(0x199048, g.box, ID) == 10000 and g.run(0x199048, g.box, 24358) == 1
print("PASS SDK JSON absent definitions and restored inventories")
