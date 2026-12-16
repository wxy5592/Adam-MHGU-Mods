"""Optional integration with local E525 and paired releases. No game saves."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from unicorn import arm_const as arm
from verify import ROOT, SDK, MANAGER, SITES
from release_items import fixture, scan

sys.path.insert(0, str(ROOT.parent / "forntier-skills/tests"))
import verify_skills
import kenshin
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
lion.prepare(g)
kenshin.setup(g)
menu.set_kenshin(g)
a, vt = g.actor, g.get(g.actor)
pouch = alloc(4096)
g.put(0x18584b8, pouch)
half(pouch + 26, 24750)
half(pouch + 28, 2)
half(a + 9504, 24750)
g.put(vt + 864, 0x3015e0)
stub(0x3a5ed0, lambda *_: 0)
g.put(a + 10100, 1)
assert g.get(a + 10104) == 300
assert kenshin.wear(g, -1, 1) == -1
# Start after GU has checked event timing and permission. Restore the guest
# stack for each call and execute the original skill query via 2D6894.
for count in (1, 0):
    g.cpu.reg_write(arm.UC_ARM_REG_R4, a)
    g.run(0x2d67a8, until=0x2d68b8)
    assert g.half(pouch + 28) == count
    assert g.get(a + 10100) == 300 and g.get(a + 10108) == 0
    assert kenshin.wear(g, -4, 1) == 0
    for _ in range(8):
        lion.tick(g, 100)
    lion.tick(g, 99)
    assert kenshin.wear(g, -4, 1) == 0
lion.tick(g, 1)
assert kenshin.wear(g, -4, 1) == -4
print("PASS F4750 + E525 + paired, zero and full gauges, refresh and expiry at 900 frames")
