"""Replay w07 full spirit and 07 settings, including per-peer position updates."""
import struct
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "dual-blades-extreme/tests"))
from verify_polish import use_sdk, Machine, MEM, arm, install_flavor, network_scene, style
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
from mhfz_dat import load_dat


def source(path, dat):
    data = load_dat(dat)
    offset, = struct.unpack_from("<I", data, 0x660)
    assert offset == 0xE575C0 and struct.unpack_from("<H", data, offset + 240) == (900,)
    m = Machine(path, thumb=True)
    actor, bank, params = MEM + 0x4000, MEM + 0x10000, MEM + 0x14000
    m.put(0x82BB48C0, bank)
    m.put(bank + 0x660, params)
    m.c.mem_write(params, data[offset:offset + 250])
    m.c.mem_write(actor + 3, b"\x07")
    m.trap(0x81869E3A, lambda *_: 0x825916BC if enabled else 0)
    m.trap(0x8182C996, lambda *_: 0)
    m.trap(0x8182B03C, lambda *_: 1)
    m.trap(0x81F8BF88, lambda _, x, y, z: flashes.append((x, y, z)))
    m.trap(0x8181D828, lambda _, duration, power, __: bonuses.append((duration, power)))
    for enabled in (False, True):
        flashes, bonuses = [], []
        for off in (2578, 1824, 3558):
            m.put(actor + off, 0)
        for value in (99, 1, 10):
            m.c.reg_write(arm.UC_ARM_REG_R0, actor)
            m.c.reg_write(arm.UC_ARM_REG_R1, value)
            m.c.reg_write(arm.UC_ARM_REG_SP, MEM + 0x4000)
            m.c.emu_start(0x818472DF, 0x81847380, count=500)
            assert m.c.reg_read(arm.UC_ARM_REG_PC) == 0x81847380
            if value == 99:
                assert not flashes and not bonuses
        assert flashes == [(0, 2, 10)]
        assert bonuses == [(900, 40 if enabled else 10)] * 2
        assert struct.unpack("<H", m.c.mem_read(actor + 3558, 2))[0] == (900 if enabled else 0)
    print("Vita: 99/100, full refresh, flash, 900 ticks, +10/+40 passed")


def check():
    g, nx, desc, manager, _, packet, a, peer, other, _, _ = network_scene(
        7, "long-sword-extreme", 0x174CF64)
    assert (nx / "plugins/long_sword_extreme.nro").read_bytes() == (
        Path(__file__).resolve().parents[1] / "long_sword_extreme.nro").read_bytes()
    for who in (a, peer, other):
        g.cpu.mem_write(g.get(who + 5060) + 1236, b"\x07")
    for pc in (0x282FD8, 0x2A2560, 0x2E9B7C, 0x2864C4, 0x2A2444, 0x53A06C):
        if pc in g.traps:
            g.cpu.hook_del(g.traps.pop(pc))
    action = style.setup_controller(g, a)
    g.cpu.hook_del(g.traps.pop(0x2A309C))
    # This fixture records the virtual hook without patching its address.
    assert g.get(g.get(a) + 0x73C) == 0x119EE7C
    g.put(g.get(a) + 0x73C, g.hooks[0x119EE7C])
    update = g.style_update(desc)
    inputs = g.alloc(40)

    def tick(dt):
        g.cpu.mem_write(a + 28, struct.pack("<f", dt))
        g.run(update, a, inputs)

    def raw(who):
        hit = who + 12320
        g.put(hit + 12, who)
        g.put(hit + 48, 0x20)
        g.run(0x169548, hit)
        value, = struct.unpack("<f", struct.pack("<I", g.cpu.reg_read(arm.UC_ARM_REG_S0)))
        return round(value * 100)

    action(1, 0)
    tick(0.)
    g.run(0x2A309C, a, 99)
    assert raw(a) == 100 and g.get(a + 10112) == 99
    g.run(0x2A309C, a, 1)
    assert raw(a) == 136 and g.get(a + 10112) == 100
    toggle = install_flavor(g, 7)
    assert raw(a) == 136
    toggle(True)
    assert raw(a) == 173 and not g.get(a + 13104)
    tick(1799.)
    assert raw(a) == 173
    g.run(g.hooks[0x119EE7C], a)
    tick(1.)
    assert raw(a) == 173
    process, position = g.alloc(48), g.alloc(64)
    g.put(process + 36, 1)
    g.put(0x1897F78, g.alloc(17600))
    g.stub(0x9FBA6C, lambda *_: 0)
    g.stub(g.originals[0x9FC3D8], lambda _, __, payload, ___:
           g.cpu.mem_write(position, bytes(g.cpu.mem_read(payload, 48))) or 1)

    def snapshot():
        g.run(0x200438, process, a)
        return bytes(g.cpu.mem_read(position, 48))

    def receive(data, who):
        g.cpu.mem_write(position, data)
        g.run(0x1FFFF4, position, who)

    action(16, 0x8000)
    g.run(0x1FED90, packet, a, 0)
    for who in (peer, other):
        g.run(0x1FF308, packet, who)
    assert raw(peer) == 100
    enhanced = snapshot()
    receive(enhanced, peer)
    toggle(False)
    assert raw(a) == 136 and raw(peer) == 173 and raw(other) == 100
    receive(snapshot(), peer)
    receive(enhanced, peer)
    assert raw(peer) == 100
    toggle(True)
    action(1, 0)
    tick(1799.)
    assert raw(a) == 100 and not g.get(a + 13104)
    g.run(g.hooks[0x119EE7C], a)
    assert raw(a) == 173
    g.exit_controller(update, a)
    assert raw(a) == 100
    print("GU: native gauge, refresh, expiry, exit, absent/late 07, toggle and stale peer snapshots passed")


if __name__ == "__main__":
    sdk, elf, dat = map(Path, sys.argv[1:])
    use_sdk(style, sdk)
    source(elf, dat)
    check()
