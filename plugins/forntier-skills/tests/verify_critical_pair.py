"""ARM regressions for native and copied affinity rolls and shared wear.

Pass a verified batch containing release/mhgu-sdk.nro, local/plugins with
matching ELF symbols, verified/mods and logs/linked-sites.json. --combat and
--sdk select development builds before the final extraction check.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import struct
import sys

from unicorn import UC_HOOK_CODE, arm_const as arm

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("batch", type=Path)
parser.add_argument("--sdk", type=Path)
parser.add_argument("--combat", type=Path)
parser.add_argument("--utilities", type=Path, help="run paired GU HP settlement and HDM2 checks")
parser.add_argument("--legacy", action="store_true", help="verify pre-service fallback")
args = parser.parse_args()
batch = args.batch.resolve()
root = batch / "local/plugins"
sdk = args.sdk or batch / "release/mhgu-sdk.nro"
pair = root / "paired-weapons/paired_weapons.nro"
os.environ["MHGU_SDK"] = str(sdk)
os.environ["FSK_REPLAY_BUILD"] = str(args.combat or root / "forntier-skills")
sys.path[:0] = [str(root / n / "tests") for n in ("zin-weapons", "forntier-skills")]
if args.sdk:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "zin-weapons/tests"))
from standard import use_sdk
style = use_sdk(sdk)
import verify_skills as skills
import adam
import garou
import kaiki
import kenshin
from lion import api_for, set_level, tick, write
import lion_fx
import menu
import peer_fx
import reflect_fx
import utilities_display
from gu_replay import STACK

files = {p.name: p for p in (batch / "verified/mods").rglob("*.nro")}
assert files["paired-weapons.nro"].read_bytes() == pair.read_bytes()
if args.combat:
    files["frontier-combat.nro"] = skills.PLUGIN
else:
    assert files["frontier-combat.nro"].read_bytes() == skills.PLUGIN.read_bytes()
lion_fx.NX = reflect_fx.NX = files["frontier-skills.nro"].parents[1]
reflect_fx.COMBAT_NX = (batch / "verified/mods/Adam-1-战斗组件/romfs/nativeNX")
for artifact in (sdk, pair, skills.PLUGIN):
    print(artifact.name, sha256(artifact.read_bytes()).hexdigest(), flush=True)


def start(reverse, hud=None):
    g = style.boot(skills.ELF, None, order=())
    sites = json.loads((batch / "logs/linked-sites.json").read_bytes())
    live = {int(k, 16) for k, v in sites.items() if v in ("paired-weapons.nro", "frontier-combat.nro")}
    live |= skills.SITES | {0x2AD288, 0x170968, 0x9D6F8, 0x16C0C0, 0x17885C, 0xE3FF8}
    live |= {0x178030, 0x177290, 0x177334}
    g.inline_hooks |= live
    g.grid_hooks |= live
    g.put(0x188C76C, style.MANAGER)
    g.symbols = dict(skills.symbols())
    paths = [(sdk, 0x9000000), (files["frontier-combat.nro"], skills.BASE),
             (files["paired-weapons.nro"], 0x9400000), (files["adam-sdk.nro"], adam.BASE),
             (files["frontier-skills.nro"], 0x9D00000)]
    opts = ("dual-wield", "tonfa-inversion", "weapon-day", "weapon-sigils")
    paths.extend((files[name + ".nro"], 0xA000000 + i * 0x100000) for i, name in enumerate(opts))
    if reverse:
        paths.reverse()
    exports = {addr: g.load(path, addr, {"mhgu_sdk_runtime_wait_for_host": lambda *_: 0})
               for path, addr in paths}
    g.skill_exports = exports[skills.BASE]
    g.registration_exports = exports[0x9D00000]
    for step, cb in enumerate(("forge_onLoad", "forge_onInit", "forge_onUpdate", "forge_onUpdate")):
        if step == 2 and hud:
            utilities_display.load(g, hud)
        for ex in exports.values():
            if cb in ex:
                g.run(ex[cb], style.MANAGER)
    assert all(pc in g.hooks for pc in (0x17885C, 0x178864, 0x178AF4, 0x2AD288, 0x2AD290, 0x2AD2D8))
    style.select_character(g, 0)
    g.actor, g.eq, g.remote = style.hunters(g)
    return g


def record(g, keys):
    calls = []
    for name, ip in keys.items():
        def observe(cpu, *_, tag=name):
            calls.append((tag, cpu.reg_read(arm.UC_ARM_REG_R4)))
        g.cpu.hook_add(UC_HOOK_CODE, observe, begin=ip, end=ip)
    return calls


def both_hands(g, h):
    hts, vt, group, parts, left, right, cb = [g.alloc(96) for _ in range(7)]
    g.put(h + 132, hts)
    g.put(hts, vt)
    g.put(vt + 68, cb)
    g.stub(cb, lambda *_: group)
    g.put(group + 4, 2)
    g.put(group + 8, parts)
    g.put(parts, left)
    g.put(parts + 4, right)
    g.put(left, 12)
    g.put(right, 8)


def queue(g):
    units = []
    pel = reflect_fx.load_pel(g, "frontier_garou", 2)
    _, manager = reflect_fx.scene_queue(g, units, lambda *_: pel)
    g.put(0x188A0D4, manager)
    g.put(0x2126F48, g.alloc(16))
    g.put(pel + 80, 1)
    return units


def probe(reverse):
    g = garou.setup(start(reverse))
    units = queue(g)
    menu.set_lion(g, False)
    menu.set_garou(g)
    garou.capacity(g, 150)
    take = peer_fx.capture(g)
    actor, eq = g.actor, g.eq
    g.put(eq + 1236, 11)
    g.put(actor + 10100, 300)
    g.put(actor + 10104, 300)
    h = actor + 12320
    target, part, out, point, phy, ele = [g.alloc(n) for n in (48000, 64, 4, 16, 4, 4)]
    write(g, h + 12, "IB", actor, 0)
    write(g, h + 32, "3f", 3., 7., 11.)
    g.put(h + 48, 0x20020)
    write(g, h + 58, "B", 1)
    write(g, h + 109, "B", 1)
    write(g, h + 148, "f", 1.)
    sym, _, _ = kaiki.equip_dual(g)
    write(g, eq + 834, "hh", 7, 0)
    write(g, eq + 800, "4h", 205, 0, 9, 0)
    g.put(actor + 5104, 3)
    g.put(actor + 9506, 2)
    seed = 12
    g.stub(0x27C8F8, lambda *_: seed)
    both_hands(g, h)
    g.run(sym["paired_contact"], actor, 11, h, 1)
    write(g, phy, "f", 0.5)
    write(g, ele, "f", 1.)
    g.run(sym["paired_factors"], actor, h, target, part, point, phy, ele)
    assert struct.unpack("<4h", g.cpu.mem_read(eq + 800, 8)) == (202, 50, 22, 9)
    calls = record(g, {"sdk": g.hooks[0x17885C], "pair": g.hooks[0x178864], "roll": 0x17886C,
                       "tail": g.hooks[0x178AF4], "impact": g.symbols["garou_impact"], "rng": 0x27C8F8})

    def check(name, aff, base, scratch, multiplier, marker, value, positive, rolls=2):
        nonlocal seed
        calls.clear()
        units.clear()
        seed = scratch
        write(g, h + 144, "hH", aff, base)
        write(g, out, "f", 1.)
        g.put(eq + 396, g.skills)
        result = g.run(0x17885C, 0, h, target, part, actor, out)
        assert g.cpu.reg_read(arm.UC_ARM_REG_SP) == STACK
        observed = Counter(k for k, _ in calls)
        gain, = struct.unpack("<f", g.cpu.mem_read(out, 4))
        layers = [g.get(u + 68) for u in units]
        flag = g.cpu.mem_read(h + 84, 1)[0]
        print(reverse, name, result, gain, flag, observed, layers, flush=True)
        assert (result, flag) == (value, marker)
        assert math.isclose(gain, multiplier, abs_tol=1e-6)
        assert [observed[k] for k in ("sdk", "pair", "roll", "tail", "rng")] == [1, 1, rolls, rolls, rolls - 1]
        impacts = positive if args.legacy else int(positive > 0)
        assert observed["impact"] == impacts and layers == [0, 1] * impacts, (name, layers)
        assert all(struct.unpack("<3f", g.cpu.mem_read(u + 304, 12)) == (3., 7., 11.) for u in units)
        assert [v == h for k, v in calls if k == "tail"] == [True, False][:rolls]
        if positive and not args.legacy:
            assert [k for k, _ in calls][-1] == "impact"

    # A new resolution, even reusing the same actor/slot/serial/target/part,
    # must never inherit a previous suppression flag.
    check("both", 100, 12, 12, 1.35, 2, 2, 2)
    check("same part", 100, 12, 12, 1.35, 2, 2, 2)
    target = g.alloc(48000)
    check("new target", 100, 12, 12, 1.35, 2, 2, 2)
    check("first", 100, 12, 94, 1.17283952, 2, 2, 1)
    check("second", 60, 94, 0, 1.17716050, 0, 94, 1)
    check("none", 0, 12, 94, 1., 0, 65535, 0)
    check("negative", -100, 0, 0, .75, 1, 1, 0)
    garou.skill(g, 150, True)
    check("Critical Boost", 100, 12, 12, 1.50, 2, 2, 2)
    garou.skill(g, 150, False)
    menu.set_futai(g)
    # E501 refreshes the current panel to +100. The copied roll is at
    # +0 with the original seed and +100 with a +100 action modifier.
    check("Futai + Garou, first only", 100, 12, 12, 1.29629636, 2, 2, 1)
    check("Futai + Garou", 200, 12, 12, 1.60, 2, 2, 2)
    menu.set_futai(g, False)
    g.run(sym["paired_contact"], actor, 11, h, 0)
    check("single", 100, 12, 12, 1.35, 2, 2, 1, 1)
    g.put(eq + 396, 0)
    tick(g, 4)
    packet = take(3)
    assert int.from_bytes(packet[10:12], "little") == peer_fx.LEGACY
    peer = garou.setup(start(not reverse))
    deliver = peer_fx.observer(peer)
    assert [x[0] for x in deliver(packet, "garou")] == [0, 1]
    deliver(packet)
    print(reverse, "remote Garou packet accepted once, duplicate ignored")


def settlement(reverse, aff, seed, rng, marker, multiplier, amounts):
    # kenshin.settlement checks 9DD40 ownership, the actual 97DDC health and
    # part deltas, and the original hit after 170968 returns.
    g = start(reverse, args.utilities)
    reports = utilities_display.listen(g)
    units = queue(g)
    calls = record(g, {"roll": 0x17886C, "tail": g.hooks[0x178AF4], "impact": g.symbols["garou_impact"]})

    def before(g, h, zone):
        actor, eq = g.actor, g.eq
        menu.set_lion(g, False)
        if len(amounts) == 1:
            menu.set_kenshin(g, False)
        menu.set_garou(g)
        garou.capacity(g, 150)
        sym, _, _ = kaiki.equip_dual(g)
        write(g, eq + 834, "hh", 7, 0)
        write(g, eq + 800, "4h", 205, 0, 9, 0)
        g.put(actor + 5104, 3)
        g.put(actor + 9506, 2)
        g.rng = rng
        both_hands(g, h)
        g.put(h + 48, 0x20020)
        g.stub(0x27C90C, lambda *_: 0)
        write(g, h + 144, "hH", aff, seed)
        write(g, h + 32, "3f", 3., 7., 11.)
        g.run(sym["paired_contact"], actor, 11, h, 1)
        g.release_pair = lambda: g.run(sym["paired_contact"], actor, 11, h, 0)
        g.expected_status = g.half(h + 80)
        g.rolls.clear()
        calls.clear()

    kenshin.settlement(g, case=(False, 11, 2, 0, amounts), before=before, position=(3., 7., 11.))
    assert g.cpu.mem_read(g.actor + 12320 + 84, 1)[0] == marker
    expected = Counter((n, 525 if i else 0) for i, n in enumerate(amounts))
    assert Counter((r[4], r[13]) for r in reports) == expected, reports
    assert all(math.isclose(r[3], multiplier, abs_tol=1e-6) and r[6:9] == (3, 2, 1) for r in reports)
    observed = Counter(k for k, _ in calls)
    assert observed["roll"] == observed["tail"] == 2 * len(amounts)
    flashes = len(amounts) if multiplier > 1 else 0
    assert observed["impact"] == flashes and [g.get(u + 68) for u in units] == [0, 1] * flashes
    print(reverse, "HP / HDM2", amounts, "marker", marker, "gain", reports[0][3], "flashes", flashes)
    g.release_pair()


def element_stats(reverse):
    g = garou.setup(start(reverse))
    api = api_for(g, b"adam::ElementStatsV1", b"EST1")
    adjust, eligible = g.get(api), g.get(api + 4)
    actor = g.actor
    for stage, expected in enumerate((60, 62, 66, 72)):
        set_level(g, stage)
        for kind in range(1, 6):
            assert g.run(adjust, g.remote, kind, 60) == 60
            assert g.run(adjust, actor, kind, 60) == expected
            for n in (0, 127, 128):
                assert g.run(adjust, actor, kind, n) == n
        assert g.run(adjust, actor, 7, 60) == 60
    assert g.run(adjust, actor, 1, 121) == 127
    menu.set_lion(g, False)
    assert g.run(adjust, actor, 1, 60) == 60
    row = g.alloc(56)
    g.stub(g.trampolines[0x2B76CC], lambda *_: 17)
    for index, hunter in enumerate((actor, g.remote)):
        write(g, hunter + 4177, "B", index)
        for off in (12320, 12504):
            hit = hunter + off
            write(g, hit + 12, "IB", hunter, 0)
            write(g, hit + 52, "H", 32)
            assert g.run(eligible, hunter, hit) == 0
            for flags, state in ((0, 2), (0x2, 1), (0x42, 2), (0x20002, 1), (0x802, 2), (7, 1)):
                assert g.run(0x2B76CC, hunter, hit, row, flags) == 17
                assert g.run(eligible, hunter, hit) == state
            if off == 12504:
                assert g.run(0x2B76CC, hunter, hit, row, 0) == 17
    for hunter in (actor, g.remote):
        for off in (12320, 12504):
            hit = hunter + off
            assert g.run(eligible, hunter, hit) == (1 if off == 12320 else 2)
            write(g, hit + 52, "H", 33)
            assert g.run(eligible, hunter, hit) == 0
    print(reverse, "EST1 E529, local/remote, caps, constructor flags, both hands and serials passed")


def debit(reverse):
    g = start(reverse)
    kenshin.setup(g)
    actor, eq = g.actor, g.eq
    g.put(eq + 1236, 11)
    sym, _, _ = kaiki.equip_dual(g)
    menu.set_kenshin(g)
    h = actor + 12320
    g.put(h + 12, actor)
    g.put(h + 48, 0x1000)
    keys = {"sdk": g.hooks[0x2AD288], "pair": g.hooks[0x2AD290], "native": 0x2AD298,
            "skills": g.hooks[0x2AD2D8], "rng": 0x27C8F8, "changed": sym["paired_changed"]}
    calls = record(g, keys)
    gauge = next(addr for name, addr in sym.items() if "6combat5GAUGE." in name)
    # The original baseline used a gauge keyed only by the hunter. New builds
    # also store the equipment owner before the two pairs of points and caps.
    points = gauge + (12 if g.get(gauge + 8) == eq else 8)
    for amount, fixed, seed, enter, expected, draws in (
            (-3, 0, 1, 0, 0, [1]), (-3, 0, 0, 0, -1, [0, 0]), (-3, 1, 1, 0, 0, [1]),
            (-3, 1, 0, 0, -3, [0]), (-3, 0, 1, 1, 0, [1]), (-3, 1, 1, 1, -3, []),
            (2, 0, 1, 0, 2, [])):
        if enter:
            g.run(sym["paired_contact"], actor, 11, h, 1)
        calls.clear()
        g.rolls.clear()
        g.rng = seed
        other = g.get(points)
        value = kenshin.wear(g, amount, fixed)
        chain = [k for k, _ in calls]
        print(reverse, amount, fixed, seed, enter, value, g.rolls, chain)
        assert (value, g.rolls) == (expected, draws)
        assert g.get(points) == other + value and g.get(points + 8) == g.get(actor + 10100)
        route = ["sdk", "pair"]
        if not enter and amount < 0:
            route.append("rng")
        if enter or not seed or amount > 0:
            route.append("native")
            if amount < 0:
                route.append("skills")
                if not fixed:
                    route.append("rng")
            route.append("changed")
        assert chain == route
        assert g.cpu.reg_read(arm.UC_ARM_REG_SP) == STACK
        if enter:
            g.run(sym["paired_contact"], actor, 11, h, 0)

    g.rng = 1
    for dual in (True, False):
        for tonfa in (True, False):
            assert g.run(sym["flavor_set"], 755, dual) == 1
            assert g.run(sym["flavor_set"], 756, tonfa) == 1
            for kind, enabled in ((11, dual), (0x10011, tonfa), (0x10010, False)):
                for flag in (0, 0x1000):
                    g.put(h + 48, flag)
                    g.run(sym["paired_contact"], actor, kind, h, 1)
                    for amount in (1, 0, -1, -3):
                        for fixed in (0, 1):
                            g.rolls.clear()
                            saved = g.run(sym["paired_wear"], actor, kind, amount, fixed)
                            want = int(enabled and not flag and amount < 0)
                            assert (saved, g.rolls) == (want, [1] * want)
                    if kind == 11:
                        g.rolls.clear()
                        saved = dual and not flag
                        assert kenshin.wear(g, -3, 1) == (0 if saved else -3)
                        assert g.rolls == ([1] if saved else [])
                    g.run(sym["paired_contact"], actor, kind, h, 0)
    print(reverse, "192 wear policy cases and 8 native fixed debits passed")


for reverse in (False, True):
    probe(reverse)
    debit(reverse)
    if not args.legacy:
        element_stats(reverse)
        if args.utilities:
            settlement(reverse, 100, 12, 12, 2, 1.35, (35,))
            settlement(reverse, 60, 94, 0, 0, 1.17716050, (31,))
            settlement(reverse, 0, 12, 94, 0, 1., (26,))
            settlement(reverse, 100, 12, 12, 2, 1.35, (35, 7))
print("PASS legacy fallback" if args.legacy else "PASS paired affinity and wear, both orders")
