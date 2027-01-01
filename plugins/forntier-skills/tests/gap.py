"""T221 / E523. GU 1.4 flight, hit, clock, movement and charge replay."""
import struct
import zlib
from unicorn import UC_HOOK_CODE, arm_const as arm

import garou
import kenshin
import menu
import thunder_travel
from lion import tick, write
from verify_skills import ROOT, TRAVEL, start, symbols
from verify_style import api_for, quest_entries

sites = {0x17260C, 0x176AD0, 0x2864C4}


def choose(g, on=True):
    menu.choose(g, "空隙", on, 0, ("适正距离", "重弩40秒", "轻弩35秒", "弓30秒"))


def rows(archive):
    result = {}
    for name, kind, encoded in quest_entries(archive):
        if kind != 0x496F8F22 or not name[:-3].endswith((b"pl_w04_000_sh", b"pl_w10_000_sh")):
            continue
        raw = zlib.decompress(encoded)
        ni, nf = struct.unpack_from("<2I", raw, 8)
        result[int(name[-3:])] = (struct.unpack_from(f"<{ni}i", raw, 20),
                                  struct.unpack_from(f"<{nf}f", raw, 20 + 4 * ni))
    return result


def gauge(g):
    return struct.unpack("<3IfI", g.cpu.mem_read(g.gap, 20))


def setup(g, *, capture_fx=True):
    garou.setup(g)
    kenshin.setup(g)
    vt, a = g.get(g.actor), g.actor
    g.put(a + 12, 1)
    g.put(g.remote + 12, 2)
    g.flag = 0
    for off, fn in ((348, lambda *_: 4), (360, lambda *_: g.gun),
                    (440, lambda _, __, key, arg: int(g.flag and (key, arg) == (0x4000, 0)))):
        code = g.alloc(4)
        g.put(vt + off, code)
        g.stub(code, fn)
    g.stub(0x27BCD0, lambda *_: 1)
    pc = g.symbols["gap_tick"]

    def watch(cpu, *_):
        g.gap = cpu.reg_read(arm.UC_ARM_REG_R0)

    g.cpu.hook_add(UC_HOOK_CODE, watch, begin=pc, end=pc)
    g.rise, g.impact = [], []
    for name, events in (("skills_gap_fx", g.rise), ("skills_gap_impact", g.impact)):
        if name in g.symbols and capture_fx:
            g.stub(g.symbols[name], lambda actor, value, *_, out=events: out.append((actor, value)))

    def s0(f):
        g.cpu.reg_write(arm.UC_ARM_REG_S0, struct.unpack("<I", struct.pack("<f", f))[0])

    # Substitute FUP lookup and the final hit acceptance only. Execute GU's
    # real age comparison, distance power calculation, skill queries and HXR1.
    g.stub(g.trampolines.get(0x4A30DC, 0x4A30DC), lambda _, key, *_args: g.ints[key] & 0xFFFFFFFF)
    g.stub(g.trampolines.get(0x4A3164, 0x4A3164), lambda _, key, *_args: s0(g.floats[key]))
    g.stub(0x4A2ED0, lambda *_: s0(1.))
    g.stub(0x4A24B8, lambda *_: 0)
    gun, arrow = rows("wbc.arc"), rows("../../shell/pl/w10.arc")
    projectile, record = g.alloc(5900), g.alloc(128)
    c = projectile + 5032
    g.put(projectile, 0x1760820)
    g.put(projectile + 4972, record)

    def accept(_, hit, target, point):
        g.amount = g.half(hit + 56)
        g.buildup = g.half(hit + 80)
        if g.accept:
            g.put(hit + 176, target)
            write(g, hit + 180, "B", 1)
        return 42

    g.stub(g.skill_resume, accept)

    def shoot(index=0, age=4, raw=100, *, accept=True, sigil=False, remote=False,
              family=None, flags=1, kind=1, forced=None, skill=0, weapon=None,
              secondary=0, status=0, buildup=0):
        bow = (weapon or g.gun) == 10
        actor = g.remote if remote else a
        g.accept = accept
        g.ints, g.floats = (arrow if bow else gun)[index]
        if sigil:
            # paired-weapons::pair_scatter_int (84/2), no extra shot detours.
            g.ints = (0, 255, 6, 24, 8, 2, 0, 14, 16, -1, -1, -1)
        g.cpu.mem_write(c, bytes(184))
        write(g, record + 4, "4I", family or (52 if bow else 42), index, actor, secondary)
        write(g, c + 32, "3f", 96., 48., -48.)
        write(g, projectile + 4984, "f", age)
        write(g, projectile + 5556, "f", raw)
        write(g, projectile + 5632, "h", raw)
        for offset in (5584, 5624):
            g.put(projectile + offset, 0)
        write(g, projectile + 5611, "BxB", 64 if skill == 170 else 0, 32 if skill == 175 else 0)
        write(g, c + 12, "IB", projectile, 2)
        g.put(c + 48, flags)
        write(g, c + 56, "hB", raw, kind)
        write(g, c + 72, "I", status)
        write(g, c + 80, "H", buildup)
        write(g, c + 82, "H", 13)
        write(g, c + 109, "B", 1)
        g.put(c + 112, actor)
        if forced is not None:
            write(g, c + 82, "H", forced)
        else:
            # Gun polled once per GU frame, arrow loops through crossed bands.
            for frame in range(int(age) + 1) if not bow else [age]:
                write(g, projectile + 4984, "f", frame)
                g.run(0x47B34C if bow else 0x4706B8, projectile)
            g.run(0x4793CC if bow else 0x46C724, projectile)
        before = g.half(c + 56)
        previous = len(g.impact)
        assert g.run(g.skill_contact, g.collision, c, g.enemy, 0, 0, 0, 0, 0) == 42
        assert g.half(c + 56) == before and g.half(c + 80) == buildup
        if len(g.impact) != previous:
            assert g.impact[previous:] == [(a, c)] and accept
        return before, g.amount

    return shoot


def weapon(g, kind):
    g.gun = kind
    write(g, g.eq + 1236, "B", kind)
    tick(g)


def charge(g, expected):
    for stage, time in enumerate(expected, 1):
        g.run(0x11B7674, g.actor, stage)
        actual, = struct.unpack("<f", struct.pack("<I", g.cpu.reg_read(arm.UC_ARM_REG_S0)))
        assert actual == time, (stage, time, actual)
        for value in (time - 1, time):
            write(g, g.actor + 11124, "f", value)
            assert g.run(0x11B88CC, g.actor) == stage - int(value < time), (expected, value)


def verify(g):
    shoot = setup(g)
    charged = g.get(api_for(g, b"adam::RangedGapV1", b"RGP1"))
    assert not g.run(charged)
    a = g.actor
    weapon(g, 6)
    assert shoot() == (150, 150)
    choose(g)
    tick(g)
    assert gauge(g) == (0, 0, 59, 0., 0)
    assert shoot(accept=False) == (150, 160)
    assert shoot(remote=True, forced=12) == (100, 100)
    assert shoot(kind=66, forced=12) == (100, 100)
    assert shoot(kind=29, forced=12) == (100, 100)
    assert shoot(family=48, forced=12) == (100, 100)
    assert shoot(flags=0x18001, forced=12) == (100, 100)
    assert shoot(6, forced=12) == (100, 100)
    assert shoot(0, 12) == (150, 150)
    assert gauge(g)[0] == 0 and not g.impact
    assert shoot(0, 11) == (150, 160)
    assert gauge(g)[0] == 480
    assert shoot(3, 21) == (150, 160)
    assert gauge(g)[0] == 648
    assert shoot(3, 22) == (150, 150)
    assert shoot(9, 8) == (150, 160)
    assert shoot(6, 7, sigil=True) == (150, 160)
    assert shoot(6, 8, sigil=True) == (150, 150)
    assert gauge(g)[0] == 1320
    if "skills_gap_impact" in g.symbols:
        assert len(g.impact) == 4
    for i in (43, 45, 46, 67):
        assert shoot(i) == (150, 160)
    for i in (84, 85, 86):
        assert shoot(i, forced=12) == (100, 100)
    for skill in (136, 277, 295):
        garou.skill(g, skill, True)
        assert shoot(0, 17) == (150, 160)
        garou.skill(g, skill, False)
    assert shoot(raw=13) == (19, 20)
    assert shoot(raw=500) == (700, 700)
    assert shoot(skill=170) == (170, 181)
    assert shoot(skill=175) == (175, 186)

    for kind, duration in ((4, 40), (6, 35), (10, 30)):
        weapon(g, kind)
        if kind == 4:
            assert shoot(0, 6, 200) == (300, 321)
            assert shoot(0, 7, 200) == (300, 300)
            assert shoot(3, 17) == (150, 160)
            assert shoot(3, 18) == (150, 150)
            assert gauge(g)[0] == 1155
        if kind == 10:
            assert shoot(0, 18) == (150, 160)
            assert shoot(0, 19) == (150, 150)
            assert shoot(7, 15) == (150, 160)
            assert shoot(10, 28) == (150, 160)
            assert shoot(12, 28) == (150, 160)
            assert gauge(g)[0] == 1888
            assert shoot(15, forced=12) == (100, 100)
            assert shoot(0, 18, family=53) == (150, 150)
            garou.skill(g, 136, True)
            assert shoot(0, 22) == (150, 160)
            garou.skill(g, 136, False)
            charge(g, (60, 120, 180))
        choose(g, False)
        choose(g)
        tick(g)
        g.rise.clear()
        age = 16 if kind == 10 else 2
        assert g.run(0x2864C4, a, 166) == 0
        for window in range(6):
            for _ in range(4):
                shoot(0, age, 500)
            assert gauge(g)[:2] == ((window + 1) * 6000, window * 6000)
            if window < 5:
                tick(g, 120)
        tick(g, 1)
        assert gauge(g)[3] == 0.
        tick(g, 1)
        assert duration - .04 < gauge(g)[3] < duration
        assert g.run(charged)
        assert g.run(0x2864C4, a, 166) == 1
        assert g.run(0x2864C4, g.remote, 166) == 0
        if kind == 10:
            charge(g, (48, 96, 144))
            for skill in (152, 266, 284, 293):
                garou.skill(g, skill, True)
                charge(g, (39, 77, 116))
                g.flag = 1
                charge(g, (39, 77, 116))
                garou.skill(g, skill, False)
                charge(g, (39, 77, 116))
                g.flag = 0
            menu.set_shuren(g)
            charge(g, (39, 77, 116))
            menu.set_shuren(g, False)
        tick(g, 58)
        if "skills_gap_fx" in g.symbols:
            assert g.rise == [(a, 1), (a, 0)], g.rise
        shoot(0, age, 500)
        for _ in range((duration - 1) // 2):
            tick(g, 120)
        if duration % 2 == 0:
            tick(g, 60)
        assert 0. < gauge(g)[3] < .001
        tick(g)
        assert gauge(g)[:2] == (0, 0) and gauge(g)[3:] == (0., 0)
        assert not g.run(charged)
        assert g.run(0x2864C4, a, 166) == 0

    # Check shared E457 and the TRV1 max rule when both timers are live.
    import thunder
    thunder.watch(g)
    thunder.activate(g)
    assert g.run(0x2864C4, a, 166) == 1
    g.put(g.gap, 32000)
    tick(g)
    frame, _ = thunder_travel.fixture(g)
    frame(5)
    frame(0, drawn=0)
    choose(g, False)
    assert g.run(0x2864C4, a, 166) == 1
    frame(5)
    choose(g)
    tick(g)
    assert gauge(g)[0] == 0
    g.put(g.gap, 32000)
    tick(g)
    menu.set_thunder(g, False)
    assert g.run(0x2864C4, a, 166) == 1
    frame(5)
    choose(g, False)
    frame(0)
    assert g.run(0x2864C4, a, 166) == 0
    choose(g)
    tick(g)
    assert gauge(g)[0] == 0
    shoot(0, 16)
    assert gauge(g)[0] > 0
    write(g, a + 5078, "h", 0)
    tick(g)
    write(g, a + 5078, "h", 100)
    tick(g)
    assert gauge(g)[0] == 0
    shoot(0, 16)
    g.put(g.quest + 164, g.alloc(4096))
    tick(g)
    assert gauge(g)[0] == 0
    shoot(0, 16)
    weapon(g, 0)
    weapon(g, 10)
    assert gauge(g)[0] == 0
    print("E523 GU windows, shot ownership, 84/2, 60-tick cap, timed E457, travel and bow focus passed")


def local_fx(sdk):
    import reflect_fx
    g = start(sdk)
    shoot = setup(g, capture_fx=False)
    menu.set_lion(g, False)
    g.put(g.get(0x1885B58) + 32, 0)
    a = g.actor
    g.put(a + 1172, g.alloc(20 * 160))
    g.put(a + 1176, g.alloc(256))
    g.cpu.mem_write(g.get(a + 1176), bytes(range(20)) + b"\xff" * 236)
    pel = reflect_fx.load_pel(g, "frontier_gap", 57)
    audio = {key: g.alloc(160) for key in ("heavy", "light", "bow", "hit")}
    units, requests = [], []

    def load(_, kind, path, flags):
        name = g.string(path)
        assert flags == 2
        if kind == 0x2125BEC:
            base, key = name.rsplit("\\", 1)
            assert base == r"sound\se\pl\frontier_gap"
            return audio[key]
        assert name == r"effect\frontier_gap\particles", name
        return pel

    def queue(_, group, bank, request):
        sp = g.cpu.reg_read(arm.UC_ARM_REG_SP)
        assert group == 7 and g.get(sp) == a
        requests.append((bank, request))
        return 1

    _, manager = reflect_fx.scene_queue(g, units, load)
    g.put(0x188A0D4, manager)
    g.put(0x2126F48, g.alloc(16))
    g.put(0x1896F5C, g.alloc(128))
    for resource in (pel, *audio.values()):
        g.put(resource + 80, 1)
    g.stub(0xB68280, lambda bank, req, *_: int(bank in audio.values()))
    g.stub(0x4EEAA4, queue)
    weapon(g, 4)
    choose(g)
    for raw, key in ((4, "heavy"), (6, "light"), (10, "bow")):
        weapon(g, raw)
        units.clear()
        requests.clear()
        if raw == 4:
            shoot()
            assert [g.get(u + 68) for u in units] == list(range(18, 30))
            assert requests == [(audio["hit"], 4197)]
            units.clear()
            requests.clear()
        g.put(g.gap, 32000)
        tick(g)
        assert [g.get(u + 68) for u in units] == [*range(41, 57), *range(30, 41)]
        assert all(g.half(u + 194) == 2 for u in units)
        units.clear()
        tick(g, 58)
        assert [g.get(u + 68) for u in units] == list(range(30, 41))
        assert requests == [(audio[key], 4143)]
    print("E523 local point, 27 activation layers, 11 sustained layers and four GU cues passed")


def clients(sdk):
    import peer_fx
    src, dest = start(sdk), garou.setup(start(sdk, reverse=True))
    shoot = setup(src, capture_fx=False)
    weapon(src, 4)
    choose(src)
    tick(src)
    deliver = peer_fx.observer(dest, preload=True)
    write(dest, dest.lion_remote_eq + 1236, "B", 4)
    take = peer_fx.capture(src)
    assert shoot() == (150, 160)
    tick(src, 4)
    point = take(3)
    assert int.from_bytes(point[16:], "little") >> 27 & 63 == 6  # F51D code 10
    rows = deliver(point, "gap")
    assert [row[0] for row in rows] == list(range(18)), rows
    assert rows[0][3] == (96., 48., -48.), rows[0]
    deliver(point)
    write(dest, dest.lion_remote_eq + 1236, "B", 6)
    shoot()
    tick(src, 4)
    deliver(take(3))  # Other weapon families have no remote 3012:12.
    write(dest, dest.lion_remote_eq + 1236, "B", 4)
    src.put(src.gap, 32000)
    tick(src, 4)
    active = take(0)
    data = int.from_bytes(active[16:], "little") >> 11
    assert data >> 16 & 31 == 2 and data >> 8 & 3 == 1  # state slot 20
    rows = deliver(active, "gap")
    assert [row[0] for row in rows] == [*range(41, 57), *range(30, 41)], rows
    assert all(row[1] == 2 for row in rows)
    deliver(active)
    tick(dest, 56)
    assert not deliver.units
    tick(dest)
    assert [dest.get(u + 68) for u in deliver.units] == list(range(30, 41))
    assert dest.run(0x2864C4, dest.actor, 166) == 0
    choose(src, False)
    tick(src, 4)
    deliver(take(0))
    tick(dest, 60)
    assert not deliver.units


def paired_shots(sdk, paired, reverse):
    def hooks(g):
        # Bind the fallback stubs to the saved GU entry, leaving the paired
        # weapon's original scatter conversion on the live lookup address.
        g.inline_hooks |= {0x4A30DC, 0x4A3164}
        g.grid_hooks |= {0x4A30DC, 0x4A3164}

    g = start(sdk, paired=paired, reverse=reverse, registration_host=hooks)
    path = ROOT.parent / "paired-weapons/target/armv7a-none-eabi/release/libpaired_weapons.so"
    setter = dict(symbols(path, 0x9400000))["flavor_set"]
    shoot = setup(g)
    weapon(g, 6)
    choose(g)
    for kind, bit, cutoff in ((6, 531, 8), (4, 534, 6)):
        weapon(g, kind)
        assert g.run(setter, bit, 1)
        for i in (6, 7, 8):
            assert shoot(i, cutoff - 1) == (150, 160)
            assert shoot(i, cutoff) == (150, 150)
        assert g.run(setter, bit, 0)
        assert shoot(6, 4, forced=12) == (100, 100)


def matrix(sdk, paired=None):
    for site in sorted(sites):
        for failure in (dict(missing=site), dict(rejected=site)):
            g = start(sdk, **failure)
            assert any("E523 disabled" in msg for _, msg in g.logs)
    for failure in (dict(missing=TRAVEL), dict(rejected=TRAVEL)):
        g = start(sdk, **failure)
        shoot = setup(g)
        weapon(g, 4)
        choose(g)
        tick(g)
        assert TRAVEL not in g.hooks and shoot() == (150, 160)
        assert gauge(g)[0] == 480
    if sdk and "skills_gap_impact" in g.symbols:
        local_fx(sdk)
        clients(sdk)
    if paired:
        for reverse in (False, True):
            paired_shots(sdk, paired, reverse)
    print(f"E523 source failures, optional TRV1, client FX and de-duplication passed, paired={bool(paired)}")
