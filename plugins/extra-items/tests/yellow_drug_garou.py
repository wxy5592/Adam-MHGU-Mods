"""Optional F1548 + E252 integration with both release plugins and paired."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import struct
from verify import ROOT, SDK, MANAGER, SITES
from release_items import fixture, scan

sys.path.insert(0, str(ROOT.parent / "forntier-skills/tests"))
import verify_skills
import garou
import lion_stats
import lion
import menu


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
alloc, stub, byte, half, *_ = fixture(g)
g.item = alloc(10000)
g.put(0x18583a8, g.item)
scan(g)
garou.setup(g)
menu.set_garou(g)
a = g.actor
pouch = alloc(4096)
g.put(0x18584b8, pouch)
half(pouch + 26, 21548)
half(pouch + 28, 2)
half(a + 9504, 21548)
g.put(g.get(a) + 864, 0x3015e0)
stub(0x3a5ed0, lambda *_: 0)


def affinity():
    lion.tick(g)
    return lion_stats._panel(g, g.eq)[1]


# Stop after the actual native setter, before GU requests the common effect.
garou.capacity(g, 600, 600, juice=1)
assert affinity() == -10
g.run(0x2fafc4, a, until=0x2fbbf4)
assert g.half(pouch + 28) == 1
assert struct.unpack("<2f", g.cpu.mem_read(a + 5088, 8)) == (600, 600)
lion.write(g, a + 10500, "f", 0.)
assert affinity() == -10
g.run(0x2fafc4, a, until=0x2fbbf4)
assert g.half(pouch + 28) == 0
assert struct.unpack("<2f", g.cpu.mem_read(a + 5088, 8)) == (150, 150)
assert affinity() == 40
menu.set_garou(g, False)
assert affinity() == -10
menu.set_garou(g)
assert affinity() == 40
g.run(0x2a5c2c, a, 150)
assert affinity() == -10
print("PASS F1548 + E252 + paired, Dash, 25 stamina, affinity +50, disable and restore")
