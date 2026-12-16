"""Replay w06 and w07 ordinary sigils against the Vita, actual styles and 07."""
import sys
from pathlib import Path
import struct
from unicorn import UC_HOOK_CODE, arm_const

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "dual-blades-extreme/tests"))
from verify_polish import use_sdk, Machine, MEM, network_scene, style, install_flavor, symbols, PLUGINS
sys.path.insert(0, str(PLUGINS.parent / "tools"))
from mhfz_dat import load_dat


def source(path, dat):
    d = load_dat(dat)
    rows, = struct.unpack_from("<I", d, 0x72C)
    assert rows == 0xE73780
    m = Machine(path, thumb=True)
    a, hit, state, params = MEM + 0x4000, MEM + 0x8000, MEM + 0x10000, MEM + 0x20000
    m.c.mem_write(params, d[rows:rows + 198 * 32])
    m.put(state + 996, 1)
    m.trap(0x817C3E88, lambda i, *_: params + 32 * i)
    m.trap(0x81818BF8, lambda *_: state)
    m.trap(0x81817886, lambda *_: draw)
    m.trap(0x816D6482, lambda _, c, v, __: int((c, v) == (category, value)))
    seen = []
    for i, category, value, flags in struct.iter_unpack("<4H", m.c.mem_read(0x82585A86, 488)):
        if category not in (56, 58, 90) or i == 80:
            continue
        scale, secondary, _, _, row, bank = struct.unpack_from("<4f2I", d, rows + 32 * i)
        assert secondary == 1.
        family = bank if flags & 8 else 0
        for draw in (0, 1):
            m.put(hit + 4, row << 16 | family)
            m.put(hit + 108, 37)
            m.put(hit + 344, 0)
            m.call(0x816D82B4, a, hit)
            power, = struct.unpack("<H", m.c.mem_read(hit + 108, 2))
            enabled = draw or not flags & 4
            assert power == (int(37 * scale + .1) if enabled else 37), (i, power)
            assert bool(m.c.mem_read(hit + 346, 1)[0] & 8) == bool(enabled and not flags & 1)
        seen.append(i)
    assert sorted(seen) == [33,34,35,36,40,41,42,43,44,45,65,69,81,83,153,154,155,156,157,160,161]
    m.trap(0x8184373A, lambda *_: 75)
    m.trap(0x81818AAC, lambda *_: reserve)
    m.trap(0x816D699A, lambda _, c, v, __: int((c, v) == (58, 3)))
    m.trap(0x8114690C, lambda _, e, *__: int(e == effect))
    for pc in (0x8184390A, 0x81812D3E, 0x81FC8398):
        m.trap(pc, lambda *_: 0)
    for effect, expected in ((0, 7), (177, 10), (178, 12)):
        for reserve in (75, 76):
            m.put(a + 1262, 0)
            m.call(0x817C426E, a)
            assert m.c.mem_read(a + 1262, 1)[0] == (expected if reserve > 75 else 0)
    print("Vita 21 contact rules, family and draw gate, flash suppression, fade threshold and evasion passed")


def check(db):
    weapon, name, vt = ((11, "dual-blades-extreme", 0x174F2B4) if db else
                        (7, "long-sword-extreme", 0x174CF64))
    g, nx, desc, manager, _, packet, a, peer, _, _, _ = network_scene(weapon, name, vt)
    g.cpu.mem_write(g.get(a + 5060) + 1236, bytes([weapon]))
    for pc in (0x282FD8, 0x2A2560, 0x2E9B7C, 0x2864C4, 0x2A2444, 0x53A06C):
        if pc in g.traps:
            g.cpu.hook_del(g.traps.pop(pc))
    action = style.setup_controller(g, a)
    update = g.style_update(desc)
    inputs = g.alloc(40)
    for pc in (0x2B6E5C, 0x2AD288, 0xDD4C4, 0x2864D4, 0x2DF9D0, 0x2A645C, 0x2DF834):
        g.stub(pc, lambda *_: 0)
    g.stub(0xDF814, lambda *_: g.get(a + 5060))
    g.cpu.mem_write(a + 5088, struct.pack("<ff", 600., 900.))
    def tick(frame):
        g.cpu.mem_write(a + 1276, struct.pack("<ff", frame + 1, frame))
        g.run(update, a, inputs)

    def begin(slot):
        action(16, 0x8000 + slot)
        tick(0)

    def attack(slot, frames):
        begin(slot)
        for f in frames:
            tick(f)
        return [g.half(a + offset + 56) for offset in (12320, 12504)]

    toggle = install_flavor(g, 15 if db else 16)
    setter = dict(symbols(PLUGINS / "paired-weapons/target/armv7a-none-eabi/release/libpaired_weapons.so", 0x9400000))["flavor_set"]
    fx = g.get(style.api_for(g, b"frontier::SigilFxV1", b"SFX1"))
    emitted = []
    g.cpu.hook_add(UC_HOOK_CODE, lambda cpu, *_: emitted.append(cpu.reg_read(arm_const.UC_ARM_REG_R0)),
                   begin=fx, end=fx)

    def check_peer():
        # w06 submits the opening strike with a delay, at frame zero.
        # Receive the sender's position state before the first peer tick.
        process, position = g.alloc(48), g.alloc(64)
        g.put(process + 36, 1)
        g.put(0x1897F78, g.alloc(17600))
        g.stub(0x9FBA6C, lambda *_: 0)
        g.stub(g.originals[0x9FC3D8], lambda _, __, payload, ___:
               g.cpu.mem_write(position, bytes(g.cpu.mem_read(payload, 48))) or 1)
        begin(15 if db else 49)
        g.run(0x1FED90, packet, a, 0)
        g.run(0x1FF308, packet, peer)
        g.run(0x200438, process, a)
        if not db:
            # Preserve bit 24 and the weapon-day snapshot when a sender with
            # Azure Sword adds both high action bits. Receiver has no local buff.
            flags = g.get(position + 44)
            assert flags & 0x0F000000 == 0x09000000
            g.put(position + 44, flags | (3 << 25))
        toggle(False)
        g.run(0x1FFFF4, position, peer)
        g.run(0x282DA8, peer)
        frame = 24 if db else 10
        g.cpu.mem_write(peer + 1276, struct.pack("<ff", frame + 1, frame))
        g.run(0x282DA8, peer)
        assert g.half(peer + 12376) == (16 if db else 35)

    if db:
        assert 11 in attack(15, [24])
        toggle(True)
        assert 16 in attack(15, [24])
        tick(36)
        assert 7 in [g.half(a + off + 56) for off in (12320, 12504)]
        assert len(emitted) == 1
        check_peer()
        assert emitted == [a, a, peer]
        print("GU dual sweep: 11/5 to 16/7, one cue per hunter passed")
        return

    assert attack(49, [10])[0] == 26
    toggle(True)
    assert attack(49, [10])[0] == 35
    tick(20)
    assert g.half(a + 12376) == 17
    assert attack(52, [38])[0] == 33
    assert g.run(setter, 17, 1)
    assert attack(10, [20])[0] == 42
    assert g.run(setter, 18, 1)
    costs = []
    g.stub(0x2A5EBC, lambda *_: costs.append(1))
    for reserve, power in ((150., 26), (151., 31)):
        g.cpu.mem_write(a + 5088, struct.pack("<f", reserve))
        g.put(a + 11072, 0)
        assert attack(66, [34])[0] == power
        assert struct.unpack("<f", g.cpu.mem_read(a + 11072, 4))[0] == (14 if reserve > 150 else 0)
    assert len(costs) == 1
    assert g.run(setter, 20, 1)
    assert attack(0, [56])[0] == 40
    for state, frame, power in ((19, 56, 60), (30, 48, 55), (31, 48, 25)):
        begin(state)
        g.cpu.mem_write(a + 1284, struct.pack("<f", 20.))
        tick(20)
        g.cpu.mem_write(a + 1284, struct.pack("<f", 240.))
        g.put(a + 12376, 0)
        tick(frame)
        assert g.half(a + 12376) == power
    check_peer()
    assert g.run(setter, 19, 1)
    g.put(a + 4076, 0)
    g.cpu.mem_write(a + 64, bytes(12))
    begin(77)
    lmt = (nx / "player/mot/frontier_ls/4.lmt").read_bytes()
    clip, = struct.unpack_from("<I", lmt, 8 + 51 * 4)
    tracks, count = struct.unpack_from("<2I", lmt, clip)
    root, = [t for t in range(tracks, tracks + count * 36, 36)
             if lmt[t:t + 4] == bytes((4, 4, 0, 255))]
    keys, = struct.unpack_from("<I", lmt, root + 12)
    bounds, = struct.unpack_from("<I", lmt, root + 32)
    scales = struct.unpack_from("<4f", lmt, bounds)

    def key(i, frame):
        return struct.unpack_from("<H", lmt, keys + frame * 8 + i * 2)[0]

    for f in (26, 28, 28, 34, 44, 45):
        tick(f)
        xyz = struct.unpack("<3f", g.cpu.mem_read(a + 64, 12))
        for i in (0, 2):
            delta = (key(i, min(f, 44)) - key(i, 26)) * scales[i] / 65535
            assert abs(xyz[i] - delta * (4.2 - 2.8) / 3.8) < .001
    print("GU thrust, rising slash, fade, draw gate, peer, instant slash LMT passed")


if __name__ == "__main__":
    sdk, elf, dat = map(Path, sys.argv[1:])
    use_sdk(style, sdk)
    source(elf, dat)
    check(True)
    check(False)
