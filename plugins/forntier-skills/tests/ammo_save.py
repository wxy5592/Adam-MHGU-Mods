"""T180. Run the packaged ARM hooks at GU 1.4's real gun and bow debits."""
from pathlib import Path
import sys

from unicorn import arm_const as arm

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_skills import start
from verify_style import api_for
from verify_levels import select
from lion import tick, write
import garou
import menu
import peer_fx

sites = {0x2AD4F4, 0x2864C4, 0x17260C}
NAME = "弹丸节约术"
BASE = ("关", "节约名人", "节约达人")
BOOST = ("关", "弹丸节约术强化+1", "弹丸节约术强化+2")
HEAVY = ((0x118082C, 0x1180884), (0x11838F4, 0x118394C),
         (0x1183F84, 0x1183FDC), (0x1184150, 0x11841A8))


def setup(g):
    garou.setup(g)
    menu.set_lion(g, False)
    return pouch_fixture(g)


def pouch_fixture(g):
    # A regular 19B670 pouch slot. Keep the real 287FEC / 2FEF48 lookup.
    pouch = g.alloc(1024)
    g.put(0x18584B8, pouch)
    g.ammo_row = pouch + 26 + 4 * 5
    row = g.alloc(64)
    write(g, row + 12, "B", 1)
    g.stub(0x194228, lambda *_: row)
    g.stub(0x191C8, lambda *_: 0)
    g.stub(0x118772C, lambda *_: 0)  # projectile creation, upstream of the debits
    vt = g.alloc(2400)
    g.cpu.mem_write(vt, bytes(g.cpu.mem_read(g.get(g.actor), 2400)))
    g.put(g.actor, vt)
    g.put(g.remote, vt)
    g.debits, g.siege = [], []

    def debit(actor, item, amount, mode):
        g.debits.append((actor, item, amount, mode))
        assert g.half(g.ammo_row) == item
        write(g, g.ammo_row + 2, "H", g.half(g.ammo_row + 2) - 1)
        return 1

    for offset, callback in (
        (864, debit), (1076, lambda *_: 0),
        (460, lambda actor, *_: g.half(actor + 11138) & 255),
        (464, lambda *_: 5),
        (1036, lambda actor, left, cap, _: g.siege.append((actor, left, cap))),
    ):
        addr = g.alloc(4)
        g.put(vt + offset, addr)
        g.stub(addr, callback)
    write(g, g.eq + 1236, "B", 6)
    return g


def fire(g, seed, *, item=101, weapon=6, actor=None, route=0, siege=False,
         native=False, expected=False, loaded=4, stock=12):
    actor = actor or g.actor
    eq = g.get(actor + 5060)
    write(g, eq + 1236, "B", weapon)
    garou.skill(g, 139, native)
    g.put(eq + 396, g.skills)
    write(g, g.ammo_row, "HH", item, stock)
    write(g, actor + 9506, "H", seed)
    g.put(actor + 11128, 0)
    write(g, actor + 11136, "6B", 5, 5, loaded, loaded, 5, 5)
    write(g, actor + 13094, "H", 1)
    g.siege.clear()
    g.debits.clear()
    g.cpu.reg_write(arm.UC_ARM_REG_R4, actor)
    g.cpu.reg_write(arm.UC_ARM_REG_R7, 0xBAD777)
    g.cpu.reg_write(arm.UC_ARM_REG_R8, 0xFFFF)
    if siege:
        g.run(0x1187AEC, actor)
        assert g.siege == [(actor, int(expected), 5)], g.siege
    elif weapon == 4:
        pc, end = HEAVY[route]
        g.run(pc, actor, 0xFFFFFFFF, until=end)
    elif weapon == 10:
        g.run(0x11B754C, until=0x11B7570)
    else:
        g.run(0x1194458, actor, 0xFFFFFFFF)
    g.put(eq + 396, 0)
    assert g.cpu.reg_read(arm.UC_ARM_REG_R7) == 0xBAD777
    assert g.half(actor + 9506) == seed
    left = loaded if weapon == 10 or expected else max(0, loaded - 1)
    assert g.half(actor + 11138) == left * 257, (
        weapon, item, seed, loaded, left, g.half(actor + 11138))
    free = expected or item == 100 or (native and seed % 100 < 20)
    assert g.debits == ([] if free else [(actor, item, 0xFFFFFFFF, 1)]), (
        weapon, item, seed, g.debits)
    assert g.half(g.ammo_row + 2) == stock - int(not free)


def hud(g):
    ptr = api_for(g, b"adam::AmmoHudV1", b"AMH1")
    for weapon, item, count, sequence in (
        (6, 101, 12, 29), (4, 166, 12, 29), (10, 208, 12, 27), (10, 254, 10, 28)
    ):
        fire(g, 0, weapon=weapon, item=item, stock=count, expected=True)
        tick(g)
        assert g.get(ptr) & 255 == sequence, (sequence, hex(g.get(ptr)))
        fire(g, 99, weapon=weapon, item=item, stock=count)
        tick(g)
        assert g.get(ptr) == 0
    fire(g, 0, expected=True)
    tick(g)
    for _ in range(16):
        tick(g)
    assert g.get(ptr) == 0


def verify(g):
    setup(g)
    for address in sites:
        assert g.skill_attempts[address] == 1
    # The default +1 alone has no effect. Preserve the native 20% inventory rule.
    fire(g, 0)
    fire(g, 19, native=True)
    fire(g, 20, native=True)
    z = 1
    for rank in (1, 2):
        select(g, NAME, BASE[rank])
        for level in (0, 1, 2):
            menu.preference(g, NAME, NAME + "强化", BOOST[z], BOOST[level])
            z = level
            normal, special = ((15, 20), (30, 60), (47, 90))[min(2, rank + z - 1)]
            for weapon, item in ((6, 166), (4, 101), (10, 208)):
                def shot(seed, expected=False):
                    fire(g, seed, weapon=weapon, item=item, expected=expected)
                shot(100 + normal - 1, True)
                for _ in range(8):
                    shot(normal)
                shot(99, True)
                shot(special - 1, True)
                shot(special)
                shot(normal)
                shot(0, True)
    for route in range(4):
        fire(g, 46, weapon=4, route=route, expected=True)
        fire(g, 47, weapon=4, route=route)
    for item in (100, 101, 166, 253):
        fire(g, 46, weapon=4, item=item, siege=True, loaded=0, expected=True)
        fire(g, 47, weapon=4, item=item, siege=True, loaded=0)
        fire(g, 46, item=item, loaded=1, expected=True)
        fire(g, 47, item=item, loaded=1)
    for item in (*range(208, 219), 254):
        fire(g, 46, weapon=10, item=item, expected=True)
    fire(g, 0, weapon=10, item=206)  # no coating
    fire(g, 0, weapon=10, item=208, actor=g.remote)
    fire(g, 0, actor=g.remote)
    if "skills_ammo_fx" in g.symbols:
        hud(g)
    # An incompatible caller layout disables both halves without suppressing
    # GU's inventory query. The unmodified skill 139 is off here.
    check = g.get(0x301770)
    g.put(0x301770, check ^ 1)
    fire(g, 0)
    g.put(0x301770, check)
    # A low roll can save only the inventory on GU 139, or both on T180.
    select(g, NAME, BASE[1])
    menu.preference(g, NAME, NAME + "强化", BOOST[2], BOOST[0])
    fire(g, 19, native=True)
    fire(g, 14, native=True, expected=True)
    # Changing ammo and areas keeps the chain. A different quest or disabling
    # the skill discards it. No inventory debit is paired with unlimited ammo.
    for i in range(8):
        fire(g, 99, item=(100, 166)[i % 2])
    write(g, g.actor + 4180, "B", 8)
    tick(g)
    fire(g, 99, item=253, expected=True)
    fire(g, 19, expected=True)
    fire(g, 19, expected=True)
    for _ in range(8):
        fire(g, 99)
    g.put(g.quest + 164, g.alloc(4096))
    tick(g)
    fire(g, 99)
    for _ in range(7):
        fire(g, 99)
    select(g, NAME, BASE[0])
    fire(g, 0)
    select(g, NAME, BASE[1])
    fire(g, 99)
    # Empty/positive deltas and direct skill queries never spend a roll.
    fire(g, 0, loaded=0)
    fire(g, 0, expected=True)
    for _ in range(8):
        fire(g, 99)
    write(g, g.actor + 5078, "h", 0)
    tick(g)
    write(g, g.actor + 5078, "h", 100)
    fire(g, 99)
    # Shared chamber function alone must not save reload, purge or shelling.
    a = g.actor
    for weapon in (4, 6, 9):
        write(g, g.eq + 1236, "B", weapon)
        write(g, a + 11136, "6B", 5, 5, 4, 4, 5, 5)
        write(g, a + 9506, "H", 0)
        assert g.run(0x2AD4F4, a, 0xFFFFFFFF) == a + 11136
        assert g.half(a + 11138) == 0x303
        g.run(0x2AD4F4, a, 3)
        assert g.half(a + 11138) == 0x505
        assert g.run(0x2864C4, a, 139) == 0
    print("T180 rank/boost matrix, 8+1+2 counter, all 6 gun sites, bow, GU139 and isolation passed")


def matrix(sdk):
    for opts in (dict(reverse=True), dict(missing=0x2AD4F4), dict(rejected=0x2AD4F4),
                 dict(missing=0x2864C4), dict(rejected=0x2864C4)):
        g = setup(start(sdk, **opts))
        select(g, NAME, BASE[2])
        for weapon, item in ((4, 101), (6, 166), (10, 218)):
            fire(g, 46, weapon=weapon, item=item, expected=bool(opts.get("reverse")))
            fire(g, 99, weapon=weapon, item=item)
            if not opts.get("reverse"):
                fire(g, 19, weapon=weapon, item=item, native=True)
    print("T180 reverse order, missing signature and declined hook passed")
    if "skills_ammo_fx" in g.symbols:
        peers(sdk)
    together(sdk)


def together(sdk):
    # The two skills count different events. A miss can save its round, and a
    # paid shot can add to Gap without disturbing the guaranteed ninth save.
    import gap
    g = start(sdk)
    shoot = gap.setup(g)
    pouch_fixture(g)
    gap.weapon(g, 6)
    gap.choose(g)
    select(g, NAME, BASE[2])
    tick(g)
    fire(g, 46, expected=True)
    assert shoot(accept=False) == (150, 160) and gap.gauge(g)[0] == 0
    for i in range(8):
        fire(g, 47)
        assert shoot() == (150, 160)
        assert gap.gauge(g)[0] == (i + 1) * 480
    fire(g, 99, expected=True)
    assert shoot() == (150, 160) and gap.gauge(g)[0] == 9 * 480
    gap.choose(g, False)
    fire(g, 89, expected=True)
    assert shoot() == (150, 150)
    gap.choose(g)
    tick(g)
    select(g, NAME, BASE[0])
    fire(g, 0)
    assert shoot() == (150, 160) and gap.gauge(g)[0] == 480
    print("T180/E523 together: misses, paid hits, guaranteed save and separate disable passed")


def peers(sdk):
    src = setup(start(sdk))
    dest = garou.setup(start(sdk, reverse=True))
    send = peer_fx.capture(src)
    deliver = peer_fx.observer(dest, preload=True)
    ptr = api_for(dest, b"adam::AmmoHudV1", b"AMH1")
    for control, rank in ((0, 1), (1, 2)):
        select(src, NAME, BASE[rank])
        write(src, src.enemy + 29728, "B", control)
        fire(src, 0, expected=True)
        tick(src, 4)
        packet = send(1)
        rows = deliver(packet, "ammo_save")
        assert [(i, joint) for i, joint, *_ in rows] == [(i, 2) for i in range(10)]
        assert dest.get(ptr) == 0
        deliver(packet)
        fire(src, 99)
        tick(src, 4)
        assert not send.pending
    menu.preference(dest, NAME, peer_fx.OPTION, "跟随默认", "关")
    fire(src, 0, expected=True)
    tick(src, 4)
    deliver(send(1))
    print("T180 both ranks, control changes, ten peer layers, deduplication and private HUD passed")


if __name__ == "__main__":
    sdk = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    verify(start(sdk))
    matrix(sdk)
