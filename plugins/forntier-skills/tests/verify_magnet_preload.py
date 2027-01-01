"""Cold weapon 16. Count native resource requests independently of simulated disk time."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_skills as skills
from verify_style import api_for
from verify_levels import select
from lion import tick, write
import evasion
import menu
import reflect_fx


def verify(sdk):
    g = evasion.prepare(skills.start(sdk))
    a = g.actor
    registry = api_for(g, b"mhgu::WeaponRegistryV9", b"WPN9")
    g.stub(g.get(registry + 4), lambda *_: 0x10010)
    write(g, g.eq + 1236, "B", 0)
    write(g, a + 9478, "H2xH", 16, 0x8000 + 116)
    g.put(a + 1172, g.alloc(20 * 160))
    g.put(a + 1176, g.alloc(256))
    g.cpu.mem_write(g.get(a + 1176), bytes(range(20)) + b"\xff" * 236)
    requests, units = [], []
    banks = {}
    layers = dict(reflect=54, lion=70, thunder=21, moushin=35, adapt=4, kouryu=12, kougeki=32)

    def load(_, kind, path, mode):
        name = g.string(path)
        requests.append((name, mode))
        if kind == 0x2125BEC:
            assert name == r"sound\se\pl\frontier_moushin\rise"
            key, bank = "rise", g.alloc(176)
        else:
            assert kind == 0x1889FDC
            key = name.split("\\")[1].removeprefix("frontier_")
            assert name == rf"effect\frontier_{key}\particles"
            bank = reflect_fx.load_pel(g, "frontier_" + key, layers[key])
        banks[key] = bank
        g.put(bank + 80, 0)
        return bank

    _, manager = reflect_fx.scene_queue(g, units, load)
    g.put(0x188A0D4, manager)
    g.put(0x2126F48, g.alloc(16))
    tick(g)
    assert not requests
    menu.set_enabled(g)
    menu.set_lion(g)
    menu.set_moushin(g)
    menu.set_thunder(g)
    select(g, "适应击", "适应击+2")
    tick(g)
    assert set(banks) == {"reflect", "lion", "moushin", "rise", "thunder", "adapt"}, requests
    select(g, "巧流", "开")
    select(g, "巧击", "开")
    tick(g)
    assert set(banks) == set(layers) | {"rise"}
    assert len(requests) == 8 and all(mode == 2 for _, mode in requests), requests
    assert not units
    # A pending PEL at a monster overlap must not force a read or lose the gain.
    evasion.motion(g, a, gain=9)
    assert not units and len(requests) == 8
    for resource in banks.values():
        g.put(resource + 80, 1)
    tick(g, 60)
    units.clear()
    evasion.dodge(g)
    assert g.get(a + 10100) == 168
    assert {g.get(u + 52) for u in units} >= {banks["kougeki"], banks["kouryu"]}
    assert len(requests) == 8, requests
    # A failed async request stays silent until the next preparation. Leave
    # the other resources ready and verify they remain cached across hunts.
    failed = banks["adapt"]
    g.put(failed + 80, 0x10)
    tick(g)
    assert len(requests) == 8
    g.put(g.quest + 164, g.alloc(4096))
    tick(g)
    tick(g)
    assert requests[8:] == [(r"effect\frontier_adapt\particles", 2)], requests
    assert banks["adapt"] != failed
    print("Magnet Spike: 8 async requests, 0 sync, pending/ready dodge, one retry on reentry")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
