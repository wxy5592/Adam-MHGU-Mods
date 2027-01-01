"""Jewels 87–89. Replay the release plugins, GU guard, sound queue and counter targets."""
import sys
import struct
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import verify_skills as skills
import hit
import reflect_fx
import lion
import menu
from verify_style import api_for
from gu_replay import STACK
from unicorn import arm_const as arm

PAIR = skills.ROOT.parent / "paired-weapons"
AUDIO = reflect_fx.COMBAT_NX / "sound/se/pl/frontier_setsuna"
WEAPONS = {0, 1, 3, 7, 8, 9, 11, 14, 16, 17, 18}


def guard_only(sdk, reverse, dormant=False):
    """No skill registration, no FSK1. Delay the first update until all init calls."""
    sys.path.append(str(PAIR / "tests"))
    import components
    from verify_style import MANAGER
    g = skills.boot(skills.ELF, None, order=())
    g.grid_hooks |= skills.SITES | {0x16C0C8, 0x16C0C0, 0x17885C, 0x178864, 0x178038, 0x1748B0, 0x29B8D4, 0x27A864}
    g.grid_hooks |= {0x170968, 0x9D6F8}
    g.inline_hooks |= g.grid_hooks
    g.put(0x188C76C, MANAGER)
    g.symbols = dict(skills.symbols())
    skills.adam.load(g)
    order = [(sdk, 0x9000000), (skills.PLUGIN, skills.BASE)]
    if not dormant:
        order.append((PAIR / "paired_weapons.nro", 0x9400000))
    if not reverse and not dormant:
        components.load(g, ["weapon-sigils"])
    for path, base in reversed(order) if reverse else order:
        ex = g.load(path, base, {"mhgu_sdk_runtime_wait_for_host": lambda *_: 0})
        for fn in ("forge_onLoad", "forge_onInit"):
            g.run(ex[fn], MANAGER)
        if path == skills.PLUGIN:
            g.skill_exports = ex
    if reverse and not dormant:
        components.load(g, ["weapon-sigils"])
    assert not (g.hooks.keys() & (skills.SITES - {skills.TRAVEL}))
    for _ in range(2):
        g.run(g.skill_exports["forge_onUpdate"], MANAGER)
    expected = set() if dormant else {0x2EE5B8, 0x2EE9C4, 0x2F0888, 0x17260C, 0x17C11C, 0x176AD0, 0x203C44, 0x203C68}
    if not dormant and 0x176AD0 in skills.hit_services(g):
        expected.remove(0x176AD0)
        assert 0x170A98 in g.hooks
    assert g.hooks.keys() & (skills.SITES - {skills.TRAVEL}) == expected, (g.hooks.keys() & skills.SITES, g.logs)
    if dormant:
        return
    skills.select_character(g, 0)
    g.actor, g.eq, g.remote = skills.hunters(g)
    with skills.adam.window(g,0) as (press, _, panel, text):
        press(menu.A)
        press()
        assert g.half(panel+96)==1 and text[3,1]=="武器风味强化"
    return g


def verify(sdk, reverse, missing=None, only=False):
    g = guard_only(sdk, reverse) if only else skills.start(sdk, paired=PAIR / "paired_weapons.nro", reverse=reverse, missing=missing)
    actor = g.actor
    query = g.get(api_for(g, b"frontier::WeaponFlavorV1", b"WFL1"))
    change = dict(skills.symbols(PAIR / "target/armv7a-none-eabi/release/libpaired_weapons.so",
                                 0x9400000))["flavor_set"]
    assert {i for i in range(19) if g.run(query, 736 + i)} == WEAPONS

    def scene(manager, check):
        def write(addr, fmt, *x):
            g.cpu.mem_write(addr, struct.pack("<" + fmt, *x))
        g.collision, g.clock = manager, g.get(0x2126764)
        q = g.alloc(200)
        g.put(0x188AD90, q)
        g.put(q + 164, g.alloc(4096))
        write(actor + 4, "B", 1)
        write(actor + 9478, "H2xH", 32, 0)
        g.stub(g.trampolines[0x17260C], lambda m, *_: m)
        # GU 2F0670 must be allowed to take its non-Just-Guard, non-InPlace
        # branch. A real +1424 would request recoil and debit guard stamina.
        recoil = []
        vt = g.get(actor)
        for off, callback in [(1420, lambda *_: 0), (1424, lambda *_: recoil.append(1)),
                              (1428, lambda *_: 0), (2164, lambda *_: 7)]:
            fn = g.alloc(4)
            g.put(vt + off, fn)
            g.stub(fn, callback)
        g.stub(0x2864C4, lambda *_: 1)
        g.stub(0x2EE144, lambda *_: 1)
        g.stub(0x2EDD2C, lambda *_: 0)
        write(actor + 12820, "HBBHHh", 0, 1, 0, 0, 1, 25)
        def block(timed, expected, part=4, sharpness=120):
            recoil.clear()
            write(actor + 9512, "f", 26.)
            assert g.run(0x2EE508, actor) == 1
            assert g.cpu.reg_read(arm.UC_ARM_REG_SP) == STACK
            assert len(recoil) == int(not timed), (recoil, timed)
            assert g.get(actor + 9512) == (0 if timed else 0x41D00000)
            check(expected, part=part, sharpness=sharpness)
        def release():
            g.put(actor + 9488, 0)
            write(actor + 9478, "H2xH", 16, 0)
            for _ in range(5):
                lion.tick(g)
        def arm_guard():
            release()
            g.put(actor + 9488, 16)
            write(actor + 9478, "H2xH", 32, 0)
            lion.tick(g)

        if missing:
            lion.tick(g)
            block(False, [])
            menu.set_enabled(g, True)
            block(False, [102], 3)
            return
        # One strike at the nearer part for 150/200. The 260/300 sphere
        # selects a different body. 250 * 1.2 * 0.5 * MV/100.
        units = []
        loads = []
        sound = g.alloc(176)
        pel = reflect_fx.particle_list(g)
        def load(_, kind, path, mode):
            name = g.string(path)
            loads.append(name)
            assert mode == 2, (name, mode)
            if kind == 0x2125BEC:
                assert name == r"sound\se\pl\frontier_setsuna\guard"
                return sound
            if name in (r"effect\frontier_lion\particles", r"effect\frontier_hiden\particles"):
                assert not only and kind == 0x1889FDC
                return g.alloc(176)
            assert name == reflect_fx.PATH
            return pel
        _, particles = reflect_fx.scene_queue(g, units, load)
        g.put(0x188A0D4, particles)
        g.put(0x2126F48, g.alloc(16))
        engine = g.alloc(236 + 64 * 36)
        g.put(0x1896F5C, engine)
        lion.tick(g)
        assert loads == [r"sound\se\pl\frontier_setsuna\guard", reflect_fx.PATH]
        assert not units and not g.get(engine + 236)
        g.put(pel + 80, 1)
        g.put(sound + 80, 1)
        # Supply parsed SRQR rows. Run GU's real B68280 search and
        # 4EEAA4 area filter / queue instead of accepting any sound call.
        table = (AUDIO / "guard.srqr").read_bytes()
        count, = struct.unpack_from("<I", table, 8)
        rows = g.alloc(132 * count)
        g.cpu.mem_write(rows, table[52:52 + 132 * count])
        g.put(sound + 104, count)
        g.put(sound + 108, rows)
        g.put(sound + 164, 0)
        owner_pos = struct.unpack("<3f", g.cpu.mem_read(actor + 64, 12))
        success = (4213, owner_pos)
        counter_sound = (4343, reflect_fx.ORIGIN)
        def queued():
            result = []
            for index in range(64):
                slot = engine + 236 + index * 36
                if not g.get(slot):
                    break
                assert g.get(slot) == 0x01070001
                assert g.get(slot + 20) == g.get(slot + 28) == actor
                assert g.get(slot + 32) == sound
                result.append((g.get(slot + 16), struct.unpack("<3f", g.cpu.mem_read(slot + 4, 12))))
                g.put(slot, 0)
            return result
        for i in range(4):
            if i:
                lion.tick(g)
            units.clear()
            block(True, [108])
            assert [g.get(u + 68) for u in units] == [*range(34, 54), 30, 31]
            assert queued() == [success, counter_sound]
        assert len(loads) == 2
        lion.tick(g)
        block(False, [])
        for _ in range(6):
            lion.tick(g)
        block(False, [])
        assert queued() == []
        if only:
            for bit,duration in ((344+3,3),(363+3,4)):
                assert g.run(change,bit,1)
                arm_guard()
                for frame in range(duration):
                    if frame: lion.tick(g)
                    block(True,[])
                    assert queued() == [success]
                lion.tick(g)
                block(False,[])
                assert queued() == []
                assert g.run(change,bit,0)
            assert not any("forntier-skills-" in p for p in g.files)
            return
        menu.set_enabled(g, True)
        block(False, [102], 3)
        assert queued() == []
        arm_guard()
        units.clear()
        block(True, [138], 3)
        assert [g.get(u + 68) for u in units] == [*range(30), 30, 31]
        assert queued() == [success, counter_sound]
        g.put(0x188A0D4, 0)
        menu.set_enabled(g, False)
        # Pending bank must not prevent damage or replay late.
        g.put(sound + 80, 0)
        arm_guard()
        block(True, [108])
        assert queued() == []
        g.put(sound + 80, 1)
        lion.tick(g)
        assert queued() == []
        assert g.run(change, 739, 0)
        assert not g.run(query, 739) and g.run(query, 753)
        block(False, [])
        arm_guard()
        block(False, [])
        assert queued() == []
        assert g.run(change, 739, 1)
        # The fixture has a fixed blue bar and no native sharpness table.
        g.stub(0x29CDFC, lambda *_: 4)
        # E313 at a higher rank than the configured jewel still uses the
        # one shared guard window. Never synthesize a second counter.
        hiden = g.get(api_for(g, b"adam::HidenV1", b"HID1") + 4)
        assert g.run(hiden, 0, 4)
        write(g.eq + 1236, "B", 0)
        for enabled, small, counter in ((0, 0, False), (1, 1, False), (1, 0, True)):
            assert g.run(change, 736, enabled)
            assert g.run(change, 344, small)
            arm_guard()
            assert loads[2:] == [r"effect\frontier_hiden\particles"], loads
            for frame in range(4):
                if frame:
                    lion.tick(g)
                # Each confirmed timed Sword King block grants ten, even with
                # the stronger jewel. Keep the same starting bar for each hit.
                block(True, [108] if counter else [], sharpness=130)
                assert [req for req, _ in queued()] == ([4213, 4343] if counter else [4213])
                g.put(actor + 10100, 120)
        write(g.eq + 1236, "B", 3)
        assert g.run(hiden, 0, 0)
        print("Sword King / small / medium / large priority and one counter passed")
        from verify_levels import select
        menu.preference(g,"反射","反射强化","反射强化+1","关")
        for rank in (1,2,3):
            select(g,"反射",f"反射+{rank}")
            arm_guard()
            block(True,[108])
            assert [req for req, _ in queued()] == [4213, 4343]
            for _ in range(4): lion.tick(g)
            block(False,[18*(rank+1)])
        select(g,"反射","反射+1")
        for old,new,damage in [("关","反射强化+1",54),("反射强化+1","反射强化+2",72),("反射强化+2","反射强化+3",102)]:
            menu.preference(g,"反射","反射强化",old,new)
            block(False,[damage],3 if damage==102 else 4)
        select(g,"反射","关")
        menu.preference(g,"反射","反射强化","反射强化+3","反射强化+1")
        for bit,duration in ((344+3,3),(363+3,4)):
            assert g.run(change,bit,1)
            arm_guard()
            for frame in range(duration):
                if frame: lion.tick(g)
                block(True,[])
                assert queued() == [success]
            lion.tick(g)
            block(False,[])
            assert queued() == []
            assert g.run(change,bit,0)
        g.put(0x1896F5C, 0)
        print("Jewel 87/88 and reflect base + Z020 transitions passed")
        write(actor + 5088, "f", 149.)
        arm_guard()
        write(actor + 5088, "f", 900.)
        lion.tick(g)
        block(False, [])
        write(actor + 5088, "f", 150.)
        arm_guard()
        block(True, [108])
        write(actor + 12826, "H", 65535)
        block(False, [])
        write(actor + 12826, "H", 1)
        assert g.run(0x2EE508, actor) == 1
        assert g.run(change, 739, 0)
        check([])
        assert g.run(change, 739, 1)
        arm_guard()
        write(actor + 12820, "H", 0x100)
        g.run(0x2EE508, actor, until=0x2EEA2C)
        check([])
        write(actor + 12820, "H", 0)
        write(actor + 5088, "f", 900.)
        g.put(0x1896F5C, engine)
        # For custom policies supply only the SDK's confirmed-success event.
        api = api_for(g, b"mhgu::WeaponRegistryV9", b"WPN9")
        custom = 0
        g.stub(g.get(api + 4), lambda *_: custom)
        for weapon, slot, yes in (
            (0, 0, True), (1, 0, True), (3, 0, True), (9, 0, True),
            (7, 0x804E, True), (7, 0, False), (8, 0x8059, True), (8, 0x805B, True),
            (8, 0, False), (11, 82, True), (11, 81, False), (14, 0, True),
            (16, 0x800E, True), (16, 0x8070, True), (17, 0, True),
            (18, 0x800C, True), (18, 0x8012, False), (2, 0, False), (4, 0, False),
        ):
            custom = 0x10000 + weapon if weapon >= 16 else 0
            write(g.eq + 1236, "B", 0 if custom else weapon)
            release()
            write(actor + 9478, "H2xH", 16 if slot else 32, slot)
            g.put(actor + 9488, 0 if slot else 16)
            lion.tick(g)
            g.run(g.symbols["skills_guarded"], actor, int(weapon == 11), 0)
            check([108] if yes else [], part=4)
            assert queued() == ([success, counter_sound] if yes else []), (weapon, slot)
            g.run(g.symbols["skills_guarded"], actor, 2, 0)
            check([])
            assert queued() == []
        custom = 0
        # Exercise GU's command 71 and the real Valor dual blades virtual.
        write(g.eq + 1236, "B", 11)
        write(g.eq + 1241, "B", 5)
        release()
        write(actor + 9478, "H2xH", 16, 82)
        write(actor + 12820, "HBBHHh", 0x40, 1, 0, 0, 1, 25)
        g.put(vt + 1784, g.get(0x174F2B4 + 1784))
        g.cpu.hook_del(g.traps.pop(0x2EDD2C))
        g.stub(0x2EDD2C, lambda *_: 1)
        lion.tick(g)
        assert g.run(0x2EE508, actor) == 0
        check([108], part=4)
        assert queued() == [success, counter_sound]
        g.put(0x1896F5C, 0)
        write(g.eq + 1241, "B", 0)
        write(actor + 12820, "H", 0)
        write(g.eq + 1236, "B", 3)
        menu.set_lion(g)
        spy = lion.watch_gauge(g)
        arm_guard()
        for _ in range(3):
            lion.tick(g)
        block(True, [108])
        assert lion.state(g)[1] == 16000
        assert loads[2:] == [r"effect\frontier_hiden\particles", r"effect\frontier_lion\particles"]
        g.cpu.hook_del(spy)
    hit.verify(g, guard_scene=scene)
    print("Setsuna native/SDK, per-weapon gates, costs, timing, 72/92/68 and E529", reverse, missing)


def parry(sdk, stock=None):
    from verify_style import SAVE, MANAGER, select_character
    sys.path.insert(0, str(PAIR / "tests"))
    import stock_replay
    g = skills.start(sdk, paired=PAIR / "paired_weapons.nro")
    g.files[SAVE] = skills.selected_styles(g, {7: 12})
    select_character(g, 0)
    if stock is None:
        stock = sdk.resolve().parents[4] / "1-frontier-weapons/romfs/nativeNX/plugins"
    path = stock / "long_sword_extreme.nro"
    ex = g.load(path, 0x9600000)
    for name in ("forge_onLoad", "forge_onInit"):
        g.run(ex[name], MANAGER)
    # The source-integrated controller calls WFL1 itself. Older stock
    # controllers still need the checked bridge at their exact build ID.
    if b"frontier::WeaponFlavorV1" not in path.read_bytes():
        stock_replay.activate(g, {12: 0x9600000})
    actor = g.actor
    menu.set_gouhou(g)
    g.put(g.eq + 1236, 7)
    g.put(actor, 0x174CF64)
    g.put(actor + 5068, 1)
    lion.prepare(g)
    g.put(actor + 12768, 1)
    g.put(actor + 9488, 16)
    lion.write(g, actor + 9478, "H2xH", 16, 0x804E)
    lion.tick(g)
    lion.write(g, actor + 12820, "HBBHHh", 0, 37, 0, 0, 1, 0)
    for _ in range(2):
        assert g.run(0x2F2BA0, actor, 0) == 1
    assert lion.state(g) == (0, 0, 0)
    assert g.run(0x2EE508, actor) == 1
    assert lion.state(g) == (0, 20000, 0), lion.state(g)
    assert g.get(actor + 11072) == 0x41000000 and g.half(actor + 9482) == 0x804E
    print("Real long sword policy: two probes, one parry, 8 invulnerability frames and E529 timed credit")


def peers(sdk):
    import peer_fx
    import garou
    src = lion.prepare(skills.start(sdk, paired=PAIR / "paired_weapons.nro"))
    dest = garou.setup(skills.start(sdk, reverse=True))
    deliver, take = peer_fx.observer(dest), peer_fx.capture(src)

    def scene(manager, check):
        src.collision, src.clock = manager, src.get(0x2126764)
        lion.write(src, src.actor + 9478, "H2xH", 32, 0)
        lion.tick(src)
        assert src.run(0x2EE508, src.actor) == 1
        check([108], part=4)
        lion.tick(src)
    hit.verify(src, guard_scene=scene)
    flash, impact = take(3), take(2)
    assert [e[0] for e in deliver(flash, "reflect")] == list(range(34, 54))
    assert len(deliver(impact, "reflect")) == 2
    deliver(impact)
    print("Guard 89: duplicate packets rejected, 20 flash layers, one impact, no peer damage")


if __name__ == "__main__":
    guard_only(Path(sys.argv[1]), False, dormant=True)
    for order in (False, True):
        verify(Path(sys.argv[1]), order, only=True)
        verify(Path(sys.argv[1]), order)
    verify(Path(sys.argv[1]), False, 0x2F0888)
    peers(Path(sys.argv[1]))
    parry(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None)
