"""Compare the Vita absorption event with the Switch Axe and 07 release NROs."""
from pathlib import Path
import struct
import sys
from unicorn import UC_HOOK_CODE

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
sys.path.insert(0, str(ROOT.parent / "great-sword-extreme/tests"))
from verify_assets import Machine, MEM
from verify_style import (
    MANAGER, api_for, boot, character_save, hunters, load_registered_style,
    select_character, service, setup_controller,
)

AXE = ROOT / "dist/switch-axe-extreme/romfs/nativeNX/plugins/switch_axe_extreme.nro"
FLAVOR = ROOT.parent / "paired-weapons"
BUILD = Path("target/armv7a-none-eabi/release")
DAY = 2
AXE_BASE, FLAVOR_BASE = 0x9200000, 0x9400000


def symbol(path, needle):
    """Find local test probes in the exact build ELF without exporting a game API."""
    so = path.read_bytes()
    offset, = struct.unpack_from("<I", so, 32)
    stride, count = struct.unpack_from("<HH", so, 46)
    sections = [struct.unpack_from("<10I", so, offset + i * stride) for i in range(count)]
    matches = []
    for _, kind, _, _, pos, length, link, _, _, size in sections:
        if kind != 2:
            continue
        strings = sections[link][4]
        for i in range(pos, pos + length, size):
            name, value = struct.unpack_from("<II", so, i)
            start = strings + name
            if needle in so[start:so.index(0, start)]:
                matches.append(value)
    result, = matches
    return result


def reference(path):
    """Run w12 event 16/4 with generated PC parameters and the original Vita math."""
    m = Machine(path, True)
    actor, data, bank, directory, params, hit = (MEM + 0x10000 * n for n in range(1, 7))
    m.put(0x82BB48C0, bank)
    m.put(bank + 2692, directory)
    m.put(directory + 24, params)
    m.c.mem_write(params, (ROOT / "target/assets/switch_axe.fsaa").read_bytes()[-150:])
    m.c.mem_write(actor + 3394, b"\x03")
    m.c.mem_write(actor + 3, b"\x0c")
    m.put(actor + 3344, hit)
    m.trap(0x81818BF8, lambda *_: data)
    m.trap(0x8182B54E, lambda *_: 1)
    m.trap(0x81869E3A, lambda *_: day)
    m.trap(0x8114690C, lambda _, effect, *__: int(effect == skill))
    results = {}
    for skill, base in ((0, 75), (302, 90), (303, 82), (304, 60)):
        for day in (0, 1):
            for monster in (0, 1):
                m.put(data + 516, 114)
                m.put(hit + 16, monster)
                m.call(0x8121C99C, actor, 4)
                light, = struct.unpack("<I", m.c.mem_read(data + 516, 4))
                assert light == 114 + base * (1 + day) * monster
                results[skill, day, monster] = light
    return results


def replay(sdk, expected, flavor_first):
    g = boot((REPO / "mhgu/main.elf").read_bytes(), character_save({8: 13}), order=())
    g.put(0x188C76C, MANAGER)
    sites = {0x5B91E8, 0x1781E4, 0x71808C, 0x2AD290, 0x16C0C8, 0x178864,
             0x178038, 0x1748B0, 0x29B8D4, 0x27A864, 0x57F558, 0x307F20,
             0x2B76D4, 0x281F00, 0x2E0874}
    g.inline_hooks = g.inline_hooks | sites
    g.grid_hooks = g.grid_hooks | sites | {0x2AD288, 0x16C0C0, 0x17885C}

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
    if flavor_first:
        load(FLAVOR / "paired_weapons.nro", FLAVOR_BASE)
    desc = load_registered_style(g, AXE, base=AXE_BASE)
    assert g.run(service(g)[1], 8) == 13
    actor, equipment, remote = hunters(g)
    g.cpu.mem_write(equipment + 1236, b"\x08")
    g.put(actor, 0x174D838)
    set_action = setup_controller(g, actor)
    g.put(actor + 240, g.alloc(128))
    inputs = g.alloc(40)
    tick = g.style_update(desc)
    hud = AXE_BASE + symbol(ROOT / BUILD / "libswitch_axe_extreme.so", b"6battle3HUD")
    g.stub(0x2B6E5C, lambda *_: set_action(1, 0))
    g.stub(0x2A69DC, lambda *_: 0)
    g.cpu.hook_del(g.traps.pop(0x283238))
    g.cpu.mem_write(actor + 5088, struct.pack("<f", 900.))
    g.cpu.mem_write(actor + 1284, struct.pack("<f", 180.))
    g.put(actor + 5068, 1)
    g.cpu.hook_del(g.traps.pop(0x2864C4))
    g.stub(0x2864C4, lambda _, candidate, *__: int(skill == candidate))
    damage, absorbed = g.alloc(4), g.alloc(4)

    def frame(n):
        g.cpu.mem_write(actor + 1280, struct.pack("<f", n))
        g.run(tick, actor, inputs)

    def check(stance, day, monster=True, drain=True):
        g.exit_controller(tick, 0)
        g.put(actor + 13100, 50)
        if drain:
            # Two real 18-point costs give Focus room to recover all 180 points.
            set_action(16, 0x8000 + 95)
            for n in (0, 78, 80):
                frame(n)
        set_action(16, 0x8000 + stance)
        frame(0)
        g.put(damage, 35)
        g.cpu.mem_write(actor + 12826, struct.pack("<H", 123 if monster else 0xFFFF))
        assert g.run(0x2F0670, actor, 0, damage, absorbed) == 1
        frame(8)
        action = stance + 1 if monster else {89: 58, 91: 59}[stance]
        assert g.half(actor + 9482) == 0x8000 + action
        assert g.half(hud) == (114 if drain else 150)
        source = {0: 0, 152: 302, 266: 302, 284: 302, 293: 302, 153: 304}[skill]
        light = min(300, expected[source, day, monster] + (0 if drain else 36))
        for n in (2, 8, 10):
            frame(n)
            assert g.half(hud) == light, (stance, day, monster, skill, n, g.half(hud), light)
            assert g.get(actor + 13100) == 50

    skill = 0
    if not flavor_first:
        check(89, False)  # 07 absent
        load(FLAVOR / "paired_weapons.nro", FLAVOR_BASE)
    query = g.get(api_for(g, b"frontier::WeaponFlavorV1", b"WFL1"))
    setter = FLAVOR_BASE + symbol(FLAVOR / BUILD / "libpaired_weapons.so", b"flavor_set")
    assert not g.run(query, DAY)
    for day in (1, 0):
        assert g.run(setter, DAY, day) and g.run(query, DAY) == day
        for stance in (89, 91):
            for skill in (0, 152, 266, 284, 293, 153):
                check(stance, day)
            skill = 152
            check(stance, day, drain=False)
            check(stance, day, monster=False)

    # Play the same success clips on another hunter. No local switch is
    # queried, even if the local character has enabled this weapon day.
    roster = g.get(0x1885B58)
    g.put(roster + 32, remote)
    g.put(remote, 0x174D838)
    g.put(remote + 240, g.alloc(128))
    g.cpu.mem_write(remote + 1284, struct.pack("<f", 180.))
    g.cpu.mem_write(remote + 28, struct.pack("<f", 2.))

    def play(who, _, clip, __):
        g.cpu.mem_write(who + 1204, struct.pack("<H", clip & 0xffff))
        return 1

    g.cpu.hook_del(g.traps.pop(0x53A06C))
    g.stub(0x53A06C, play)
    playback = AXE_BASE + symbol(ROOT / BUILD / "libswitch_axe_extreme.so", b"4peer8PLAYBACK")
    receive = g.get(playback)
    queries = []
    watch = g.cpu.hook_add(UC_HOOK_CODE, lambda *_: queries.append(True), begin=query, end=query)
    assert g.run(setter, DAY, 1)
    skill = 0
    queries.clear()
    before = g.get(hud)
    for action, clip in ((90, 1473), (92, 1472)):
        g.cpu.mem_write(remote + 5, b"\0")
        g.run(receive, remote, action)
        assert g.half(remote + 1204) == clip
        assert not queries and before == g.get(hud)
    check(89, True)
    assert queries
    g.cpu.hook_del(watch)
    # Keep the actual style selection, ARM prologue and return stack.
    g.cpu.mem_write(0x281f08,struct.pack("<II",0xecbd8b04,0xe8bd88f0))
    def move(cpu,*args):
        cpu.mem_write(actor+64,struct.pack("<3f",10.,20.,-5.))
    g.cpu.hook_add(UC_HOOK_CODE, move, begin=0x281f08, end=0x281f08)
    for state in (112,113,163,164):
        set_action(16,0x8000+state)
        for common,specific in ((0,0),(0,1),(1,1),(1,0)):
            assert g.run(setter,72,common) and g.run(setter,32,specific)
            g.cpu.mem_write(actor+64,bytes(12))
            g.run(0x281ef8,actor)
            x = 10 + (2*(common+specific) if state in (113,164) else 0)
            assert struct.unpack("<3f",g.cpu.mem_read(actor+64,12))==(x,20.,-x/2.)
    print("07: stationary and walking axe charge, 96/1 and 97/3 passed")
    assert not g.opened and not g.io_mount


if __name__ == "__main__":
    sdk, vita = map(Path, sys.argv[1:])
    expected = reference(vita)
    for first in (False, True):
        replay(sdk, expected, first)
    print("Vita and GU: both 07 load orders, absent/off, axe/sword, Focus/Slow, non-monster, cap and peer isolation passed")
