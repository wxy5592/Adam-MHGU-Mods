"""GU 1.4 ARM replay of 4197's blade, 4198's private boost PEL, and MGV1.

Uses the matching controller ELF only to supply a synthetic meter, decode
remote pose samples and drive BoostEffects::advance. Equipment, MGV1,
controller clocks, bank selection, layer indices and part masks run in the
loaded NROs. No real save, renderer, network or installed mods are used.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

from unicorn import UC_HOOK_CODE, arm_const as arm

PLUGINS = Path(__file__).resolve().parents[2]
ROOT = PLUGINS.parent
sys.path[:0] = [str(PLUGINS / p / "tests") for p in
                ("paired-weapons", "zin-weapons", "switch-axe-extreme", "stygian-spike")]
import stock_lights as lights
import stock_locate
from standard import use_sdk
from verify_weapon_day import symbol
from verify import install_fake_heap

BASE = 0x9200000
FINISH = 0x88F62C
PRELOAD = 0x29B7D4
BANKS = (r"effect\frontier_ms\particles", r"effect\frontier_ms\ecl4198")
IDENTITY = struct.pack("<16f", 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)
VALID = 1 << 16


def profile(item):
    box = {"next_id": 2, "equipped": 1, "instances": {"1": {"equipment": item, "upgrade": 0}}}
    return json.dumps({"version": 2, "slot": 0, "data": {"equipment_box": box}}).encode()


def start(style, blob, nx, paths, reverse, baseline):
    g = style.boot(blob, profile(4198), order=())
    install_fake_heap(g)
    g.put(0x188C76C, style.MANAGER)
    sites = {0x16DB68, FINISH, 0x3066FC}
    g.inline_hooks |= sites
    g.grid_hooks |= sites
    for category in ("weapon/w16", "weapon/w17", "patches"):
        for file in (nx / "table/equipment" / category).glob("*.json"):
            g.romfs["app:/nativeNX/" + file.relative_to(nx).as_posix()] = file.read_bytes()

    original = g.hook
    requested = set()

    def hook(ret, pc, dst, saved):
        assert pc < 0x9000000 and all(abs(pc - old) >= 8 for old in requested), hex(pc)
        requested.add(pc)
        return original(ret, pc, dst, saved)

    g.hook = hook
    entries = [g.load(p, 0x9000000 + n * 0x200000) for n, p in enumerate(paths)]
    if reverse:
        entries.reverse()
    # The previous release still performs its optional read-only NRO scan.
    stock_locate.install(g)
    for event in ("forge_onLoad", "forge_onInit"):
        for ex in entries:
            if event in ex:
                g.run(ex[event], style.MANAGER)
    calls = []
    state = None
    if not baseline:
        api = style.api_for(g, b"frontier::MagnetVisualV1", b"MGV1")
        state, register, preload = struct.unpack("<3I", g.cpu.mem_read(api, 12))
        assert all(BASE <= pc < BASE + paths[1].stat().st_size for pc in (state, register, preload))

        def observe(cpu, *_):
            calls.append(tuple(cpu.reg_read(reg) for reg in
                               (arm.UC_ARM_REG_R0, arm.UC_ARM_REG_R1, arm.UC_ARM_REG_R2)))

        listener = g.cpu.hook_add(UC_HOOK_CODE, observe, begin=register, end=register)
    for _ in range(2):
        for ex in entries:
            if "forge_onUpdate" in ex:
                g.run(ex["forge_onUpdate"], style.MANAGER)
    if not baseline:
        g.cpu.hook_del(listener)
        [(template, name, matches)] = calls
        assert g.string(name) == BANKS[1] and template and matches
        assert not g.run(register, template, name, matches)  # duplicate registration
        assert not g.run(register, 0, name, matches)
        assert not g.run(register, template, 0, matches)
        assert g.run(state, 0) == 0 and g.run(state, g.alloc(14200)) == 0
    assert not any("registration failed" in msg.lower() for _, msg in g.logs), g.logs
    assert {PRELOAD, FINISH, lights.EVENT} <= requested
    style.select_character(g, 0)
    return g, state, requested


class Scene:
    def __init__(self, g, elf):
        self.g = g
        self.manager = g.alloc(40032)
        g.put(0x1885B58, self.manager)
        self.local = self.hunter(0)
        self.peer = self.hunter(1)
        self.packet = g.alloc(1472)
        g.put(0x18843F0, g.alloc(0x16280))
        g.put(self.packet + 8 + 28, 7)
        # Independent melee weapons can use the native great sword category.
        # The actual weapon type belongs to the registered equipment record.
        g.cpu.mem_write(self.packet + 8 + 1236, b"\0")
        g.stub(0x22D8B4, lambda _, slot, *rest: slot == 1)
        g.stub(g.originals[0x26E600], lambda dst, src, *_:
               g.cpu.mem_write(dst, bytes(g.cpu.mem_read(src, 1376))))
        g.stub(0x13EFE3C, lambda dst, src, n, *_: g.cpu.mem_write(dst, bytes(g.cpu.mem_read(src, n))))
        for pc in (0x26E580, 0x4D31E8, 0x4D399C, 0x26FC24, 0xE174C, 0x561F44, 0x2861C4,
                   0x3F8398, 0x53A058):
            g.stub(pc, lambda *_: 0)
        g.stub(g.originals[lights.EVENT], lambda *_: 1)
        g.stub(g.originals[FINISH], lambda *_: 5)
        g.stub(g.originals[PRELOAD], lambda *_: 7)
        self.meters = BASE + symbol(elf, b"6magnet7MAGNETS")
        self.poses = BASE + symbol(elf, b"6motion5POSES.llvm")
        self.boosts = BASE + symbol(elf, b"6magnet6boosts")
        self.local_pose = BASE + symbol(elf, b"6motion10local_pose")
        self.decode_mode = BASE + symbol(elf, b"4peer11decode_mode")
        self.decode_position = BASE + symbol(elf, b"4peer15decode_position")
        self.advance = BASE + symbol(elf, b"2fxNtB5_12BoostEffects7advance")

    def hunter(self, slot):
        g = self.g
        actor, part, mesh, vt, dti, joints, table = (
            g.alloc(n) for n in (14200, 5500, 256, 2224, 32, 54 * 160, 256))
        g.cpu.mem_write(vt, bytes(g.cpu.mem_read(0x174D838, 2224)))
        equipment = self.manager + (1500 + 1376 * slot if slot else 124)
        for a, b in (
            (self.manager + 28 + 4 * slot, actor), (actor, vt), (actor + 5060, equipment),
            (actor + 5068, 1), (actor + 5104, 1), (actor + 9120, part), (actor + 5064, slot),
            (part, 0x1752088), (part + 48, actor), (part + 240, mesh), (dti + 16, 0x1886BB8),
            (part + 1172, joints), (part + 1176, table),
        ):
            g.put(a, b)
        # A deterministic open pose for the wk580 fold callback. Use identical
        # joint bases in both cases and compare the resulting child transform.
        g.cpu.mem_write(table, bytes(range(54)))
        for i in range(54):
            g.cpu.mem_write(joints + i * 160 + 16, IDENTITY)
            g.cpu.mem_write(joints + i * 160 + 145, b"\3")
        g.cpu.mem_write(part + 272, b"\xff" * 64)
        g.cpu.mem_write(actor + 5, b"\1")  # accepted, no longer waiting to start
        g.cpu.mem_write(actor + 4177, bytes([slot]))
        g.cpu.mem_write(actor + 10057, b"\1")
        g.cpu.mem_write(actor + 9478, struct.pack("<4H", 16, 0, 0x8000, 0))
        g.cpu.mem_write(part + 28, struct.pack("<f", 1.))
        for off, fn in ((20, lambda *_: dti), (376, lambda *_: g.cpu.mem_read(actor + 10057, 1)[0]),
                        (192, lambda *_: 0)):
            lights.virtual(g, vt, off, fn)
        return actor

    def equip(self, actor, item, native=0):
        g = self.g
        if actor == self.peer:
            g.put(self.manager + 32, 0)
            g.cpu.mem_write(self.packet + 8 + 1236, bytes([native]))
            g.put(self.packet + 1400, 0x98000000 | (item << 1))
            g.run(0x202894, 0, self.packet, 1)
            g.run(g.hooks[0x26E600], g.get(actor + 5060), self.manager + 7004 + 1376)
            g.put(g.get(actor + 5060) + 1292, actor)
            g.put(self.manager + 32, self.peer)
        else:
            assert actor == self.local
            g.files[lights.style.SAVE] = profile(item)
            lights.style.select_character(g, 0)
        g.cpu.mem_write(g.get(actor + 5060) + 1236, bytes([native]))
        self.model(actor, {4197: "wk580", 4198: "m06", 4194: "m05", 4356: "tonfa"}[item])

    def model(self, actor, name, materials=None):
        g = self.g
        part = g.get(actor + 9120)
        mesh = g.get(part + 240)
        g.cpu.mem_write(mesh + 8, (lights.PREFIX + name).encode() + b"\0")
        g.put(part + 252, materials or (8 if name == "wk580" else 7))
        g.put(part + 1168, 54 if name == "wk580" else 11)

    def pose(self, actor, mode, bits, action=0, drawn=True):
        g = self.g
        g.cpu.mem_write(actor + 10057, bytes([drawn]))
        g.cpu.mem_write(actor + 9478, struct.pack("<4H", 16, 0, 0x8000 + action, 0))
        if actor == self.peer:
            g.run(self.decode_mode, actor, mode)
            g.run(self.decode_position, actor, bits << 8 | 0xFF)
        else:
            # Initialize through HPT1. Only the test fixture writes the local
            # slot in this build, with owner and getter checks on both sides.
            g.run(self.boosts, actor)
            g.run(self.local_pose, actor)
            assert g.get(self.meters) == actor == g.get(self.poses + 4)
            g.put(self.poses + 20, mode)
            for i in (0, 1):
                g.cpu.mem_write(self.meters + 0xB8 + i * 8, struct.pack("<If", bits >> i & 1, 300.))
            assert g.run(self.boosts, actor) == bits and g.run(self.local_pose, actor) & 255 == mode

    def blade(self, actor, charged):
        g = self.g
        part = g.get(actor + 9120)
        g.put(part + 272, 0x94ABDA80)
        assert g.run(g.hooks[FINISH], part) == 5
        assert g.get(part + 272) == 0x94ABDA81 | (1 << (6 if charged else 1)), (
            hex(g.get(part + 272)), charged, g.logs[-5:])
        return bytes(g.cpu.mem_read(g.get(part + 1172) + 160 * 13 + 16, 64))


class Particles:
    """Replace only GU's file acquisition and particle manager boundaries."""
    def __init__(self, scene):
        self.scene = scene
        g = scene.g
        res, vt, particle, handle, joint = (g.alloc(n) for n in (192, 128, 256, 24, 64))
        self.banks = [g.alloc(176), g.alloc(176)]
        self.requests, self.emitted = [], []
        for a, v in ((0x2126A64, res), (res, vt), (0x188A0D4, particle), (0x2126F48, g.alloc(88)),
                     (self.banks[0] + 80, 1), (self.banks[1] + 80, 0)):
            g.put(a, v)
        g.cpu.mem_write(joint, IDENTITY[:48] + struct.pack("<4f", 100, 90, 120, 1))

        def load(_, kind, name, flags):
            path = g.string(name)
            if path not in BANKS:
                return 0
            assert kind == 0x1889FDC and flags in (1, 2)
            self.requests.append((path, flags))
            return self.banks[BANKS.index(path)]

        def acquire(mgr, lib, flag, _):
            assert mgr == particle and not flag and lib in self.banks
            g.put(handle + 4, self.banks.index(lib) + 1)
            return handle

        def spawn(mgr, unit, which, mode):
            selector = g.get(g.cpu.reg_read(arm.UC_ARM_REG_SP))
            assert mgr == particle and mode == 1 and which in (1, 2)
            xyz = struct.unpack("<3f", g.cpu.mem_read(unit + 304, 12))
            self.emitted.append((which, selector, xyz))
            return 1

        lights.virtual(g, vt, 48, load)
        parts = [g.get(actor + 9120) for actor in (scene.local, scene.peer)]
        for pc, cb in ((0xC1628, lambda a, j, *_: joint if a in parts and j == 4 else 0),
                       (0x3268D8, acquire), (0x3288C4, lambda n, *_: g.alloc(n)),
                       (0x328900, lambda *_: 0), (0x3267D0, spawn), (0x326C78, lambda *_: 0)):
            if pc in g.traps:
                g.cpu.hook_del(g.traps.pop(pc))
            g.stub(pc, cb)

    def emit(self, actor, mode, dim, active=True, attached=True):
        g = self.scene.g
        local = actor == self.scene.local
        state = g.alloc(128)
        g.cpu.mem_write(state, bytes(128))
        g.put(state + 4, 4)  # empty Vec, aligned non-null sentinel
        self.emitted.clear()
        frames, = struct.unpack("<I", struct.pack("<f", 42. if local else 54.))
        g.run(self.scene.advance, state, actor, g.get(actor + 4180) & 255, frames,
              mode, int(active) << mode, int(local))
        start = 174 if mode else 168
        pulse = 166 if mode else 164
        selectors = list(range(start, start + 6))
        if local:
            selectors = list(range(146, 164)) + selectors + [pulse, pulse + 1]
        if not active or not attached:
            selectors = []
        actual = [(bank, selector) for bank, selector, _ in self.emitted]
        expected = [(2, i - 146) if dim else (1, i) for i in selectors]
        assert actual == expected, (actual, expected, self.requests, g.logs[-4:])
        return [xyz for _, _, xyz in self.emitted]


def check_blade(scene, actor, state):
    g = scene.g
    other = scene.peer if actor == scene.local else scene.local
    cold = hot = None
    for mode in (0, 1):
        for bits in (0, 1, 2, 3):
            scene.pose(actor, mode, bits)
            scene.pose(other, mode, bits ^ 3)
            if state:
                assert g.run(state, actor) == VALID | (mode << 8) | bits
                assert g.run(state, other) == VALID | (mode << 8) | (bits ^ 3)
            on = bool(state and bits & (1 << mode))
            pose = scene.blade(actor, on)
            if on:
                hot = hot or pose
                assert pose == hot and pose != cold
            else:
                cold = cold or pose
                assert pose == cold
    # These actions temporarily borrow slash appearance during hammer play.
    for action in (94, 98, 99):
        scene.pose(actor, 1, 1, action)
        if state:
            assert g.run(state, actor) == VALID | 1
        # 94 independently opens the blade on a magnetic action.
        scene.blade(actor, bool(state) or action == 94)
    scene.pose(actor, 0, 0, action=39)
    assert scene.blade(actor, True) != cold  # existing action-held light
    scene.pose(actor, 0, 1, drawn=False)
    assert scene.blade(actor, False) == cold
    if state:
        assert not g.run(state, actor)
    scene.pose(actor, 0, 1)
    if state:
        for native in (16, 0):
            scene.equip(actor, 4197, native=native)
            scene.pose(actor, 0, 1)
            assert g.run(state, actor) == VALID | 1
            scene.blade(actor, True)


def check_particles(scene, fx, actor, state):
    g = scene.g
    part = g.get(actor + 9120)
    for mode in (0, 1):
        scene.pose(actor, mode, 1 << mode)
        g.put(fx.banks[1] + 80, 0)  # not yet loaded
        stock = fx.emit(actor, mode, False)
        g.put(fx.banks[1] + 80, 1)
        assert fx.emit(actor, mode, bool(state)) == stock
        fx.emit(actor, mode, False, active=False)
        for name, count in (("m06", 5), ("m06", 16), ("m05", 7)):
            scene.model(actor, name, count)
            assert fx.emit(actor, mode, False) == stock
        scene.model(actor, "m06")
        g.put(part + 48, 0)
        # With no parent, GU cannot obtain the joint for either bank.
        fx.emit(actor, mode, False, attached=False)
        g.put(part + 48, actor)
        g.put(fx.banks[1] + 80, 0x51)  # failed resource
        assert fx.emit(actor, mode, False) == stock
        g.put(fx.banks[1] + 80, 1)
        assert fx.emit(actor, mode, bool(state)) == stock


def replay(style, blob, nx, paths, elf, reverse, baseline):
    g, state, sites = start(style, blob, nx, paths, reverse, baseline)
    scene = Scene(g, elf)
    local, peer = scene.local, scene.peer
    scene.equip(local, 4198)
    scene.equip(peer, 4197)
    fx = Particles(scene)
    if state:
        assert not g.run(state, peer)  # No decoded peer pose yet.
    if not reverse:
        assert g.run(g.hooks[PRELOAD], local) == 7
        assert ((BANKS[1], 2) in fx.requests) == bool(state), fx.requests
    for eclipse, dragon in ((local, peer), (peer, local)):
        if dragon == local:
            scene.equip(local, 4197)
            scene.equip(peer, 4198)
        check_blade(scene, dragon, state)
        check_particles(scene, fx, eclipse, state)
        # Expose a convincing model on the wrong equipment. The EEF1
        # identity must win even when the other hunter has the real item.
        scene.pose(dragon, 0, 1)
        scene.model(dragon, "m06")
        fx.emit(dragon, 0, False)
        scene.model(dragon, "wk580")
        scene.pose(eclipse, 1, 2)
        scene.model(eclipse, "wk580")
        scene.blade(eclipse, False)
        scene.model(eclipse, "m06")
        # Run 4198's ordinary EEF1 part update. No double flame after
        # sheathing, even when the controller still holds both boosts.
        part = g.get(eclipse + 9120)
        for drawn, last in ((True, 37), (False, 109)):
            scene.pose(eclipse, 0, 3, drawn=drawn)
            g.run(g.hooks[lights.EVENT], part, eclipse, 16)
            mask = int.from_bytes(g.cpu.mem_read(part + 272, 64), "little")
            assert mask & (1 << last) and mask & 1 and bool(mask & (1 << 109)) != drawn, hex(mask)
    assert all(flags == 2 for path, flags in fx.requests if path == BANKS[1])
    assert any(path == BANKS[1] for path, _ in fx.requests) == bool(state)
    if state and any(p.name == "tonfa.nro" for p in paths):
        for actor in (local, peer):
            scene.equip(actor, 4356)
            scene.pose(actor, 0, 1)
            scene.model(actor, "wk580")
            assert not g.run(state, actor), "W17 has the same native class but is not W16"
            scene.blade(actor, False)
            scene.equip(actor, 4197)
            scene.pose(actor, 0, 1)
            assert g.run(state, actor) == VALID | 1
            scene.blade(actor, True)
        print("Local and remote W16 -> W17 -> W16 with native cEquip category 0 passed")
    scene.equip(peer, 4194)
    scene.pose(peer, 1, 3)
    scene.model(peer, "m06")
    fx.emit(peer, 1, False)
    scene.model(peer, "wk580")
    scene.blade(peer, False)
    g.put(scene.manager + 32, 0)
    if state:
        assert not g.run(state, peer)
    print("Previous primary bank" if baseline else "MGV1 with private bank",
          "reverse", reverse, "4197 local/peer, 4198 local/peer, profile swap, fallback,",
          len(sites), "GU hooks, no private detours")
    return sites


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("--magnet-build", type=Path, required=True)
    parser.add_argument("--weapons", type=Path, required=True, help="Weapon mod containing romfs")
    parser.add_argument("--companion", type=Path, required=True, help="Controller mod containing romfs")
    parser.add_argument("--baseline", action="store_true", help="Expect old controller fallback")
    parser.add_argument("--cross-weapon", action="store_true", help="Load Tonfa and test a real W17 swap")
    args = parser.parse_args()
    style = use_sdk(args.sdk)
    nx = args.weapons / "romfs/nativeNX"
    controller = args.companion / "romfs/nativeNX/plugins/magnet_spike.nro"
    assert controller.read_bytes() == (args.magnet_build / controller.name).read_bytes()
    elf = args.magnet_build / "target/armv7a-none-eabi/release/libmagnet_spike.so"
    paths = [args.sdk, controller, *(nx / "plugins" / (name + ".nro") for name in
             ("stygian_spike", "alatreon_fold", "eclipse_carry", "fatalis_gaze", "zin_refresh"))]
    if args.cross_weapon:
        paths.append(controller.with_name("tonfa.nro"))
    for path in [*paths, elf]:
        print(path.name, sha256(path.read_bytes()).hexdigest())
    blob = (ROOT / "mhgu/main.elf").read_bytes()
    normal = replay(style, blob, nx, paths, elf, False, args.baseline)
    reverse = replay(style, blob, nx, paths, elf, True, args.baseline)
    assert normal == reverse, sorted(map(hex, normal ^ reverse))


if __name__ == "__main__":
    main()
