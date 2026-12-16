"""Vita and GU 1.4 Switch Axe 97/1 bursts and 97/2 defensive absorption."""
from pathlib import Path
import struct
import sys
import zlib
from unicorn import arm_const as arm

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_weapon_day import (
    ROOT, REPO, BUILD, AXE, AXE_BASE, FLAVOR, FLAVOR_BASE, symbol, Machine, MEM,
    MANAGER, api_for, boot, character_save, hunters, load_registered_style,
    select_character, setup_controller,
)
from verify_style import quest_entries
sys.path.insert(0, str(REPO / "tools"))
from mhfz_dat import load_dat

STUN = 30
STATES = [(60, 1), (63, 2), (75, 5), (85, 4), (86, 3)]


def source(vita, dat):
    data = load_dat(dat)
    word = lambda i: struct.unpack_from("<I", data, i)[0]
    ptr = word(word(0xA8C) + 28)
    assert ptr == 0xC7A004
    amounts = struct.unpack_from("<5I", data, ptr)
    assert amounts == (30, 20, 70, 20, 10)
    n, start = struct.unpack_from("<II", data, word(0x614) + 12 * 8)
    rows = []
    for state in range(n):
        count, table = struct.unpack_from("<II", data, start + 24 * state + 16)
        for i in range(count):
            event, ident = struct.unpack_from("<HH", data, table + i * 12 + 8)
            if event == 5:
                rows.append((state, ident))
    assert rows == STATES + [(177, 1), (177, 3)]
    sdt = (ROOT / "target/assets/switch_axe.fsaa").read_bytes()
    base = sdt.index(b"SAFX") + 4
    assert all(sdt[base + i * 40 + 33] == 0 for i in range(6))
    m = Machine(vita, True)
    hunter, hit, bank, directory, sizes, table = [MEM + i * 0x10000 for i in range(1, 7)]
    m.put(0x82BB48C0, bank)
    m.put(bank + 0x984, sizes)
    m.put(sizes + 18, 5)
    m.put(bank + 0xA88, directory)
    m.put(directory + 28, table)
    m.c.mem_write(table, data[ptr:ptr+20])
    m.c.mem_write(hunter, b"\x01")
    m.put(hit + 172, hunter)
    m.trap(0x816D699A, lambda actor, category, param, _: int(enabled and
           (actor, category, param) == (hunter, 97, 1)))
    for ident, bonus in enumerate(amounts, 1):
        m.put(hit + 4, 107 | ident << 16)
        for enabled, extra in ((False, 0), (True, bonus)):
            for initial in (0, 5, 250):
                m.c.mem_write(hit + 137, bytes([initial]))
                m.c.reg_write(arm.UC_ARM_REG_R5, hit)
                m.c.reg_write(arm.UC_ARM_REG_SP, MEM + 0x3FF000)
                m.c.emu_start(0x81164A7D, 0x81164AC6, count=200)
                assert m.c.mem_read(hit + 137, 1)[0] == min(255, initial + extra)
    print("FZ 97/1: six states, five 107 rows, inactive, additive and clamp passed")
    params = word(0xAA0)
    assert params == 0xC79F80 and struct.unpack_from("<3h", data, params + 12) == (10, 300, 15)
    m.put(bank + 0xA9C, table)
    m.c.mem_write(table, data[params:params + 18])
    m.trap(0x818173BE, lambda *_: 12)
    m.trap(0x816D699A, lambda actor, category, param, _: int(enabled and
           (actor, category, param) == (hunter, 97, 2)))
    m.trap(0x818184E8, lambda *_: monster)
    changes = []
    m.trap(0x8183F288, lambda p, hp, route, _: changes.append((p, hp, route)) or 0)
    for enabled in (True, False):
        assert m.call(0x81147200, hunter) == 10 * enabled
        for monster in (True, False):
            for chip in (0, 35, 100):
                changes.clear()
                m.call(0x81147238, hunter, chip)
                delta = -max(15, chip * 3 // 10) & 0xffffffff
                assert changes == ([(hunter, delta, 0)] if monster and enabled else [])
    print("FZ 97/2: half-angle, owner check, zero and nonzero chip recovery passed")
    return amounts


def replay(sdk, amounts):
    g = boot((REPO / "mhgu/main.elf").read_bytes(), character_save({8: 13}), order=())
    g.put(0x188C76C, MANAGER)
    sites = {0x5B91E8, 0x1781E4, 0x71808C, 0x2AD290, 0x16C0C8, 0x178864,
             0x178038, 0x1748B0, 0x29B8D4, 0x27A864, 0x57F558, 0x307F20,
             0x281F00, 0x2B76D4}
    g.inline_hooks |= sites
    g.grid_hooks |= sites | {0x2AD288, 0x16C0C0, 0x17885C}

    sys.path.append(str(Path(__file__).resolve().parents[2] / "paired-weapons/tests"))
    import components
    components.prepare(g)
    def load(path, base):
        exports = g.load(path, base, {"mhgu_sdk_runtime_wait_for_host": lambda *_: 0})
        for name in ("forge_onLoad", "forge_onInit", "forge_onUpdate"):
            if name in exports:
                g.run(exports[name], MANAGER)

    load(sdk, 0x9000000)
    select_character(g, 0)
    tick = g.style_update(load_registered_style(g, AXE, base=AXE_BASE))
    actor, eq, remote = hunters(g)
    g.cpu.mem_write(eq + 1236, b"\x08")
    g.put(g.get(0x1885B58) + 32, remote)
    inputs, packet = g.alloc(40), g.alloc(192)
    set_action = setup_controller(g, actor)
    g.cpu.hook_del(g.traps.pop(0x53A06C))
    g.stub(0x53A06C, lambda who, _, clip, __:
           g.cpu.mem_write(who + 1204, struct.pack("<H", clip & 65535)) or 1)
    g.stub(0x2B6E5C, lambda *_: set_action(1, 0))
    g.stub(0x2A69DC, lambda *_: 0)
    g.stub(g.originals[0x1FED90], lambda *_: 0)
    g.stub(0x13EFDC4, lambda dest, n, *_: g.cpu.mem_write(dest, bytes(n)))
    g.stub(0x887648, lambda *_: 0)
    g.stub(0x887660, lambda *_: 0)
    g.stub(0x16B920, lambda *_: 1)
    shape, mgr, vt, loader = [g.alloc(n) for n in (128, 32, 64, 4)]
    g.put(shape + 80, 1)
    g.put(mgr, vt)
    g.put(vt + 48, loader)
    g.put(0x2126A64, mgr)
    g.stub(loader, lambda _, kind, *__: shape if kind == 0x1857810 else 0)
    hdp = next(zlib.decompress(b) for name, kind, b in quest_entries("w08.arc")
               if kind == 0x4E2EF008 and name.endswith(b"pl_we08_hitdata"))
    data, obj, vt = g.alloc(len(hdp)), g.alloc(112), g.alloc(72)
    g.cpu.mem_write(data, hdp)
    g.put(obj, vt)
    g.put(vt + 64, 0x270D8C)
    g.put(vt + 68, 0x270D98)
    g.put(obj + 100, data)
    g.put(obj + 104, data + 16)
    for p in (actor, remote):
        g.put(p, 0x174D838)
        g.put(p + 240, g.alloc(128))
        g.put(p + 12696, obj)
        g.put(p + 12700, shape)
        g.cpu.mem_write(p + 1284, struct.pack("<f", 180.))
        g.cpu.mem_write(p + 28, struct.pack("<f", 2.))
        g.cpu.mem_write(p + 5088, struct.pack("<f", 900.))
        for hand in (12320, 12504):
            g.run(0x1687A8, p + hand)
    playback = AXE_BASE + symbol(ROOT / BUILD / "libswitch_axe_extreme.so", b"4peer8PLAYBACK")
    receive, decode = g.get(playback), g.get(g.get(playback + 8) + 4)

    def play(p, state, bits=None):
        hit = p + 12504
        g.cpu.mem_write(hit + 86, b"\x7f")
        if p == actor:
            set_action(16, 0x8000 + state)
        else:
            g.cpu.mem_write(p + 9478, struct.pack("<H2xH", 16, 0x8000 + state))
            g.cpu.mem_write(p + 5, b"\0")
            g.run(decode, p, bits)
        for frame in ([0] if state in (60, 63) else [0, 144]):
            g.cpu.mem_write(p + 1280, struct.pack("<f", frame))
            if p == actor:
                g.run(tick, p, inputs)
            else:
                g.run(receive, p, state)
        assert g.get(hit + 12) == p and g.half(hit + 56) > 0
        return g.cpu.mem_read(hit + 86, 1)[0]

    base = {state: play(actor, state) for state, _ in STATES}
    load(FLAVOR / "paired_weapons.nro", FLAVOR_BASE)
    query = g.get(api_for(g, b"frontier::WeaponFlavorV1", b"WFL1"))
    setter = FLAVOR_BASE + symbol(FLAVOR / BUILD / "libpaired_weapons.so", b"flavor_set")
    assert not g.run(query, STUN)
    for state, ident in STATES:
        for active in (True, False):
            assert g.run(setter, STUN, active)
            expected = base[state] + amounts[ident - 1] * active
            got = play(actor, state)
            assert got == expected, (state, got, expected)
            g.put(packet + 16, 0)
            g.run(g.hooks[0x1FED90], packet, actor, 0)
            bits = g.get(packet + 16) >> 16 & 15
            assert bits & 8 and ((bits & 3) == 3) == active
            assert g.run(setter, STUN, not active)
            assert play(remote, state, bits & 7) == expected
            assert play(remote, state, 255) == base[state]
    print("GU 97/1: off, all five releases, peer snapshot, old sender and no provider passed")
    assert g.run(setter, STUN, 0)
    g.cpu.hook_del(g.traps.pop(0x283238))
    g.put(actor + 5068, 1)
    g.stub(0x3A5ED0, lambda *_: 0)
    g.stub(0x2864D4, lambda *_: 0)
    g.stub(0x2864E0, lambda *_: 0)
    damage, special = g.alloc(4), g.alloc(4)
    for state in (89, 91):
        for active, monster, hp in ((False, True, 50), (True, False, 50), (True, True, 50),
                                    (True, True, 95), (False, True, 50)):
            assert g.run(setter, 31, active) and g.run(query, 31) == active
            g.exit_controller(tick, 0)
            set_action(16, 0x8000 + state)
            g.cpu.mem_write(actor + 5078, struct.pack("<3H", hp, 100, hp))
            g.put(actor + 1280, 0)
            g.run(tick, actor, inputs)
            limit = 18204 if active else 16384
            assert g.run(0x2F2BA0, actor, limit) == 1
            assert g.run(0x2F2BA0, actor, (-limit) & 0xffff) == 1
            assert not g.run(0x2F2BA0, actor, limit + 1)
            g.put(actor + 12820, 0x100)
            assert not g.run(0x2F2BA0, actor, 0)
            g.put(actor + 12820, 0x20)
            assert not g.run(0x2F2BA0, actor, 0)
            g.put(actor + 12820, 0)
            assert g.half(actor + 5078) == hp
            g.cpu.mem_write(actor + 12824, struct.pack("<HH", limit, 123 if monster else 65535))
            g.put(damage, 100)
            assert g.run(0x2F0670, actor, 0, damage, special) == 1 and g.get(damage) == 0
            expected = min(100, hp + 15) if active and monster else hp
            assert g.half(actor + 5078) == g.half(actor + 5082) == expected
            g.cpu.mem_write(actor + 1280, struct.pack("<f", 8.))
            g.run(tick, actor, inputs)
            result = state + 1 if monster else {89: 58, 91: 59}[state]
            assert g.half(actor + 9482) == 0x8000 + result, (state, active, monster, g.half(actor + 9482))
            assert g.half(actor + 5078) == expected
    print("GU 97/2: both stances, cone edges, rejected contacts, monster HP cap and fallback passed")


if __name__ == "__main__":
    sdk, vita, dat = map(Path, sys.argv[1:])
    replay(sdk, source(vita, dat))
