"""T184 through GU 170968, native damage, typed buildup and the peer receiver."""
import struct

from unicorn import UC_HOOK_CODE, arm_const as arm

import futai
import garou
import kaiki
import kenshin
import lion
import menu
import peer_fx
import thunder
from lion import write
from verify_levels import select
from verify_skills import start

sites = {0x176AD0, 0x16DC80, 0x1786A4, 0x177554}
TITLE = "适应击"
BOOST = TITLE + "强化"
RANKS = ("关", TITLE+"+1", TITLE+"+2")
BOOSTS = ("关", BOOST+"+1", BOOST+"+2")


def configure(g, level, boost):
    select(g, TITLE, RANKS[level])
    if boost != 1:
        menu.preference(g, TITLE, BOOST, BOOSTS[1], BOOSTS[boost])


def verify(g):
    configure(g, 1, 2)
    old = dict(g.files)
    cold = g.reboot(old)
    menu.preference(cold, TITLE, "技能等级", RANKS[1])
    menu.preference(cold, TITLE, BOOST, BOOSTS[2])
    for slot in (1, 2):
        menu.preference(cold, TITLE, "技能等级", "关", slot=slot)
        menu.preference(cold, TITLE, BOOST, BOOSTS[1], slot=slot)
    assert cold.files == old
    menu.preference(cold, TITLE, "技能等级", RANKS[1], "关")
    menu.preference(cold, TITLE, BOOST, BOOSTS[2])
    print("T184 rank, independent Z018, reload and slot isolation passed")


def strike(g, rank, boost, amounts, types, *, weapon=0, hp=100,
           weights=(100, 0), zones=(30, 60, 50), remote=False, prepare=None,
           with_peer=False, sleep=False, exe=None, position=None):
    seen = []
    ranged = weapon in (4, 6, 10)
    native = 8 if ranged else 1 if weights[1] > weights[0] else 2

    def setup(g, h, zone):
        configure(g, rank, boost)
        write(g, g.actor+5078, "h", hp)
        write(g, g.actor+11120, "BB", *weights)
        write(g, zone, "3B", *zones)
        g.put(h+64, 0x100 | native)
        if ranged:
            kaiki.projectile(weapon, 12 if weapon == 10 else 0, 22, 2., remote=remote)(g, h, zone)
        if prepare:
            prepare(g, h, zone)
        if with_peer:
            g.take_adapt = peer_fx.capture(g)

        def part(cpu, *_):
            seen.append((cpu.reg_read(arm.UC_ARM_REG_R2), cpu.reg_read(arm.UC_ARM_REG_R3)))
        g.cpu.hook_add(UC_HOOK_CODE, part, begin=0x9D8B4, end=0x9D8B4)

    # Includes the real queue and HP/stagger flush, even for the second hit.
    case = (sleep, weapon, int(sleep), int(sleep), amounts)
    kenshin.settlement(g, exe=exe, position=position, case=case, before=setup)
    h = g.actor + 12320
    assert g.get(h + 64) == 0x100 | native, (hex(g.get(h + 64)), native)
    assert g.half(h + 86) == 0  # No new KO buildup.
    expected = []
    for amount in amounts:
        expected.extend((kind, amount) for kind in types)
        if sleep:
            expected.append((11, 0))  # GU also reports the sleep buildup slot.
    assert seen == expected, (rank, boost, amounts, seen)
    assert tuple(g.cpu.mem_read(g.actor+11120, 2)) == weights


def registry(key):
    def equip(g, hit, zone):
        from verify_style import api_for
        try:
            api = api_for(g, b"mhgu::WeaponRegistryV9", b"WPN9")
        except AssertionError:
            api = api_for(g, b"mhgu::WeaponRegistryV8", b"WPN8")
        g.stub(g.get(api+4), lambda *_: 0x10000 + key)
    return equip


def matrix(sdk, paired=None, recomp=None):
    for level in (1, 2):
        for boost in (0, 1, 2):
            index = min(2, level-1+boost)
            strike(start(sdk), level, boost, [(45, 9), (51, 10), (56, 11)][index], [1, 0])
            strike(start(sdk, reverse=True), level, boost, ((57, 64, 72)[index],),
                   [1, 0, 2], weapon=10, zones=(90, 90, 50))
    print("T184 all six melee + ranged ranks, ties, truncation and E525 passed", flush=True)
    strike(start(sdk), 0, 2, (31, 6), [1])
    strike(start(sdk), 2, 2, (31, 6), [1], hp=99)
    strike(start(sdk), 1, 0, (37, 7), [1], zones=(36, 50, 30))
    strike(start(sdk), 1, 0, (37, 7), [1, 2], zones=(36, 50, 50))
    strike(start(sdk), 1, 0, (37, 7), [1, 0], weapon=2, weights=(0, 100), zones=(50, 36, 30))
    strike(start(sdk), 1, 0, (37, 7), [1, 0, 2], weapon=2, weights=(0, 100), zones=(50, 36, 50))
    strike(start(sdk), 1, 0, (45, 9), [1, 2], zones=(30, 40, 60))
    strike(start(sdk), 1, 0, (45, 9), [1, 0], weapon=2, weights=(0, 100), zones=(60, 30, 50))
    strike(start(sdk), 1, 0, (45, 9), [1, 0], weapon=3, weights=(100, 72))
    strike(start(sdk), 1, 0, (56, 11), [1, 0], weapon=1, weights=(125, 0))
    strike(start(sdk), 1, 0, (52, 10), [1, 0], sleep=True)
    strike(start(sdk), 2, 2, (50,), [2], weapon=10, zones=(90, 90, 50), remote=True)
    print("T184 HP, off, lance, SnS, hammer cut, sleep and foreign projectiles passed", flush=True)

    def softened(g, h, z):
        futai.strike(0)(g, h, z)
        thunder.watch(g)
        thunder.activate(g)

    strike(start(sdk), 1, 0, (49, 9), [1, 0], prepare=futai.strike(0))
    strike(start(sdk), 1, 0, (52, 10), [1, 0], prepare=softened)
    for missing in (0x9D89C, 0x1770AC):
        strike(start(sdk, missing=missing), 1, 0, (45, 9), [1, 0])
    for w, base, converted in ((4, 74, 84), (6, 65, 74)):
        strike(start(sdk), 0, 0, (base,), [2], weapon=w, zones=(90, 30, 50))
        strike(start(sdk), 1, 0, (converted,), [1, 2], weapon=w, zones=(90, 30, 50))
    for w in (13, 14):
        strike(start(sdk), 1, 0, (45, 9), [1, 0], weapon=w)
    for key in (16, 17, 18):
        strike(start(sdk), 1, 0, (45, 9), [1, 0], prepare=registry(key))
    strike(start(sdk), 1, 0, (31, 6), [1], prepare=registry(19))
    print("T184 both bowguns, IG, CB, registry 16..18 and unknown carrier passed", flush=True)
    if recomp:
        exe = recomp.read_bytes()
        strike(start(sdk), 1, 0, (45, 9), [1, 0], weapon=2, weights=(0, 100), zones=(60, 30, 50), exe=exe)
        strike(start(sdk), 1, 0, (57,), [1, 0, 2], weapon=10, zones=(90, 90, 50), exe=exe)
        print("T184 controller HP, typed part deltas and single credit passed", flush=True)
    for missing in (0x16DC80, 0x1786A4, 0x177554):
        strike(start(sdk, missing=missing), 2, 2, (31, 6), [1])
    if paired:
        for reverse in (True, False):
            strike(start(sdk, paired=paired, reverse=reverse), 1, 0, (37, 7), [1, 0],
                   weapon=0, weights=(0, 100), zones=(50, 50, 30), prepare=kaiki.tonfa)
    print("T184 missing source fallback passed", flush=True)


def visuals(sdk):
    point = (96., 48., -144.)

    def watch(g, hit, zone):
        g.watch = peer_fx.observer(g)

    plain = start(sdk)
    strike(plain, 1, 0, (50,), [2], weapon=10, zones=(60, 30, 50), prepare=watch, position=point)
    assert not plain.watch.units
    src = start(sdk)
    strike(src, 1, 0, (57,), [1, 2], weapon=10, zones=(90, 30, 50), prepare=watch,
           position=point, with_peer=True)
    assert [(src.get(u+68), struct.unpack("<3f", src.cpu.mem_read(u+304, 12)))
            for u in src.watch.units] == [(i, point) for i in range(4)]
    dest = garou.setup(start(sdk, reverse=True))
    deliver = peer_fx.observer(dest)
    for _ in range(4):
        lion.tick(src, 4)
    packets = [p for p in src.take_adapt.pending if p[12]&3 == 3]
    assert len(packets)==1, src.take_adapt.pending
    layers = deliver(packets[0], "adapt")
    assert [(v[0], v[-1]) for v in layers] == [(i, point) for i in range(4)], layers
    hidden = garou.setup(start(sdk, reverse=True))
    menu.preference(hidden, TITLE, "显示队友特效", "跟随默认", "关")
    peer_fx.observer(hidden)(packets[0])
    print("3010:2 peer point, duplicate suppression, opt-out, no second damage passed")
