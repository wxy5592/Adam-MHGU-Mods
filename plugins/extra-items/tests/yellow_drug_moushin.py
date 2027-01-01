"""F1548 and E516 across consecutive quests in the same GU ARM process."""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify import ROOT, SDK, MANAGER, SITES
from release_items import fixture, scan

sys.path.insert(0, str(ROOT.parent / "forntier-skills/tests"))
import garou
import lion
import lion_stats
import menu
import moushin
import verify_skills


g = verify_skills.start(SDK, paired=ROOT.parent / "paired-weapons/paired_weapons.nro")
g.inline_hooks |= SITES
g.grid_hooks |= SITES
g.defer_creates = True
before = set(g.hooks)
ex = g.load(ROOT / "extra_items.nro", 0x9600000, {"mhgu_sdk_runtime_wait_for_host": lambda *_: 0})
for callback in ("forge_onLoad", "forge_onInit"):
    g.run(ex[callback], MANAGER)
assert set(g.hooks) - before == SITES
assert all(abs(x-y) >= 8 for x in SITES for y in before)
alloc, stub, _, half, *_ = fixture(g)
g.item = alloc(10000)
g.put(0x18583A8, g.item)
scan(g)
moushin.setup(g)
menu.set_moushin(g)
scene = moushin.quest_scene(g)
a = g.actor
pouch = alloc(4096)
g.put(0x18584B8, pouch)
half(pouch + 26, 21548)
half(a + 9504, 21548)
g.put(g.get(a) + 864, 0x3015E0)
stub(0x3A5ED0, lambda *_: 0)


def drink(expected):
    # Execute the real debit and cap setter. Stop before the common effect.
    count = g.half(pouch + 28)
    assert count > 0
    g.run(0x2FAFC4, a, until=0x2FBBF4)
    assert g.half(pouch + 28) == count - 1
    assert struct.unpack("<2f", g.cpu.mem_read(a + 5088, 8)) == (expected, expected)


# Inject the commit while still drawn to isolate the maximum possible waiver.
half(pouch + 28, 1)
garou.capacity(g, 600, 600)
moushin.gp(g, 20)
lion.tick(g)
assert lion_stats._refresh(g)[0] == g.raw + 200
assert not g.get(a + 10500) and not g.get(a + 10768)
drink(600)
assert moushin.state(g)[:2] == (200000, 3)

# No collision between quests. All player and quest pointers are reused.
moushin.reenter(g, scene)
assert lion_stats._refresh(g)[0] == g.raw
lion.write(g, a + 10057, "B", 0)
half(pouch + 26, 21548)
half(pouch + 28, 3)
garou.capacity(g, 900, 900)
drink(150)
menu.set_moushin(g, False)
garou.capacity(g, 900, 900, juice=1)
drink(900)
garou.capacity(g, 900, 900, melody=1)
drink(900)

# A full bar of buildup with the enhancement disabled stops at stage two.
menu.set_moushin(g)
moushin.boost(g, False)
lion.write(g, a + 10057, "B", 1)
half(pouch + 26, 21548)
half(pouch + 28, 3)
garou.capacity(g, 600, 600)
moushin.gp(g, 20)
lion.tick(g)
assert moushin.state(g)[:2] == (100000, 2)
drink(150)
moushin.boost(g, True)
garou.capacity(g, 900, 900)
moushin.gp(g, 10)
lion.tick(g)
assert moushin.state(g)[:2] == (200000, 3)
drink(900)
menu.set_moushin(g, False)
drink(150)
print("PASS F1548 + E516: stage 3 or Dash protects, repeat quest, stage 2 and disable clamp to 25")
