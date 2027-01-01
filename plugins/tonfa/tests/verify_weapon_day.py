"""Execute the w11 Vita weapon-day branches and compare with the shipped NROs."""
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "great-sword-extreme/tests"))
from verify_assets import Machine, MEM, arm


def reference(path):
    machine = Machine(path, True)
    c = machine.c
    actor, bank, parts, hit = (MEM + n * 0x10000 for n in range(1, 5))
    machine.put(0x823D43DC, 0x823D43E0)
    machine.put(0x82BB48DC, bank)
    machine.put(bank + 44, parts)
    machine.put(hit + 40, 0xffff)
    machine.trap(0x81849A84, lambda *_: 1)
    machine.trap(0x8168EF62, lambda *_: hit)
    machine.trap(0x8168E438, lambda *_: limit)

    def featured(weapon, *_):
        assert weapon == 11
        return day

    def run(start, stop):
        c.reg_write(arm.UC_ARM_REG_SP, MEM + 0x3ff000)
        c.emu_start(start | 1, stop, count=1000)
        assert c.reg_read(arm.UC_ARM_REG_PC) == stop

    machine.trap(0x81869F54, featured)
    machine.trap(0x81F8BF88, lambda *_: 0)
    machine.trap(0x8181D828, lambda who, duration, amount, _: payouts.append((duration, amount)))
    machine.trap(0x8184344C, lambda who, amount, *_: payouts.append(amount))
    for day in (0, 1):
        for limit in (17, 49, 123, 750, 65535):
            machine.put(actor + 2132, 0)
            machine.put(actor + 2092, 0)
            machine.call(0x816B24E8, actor, 0, 0, 1)
            assert struct.unpack("<H", c.mem_read(actor + 2132, 2))[0] == limit * (900 if day else 600) // 1000 // 15
            assert c.mem_read(actor + 2092, 1)[0] & 2
        c.reg_write(arm.UC_ARM_REG_R6, actor)
        c.reg_write(arm.UC_ARM_REG_R7, actor)
        run(0x816B1E3C, 0x816B1E58)
        assert struct.unpack("<H", c.mem_read(actor + 3352, 2))[0] == (900 if day else 600)
        payouts = []
        machine.put(actor + 3382, 0)
        run(0x816B3A54, 0x816B3A64)
        run(0x816B3C34, 0x816B35EE)
        assert payouts == [(900, 50 if day else 25), 30 if day else 15]
        assert c.mem_read(actor + 3382, 1)[0] & 1
    data = (ROOT / "target/assets/tonfa.ftfa").read_bytes()
    states = {}
    for state in range(153):
        count, ptr = struct.unpack_from("<II", data, 16 + 24 * state + 16)
        rows = [struct.unpack_from("<HH", data, ptr + 12 * i + 8) for i in range(count)]
        hits = {value for kind, value in rows if kind == 3}
        if hits & {12, 14, 27, 28}:
            states[state] = hits
    assert states == {i: ({27, 28} if i == 9 else {12, 14}) for i in (5, 9, 62, 66, 86)}
    print("Vita w11 day: timers, shared bleed/cut amount, attack, sharpening and PC event rows passed")


def load_settings(g):
    from verify_port import MANAGER, api_for
    sys.path.insert(0, str(ROOT.parent / "switch-axe-extreme/tests"))
    from verify_weapon_day import symbol
    folder = ROOT.parent / "paired-weapons"
    g.put(0x188C76C, MANAGER)
    base = 0x9400000
    sites = {0x5B91E8, 0x1781E4, 0x71808C, 0x2AD290, 0x16C0C8, 0x178864,
             0x178038, 0x1748B0, 0x29B8D4, 0x27A864, 0x57F558, 0x307F20}
    g.inline_hooks = g.inline_hooks | sites
    g.grid_hooks = g.grid_hooks | sites | {0x2AD288, 0x16C0C0, 0x17885C}
    sys.path.append(str(Path(__file__).resolve().parents[2] / "paired-weapons/tests"))
    import components
    components.prepare(g)
    exports = g.load(folder / "paired_weapons.nro", base, {"mhgu_sdk_runtime_wait_for_host": lambda *_: 0})
    for cb in ("forge_onLoad", "forge_onInit", "forge_onUpdate"):
        if cb in exports:
            g.run(exports[cb], MANAGER)
    query = g.get(api_for(g, b"frontier::WeaponFlavorV1", b"WFL1"))
    setter = base + symbol(folder / "target/armv7a-none-eabi/release/libpaired_weapons.so", b"flavor_set")

    return query, setter


def scenario(g, actor, monster, contact, hit, elapsed, damage, callbacks, set_action):
    from verify_port import verify_aftereffects
    encode = g.get(callbacks[b"StylePositionState"])
    set_action(16, 0x8005)
    assert g.run(encode, actor) & 255 <= 5
    query, setter = load_settings(g)

    def toggle(day):
        assert g.run(setter, 5, day) and g.run(query, 5) == day

    assert not g.run(query, 5)
    toggle(1)
    for state in (5, 9, 62, 66, 86, 57, 6):
        set_action(16, 0x8000 + state)
        assert (g.run(encode, actor) & 255 == 6) == (state not in (57, 6))
    set_action(1, 0)
    toggle(0)
    status = g.get(monster + 5160)
    g.cpu.mem_write(status + 23744, bytes([3]))
    g.cpu.mem_write(contact + 4, bytes([3]))
    elapsed(2)

    def arm(part, count):
        for _ in range(count):
            hit(36)
        if part == 0:
            # Remote detonator. The local switch is off.
            hit(0x8000 | 12)
        elif part == 7:
            # Migrate a remote, empowered ARM before the countdown ends.
            peer = g.alloc(14000)
            g.put(peer, g.get(actor))
            g.put(g.get(0x1885B58) + 32, peer)
            g.cpu.mem_write(peer + 4177, b"\1")
            g.cpu.mem_write(status + 424, b"\x08")
            g.cpu.mem_write(monster + 29728, b"\0")
            g.cpu.mem_write(monster + 29732, b"\1")
            packet = g.alloc(48)
            g.put(packet, 0x1741604)
            g.put(0x185A994, g.alloc(4))
            g.stub(0x49694, lambda *_: 0)
            g.cpu.mem_write(packet + 8, struct.pack(
                "<4BH2B4sIIHH4BIfI", 0, 1, 0, 9, 0, 4, 0, b"MHS1", 17,
                0x50080, 41, 1, 0, 0, 0, 0, 0x0102ffff, 100., 0))
            assert g.run(0x1F51F4, 0, packet, 1, 1) == 1
            elapsed(30, False)
            g.cpu.mem_write(monster + 29728, b"\1")
            elapsed(70)
            return
        else:
            toggle(1)
            g.cpu.mem_write(contact + 46, b"\1")
            hit(27)
            g.cpu.mem_write(contact + 46, b"\0")
            toggle(0)
        hit(14)
        elapsed(100)

    verify_aftereffects(g, actor, monster, contact, hit, elapsed, damage, None, True, arm)
    print("Tonfa NRO + 07: absent/off/on, remote arm, day snapshot, KO expiry, bleed/cut and sharpness passed")


def sigil_reference(path, source):
    sys.path.insert(0, str(ROOT.parents[1] / "tools"))
    from mhfz_dat import load_dat
    data = load_dat(source)
    ptr = lambda at: struct.unpack_from("<I", data, at)[0]
    ftfa = (ROOT / "target/assets/tonfa.ftfa").read_bytes()
    m = Machine(path, True)
    actor, work, root, params, table, gain, sigils, directory = (
        MEM + 0x10000 * n for n in range(1, 9))
    m.put(0x82BB48C0, root)
    m.put(root + 1632, params)
    m.put(root + 2408, gain)
    m.put(root + 16, directory)
    # PC has one fewer table entry here than Vita (+0x964 vs +0x968).
    counts = struct.unpack_from("<4H", data, ptr(16) + 912)
    assert counts == (51, 25, 4, 7) and ptr(0x964) + 7*4 == ptr(0x960)
    m.put(directory + 920, counts[3])
    m.put(root + 2716, table)
    # PC inserts an additional table before this directory entry.
    assert ptr(2720) == 0xc79f80 and ptr(ptr(2720)) == 0xc79fb0
    m.c.mem_write(table, data[ptr(2720):ptr(2720)+20])
    m.c.mem_write(sigils, data[ptr(0x72c)+152*32:ptr(0x72c)+153*32])
    m.c.mem_write(params + 1400, ftfa[-152:])
    assert ftfa[-208:-180] == data[ptr(0x964):ptr(0x960)]
    m.c.mem_write(gain, ftfa[-208:-180])
    m.c.mem_write(actor + 3, b"\x0b")
    m.c.mem_write(actor + 3394, b"\x03")
    m.put(work + 532, 1)
    m.trap(0x81818BF8, lambda *_: work)
    m.trap(0x8182E052, lambda _, style, *__: int(style == 8))
    m.trap(0x8182C996, lambda *_: rank)
    m.trap(0x81EC9188, lambda *_: level)
    m.trap(0x81EC987A, lambda *_: 0)
    m.trap(0x817C3E88, lambda row, *_: sigils if row == 152 else 0)
    m.trap(0x816D699A, lambda _, category, index, __: int(category == 94 and index == enabled))
    for enabled in (0, 1, 2):
        for rank in (0, 3, 4, 5):
            cells = 5 + int(rank >= 4)
            assert m.call(0x81EC96D8, actor) == cells
            assert m.call(0x81EC955A, actor) == 500 * cells
            for level in range(cells + 1):
                check_level(m, actor, work, level, enabled, cells)
        assert m.call(0x81ECA402, actor, 0) == (2867 if enabled == 2 else 4096)
        assert m.call(0x81ECA402, actor, 1) == 0
    print("Vita w11 C0..6, Hiden caps, 94/1 and 94/2, evade table, decay and resonance passed")


def check_level(m, actor, work, level, enabled, cells):
    for evade in (0, 1):
        m.put(work + 496, 0)
        base = 150 if evade else 47
        amount = m.call(0x81EC9936, actor, base, evade)
        before = base if evade else base * (1000, 1250, 1500, 2000, 2500, 3000, 4000)[level] // 1000
        assert amount == (before * 6 // 5 if enabled == 1 else before), (level, enabled, amount)
        timer = struct.unpack("<I", m.c.mem_read(work + 508, 4))[0]
        assert timer == (210 * level + 300 * (cells - level)) // cells * 4096


def gauges(g, actor, contact, callbacks, charge, dispatch_time, sprite, set_action, pad):
    from verify_port import verify_evade, evade_scene
    query, setter = load_settings(g)
    assert not g.run(query, 12) and not g.run(query, 13)
    def build():
        g.run(callbacks[b"StrikePart"], actor, contact)
    build()
    assert charge() == 48
    assert g.run(setter, 12, 1)
    build()
    assert charge() == 105
    for _ in range(9):
        build()
    assert charge() == 633, charge()
    verify_evade(g, actor, callbacks[b"StyleAttackPassV1"], evade_scene(g, actor), charge,
                 lambda: bool(g.run(g.get(callbacks[b"StylePositionState"]), actor) & 0x100),
                 expected_gain=180)
    for _ in range(40):
        build()
    assert charge() == 2500
    for on, group, slot, expected in ((0, 1, 0, 56), (1, 1, 0, 59),
                                      (1, 32, 3, 63), (0, 32, 3, 62)):
        assert g.run(setter, 13, on)
        set_action(1, 0)
        pad.poll(0)
        dispatch_time(3000)
        build()
        set_action(group, slot)
        pad.poll(0)
        dispatch_time(72)
        assert sprite(0) % 65 == expected, (on, slot, sprite(0))
    print("07 EX gain, dodge, cap, combo clock, guard slow rate and toggle passed")


if __name__ == "__main__":
    import os
    os.environ["MHGU_SDK"] = sys.argv[1]
    os.environ["MHFZ_ELF"] = sys.argv[2]
    sys.path.insert(0, str(ROOT / "tests"))
    from verify_port import replay
    reference(Path(sys.argv[2]))
    if len(sys.argv) == 4:
        sigil_reference(Path(sys.argv[2]), Path(sys.argv[3]))
        replay(gauge_test=gauges)
    replay(scenario)
