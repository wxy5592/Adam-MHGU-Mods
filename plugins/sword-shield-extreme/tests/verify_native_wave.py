"""Native SnS: replay GU's spin and Round Force through the two packaged NROs."""

import math
import struct
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_flavor import load_flavor, use_standard_sdk, verify_contacts, verify_style
from verify_port import ROOT, art_events, float_bits
from unicorn import arm_const as arm


def extra_resources(g, kind, name, mode):
    if name in (r"effect\frontier_sns\particles", r"sound\se\pl\frontier_sns\blade"):
        assert mode == 2 and kind in (0x1889FDC, 0x2125BEC)
        obj = g.alloc(128)
        g.put(obj + 80, 1)
        return obj
    return 0


def check(s, _tick, waves, collision, resolve, native):
    assert native
    g, a, peer = s.g, s.actor, s.remote
    eq, mgr = g.get(a + 5060), g.get(0x1885B58)
    commands, pma, events = art_events(g)
    # Animation loading and general player state are supplied by the fixture.
    s.stub(g.get(g.get(a) + 1132), lambda *_: 0)
    s.stub(0x281998, lambda *_: 0)
    g.put(a + 12704, pma)
    # Capture the PEL selector and audio queue request without a GPU or audio driver.
    visuals, cues = [], []
    routes = (ROOT / "target/assets/effects/routes.bin").read_bytes()
    handle = g.alloc(32)
    for addr in (0x188A0D4, 0x2126F48, 0x1896F5C):
        g.put(addr, g.alloc(128))
    s.stub(0x3268D8, lambda *_: handle)
    s.stub(0x3288C4, lambda *_: g.alloc(416))
    s.stub(0x328900, lambda *_: 0)
    s.stub(0x326C78, lambda *_: 0)
    s.stub(0x3267D0, lambda *_: visuals.append(g.get(g.cpu.reg_read(arm.UC_ARM_REG_SP))) or 1)
    s.stub(0xB68280, lambda *_: 1)
    s.stub(0x4EEAA4, lambda _, group, bank, cue:
           cues.append((group, cue, g.get(g.cpu.reg_read(arm.UC_ARM_REG_SP)))) or 1)

    def effects(actor, route):
        start, count = struct.unpack_from("<HH", routes, 4 * route)
        assert visuals == list(range(start, start + count)), visuals
        assert cues == [(7, 4096 + 22, actor)], cues
        visuals.clear()
        cues.clear()

    def action(actor, slot):
        g.cpu.mem_write(actor + 9478, struct.pack("<H2xH", 16, slot))
        g.cpu.mem_write(actor + 5, b"\0")
        g.put(actor + 1280, 0)
        g.run(0x1169A7C, actor)

    def spin(actor, slot=15):
        blade = actor + 12320
        g.put(blade + 56, 0)
        action(actor, slot)
        assert g.half(blade + 56) == 24
        assert struct.unpack("<2f", g.cpu.mem_read(blade + 92, 8)) == (26, 6)

    def submit(actor, frame=30):
        g.put(actor + 1280, float_bits(frame))
        waves.clear()
        g.run(g.hooks[0x16ABAC], collision)
        for h in waves:
            assert h not in (actor + 12320, actor + 12504)
            assert g.get(h + 12) == actor and g.cpu.mem_read(h + 16, 1)[0] == 0
            assert g.half(h + 56) == 16
        return tuple(waves)

    def shape(hit, count):
        g.put(collision + 10288, 0)
        assert g.run(0x1696FC, hit) == g.get(collision + 10288) == count
        return struct.unpack("<B3x7f", g.cpu.mem_read(collision + 0x2030, 32))

    spin(a)
    assert not submit(a)  # No 07 host. Native stays untouched.
    toggle = load_flavor(g)
    for slot in (15, 62, 63):
        spin(a, slot)
        for t in (0, 26, 29):
            assert not submit(a, t)
        wave, = submit(a)
        effects(a, 0)
        for i in range(17):
            if i:
                assert submit(a) == (wave,)
            assert shape(wave, 1)[:5] == (1, 200, 0, 100, i * 10)
            if i == 0:
                resolve(wave, None, (0, 100, 203))
                resolve(wave, 16, (0, 100, 201))
        assert not submit(a)
    spin(a)
    g.cpu.mem_write(a + 9482, struct.pack("<H", 14))
    assert not submit(a)
    spin(a)
    g.put(a + 12320 + 52, 0)
    assert not submit(a)
    toggle(11, False)
    spin(a)
    assert not submit(a)
    toggle(11, True)
    assert not submit(a)
    assert not cues and not visuals
    toggle(6, True)
    g.cpu.mem_write(eq + 804, struct.pack("<H", 19))
    g.cpu.mem_write(eq + 834, struct.pack("<H", 1))
    spin(a)
    wave, = submit(a)
    assert g.half(wave + 80) == 9  # Weapon day applies to Extreme only.
    g.cpu.mem_write(eq + 804, bytes(2))
    g.cpu.mem_write(eq + 834, bytes(2))
    toggle(11, False)
    assert not submit(a)
    toggle(11, True)
    toggle(512, True)
    for field, value in ((a + 4180, 3), (eq + 1236, 2), (a + 5078, 0)):
        spin(a)
        wave, = submit(a)
        resolve(wave, 12, (0, 100, 0))
        old = bytes(g.cpu.mem_read(field, 1))
        g.cpu.mem_write(field, bytes([value]))
        assert not submit(a)
        g.cpu.mem_write(field, old)
        assert not submit(a)
    print("Native SnS: GU HDP13 slots 15/62/63, timing, owner, HP, element, Azure and cleanup passed")

    process, packet = g.alloc(64), g.alloc(64)
    g.put(0x1897F78, g.alloc(17600))
    g.put(process + 36, 1)
    s.stub(0x9FBA6C, lambda *_: 0)
    s.stub(g.originals[0x9FC3D8], lambda _, __, msg, ___:
           g.cpu.mem_write(packet, bytes(g.cpu.mem_read(msg, 48))) or 1)
    g.run(0x200438, process, a)
    assert g.get(packet + 44) == 0x05740500
    g.put(mgr + 32, peer)
    g.put(peer, g.get(a))
    g.put(peer + 5078, 100)
    g.put(peer + 12696, g.get(a + 12696))
    g.put(peer + 12700, g.get(a + 12700))
    g.put(peer + 12704, pma)
    g.put(peer + 240, g.alloc(128))
    g.put(peer + 1188, 1)
    g.put(peer + 1284, float_bits(120))
    g.run(0x1687A8, peer + 12320)
    toggle(11, False)
    spin(peer)
    assert not submit(peer)
    g.run(0x1FFFF4, packet, peer)
    spin(peer)
    wave, = submit(peer)
    assert shape(wave, 1)[:5] == (1, 200, 0, 100, 0)
    g.put(packet + 44, 0x05740100)
    g.run(0x1FFFF4, packet, peer)
    assert not submit(peer)
    g.put(packet + 44, 0x05740400)
    g.run(0x1FFFF4, packet, peer)
    spin(peer)
    assert submit(peer)
    g.put(mgr + 32, 0)
    assert not submit(peer)
    g.put(mgr + 32, peer)
    spin(peer)
    assert not submit(peer)
    g.run(0x1FFFF4, packet, peer)
    for _ in range(120):
        assert not submit(peer)
    spin(peer)
    assert not submit(peer)
    print("Native SnS: 0574 sender flag, Azure coexistence, peer owner, disable, drop and expiry passed")

    # Keep the retail PMA dispatcher and first-event cursor. Suppress art blade work.
    s.stub(0x2A8D10, lambda *_: 0)
    s.stub(0x2B72D4, lambda *_: 0)

    def art(actor, tier, enabled):
        visuals.clear()
        cues.clear()
        action(actor, commands[tier][1])
        assert (g.get(actor + 12712), g.get(actor + 12716)) == (15 + tier, 0)
        first = events[15 + tier][0]
        g.put(actor + 5328, float_bits(first - 1))
        g.run(0x1169A7C, actor)
        assert not submit(actor)
        for i, frame in enumerate(events[15 + tier], 1):
            g.put(actor + 5328, float_bits(frame))
            g.run(0x1169A7C, actor)
            g.run(0x1169A7C, actor)
            assert g.get(actor + 12716) == i
        if not enabled:
            assert not submit(actor)
            assert not cues and not visuals
            return
        effects(actor, 23)
        reach = ([175, 200, 300][tier] * math.sqrt(2) + 125) * 1.15
        for age in range(0, 34, 2):
            ring, = submit(actor)
            kind, radius, x, y, z, *_ = shape(ring, 8)
            assert (kind, y) == (2, 100)
            assert math.isclose(radius, .12 * reach, abs_tol=.001)
            r = (.1 + .78 * min(age / 30, 1)) * reach
            assert math.isclose(math.hypot(x, z), r, abs_tol=.001)
            if actor == a and age == 30:
                resolve(ring, None, (0, 100, 0))
                resolve(ring, 12, (0, 100, r))
        assert not submit(actor)

    art(a, 0, False)
    g.run(0x1FFFF4, packet, peer)
    art(peer, 1, True)
    toggle(11, True)
    for tier in range(3):
        art(a, tier, True)
    print("Native SnS: Round Force I/II/III PMA, one ring, radii, inner gap and peer ownership passed")


if __name__ == "__main__":
    use_standard_sdk(Path(sys.argv[1]))
    game = verify_style.Game
    entries = {0x1696FC, 0x16C0C0, 0x1FFFF4, 0x2B76CC, 0x281EF8, 0x17885C, 0x178030}
    # Keep the registered style inactive. Never invoke its controller in this fixture.
    with patch("verify_weapon_arts.Scene.tick", return_value=None), \
            patch("verify_weapon_arts.character_save", return_value=verify_style.character_save({})), \
            patch("verify_weapon_arts.subprocess.check_output", return_value=""), \
            patch.object(game, "grid_hooks", game.grid_hooks | entries):
        verify_contacts.replay(azure=check, native=True, extra_resources=extra_resources)
