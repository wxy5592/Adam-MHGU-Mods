"""Compare Vita/PC w11 combo tiers with the GU Tonfa and standard SDK."""
import os
from pathlib import Path
import struct
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_weapon_day import Machine, MEM, ROOT, arm


def reference(vita, dat):
    # The sigil and weapon fixtures each provide their own verify_menu module.
    # Keep the decoder's imports isolated from the GU registry fixture.
    data = subprocess.check_output([
        sys.executable, "-B", "-X", "utf8", "-c",
        "import sys,pathlib;sys.path.insert(0,sys.argv[1]);from sigil_sonic import sdt;"
        "sys.stdout.buffer.write(sdt(pathlib.Path(sys.argv[2])))",
        ROOT.parent / "paired-weapons/tests", dat,
    ])
    bank_row = data[5 * 28:6 * 28]
    params, = struct.unpack_from("<I", bank_row, 20)
    assert struct.unpack_from("<2I", data, params + 136 * 32 + 16) == (137, 141)
    assert struct.unpack_from("<4f2I", data, params + 137 * 32) == (110, 120, 130, 140, 150, 160)
    assert struct.unpack_from("<4f2I", data, params + 130 * 32) == (105, 110, 115, 120, 125, 130)
    dragon = (ROOT / "target/assets/dragon.bin").read_bytes()
    assert dragon[234:240] == bytes(range(105, 131, 5))
    m = Machine(vita, True)
    actor, work, bank, rows = (MEM + n * 0x10000 for n in range(1, 5))
    m.c.mem_write(bank, bank_row)
    m.c.mem_write(rows, data[params:params + 142 * 32])
    m.put(bank + 20, rows)
    m.trap(0x81898A2C, lambda family, *_: bank if family == 100 else 0)
    m.trap(0x81818BF8, lambda *_: work)
    m.c.mem_write(actor + 3, b"\x0b")
    m.c.mem_write(actor + 3394, b"\3")
    results = {}
    for tier in range(7):
        for form in (0, 2):
            m.c.mem_write(actor + 2856, bytes([3 * tier + form]))
            for raw in (100, 117, 350, 999):
                value = m.call(0x81DE17E8, actor, raw)
                if raw == 100:
                    assert value == 100 + tier * 10, (tier, value)
                assert results.setdefault((tier, raw), value) == value
    print("Vita 81DE17E8, PC SDT 100:129/130 and 136/137, C0..6, both forms passed")
    return results


def scenario(g, actor, callbacks, charge, dispatch_time, sprite, set_action, pad,
             meter, hit, local_hit):
    set_action(1, 0)
    pad.poll(0)
    dispatch_time(3000)
    assert charge() < 2500 and sprite(1) == 130
    # Publish only the HID1 rank getter. The combat component has its own
    # tests for calculating that rank and applying the common panel bonus.
    dti, name, api, query = (g.alloc(n) for n in (40, 24, 12, 4))
    g.cpu.mem_write(name, b"adam::HidenV1\0")
    g.cpu.mem_write(dti + 32, b"HID1")
    g.put(dti + 36, api)
    g.put(api + 8, query)
    g.stub(query, lambda weapon, *_: rank if weapon == 17 else 0)
    g.run(0x7AEDCC, dti, name, 0, 0, 0, 0, 0)
    rule = callbacks[b"StylePhysicalPowerV1"]
    assert g.get(rule) == 1
    physical = g.get(rule + 4)
    position = callbacks[b"StylePositionState"]
    action_state = g.get(callbacks[b"StylePlaybackV1"] + 8)
    eq = g.get(actor + 5060)
    contact = g.alloc(128)
    g.put(contact + 12, actor)
    g.put(contact + 48, 0x20)

    def check(tier):
        code = 7 if tier == 6 else tier
        assert g.run(g.get(position), actor) & 255 == code
        assert g.run(g.get(action_state), actor) & 255 == code
        for raw in (100, 117, 350, 999):
            expected = source[tier, raw]
            assert g.run(physical, actor, raw) == expected
            if tier:
                g.cpu.mem_write(eq + 800, struct.pack("<h", raw))
                g.run(0x169548, contact)
                value, = struct.unpack("<f", struct.pack("<I", g.cpu.reg_read(arm.UC_ARM_REG_S0)))
                assert round(value * 100) == expected, (tier, raw, expected, value)

    for rank in (0, 1, 2, 3):
        charge()
        assert g.cpu.mem_read(meter + 4, 1)[0] == 5 and sprite(1) == 130
    check(0)
    for tier in range(1, 6):
        for _ in range(16):
            if g.run(g.get(position), actor) & 255 >= tier:
                break
            local_hit(36)
        check(tier)
    for _ in range(12):
        local_hit(36)
    assert charge() == 2500 and dispatch_time(2) == 100
    rank = 4
    assert dispatch_time(2) == 83 and charge() == 2500
    assert g.cpu.mem_read(meter + 4, 1)[0] == 6 and sprite(1) == 335
    check(5)
    for _ in range(13):
        local_hit(36)
    check(6)
    assert charge() == 3000 and dispatch_time(128) == 100
    assert (sprite(2), sprite(4)) == (144, 145)
    rank = 5
    check(6)

    # The private action codec and the position codec both reserve 6 for
    # featured detonators. Old peers that omit the action clear a stale C6.
    peer = g.alloc(14000)
    g.put(g.get(0x1885B58) + 32, peer)
    g.put(peer, g.get(actor))
    g.run(g.get(position + 4), peer, 0xFF07)
    rank = 0
    check(5)
    assert charge() == 2500 and sprite(1) == 130
    assert g.run(physical, peer, 100) == 160
    for code, expected in ((3, 130), (6, 130), (7, 160), (255, 100)):
        g.run(g.get(action_state + 4), peer, code)
        assert g.run(physical, peer, 100) == expected
    g.put(g.get(0x1885B58) + 32, 0)
    rank = 5
    assert charge() == 2500 and dispatch_time(2) == 83
    # Resonance fills six cells and draws both countdown strips. Shrinking
    # and expanding during the effect must preserve its original end time.
    for _ in range(20):
        hit(36)
    hit(12)
    assert dispatch_time(2) == 100 and charge() == 3000
    assert (sprite(2), sprite(4), sprite(6), sprite(7), sprite(8), sprite(9)) == (
        144, 145, 197, 220, 226, 253)
    flashes = set()
    for _ in range(60):
        dispatch_time(2)
        flashes.add(sprite(10))
    assert flashes == {None, *range(148, 164)}
    rank = 3
    assert dispatch_time(2) == 100 and charge() == 2500
    rank = 4
    assert dispatch_time(2) == 100 and charge() == 3000
    assert dispatch_time(474) == 100 and sprite(6) is None and sprite(8) is None
    assert dispatch_time(422) == 0 and charge() == 3000
    check(0)
    print("GU 169548 + Tonfa C0..6, HID1 0..5, remote codecs, HUD, EX, resonance and toggles passed")


if __name__ == "__main__":
    os.environ["MHGU_SDK"] = sys.argv[1]
    os.environ["MHFZ_ELF"] = sys.argv[2]
    source = reference(Path(sys.argv[2]), Path(sys.argv[3]))
    from verify_port import replay
    replay(hiden_test=scenario)
