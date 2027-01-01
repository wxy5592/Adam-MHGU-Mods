"""GU 1.4 E514. Run the release ARM plugins and native contacts with memory saves."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_skills import start
from verify_style import api_for
from verify_levels import select
from lion import tick, write
import evasion
import lion_stats
import menu
import moushin
import peer_fx


def setup(sdk, reverse=False):
    g = evasion.prepare(start(sdk, reverse=reverse))
    write(g, g.eq + 1236, "B", 0)
    write(g, g.actor + 9478, "H2xH", 2, 1)
    write(g, g.actor + 5088, "f", 600.)
    g.put(g.actor + 9488, 0)
    tick(g)
    return g


def attack(g):
    return g.half(g.eq + 830)


def guard(g, just=False, actor=None):
    g.run(g.symbols["skills_guarded"], actor or g.actor, 0, int(just))


def verify(g):
    a = g.actor
    guard(g)
    assert attack(g) == 240
    select(g, "雌伏", "开")
    menu.preference(g, "雌伏", "雌伏强化", "雌伏强化")
    guard(g, actor=g.remote)
    write(g, a + 12826, "H", 65535)
    guard(g)
    assert attack(g) == 240
    write(g, a + 12826, "H", 17)
    menu.preference(g, "雌伏", "雌伏强化", "雌伏强化", "关")
    for i, bonus in enumerate((30, 60, 90, 120, 150, 165, 180, 195, 210, 225, 225)):
        guard(g, just=True)
        assert attack(g) == 240 + bonus, (i, attack(g))
        tick(g, 59)
        guard(g)
        assert attack(g) == 240 + bonus
        tick(g, 1)
    assert g.get(a + 10100) == 150
    write(g, a + 4180, "B", 8)
    write(g, a + 10057, "B", 0)
    tick(g, 120)
    assert attack(g) == 465
    menu.preference(g, "雌伏", "雌伏强化", "关", "雌伏强化")
    assert attack(g) == 240
    # 3 Frontier ticks = 6 GU frames. Held guard never re-arms.
    g.put(a + 9488, 16)
    tick(g, 5)
    tick(g, 1)
    guard(g)
    assert attack(g) == 390, attack(g)
    tick(g, 60)
    guard(g)
    assert attack(g) == 415
    tick(g, 60)
    guard(g, just=True)
    assert attack(g) == 465 and g.get(a + 10100) == 150
    tick(g, 60)
    guard(g)
    assert g.get(a + 10100) == 155
    tick(g, 60)
    guard(g, just=True)
    assert g.get(a + 10100) == 170
    # 2B99D4 maps grounded flinches to 2BA480/2BA6AC. The six airborne
    # reactions use 2BA82C/2BB164. Only monster hits may reset E514.
    g.stub(g.trampolines[0x2F0F04], lambda *_: 9)
    g.put(a + 9488, 0)
    def damage(src, move, raw):
        write(g, a + 12826, "H", src)
        assert g.run(0x2F0F04, a, 5, 0) == 9
        write(g, a + 9478, "H2xH", 64, move)
        tick(g)
        assert attack(g) == raw, (src, move, attack(g))
    for move in (0, 1, 2, 3, 16, 17, 18):
        damage(17, move, 465)
    for move in (4, 5, 6, 7, 25, 36):
        damage(65535, move, attack(g))
        assert attack(g) > 240
        damage(17, move, 240)
        if move != 36:
            write(g, a + 9478, "H2xH", 2, 1)
            guard(g, just=True)
            assert attack(g) == 390
    write(g, a + 9478, "H2xH", 32, 0)
    write(g, a + 5088, "f", 149.)
    tick(g)
    guard(g)
    assert attack(g) == 290
    select(g, "雌伏", "关")
    assert attack(g) == 240
    cold = g.reboot(g.files)
    menu.preference(cold, "雌伏", "技能开关", "关")
    menu.preference(cold, "雌伏", "雌伏强化", "雌伏强化")
    menu.preference(cold, "雌伏", "技能开关", "关", slot=1)
    print("E514 default, Z023, 59/60 frames, guard age, stamina, launch and removal passed")


def weapons(g):
    a = g.actor
    registry = api_for(g, b"mhgu::WeaponRegistryV9", b"WPN9")
    custom = 0
    g.stub(g.get(registry + 4), lambda *_: custom)
    select(g, "雌伏", "开")
    for raw, half, cap, normal, timed in (
            (0, 150, 225, 5, 15), (1, 210, 300, 4, 12), (3, 210, 300, 2, 10),
            (7, 90, 150, 5, 11), (8, 150, 225, 4, 10), (9, 210, 300, 5, 20),
            (14, 150, 225, 5, 15), (16, 150, 225, 4, 10),
            (17, 210, 300, 5, 13), (18, 150, 225, 4, 10),
            *((w, 0, 0, 0, 0) for w in (2, 4, 6, 10, 12, 13))):
        custom = 0x10000 + raw if raw >= 16 else 0
        write(g, g.eq + 1236, "B", 0 if custom else raw)
        g.put(a + 10100, 150)
        tick(g)
        base = lion_stats._refresh(g)[0]
        for just, bonus, restored in ((True, half, 0), (True, cap, 0),
                                      (False, cap, normal), (True, cap, normal + timed)):
            guard(g, just=just)
            tick(g, 60)
            assert attack(g) == base + bonus, (raw, base, bonus, attack(g))
            assert g.get(a + 10100) == 150 + restored, (raw, restored, g.get(a + 10100))
    print("E514 native, CB, Tonfa, Magnet Spike, Accel Axe and guard exclusions passed")


def dual(g):
    a = g.actor
    write(g, g.eq + 1236, "B", 11)
    write(g, a + 9478, "H2xH", 16, 82)
    select(g, "雌伏", "开")
    base = lion_stats._refresh(g)[0]
    guard(g)
    moushin.gp(g, actor=g.remote)
    moushin.gp(g, result=0)
    assert attack(g) == base
    tick(g)
    moushin.gp(g)
    assert attack(g) == base + 90, attack(g)
    # The opening is sampled at the start of each collision pass.
    tick(g, 58)
    tick(g, 2)
    moushin.gp(g)
    assert attack(g) == base + 110, attack(g)
    for _ in range(3):
        tick(g, 60)
        moushin.gp(g)
    assert attack(g) == base + 150 and g.get(a + 10100) == 155
    write(g, a + 9482, "H", 81)
    tick(g, 60)
    moushin.gp(g)
    assert g.get(a + 10100) == 155
    tick(g)
    write(g, a + 9482, "H", 82)
    tick(g)
    moushin.gp(g)
    assert g.get(a + 10100) == 166
    menu.preference(g, "雌伏", "雌伏强化", "雌伏强化", "关")
    for i in range(1, 11):
        tick(g, 60)
        moushin.gp(g)
        assert attack(g) == base + 10 * (i + min(i, 5))
    write(g, a + 5078, "h", 0)
    tick(g)
    write(g, a + 5078, "h", 100)
    assert lion_stats._refresh(g)[0] == base
    scene = moushin.quest_scene(g)
    moushin.gp(g)
    assert attack(g) == base + 20
    moushin.reenter(g, scene)
    assert lion_stats._refresh(g)[0] == base
    print("Valor DB GP: timing, cap, both sharpness rates, sheathe, faint and quest reset passed")


def ignition(g):
    # Use the controller's ABI as the boundary. Simulate the full locked bar
    # and the controller's final 100-point debit before releasing GLI1.
    a = g.actor
    dti, name, api, query = (g.alloc(n) for n in (40, 36, 4, 4))
    g.cpu.mem_write(name, b"adam::GunlanceIgnitionV1\0")
    g.cpu.mem_write(dti + 32, b"GLI1")
    g.put(dti + 36, api)
    g.put(api, query)
    locked = True
    g.stub(query, lambda actor, *_: int(locked and actor == a))
    g.run(0x7AEDCC, dti, name, 0, 0, 0, 0, 0)
    write(g, g.eq + 1236, "B", 9)
    select(g, "雌伏", "开")
    g.put(a + 10100, 250)
    for just in (True, True, False, True):
        tick(g, 60)
        guard(g, just=just)
    tick(g, 60)
    locked = False
    g.put(a + 10100, 150)
    tick(g)
    tick(g)
    assert g.get(a + 10100) == 175, g.get(a + 10100)
    locked = True
    guard(g, just=True)
    write(g, g.eq + 1236, "B", 0)
    tick(g)
    locked = False
    tick(g)
    assert g.get(a + 10100) == 175
    print("GLI1 simulated lock: 5+20 delayed recovery once, discarded on weapon change")


def controller(sdk):
    """Exercise both release NROs on one hunter, without requiring a full quest map."""
    import struct
    from unicorn import UC_HOOK_CODE, arm_const as arm
    from verify_skills import ROOT, symbols

    g = setup(sdk)
    a = g.actor
    folder = ROOT.parent / "gunlance-extreme"
    base = 0x9A00000
    g.load(folder / "gunlance_extreme.nro", base)
    elf = folder / "target/armv7a-none-eabi/release/libgunlance_extreme.so"
    table = dict(symbols(elf, base))

    def address(part):
        pc, = [value for name, value in table.items() if part in name]
        return pc

    def frames(value):
        return struct.unpack("<I", struct.pack("<f", value))[0]

    write(g, g.eq + 1236, "B", 9)
    select(g, "雌伏", "开")
    g.put(a + 10100, 250)
    g.put(a + 10104, 350)
    # Publish the controller's own LOCK with its real GLI1 registration code.
    assert g.run(address("gunlance16publish_ignition"), address("heat7install4LOCK"))
    lock = g.get(api_for(g, b"adam::GunlanceIgnitionV1", b"GLI1"))
    assert lock == address("4heat16sharpness_locked")
    assert not g.run(lock, a)

    # Observe Battle::ignite's self pointer so the timer can run directly on
    # the same controller state without assuming Rust's field layout.
    owners = []
    ignite = address("6Battle6ignite")
    g.cpu.hook_add(UC_HOOK_CODE, lambda cpu, *_: owners.append(cpu.reg_read(arm.UC_ARM_REG_R0)),
                   begin=ignite, end=ignite)
    g.run(address("6battle13dragon_breath"), a, frames(1800))
    battle, = owners
    advance = address("6Battle13tick_ignition")
    assert g.run(lock, a) and not g.run(lock, g.remote)
    assert g.get(a + 10100) == 350
    # First reach six stacks, then defer a regular and a precise recovery.
    for just in (True, True, False, True):
        g.run(advance, battle, frames(60))
        tick(g, 60)
        guard(g, just=just)
        assert g.run(lock, a) and g.get(a + 10100) == 350
    g.run(advance, battle, frames(1800 + 7200 - 4 * 60 - 1))
    tick(g)
    assert g.run(lock, a) and g.get(a + 10100) == 350
    g.run(advance, battle, frames(1))
    assert not g.run(lock, a) and g.get(a + 10100) == 150
    for _ in range(2):
        tick(g)
        assert g.get(a + 10100) == 175
    print("E514 + GLI1 real controller: Dragon Breath, 250 -> 350 -> 150 -> 175 once passed")


def preload(sdk):
    from verify_skill_preload import scene, update
    g = scene(sdk)
    g.put(g.get(0x1885B58) + 32, 0)
    write(g, g.actor + 12826, "H", 17)
    write(g, g.eq + 1236, "B", 0)
    update(g)
    assert not g.requests
    select(g, "雌伏", "开")
    update(g)
    assert sorted(g.requests) == ["hiden", "shifuku"]
    guard(g, just=True)
    tick(g)
    assert attack(g) == 390 and not g.units and len(g.requests) == 2
    print("E514 both async banks preloaded, first guard works with pending resources")


def stacked_guard(sdk, step):
    """Match the first and repeated Switch Axe guard requests in the Vita trace."""
    g = start(sdk, reverse=step == 2)
    units, sounds, m, s = moushin.local_banks(g, with_guard=True)
    write(g, g.eq + 1236, "B", 8)
    select(g, "雌伏", "开")

    def check(expected):
        rows = [(g.get(u + 52), g.get(u + 68)) for u in units]
        assert rows == expected, (step, rows, expected)
        units.clear()

    # Reach both caps via real guard callbacks. The 20th guard coincides
    # with both auras and the E516 stage-3 transition (Vita tick 570).
    for i in range(20):
        guard(g)
        check([(s, k) for k in (range(7) if i < 5 else range(7, 40))])
        if step == 1:
            tick(g, 1)
            check([])
        tick(g, step)
        if i == 0:
            first = range(9)
        elif i < 9:
            first = range(6, 9)
        elif i == 9:
            first = range(9, 21)
        elif i == 19:
            first = range(21, 35)
        else:
            first = range(17, 21) if (i - 9) % 2 == 0 else ()
        check([(s, 82), (s, 83)] + [(m, k) for k in first])
        if i == 19:
            break
        for elapsed, delta in ((20, 20), (40, 20), (58, 18)):
            tick(g, delta)
            middle = i >= 9 and delta == 20 and (60 * (i - 9) + elapsed) % 40 == 0
            check([(m, k) for k in range(17, 21)] if middle else [])
    assert sounds == [4185] * 3
    print(f"E514+516: {60 // step} Hz Switch Axe, 20 guards, both auras and three rises passed")


def visuals(sdk):
    src, dest = setup(sdk), setup(sdk, reverse=True)
    take, deliver = peer_fx.capture(src), peer_fx.observer(dest, preload=True)
    select(src, "雌伏", "开")
    # Reaching cap does not sharpen yet. Later guards send two separate
    # cues, a root pulse and the glint from the shared Hiden bank.
    for i, (just, low, high) in enumerate(((False, 0, 7), (True, 40, 48),
                                          (True, 48, 82), (False, 7, 40))):
        guard(src, just=just)
        for _ in range(3):
            tick(src, 4)
        pulses, glints, aura = [], [], []
        for packet in take.pending:
            kind = packet[12] & 3
            assert kind in (0, 1, 2)
            bank = ("shifuku" if i == 0 else None, "shifuku", "hiden")[kind]
            (aura, pulses, glints)[kind].extend(r[0] for r in deliver(packet, bank))
        take.pending.clear()
        assert aura == ([82, 83] if i == 0 else []), aura
        assert pulses == list(range(low, high)), pulses
        assert glints == (list(range(6)) if i == 3 else []), glints
        deliver.units.clear()
        tick(dest, 60)
        assert [dest.get(u + 68) for u in deliver.units] == [82, 83]
        tick(src, 48)
    menu.preference(dest, "雌伏", peer_fx.OPTION, "跟随默认", "关")
    deliver.units.clear()
    guard(src, just=True)
    for _ in range(3):
        tick(src, 4)
    assert {packet[12] & 3 for packet in take.pending} >= {1, 2}
    for packet in take.pending:
        deliver(packet)
    tick(dest, 60)
    assert not deliver.units
    print("E514 F51D all 84 layers, shared glint, deduplication and receiver switch passed")


def matrix(sdk):
    first = setup(sdk)
    verify(first)
    if not sdk:
        return
    weapons(setup(sdk))
    dual(setup(sdk, reverse=True))
    ignition(setup(sdk))
    if "lion_emit" in first.symbols:
        preload(sdk)
        visuals(sdk)
        for step in (1, 2):
            stacked_guard(sdk, step)
    for failure in ("missing", "rejected"):
        partial = start(sdk, **{failure: 0x2F0F04})
        assert any("E514 disabled" in msg for _, msg in partial.logs)
    print("E514 missing and rejected damage source passed")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("--controller", action="store_true", help="Run only the GLI1 two-plugin replay")
    args = parser.parse_args()
    if args.controller:
        controller(args.sdk)
    else:
        matrix(args.sdk)
