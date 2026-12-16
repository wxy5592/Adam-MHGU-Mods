"""Compare the Vita SnS feature multiplier and GU 1.4 contacts under 07."""
import math
import struct
import sys
from pathlib import Path
from unittest.mock import patch
from unicorn import UC_HOOK_CODE

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import verify_contacts
import verify_style
from verify_assets import Machine, MEM, arm
from verify_style import MANAGER, api_for

sys.path.insert(0, str(ROOT.parent / "switch-axe-extreme/tests"))
from verify_weapon_day import BUILD, FLAVOR, FLAVOR_BASE, symbol


def use_standard_sdk(path):
    sys.path.insert(0, str(FLAVOR / "tests"))
    from azure_sdk import use_sdk
    use_sdk(verify_style, path)


def source(path):
    m = Machine(path, True)
    actor, hit = MEM + 0x10000, MEM + 0x20000
    table, = struct.unpack("<I", m.c.mem_read(0x82C371E4, 4))
    assert table == 0x825916BC and bytes(m.c.mem_read(table + 16, 4)) == bytes(4)
    m.c.mem_write(actor + 3, b"\x04")
    m.trap(0x81869E3A, lambda *_: table if day else 0)
    for day in (False, True):
        for family, subtype, valid in ((0, 0, True), (87, 1, True), (87, 2, False), (3, 12, False)):
            m.put(hit + 4, family | subtype << 16)
            m.call(0x816F9D22, actor, hit)
            scale, = struct.unpack("<f", struct.pack("<I", m.c.reg_read(arm.UC_ARM_REG_S0)))
            assert round(scale, 3) == (1.2 if day and valid else 1)
    print("Vita w04 weapon-day blade, wave 87/1 and excluded families passed")
    emitted = []
    m.trap(0x816D6482, lambda _, category, param, *__: int(active and (category, param) == (63, 1)))
    m.trap(0x8182B03C, lambda *_: 0)
    m.trap(0x81E97CB0, lambda hunter, flags, kind, _: emitted.append((hunter, flags, kind)) or 0)
    for active in (False, True):
        m.call(0x81E97DDC, actor)
        assert emitted == ([(actor, 0x4000, 1)] if active else [])
    print("Vita w04 sigil 63/1 gates family 87/1")


def load_flavor(g):
    g.put(0x188C76C, MANAGER)
    sites = {0x5B91E8, 0x1781E4, 0x71808C, 0x2AD290, 0x16C0C8, 0x178864,
             0x178038, 0x1748B0, 0x29B8D4, 0x27A864, 0x57F558, 0x307F20,
             0x281F00, 0x2B76D4, 0x169704, 0x200510, 0x1FFFFC}
    g.inline_hooks |= sites
    g.grid_hooks |= sites | {0x2AD288, 0x16C0C0, 0x17885C}
    sys.path.append(str(Path(__file__).resolve().parents[2] / "paired-weapons/tests"))
    import components
    components.prepare(g)
    exports = g.load(FLAVOR / "paired_weapons.nro", FLAVOR_BASE)
    for cb in ("forge_onLoad", "forge_onInit", "forge_onUpdate"):
        if cb in exports:
            g.run(exports[cb], MANAGER)
    query = g.get(api_for(g, b"frontier::WeaponFlavorV1", b"WFL1"))
    setter = FLAVOR_BASE + symbol(FLAVOR / BUILD / "libpaired_weapons.so", b"flavor_set")

    def set_bit(bit, active):
        assert g.run(setter, bit, active) and g.run(query, bit) == active

    assert not g.run(query, 6)
    return set_bit


def track_flashes(g):
    fx = g.get(api_for(g, b"frontier::SigilFxV1", b"SFX1"))
    emitted = []
    g.cpu.hook_add(UC_HOOK_CODE, lambda cpu, *_: emitted.append(cpu.reg_read(arm.UC_ARM_REG_R0)),
                   begin=fx, end=fx)
    return emitted


def azure(s, tick, waves, collision, resolve, native):
    """Use retail GU damage, HTS expansion and a two-unit target to probe the actual boundaries."""
    g, actor = s.g, s.actor
    eq = g.get(actor + 5060)
    sword, shield = actor + 12320, actor + 12504
    set_bit = load_flavor(g)
    query = g.get(api_for(g, b"frontier::WeaponFlavorV1", b"WFL1"))
    assert all(site in g.trampolines for site in (0x169704, 0x16C0C8, 0x200510, 0x1FFFFC))
    seen = []
    settle = g.originals[0x16C0C8]
    g.cpu.hook_add(UC_HOOK_CODE, lambda *_: seen.append(g.half(eq + 800)), begin=settle, end=settle)

    def probe(hit, damage, center, raw=100):
        seen.clear()
        assert g.half(eq + 800) == raw
        apply = level and g.get(hit + 48) & 0x100020 == 0x20
        resolve(hit, damage, center)
        assert seen == [max(1, raw - 25) if apply else raw], (level, seen)
        assert g.half(eq + 800) == raw

    def shape(hit, expected):
        g.put(collision + 10288, 0)
        assert g.run(0x1696FC, hit) == 1
        assert g.get(hit + 28) == 0 and g.get(collision + 10288) == 1
        got = struct.unpack("<B3x7f", g.cpu.mem_read(collision + 0x2030, 32))
        assert all(math.isclose(x, y, abs_tol=0.0001) for x, y in zip(got, expected)), (level, got)

    def blade(power):
        radius, start, end = ((49, 30, 80), (49, 30, 140), (60, 170, 240))[min(level, 2)]
        shape(sword, (2, radius, 0, 0, start, 0, 0, end))
        wrist = g.get(actor + 1172) + 176
        saved = bytes(g.cpu.mem_read(wrist, 64))
        # Rotate +Z onto +X and move the wrist. Re-expand the same serial without accumulating range.
        g.cpu.mem_write(wrist, struct.pack("<16f", 0, 0, -1, 0, 0, 1, 0, 0, 1, 0, 0, 0, 7, 20, -10, 1))
        shape(sword, (2, radius, 7 + start, 20, -10, 7 + end, 20, -10))
        g.cpu.mem_write(wrist, saved)
        if level:
            set_bit(511 + level, False)
            shape(sword, (2, 49, 0, 0, 30, 0, 0, 80))
            set_bit(511 + level, True)
        assert g.half(sword + 56) == power
        probe(sword, None, (0, 0, end + radius + 3))
        if level >= 2:
            probe(sword, None, (0, 0, 50))
            probe(sword, None, (0, 0, 107))
        z = 109 if level == 3 else end + radius + 1
        probe(sword, power * (75 if level else 100) // 100, (0, 0, z))

    for level in (0, 1, 2, 3, 0):
        if level:
            set_bit(511 + level, True)
        else:
            set_bit(514, False)
        assert [i for i in (1, 2, 3) if g.run(query, 511 + i)] == ([level] if level else [])
        if native:
            # Native w01 HDP rows 1, 13 and 3, with the retail multigroup HTS.
            s.action(16, 3)
            for row, power in ((1, 14), (13, 24)):
                g.run(0x2B7240, actor, 0, row, 0)
                blade(power)
            g.run(0x2B7240, actor, 0, 3, 0)
            shape(sword, (2, 53, 0, 0, 1, 0, 40, 1))
            probe(sword, None, (0, 0, 57))
            probe(sword, 7 if level else 10, (0, 0, 55))
        else:
            g.exit_controller(s.controller, 0)
            s.action(16, 0x8037)
            tick(0)
            tick(24)
            blade(31)
            tick(30)
            waves.clear()
            g.run(g.hooks[0x16ABAC], collision)
            wave, = waves
            shape(wave, (1, 200, 0, 100, 0))
            probe(wave, None, (0, 100, 203))
            probe(wave, 12 if level else 16, (0, 100, 201))

            # Cancel into the first Round Force cue. The octagon has its own world-space reach.
            s.stub(g.originals[0x116D464], lambda owner, *_: g.put(owner + 12716, 1))
            s.action(16, 43)
            g.cpu.mem_write(actor + 5, bytes([1]))
            g.put(actor + 12716, 0)
            g.run(0x1169A7C, actor)
            waves.clear()
            g.run(g.hooks[0x16ABAC], collision)
            forward, ring = waves
            assert forward == wave
            probe(ring, None, (0, 100, 98))
            probe(ring, 12 if level else 16, (0, 100, 95))
            g.exit_controller(s.controller, 0)
            s.action(16, 0x800A)
            tick(0)
            tick(4)
            shape(shield, (2, 65, 0, -40, 1, 0, 40, 1))
            probe(shield, None, (0, 0, 69))
            probe(shield, 9 if level else 13, (0, 0, 67))

        if level == 2:
            # Cost is scoped even on misses, never wraps below one, and skips fixed raw.
            g.cpu.mem_write(eq + 800, struct.pack("<H", 20))
            probe(sword, None, (0, 0, 500), 20)
            g.cpu.mem_write(eq + 800, struct.pack("<H", 100))
            flags = g.get(sword + 48)
            for mask in (flags | 0x100000, flags & ~0x20):
                g.put(sword + 48, mask)
                probe(sword, None, (0, 0, 500))
            g.put(sword + 48, flags)
    label = "native HDP 1/13 and shield 3" if native else "Extreme blade, shield, forward wave and ring"
    print(f"07 Azure w01 {label}: 0/1/2/3/off, reach, inner gap, raw cost, HP and restoration passed")


def coexist(s, tick, waves, collision, resolve, native):
    """Start from directional A with 07's live Azure emitters on the weapon."""
    assert not native
    g, a = s.g, s.actor
    toggle = load_flavor(g)
    g.cpu.mem_write(0x281F08, struct.pack("<II", 0xECBD8B04, 0xE8BD88F0))
    model, parent, vt, getter = (g.alloc(n) for n in (1400, 128, 320, 4))
    g.put(a + 9120, model)
    g.put(model, vt)
    g.put(model + 1172, g.get(a + 1172))
    g.put(model + 1176, g.get(a + 1176))
    g.put(vt + 304, getter)
    s.stub(getter, lambda *_: parent)
    g.cpu.mem_write(a + 10057, b"\x01")
    for addr in (0x188A0D4, 0x2126F48):
        g.put(addr, g.alloc(128))
    for addr in (0x27F678, 0x27F5D0, 0x2A2DB4, g.get(0x174A354 + 440), 0x328900, 0x326C78):
        s.stub(addr, lambda *_: 0)
    s.stub(0x27E608, lambda *_: 1)
    s.stub(0x3268D8, lambda _, pel, *__: pel)
    s.stub(0x3288C4, lambda *_: g.alloc(416))
    flames, emitted = {}, []
    s.stub(0x32A400, lambda u, *_: flames.pop(u))
    unit_vt, destroy = g.alloc(8), g.alloc(4)
    g.put(unit_vt + 4, destroy)
    dropped = []
    s.stub(destroy, lambda u, *_: dropped.append(u) or 0)

    def spawn(_, unit, bank, __):
        sel = g.get(g.cpu.reg_read(arm.UC_ARM_REG_SP))
        if bank == 1:
            assert g.get(unit + 320) == parent
            flames[unit] = sel
        elif bank == 2 or sel < 4:
            assert g.get(unit + 140) == 1
            if partial and bank == 2 and sel == 1:
                g.put(unit, unit_vt)
                return 0
            emitted.append((bank, sel))
        return 1

    s.stub(0x3267D0, spawn)
    for n, partial in ((1, False), (2, False), (3, False), (3, True), (0, False)):
        toggle(511 + n if n else 514, bool(n))
        for active in (False, True):
            toggle(11, active)
            g.exit_controller(s.controller, 0)
            s.action(1, 0)
            g.run(0x281EF8, a)
            first = 10 if n == 1 else 15
            expected = list(range(first, first+5)) if n else []
            assert list(flames.values()) == expected
            emitted.clear()
            g.put(s.inputs + 16, 1 << 22)
            tick(0)
            g.put(s.inputs + 16, 0)
            assert g.half(a + 9482) == (0x8037 if active else 0x8002)
            tick(24)
            resolve(a + 12320, 23 if n else 31, (0, 0, (80, 180, 290, 290)[n]))
            tick(29)
            assert not emitted
            tick(31)
            tick(31)
            g.run(0x281EF8, a)
            assert list(flames.values()) == expected
            expected_wave = [(2, 0), (2, 2), (2, 3), (0, 1)] if partial else [(2, i) for i in range(4)]
            assert emitted == (expected_wave if active else []), emitted
            waves.clear()
            g.run(g.hooks[0x16ABAC], collision)
            assert len(waves) == int(active)
            if active:
                assert g.half(waves[0] + 52) != g.half(a + 12320 + 52)
                resolve(waves[0], None, (0, 100, 203))
                resolve(waves[0], 12 if n else 16, (0, 100, 201))
    assert len(dropped) == 1
    print("Extreme stick+A: Azure 0..3, blade HP, 4 wave layers, partial fallback and wave HP passed")


def particles(g, kind, name, mode):
    if kind == 0x1889FDC:
        obj = g.alloc(128)
        g.put(obj + 80, 1)
        g.put(obj + 4, [r"effect\frontier_sns\particles", r"effect\frontier_azure\particles",
                        r"effect\frontier_vac\particles"].index(name))
        return obj
    return 0


def check(s, tick, waves, collision):
    g, a = s.g, s.actor
    eq = g.get(a + 5060)
    sword, shield = a + 12320, a + 12504

    def submit():
        waves.clear()
        g.run(g.hooks[0x16ABAC], collision)
        return tuple(waves)

    def spin(kind, value, proc=True):
        g.exit_controller(s.controller, 0)
        g.cpu.mem_write(eq + 804, struct.pack("<H", value))
        g.cpu.mem_write(eq + 834, struct.pack("<H", kind))
        s.stub(0x302208, lambda *_: int(proc))
        s.action(16, 0x8037)
        tick(0)
        tick(24)
        tick(30)
        wave, = submit()
        assert g.half(eq + 804) == value and g.half(eq + 834) == kind
        assert (g.half(sword + 56), g.half(wave + 56)) == (31, 16)
        return wave

    def amounts(wave):
        return g.half(sword + 80), g.half(wave + 80)

    assert amounts(spin(1, 19)) == (19, 9)
    set_bit = load_flavor(g)
    flashes = track_flashes(g)
    assert amounts(spin(1, 19)) == (19, 9)
    set_bit(6, True)
    for kind in range(1, 10):
        wave = spin(kind, 19)
        assert amounts(wave) == (22, 10), (kind, amounts(wave))
        submit()
        assert amounts(wave) == (22, 10)
        if kind > 5:
            assert amounts(spin(kind, 19, False)) == (0, 0)
    wave = spin(1, 25)
    assert amounts(wave) == (30, 14)
    set_bit(6, False)
    submit()
    assert amounts(wave) == (25, 12)
    set_bit(6, True)
    submit()
    assert amounts(wave) == (30, 14)
    g.exit_controller(s.controller, 0)
    s.action(16, 0x800A)
    tick(0)
    tick(4)
    submit()
    assert g.half(shield + 56) == 13 and g.half(shield + 80) == 30
    tick(28)
    submit()
    assert g.half(sword + 56) == 21 and g.half(sword + 80) == 30
    g.cpu.mem_write(eq + 1236, b"\x00")
    submit()
    assert g.half(sword + 80) == 25
    g.cpu.mem_write(eq + 1236, b"\x01")
    set_bit(6, False)
    print("07 w01: five elements, four status rolls, both hands, half waves and mid-pass disable passed")
    packet = g.alloc(192)
    s.stub(g.originals[0x1FED90], lambda *_: 0)
    s.stub(0x27E608, lambda *_: 1)
    s.stub(0x27F678, lambda *_: 0)
    s.stub(0x27F5D0, lambda *_: 0)
    s.stub(0x2A2DB4, lambda *_: 0)
    s.stub(g.get(0x174A354 + 440), lambda *_: 0)
    for active in (False, True):
        set_bit(11, active)
        g.exit_controller(s.controller, 0)
        s.action(1, 0)
        g.put(s.inputs + 16, 1 << 22)
        tick(0)
        g.put(s.inputs + 16, 0)
        assert g.half(a + 9482) == (0x8037 if active else 0x8002)
        tick(24)
        tick(30)
        tick(30)
        assert g.half(sword + 56) == 31
        assert len(submit()) == int(active)
        s.action(16, 43)
        g.cpu.mem_write(a + 5, b"\x01")
        g.put(a + 12716, 0)
        g.put(packet + 16, 0)
        g.run(g.hooks[0x1FED90], packet, a, 0x40)
        assert (g.get(packet + 16) >> 16) & 15 == (9 if active else 0)
        g.run(0x1169A7C, a)
        g.run(0x1169A7C, a)
        assert g.get(a + 12716) == 1
        assert len(submit()) == 2 * int(active)
    print("07 w01: vacuum toggles the line, ring and sender's art marker once")
    for bit, state, frame, initial, final in (
        (24, 15, 32, (21, 0), (31, 0)),
        (25, 14, 16, (13, 5), (19, 6)),
        (25, 21, 22, (18, 10), (27, 12)),
        (26, 23, 24, (25, 0), (28, 0)),
        (26, 24, 20, (25, 0), (28, 0)),
        (26, 25, 30, (25, 0), (28, 0)),
        (25, 47, 26, (20, 13), (20, 13)),
    ):
        for active in (False, True):
            set_bit(bit, active)
            flashes.clear()
            g.exit_controller(s.controller, 0)
            s.action(16, 0x8000 + state)
            tick(0)
            tick(frame)
            got = (g.half(sword + 56), g.cpu.mem_read(sword + 86, 1)[0])
            assert got == (final if active else initial), (state, active, got)
            assert flashes == ([a] if active and state != 47 else []), (state, active, flashes)
            g.put(packet + 16, 0)
            g.run(g.hooks[0x1FED90], packet, a, 0x40)
            assert (g.get(packet + 16) >> 16) & 15 == (10 if active and state != 47 else 0)
    print("07 w01: slide, shield KO, looping slashes and non-target shield passed")


if __name__ == "__main__":
    sdk, vita = map(Path, sys.argv[1:])
    use_standard_sdk(sdk)
    source(vita)
    # Scene probes HUD symbols only for other weapons. SnS has no custom HUD.
    # Copy both ARM prologue instructions before the 07 interior hooks are installed.
    game = verify_style.Game
    entries = {0x1696FC, 0x16C0C0, 0x1FFFF4, 0x2B76CC, 0x281EF8, 0x17885C, 0x178030}
    with patch("verify_weapon_arts.subprocess.check_output", return_value=""), \
            patch.object(game, "grid_hooks", game.grid_hooks | entries):
        verify_contacts.replay(azure=coexist, extra_resources=particles)
        verify_contacts.replay(check)
        verify_contacts.replay(azure=azure)
        with patch("verify_weapon_arts.character_save", return_value=verify_style.character_save({})):
            verify_contacts.replay(azure=azure, native=True)
