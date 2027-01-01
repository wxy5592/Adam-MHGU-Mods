"""T183 packaged ARM replay. Inject controlled totals at GU 177554, then test real settlement."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_skills import start
import garou
import gouhou
import kenshin
import lion_stats
import menu
import peer_fx
from lion import tick, write
from makunashi import WEAPONS
from verify_levels import select

sites = {0x176AD0, 0x177554, 0x17260C, 0xE3FF8, 0x2F0F04, 0x2F0C9C}
GAIN = (7, 4, 5, 4, 4, 3, 3, 4, 5, 4, 4, 3, 4, 6)
Z = ("关", "吸血强化+1", "吸血强化+2")


def setup(g):
    garou.setup(g)
    menu.set_lion(g, False)
    write(g, g.eq + 1236, "B", 0)
    assert lion_stats._refresh(g)[0] == 240
    a = g.actor
    h = g.alloc(184)
    projectile = g.alloc(5600)
    # Mock only the inner GU damage calculation. Save nonvolatile r6/r9,
    # pass contact/target, then return through the real 177554 observer.
    code = g.alloc(36)
    write(g, code, "8I", 0xe92d4248, 0xe1a06001, 0xe1a09002, 0xe59f0008,
          0xe51ff004, 0x177554, 0, 0)
    write(g, g.skill_resume, "II", 0xe51ff004, code)
    g.put(g.trampolines[0x177554], 0xe8bd8248)
    g.healed = []
    g.stub(0x2A451C, lambda actor, hp, route, _: g.healed.append((actor, hp, route)))
    g.put(0x2126554, g.alloc(16))
    g.stub(0xB91E68, lambda *_: g.roll)

    def hit(amount=100, roll=0, actor=a, kind=1, source=0, accepted=True, owner=1, vt=0x1760820):
        g.roll = roll
        g.put(code + 28, amount)
        g.put(projectile, vt)
        write(g, h + 12, "IB", projectile if source == 2 else actor, source)
        g.put(h + 48, 1 if source else 32)
        write(g, h + 56, "hB", 50, kind)
        write(g, h + 109, "BB", owner, 0)
        g.put(h + 112, actor)
        write(g, h + 176, "IB", g.enemy, int(accepted))
        n = len(g.healed)
        assert g.run(g.skill_contact, g.collision, h, g.enemy, 0, 0, 0, 0, 0) == amount
        new = g.healed[n:]
        if new:
            assert new == [(a, new[0][1], 0)]
            return new[0][1]
        return 0

    g.hit = hit
    return g


def verify(g):
    setup(g)
    assert not g.hit()
    boost = 1
    for rank in (1, 2):
        select(g, "吸血", f"吸血+{rank}")
        for z in (0, 1, 2):
            menu.preference(g, "吸血", "吸血强化", Z[boost], Z[z])
            boost = z
            chance = min(100, 40 + 20 * (rank + z))
            assert g.hit(100, chance - 1) == (3 if chance == 60 else 5)
            if chance < 100:
                assert not g.hit(100, chance)
            assert g.hit(1) == 1
            assert g.hit(30000) == (20 if chance == 60 else 30)
    for kwargs in (dict(actor=g.remote), dict(source=2, actor=g.remote), dict(accepted=False),
                   dict(amount=0), dict(kind=66), dict(kind=29), dict(owner=2), dict(source=1)):
        assert not g.hit(**kwargs), kwargs
    for vt, update in ((0x175ee8c, 0x45fb3c), (0x175eff0, 0x4608d8), (0x175fb08, 0x467460)):
        assert g.get(vt+36) == update
        assert not g.hit(source=2, vt=vt)
    select(g, "吸血", "关")
    assert not g.hit() and lion_stats._refresh(g)[0] == 240
    select(g, "吸血", "吸血+2")
    for weapon, row in WEAPONS.items():
        write(g, g.eq+1236, "B", weapon)
        tick(g)
        base = g.half(g.eq+830)
        assert g.hit(source=2 if row in (1, 5, 10) else 0) == 5
        tick(g)
        assert g.half(g.eq+830) == 240 + GAIN[row], (weapon, base, g.half(g.eq+830))
    write(g, g.eq+1236, "B", 0)
    for _ in range(14):
        assert g.hit() == 5
    assert lion_stats._refresh(g)[0] == 320
    hp = g.actor+5078
    write(g, hp, "h", 99)
    tick(g)
    assert lion_stats._refresh(g)[0] == 320
    g.stub(g.trampolines[0x2F0F04], lambda a, d, *_: write(g, hp, "h", 99-d))
    for d in (0, 10):
        g.run(0x2F0F04, g.actor, d, g.alloc(8))
        assert lion_stats._refresh(g)[0] == (240 if d else 320)
    print("T183 six combinations, minimum, cap, 17 weapon mappings, full HP, owner and actual loss passed")


def native(sdk):
    g = setup(start(sdk))
    g.cpu.hook_del(g.traps.pop(0x2A451C))
    gouhou.setup(g)
    g.cpu.hook_del(g.traps.pop(0xDF814))
    select(g, "吸血", "吸血+1")
    menu.preference(g, "吸血", "吸血强化", Z[1], Z[2])
    menu.preference(g, "吸血", peer_fx.OPTION, "跟随默认", "关")
    saved = dict(g.files)
    cold = g.reboot(saved)
    menu.preference(cold, "吸血", "技能等级", "吸血+1")
    menu.preference(cold, "吸血", "吸血强化", Z[2])
    menu.preference(cold, "吸血", peer_fx.OPTION, "关")
    for slot in (1, 2):
        menu.preference(cold, "吸血", "技能等级", "关", slot=slot)
        menu.preference(cold, "吸血", "吸血强化", Z[1], slot=slot)
    assert cold.files == saved
    a = g.actor
    # The first hit heals immediately. No second contact before the panel refresh.
    write(g, a+5078, "hhh", 67, 100, 69)
    for amount, expected in ((119, 72), (999, 100), (999, 100)):
        g.hit(amount, 99)
        assert g.half(a+5078) == g.half(a+5082) == expected, (amount, g.half(a+5078))
        # GU 16B15C calls 17260C even with an empty contact list.
        assert g.get(g.collision+2056*4) == 0
        g.run(0x16B15C, g.collision)
        if amount == 119:
            assert g.half(g.eq+830) == 247
            for _ in range(10):
                g.run(0x16B15C, g.collision)
            assert g.half(g.eq+830) == 247
    assert g.half(g.eq+830) == 261
    gouhou.hit(g, 1, 10)
    assert g.half(g.eq+830) == 240
    g.hit(50)
    tick(g)
    assert g.half(g.eq+830) == 247
    # Re-enter the native HP hook with the GU guard callers and a non-guard caller.
    bridge = g.alloc(16)
    for caller in (0x2F4BEC, 0x2F4D4C):
        write(g, bridge, "4I", 0xe59fe000, 0xe59ff000, caller, 0x2F0C9C)
        before = g.half(a+5078)
        g.run(bridge, a, 0xffffffff, g.alloc(4), 0, until=caller)
        assert g.half(a+5078) == before-1
        assert g.half(g.eq+830) == 240
        g.hit(50)
        tick(g)
        assert g.half(g.eq+830) == 247
    g.run(0x2F0C9C, a, 0xffffffff, g.alloc(4), 4)
    assert lion_stats._refresh(g)[0] == 247
    g.put(g.quest+164, g.alloc(4096))
    tick(g)
    assert g.half(g.eq+830) == 240
    empty = start(sdk, missing=0x177554)
    unexpected = []

    def enable(vm, h, zone):
        select(vm, "吸血", "吸血+2")
        vm.stub(0x2A451C, lambda *_: unexpected.append(True))

    kenshin.settlement(empty, before=enable)
    assert not unexpected
    print("T183 GU 2A451C heal and overflow, 2EE508 debit, quest reset, missing damage hook and FSK1 passed")


def matrix(sdk):
    native(sdk)
    g = start(sdk)
    heals = []

    def prepare(g, h, zone):
        select(g, "吸血", "吸血+2")
        g.stub(0x2A451C, lambda a, n, *_: heals.append(n))
    kenshin.settlement(g, before=prepare)
    assert heals == [1, 1], heals
    src = setup(start(sdk))
    dest = garou.setup(start(sdk, reverse=True))
    select(src, "吸血", "吸血+2")
    take = peer_fx.capture(src)
    deliver = peer_fx.observer(dest, preload=True)
    for i in range(13):
        write(src, src.enemy + 29728, "B", i % 2)
        assert src.hit() == 5
        tick(src, 4)
        rows = deliver(take(1), "vampire")
        first = 6 if i >= 11 else 0
        assert [(r[0], r[1]) for r in rows] == [(k, 2) for k in range(first, first+6)], rows
    menu.preference(dest, "吸血", peer_fx.OPTION, "跟随默认", "关")
    src.hit()
    tick(src, 4)
    deliver(take(1))
    print("T183 native sword follow-up, 3010:12/31, joint 2 and receiver preference passed")


if __name__ == "__main__":
    sdk = Path(sys.argv[1])
    verify(start(sdk))
    matrix(sdk)
