"""Cold GU requests before local actions, controller events and peer packets."""
from pathlib import Path
from zipfile import ZipFile
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_hiden import api, start
from verify_levels import select
from verify_style import MANAGER
from lion import tick, write
import garou
import menu
import reflect_fx


KICKS = r"player\mot\frontier_shuren\kicks"
GUARD = r"sound\se\pl\frontier_katsu\guard"
GAP = {key: rf"sound\se\pl\frontier_gap\{key}" for key in ("heavy", "light", "bow", "hit")}
PARTICLES = "adapt ammo_save gap garou hiden katsu kougeki kouryu lion makunashi moushin reflect shifuku thunder vampire".split()


def inventory():
    # A new external bank must be accounted for in the cold-start replays.
    dist = Path(__file__).resolve().parents[1] / "dist"
    actual = []
    for bundle in ("Adam-1-战斗组件", "Adam-2-边境技能"):
        with ZipFile(dist / (bundle + ".zip")) as z:
            for item in z.namelist():
                if item.endswith((".lmt", ".pel", ".srqr")):
                    path = item.split("/nativeNX/")[1]
                    actual.append(path.rsplit(".", 1)[0].replace("/", "\\"))
    expected = [rf"effect\frontier_{key}\particles" for key in PARTICLES]
    expected.extend(GAP.values())
    expected.extend([KICKS, GUARD, r"sound\se\pl\frontier_setsuna\guard",
                     r"sound\se\pl\frontier_moushin\rise"])
    assert sorted(actual) == sorted(expected), actual
    print("Release packages: 15 particle lists, 7 sound banks and 1 motion bank")


def scene(sdk):
    g = garou.setup(start(sdk))
    menu.set_lion(g, False)
    g.requests, g.units = [], []

    def load(_, kind, path, mode):
        name = g.string(path)
        if name == KICKS:
            assert (kind, mode) == (0x2125210, 1)
            g.requests.append(name)
            return 0  # Missing LMT must preserve GU's normal kick.
        assert mode == 2, (name, mode)
        if kind == 0x1889FDC:
            key = name.split("\\")[1].removeprefix("frontier_")
            assert name == rf"effect\frontier_{key}\particles"
            g.requests.append(key)
        else:
            assert kind == 0x2125BEC and (name == GUARD or name in GAP.values())
            g.requests.append(name)
        return g.alloc(176)  # pending

    _, manager = reflect_fx.scene_queue(g, g.units, load)
    g.put(0x188A0D4, manager)
    g.put(0x2126F48, g.alloc(16))
    return g


def update(g):
    for _ in range(2):
        g.run(g.skill_exports["forge_onUpdate"])
    assert not g.units


def local(sdk):
    g = scene(sdk)
    g.put(g.get(0x1885B58) + 32, 0)
    update(g)
    assert not g.requests, g.requests
    select(g, "喝", "赤魂")
    update(g)
    assert g.requests == ["katsu"], g.requests
    select(g, "喝", "青魂")
    update(g)
    assert g.requests == ["katsu", GUARD], g.requests
    select(g, "巧流", "开")
    update(g)
    assert sorted(g.requests[2:]) == ["kouryu", "reflect"], g.requests
    _, change, rank = api(g)
    for weapon in (0, 2, 3):
        write(g, g.eq + 1236, "B", weapon)
        assert change(weapon, 3) and rank(weapon) == 3
        update(g)
        assert len(g.requests) == (4 if weapon == 0 else 5)
        assert change(weapon, 4) and rank(weapon) == 4
        update(g)
        assert len(g.requests) == 5 and g.requests[-1] == "hiden", g.requests
    menu.set_shuren(g)
    update(g)
    assert g.requests[5:] == [KICKS], g.requests
    a = g.actor
    g.put(a + 240, g.alloc(128))
    write(g, a + 9478, "4H", 16, 2, 800, 1)
    c, row = a + 12320, g.alloc(64)
    g.put(c + 12, a)
    for _ in range(2):
        tick(g)
        write(g, c + 56, "hB", 2, 1)
        g.put(c + 116, 50)
        g.run(0x2B76CC, a, c, row, 36)
        assert g.half(c + 56) == 2 and g.get(c + 116) == 50
    assert g.requests[5:] == [KICKS], g.requests
    g.put(g.quest + 164, g.alloc(4096))
    update(g)
    assert g.requests[5:] == [KICKS, KICKS], g.requests
    g.put(g.get(0x1885B58) + 32, g.remote)
    update(g)
    assert g.requests.count(KICKS) == 2  # local owner already attempted this hunt
    print("Red/blue, counter-only impact, three shared secret routes, missing LMT and re-entry passed")


def new_skills(sdk):
    g = scene(sdk)
    g.put(g.get(0x1885B58) + 32, 0)
    write(g, g.eq + 1236, "B", 3)
    update(g)
    assert not g.requests
    for name, value, banks in (("红焰的威光", "红焰的威光+1", ["katsu"]),
                               ("雌伏", "开", ["hiden", "shifuku"]),
                               ("吸血", "吸血+1", ["vampire"]),
                               ("幕无", "开", ["garou", "makunashi"])):
        prev = len(g.requests)
        select(g, name, value)
        update(g)
        assert sorted(g.requests[prev:]) == banks, g.requests
    select(g, "红焰的威光", "红焰的威光+2")
    update(g)
    assert len(g.requests) == 6, g.requests
    print("E460/E461 + E472/E473 + E514 + E520: local cold load and shared banks requested once")


def ranged(sdk):
    g = scene(sdk)
    g.put(g.get(0x1885B58) + 32, 0)
    expected = []
    for raw, key in ((4, "heavy"), (6, "light"), (10, "bow"), (4, "heavy")):
        write(g, g.eq + 1236, "B", raw)
        if not expected:
            select(g, "弹丸节约术", "节约名人")
            select(g, "空隙", "开")
            expected.extend(["ammo_save", "gap", GAP["hit"]])
        if GAP[key] not in expected:
            expected.append(GAP[key])
        update(g)
        assert sorted(g.requests) == sorted(expected), g.requests
    print("E453/E454 and E523 share cached particles, only the equipped activation bank loads")


def peers(sdk):
    g = scene(sdk)
    root = Path(__file__).resolve().parents[2]
    for i, name in enumerate(("magnet-spike", "switch-axe-extreme")):
        ex = g.load(root / name / (name.replace("-", "_") + ".nro"), 0xA400000 + i * 0x400000)
        for callback in ("forge_onLoad", "forge_onInit"):
            g.run(ex[callback], MANAGER)
    menu.mode(g, "默认开", "强制全关")
    update(g)
    assert sorted(g.requests) == sorted([KICKS, "katsu"]), g.requests
    menu.mode(g, "强制全关", "默认关")
    menu.preference(g, "巧流", "显示队友特效", "跟随默认", "开")
    update(g)
    assert sorted(g.requests[-3:]) == sorted([KICKS, "kouryu", "reflect"]), g.requests
    menu.mode(g, "默认关", "强制全开")
    update(g)
    expected = PARTICLES + ["ms", "sa"]
    assert sorted(k for k in g.requests if k != KICKS) == sorted(expected), g.requests
    print("Peer-only: 15 PELs + AXF1/MGS1, hidden/individual/all, no audio or emission passed")


if __name__ == "__main__":
    inventory()
    local(Path(sys.argv[1]))
    new_skills(Path(sys.argv[1]))
    ranged(Path(sys.argv[1]))
    peers(Path(sys.argv[1]))
