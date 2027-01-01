"""Replay w06 netPlAction send/receive and private playback in the ARM build.

Uses the stock GU 1.4 packet routines through the specified SDK and a four-slot
quest roster. In addition to verify_fire's fixtures, replace map, renderer,
motion playback, packet sequence and equipment refresh services. This exercises
the game packet in memory, without a transport, collision or monster authority.
"""

import argparse
import hashlib
import itertools
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_fire import BASE, ELF, REPO, ROOT, LightBowgun, fire_symbols
sys.path.insert(0, str(ROOT.parent / "great-sword-extreme/tests"))
from verify_style import MANAGER, SAVE, api_for, character_save, load_registered_style, select_character, service

NX = ROOT / "dist/light-bowgun-extreme/romfs/nativeNX"
VT = 0x174C694
SEND, RECV, DISPATCH = 0x1FED90, 0x1FF308, 0x282DA8
ROUNDS = (0, 1, 3, 6, 9, 15, 16, 17, 18)
COUNTS = (5, 5, 3, 3, 2, 5, 3, 3, 3)
SCALES = (.50, .45, .375, .375, .45, .35, .35, .35, .35)


class Network(LightBowgun):
    def __init__(self, main, sdk, nro):
        super().__init__(main)
        g = self.g
        g.put(g.run(g.get(VT + 20)) + 16, 0x1886BB8)
        # This checkout's SDK uses a V1 selection array. Current installed
        # builds serialize a sparse V2 map. Both fixtures are in RAM only.
        g.files[SAVE] = (b'{"version":2,"slot":0,"data":{"weapon_styles":{"6":{"selected":19}}}}'
                         if b"weapon_styles" in sdk.read_bytes() else character_save({6: 19}))
        g.inline_hooks = g.inline_hooks | {
            SEND, RECV, DISPATCH, 0x27C6A0, 0x27C6D4, 0x2AB670, 0x2B8178, 0x9FC3D8, 0x1FFFF4,
        }
        self.boot(sdk, 0x9000000)
        select_character(g, 0)
        print(nro.name, "SHA-256", hashlib.sha256(nro.read_bytes()).hexdigest())
        desc = load_registered_style(g, nro, base=BASE)
        self.update = g.style_update(desc)
        assert (g.get(desc), g.get(desc + 4), g.run(service(g)[1], 6)) == (19, 6, 19)
        assert all(pc in g.hooks for pc in (SEND, RECV, DISPATCH, 0x2B8178)), g.logs
        assert not any("LBG" in message for _, message in g.logs), g.logs
        self.roster = g.alloc(40032)
        self.packet = g.alloc(200)
        g.put(0x1885B58, self.roster)
        g.put(0x188CA48, g.alloc(128))
        for addr in (0x2AC690, 0x27C8F8, 0xE6890, 0x2827B4, 0x227B3C, 0x280548, 0x281B4C,
                     0xE174C, 0x282FD8, 0x2A2560, 0x2B76CC, 0x283238, 0x2A25A8,
                     0x2A5CE4, 0x2A8458, 0x27E608, 0x27F5D0, 0x2A309C, 0x3F8398):
            g.stub(addr, lambda *_: 0)
        for offset in (164, 884, 348, 508, 2056, 612, 1828, 1356, 1992):
            g.stub(g.get(VT + offset), lambda *_: 0)
        for addr in (0x2A2444, g.get(VT + 136)):
            g.stub(addr, lambda *_: 1)
        seq = itertools.count(1)
        g.stub(0x16B920, lambda *_: next(seq))
        for addr in (0x13EFDC4, 0x13EFDAC):
            g.stub(addr, lambda p, n, *_: g.cpu.mem_write(p, bytes(n)))
        self.clips = []
        g.stub(0x53A06C, self.motion)
        self.select()
        self.put(self.actor + 5078, "H", 100)
        self.put(self.actor + 4180, "B", 1)
        g.put(self.roster + 28, self.actor)
        self.peers = [self.hunter(i) for i in (1, 2, 3)]
        self.sender = self.hunter(1, register=False)
        self.inputs = g.alloc(48)
        self.process, self.position = g.alloc(48), g.alloc(64)
        g.put(self.process + 36, 1)
        g.put(self.sender + 5068, 1)
        g.put(self.sender + 9536, 1)
        g.stub(0x9FBA6C, lambda *_: 0)
        g.stub(g.trampolines[0x9FC3D8], lambda _, __, payload, ___:
               g.cpu.mem_write(self.position, bytes(g.cpu.mem_read(payload, 48))) or 1)
        g.stub(0x2E9D54, self.transition)

    def transition(self, actor, *_):
        g = self.g
        entry = g.get(g.get(g.get(actor + 9384) + 20))
        group, slot = self.get(g.get(entry + 8) + 100, "HH")
        self.put(actor + 9478, "H2xH", group, slot)
        self.put(actor + 5, "B", 0)
        return 1

    def hunter(self, i, register=True):
        g = self.g
        p = g.alloc(0x5000)
        g.cpu.mem_write(p, bytes(g.cpu.mem_read(self.actor, 0x5000)))
        eq = g.alloc(2048)
        g.cpu.mem_write(eq, bytes(g.cpu.mem_read(self.eq, 2048)))
        g.put(p + 5060, eq)
        g.put(p + 5068, 0)
        g.put(p + 240, g.alloc(100))
        self.put(p + 4177, "B", i)
        self.put(p + 28, "f", 2.0)
        self.put(p + 1292, "f", 1.0)
        g.put(p + 11128, 74)
        g.put(p + 11136, 0)
        g.put(p + 4, 0)
        if register:
            g.put(self.roster + 28 + 4 * i, p)
        return p

    def motion(self, actor, _, request, __):
        # Verify each actual request against the packaged bank. GU skeleton
        # playback is replaced with its packed-id result for later ticks.
        assert 0x10000 <= request < 0x20000
        clip = request & 0xFFFF
        bank, slot = divmod(clip - 1000, 100)
        data = (NX / f"player/mot/frontier_lbg/{bank}.lmt").read_bytes()
        assert 0 < int.from_bytes(data[8+slot*4:12+slot*4], "little") < len(data)
        self.clips.append((actor, clip))
        self.put(actor + 1204, "H", 0xF00 | slot)
        return 1

    def send(self, peer, state, index, loaded, yaw=0x3100, *, dispatch=True):
        g, p, s = self.g, self.packet, self.sender
        self.put(s + 4177, "B", self.get(peer + 4177, "B")[0])
        self.put(s + 9478, "H2xH", 16, 0x8000 + state)
        g.put(s + 11128, index)
        self.put(s + 11138, "B", loaded)
        g.put(s + 5280, yaw)
        g.put(self.roster + 28, s)
        g.run(SEND, p, s, 0)
        g.put(self.roster + 28, self.actor)
        assert self.get(p + 54, "HH") == (16, 0x8000 + state)
        assert g.half(p + 106) == index
        assert self.get(p + 12, "f")[0] == int(self.get(s + 5304, "f")[0])
        assert (g.get(p + 16) >> 16) & 15 == loaded & 15
        self.receive(peer, dispatch=dispatch)

    def receive(self, peer, *, dispatch=True):
        g, p = self.g, self.packet
        g.run(RECV, p, peer)
        assert self.get(peer + 9478, "H2xH") == self.get(p + 54, "HH")
        self.index = g.half(p + 106)
        assert g.get(peer + 11128) == self.index
        assert self.get(peer + 11138, "B")[0] == (g.get(p + 16) >> 16) & 15
        assert g.get(peer + 5280) == g.half(p + 50)
        assert g.get(peer + 5304) == g.get(p + 12)
        if dispatch:
            self.tick(peer)

    def tick(self, peer):
        stored = self.get(peer + 11138, "B")
        self.g.run(DISPATCH, peer)
        assert self.get(peer + 11138, "B") == stored
        assert self.counters() == (3, 9) and not self.callers and not self.debits

    def open(self, peer, pitch, yaw, *, dispatch=True):
        g, s = self.g, self.sender
        g.put(self.roster + 28, s)
        g.exit_controller(self.update, s)
        g.put(s + 11128, 1)
        self.put(s + 11136, "BxBxB", 5, 2, 4)
        self.put(s + 9478, "H2xH", 16, 100)
        self.put(s + 10057, "B", 1)
        g.put(s + 10068, 3)
        self.put(s + 5088, "ff", 1000., 1000.)
        g.put(s + 5280, yaw)
        g.put(s + 5304, 0)
        g.put(s + 12000, (pitch + g.half(s + 11994)) & 65535)
        # The normal stock launch has already completed on the sender.
        g.put(s + 4, 0x10200)
        assert g.run(self.update, s, self.inputs) == 0
        assert self.get(s + 9478, "H2xH") == (16, 0x8001)
        g.run(SEND, self.packet, s, 0)
        serial = g.get(self.packet + 16) >> 26
        assert serial and (g.get(self.packet + 16) >> 16) & 15 == 2
        # Move the sight after the lock. The periodic sample must still
        # contain the opening shot, not a fresh read of the live angles.
        g.put(s + 12000, 0x2100)
        g.run(0x200438, self.process, s)
        flags = g.get(self.position + 44)
        assert flags & (1 << 27) and (flags >> 8) & 63 == serial
        assert (flags >> 16) & 255 == 1
        value = ((flags >> 24) & 7) | ((flags & 15) << 3)
        expected = round((value - 63) * 16384 / 63)
        assert abs(expected - pitch) <= 131, (value, pitch, expected)
        g.put(self.roster + 28, self.actor)
        self.receive(peer, dispatch=dispatch)
        return bytes(g.cpu.mem_read(self.position, 48)), (expected & 65535, yaw, 0x100)

    def correction(self, peer, data):
        self.g.cpu.mem_write(self.position, data)
        self.g.run(0x1FFFF4, self.position, peer)
        self.empty()


def replay(t):
    g = t.g
    peer, second, third = t.peers
    for state in range(128):
        t.put(peer + 9478, "H2xH", 16, 0x8000 + state)
        assert g.run(0x1196918, peer) == 0
    aim = t.aim()
    t.send(peer, 1, 1, 3)
    t.empty()
    assert t.clips == [(peer, 1405)], t.clips
    t.send(peer, 26, 1, 2, 0x0042)
    t.check(aim, 1.3, actor=peer)
    t.receive(peer)
    t.empty()
    assert len(t.clips) == 2
    for state, power in ((77, 1.3), (69, 1.4), (80, 1.4), (71, 2.8)):
        t.send(peer, state, 1, 1, 0x0270)
        t.check(aim, power, actor=peer)
        t.receive(peer)
        t.empty()
    t.send(peer, 5, 1, 4)
    t.empty()
    t.send(peer, 1, 73, 15)
    t.send(peer, 72, 73, 14)
    t.check((0, aim[1], 0), 1.0, actor=peer)
    for state, clip in ((42, 1437), (75, 1438), (43, 1438), (74, 1437), (45, 1436)):
        before = len(t.clips)
        t.send(peer, state, 1, 2, 0x7130)
        t.receive(peer)
        t.empty()
        assert t.clips[before:] == [(peer, clip)]
        assert t.get(peer + 11138, "B") == (2,)
    print("PASS GU private action packets, chamber and shell fields, duplicate packet suppression")

    old, one = t.open(peer, -9845, 0x1320, dispatch=False)
    t.correction(peer, old)  # Before the first animation tick.
    t.tick(peer)
    newer, two = t.open(second, 3843, 0x6000)
    t.correction(second, newer)
    t.correction(second, old)  # Wrong serial even with the same opening action.
    t.send(peer, 26, 1, 1)
    t.check(one, 1.3, actor=peer)
    t.correction(peer, old)  # Late correction cannot spawn a shell.
    t.send(second, 69, 1, 1)
    t.check(two, 1.4, actor=second)
    t.send(peer, 50, 1, 0)
    t.check((0, one[1], 0), 0.78, actor=peer)
    for pitch in (-16384, 0, 16384):
        data, lock = t.open(third, pitch, 0x7000)
        t.correction(third, data)
        t.correction(third, data)
        t.send(third, 49, 1, 0)
        t.check(lock, 2.6, actor=third)
    # A different actor in the same roster slot must not inherit a lock.
    replacement = t.hunter(2)
    t.put(t.sender + 5304, "f", 50.9)
    t.send(replacement, 69, 1, 1)
    t.check(aim, 1.4, actor=replacement)
    print("PASS SDK position state: early/late pitch, stale stamp, independent peers, roster reuse")


def burst(t):
    # Replace WFL1 toggles only. The actual controller must detect a supported
    # row, enter a private group, run GU's rapid clock and debit once per group.
    g, a = t.g, t.actor
    dti, name, api, query = (g.alloc(n) for n in (40, 40, 4, 4))
    g.cpu.mem_write(name, b"frontier::WeaponFlavorV1\0")
    g.cpu.mem_write(dti + 32, b"WFL1")
    g.put(dti + 36, api)
    g.put(api, query)
    enabled = None
    g.stub(query, lambda bit, *_: int(bit == enabled))
    g.run(0x7AEDCC, dti, name, 0, 0, 0, 0, 0)
    g.put(a + 240, g.alloc(128))
    t.put(a + 10057, "B", 1)
    t.put(a + 28, "f", 1.)
    g.put(a + 10068, 3)
    t.put(a + 5088, "ff", 1000., 1000.)
    t.put(a + 1292, "f", 1.)

    def update(frame, press=False):
        t.put(a + 5328, "f", frame - 1)
        g.put(t.inputs + 16, 0x100010 if press else 0)
        return g.run(t.update, a, t.inputs)

    for row, index in enumerate(ROUNDS):
        n = COUNTS[row]
        enabled = None
        g.exit_controller(t.update, a)
        t.select(index, rapid=True, loaded=6, capacity=6)
        mode = 1 if index in (6, 9) else 0
        t.put(a + 9482, "H", 103 + mode)
        t.put(t.row + 8, "BBB", n + 1, int(SCALES[row] * 100), mode)
        g.put(a + 4, 0)
        assert update(1) == 0xFFFFFFFF
        enabled = 270 + row
        assert update(1) == 0
        aim = t.aim()
        total = 0
        for group in range(6):
            assert t.get(a + 9478, "H2xH") == (16, 0x8000 + 82 + group)
            assert t.get(a + 5, "BBB") == (1, 0, n + group - 1)
            for i in range(n + group):
                assert update(3) == 0
                t.empty()
                left = n + group - 1 - i
                assert update(4, left == min(2, n + group - 1)) == 0
                scale = .30 if index == 3 and total >= 16 else SCALES[row]
                t.check(aim, scale, first=i == 0)
                total += 1
                assert t.counters() == (5 - group, 9 if index == 0 else 8 - group)
                assert update(4) == 0
                t.empty()
                assert update(26) == 0
                t.empty()
        assert total == 6 * n + 15
        assert t.get(a + 5, "3B") == (2, 1, 0)
        assert t.debits == ([] if index == 0 else [t.items[index]] * 6)
    print("PASS NRO: all nine super rapid rows, six groups each, early pierce scale and exact debits")

    # Receiving side has no WFL1 option. The action, shell and burst number
    # alone must drive the native launch clock, even on a non-rapid loadout.
    enabled = None
    t.select(3, rapid=False)
    peer = t.hunter(1)
    for group in (0, 1, 4):
        t.send(peer, 82 + group, 3, 4)
        t.empty()
        for i in range(3 + group):
            t.put(peer + 5328, "f", 3.0)
            t.tick(peer)
            t.check(aim, .30 if group == 4 else .375, first=i == 0, actor=peer)
            t.receive(peer)
            t.empty()
            t.put(peer + 5328, "f", 25.0)
            t.tick(peer)
            t.empty()
    print("PASS SDK: peer super rapid groups, duplicate suppression and no remote spending")


def adam(t, nro, adam_sdk, reverse):
    """Five real NROs. Use the paired component's own switch setter and
    per-hunter hook. No stub registry, WFL1, style selector or loadout edits.
    The fixture replaces GU travel after the hook prologue as in verify_sigils.
    """
    sys.path.insert(0, str(ROOT.parent / "forntier-skills/tests"))
    from verify_skills import symbols

    g, a = t.g, t.actor
    t.symbols = fire_symbols(nro, ELF)
    g.inline_hooks |= {0x281F00, 0x2AD288, 0xE3FF8}
    g.grid_hooks |= {0x281F00, 0x2AD288, 0x16C0C0, 0x17885C, 0xE3FF8}
    g.put(0x188C76C, MANAGER)
    paired = ROOT.parent / "paired-weapons"
    base = 0x9400000
    order = [
        (adam_sdk, 0x9C00000),
        (paired / "paired_weapons.nro", base),
        (ROOT.parent / "weapon-sigils/weapon_sigils.nro", 0xA300000),
    ]
    updates = []
    for path, address in reversed(order) if reverse else order:
        print(path.name, "SHA-256", hashlib.sha256(path.read_bytes()).hexdigest())
        exports = g.load(path, address, {"mhgu_sdk_runtime_wait_for_host": lambda *_: 0})
        for cb in ("forge_onLoad", "forge_onInit"):
            g.run(exports[cb], MANAGER)
        if "forge_onUpdate" in exports:
            updates.append(exports["forge_onUpdate"])
    for update in updates:
        g.run(update, MANAGER)
    select_character(g, 0)
    query = g.get(api_for(g, b"frontier::WeaponFlavorV1", b"WFL1"))
    so = paired / "target/armv7a-none-eabi/release/libpaired_weapons.so"
    setter = dict(symbols(so, base))["flavor_set"]
    assert 0x281F00 in g.hooks and g.run(service(g)[1], 6) == 19
    t.put(0x281F08, "II", 0xECBD8B04, 0xE8BD88F0)
    g.cpu.ctl_remove_cache(0x281EF8, 0x281F20)
    g.put(a + 240, g.alloc(128))
    t.put(a + 10057, "B", 1)
    t.put(a + 28, "f", 2.)
    g.put(a + 10068, 3)
    t.put(a + 5088, "ff", 1000., 1000.)
    t.put(a + 1292, "f", 1.)

    def toggle(bit, val=1):
        assert g.run(setter, bit, val) and g.run(query, bit) == val, (bit, val)
        g.run(0x281EF8, a)

    def tick(frame=0, weapon=0):
        t.put(a + 1280, "f", float(frame))
        g.put(t.inputs + 16, weapon)
        return g.run(t.update, a, t.inputs)

    for i, index in enumerate(ROUNDS):
        g.exit_controller(t.update, a)
        t.select(index, rapid=False, loaded=4, capacity=4)
        aim = t.aim()
        toggle(261 + i)
        assert t.ammo()[3] == 1
        n, scale, mode = t.get(t.row + 8, "3B")
        assert n == COUNTS[i]
        t.put(a + 9482, "H", 103 + mode)
        g.put(a + 4, 0)
        assert tick() == 0xFFFFFFFF
        t.frame(1)
        for j in range(n):
            t.frame(4)
            t.check(aim, scale / 100, first=j == 0)
            assert tick() == 0xFFFFFFFF
            t.frame(26)
        assert t.counters() == (3, 9 - int(index != 0))
        g.exit_controller(t.update, a)
        toggle(270 + i)
        assert not g.run(query, 261 + i) and t.ammo()[3] == 1
        g.put(a + 4, 0)
        assert tick() == 0 and g.half(a + 9482) == 0x8052
        for j in range(n):
            t.put(a + 5328, "f", 3)
            tick()
            t.check(aim, SCALES[i], first=j == 0)
            t.put(a + 5328, "f", 25)
            tick()
        assert t.counters() == (2, 9 - 2 * int(index != 0))
        g.exit_controller(t.update, a)
        toggle(279 + i)
        assert not g.run(query, 270 + i) and t.ammo()[3] == 0
        for just in (0, 1):
            g.exit_controller(t.update, a)
            toggle(758, just)
            assert t.reload()
            t.put(a + 9482, "H", 100)
            g.put(a + 4, 0x100)
            assert tick() == 0xFFFFFFFF
            t.frame(4)
            t.check(aim, 1.0)
            assert tick() == 0 and g.half(a + 9482) == 0x8001
            tick(40, 16)
            if just:
                assert g.half(a + 9482) == 0x801A
                t.check(aim, 1.3)
            else:
                t.empty()
        toggle(279 + i, 0)

    g.exit_controller(t.update, a)
    t.select(1)
    toggle(271)
    assert t.ammo()[3] == 1
    saved = g.files[SAVE]
    g.files[SAVE] = (b'{"version":2,"slot":0,"data":{}}'
                     if b"weapon_styles" in saved else character_save({}))
    select_character(g, 0)
    toggle(271)
    assert g.run(service(g)[1], 6) == 0 and t.ammo()[3] == 0
    g.files[SAVE] = saved
    select_character(g, 0)
    toggle(271)
    assert g.run(service(g)[1], 6) == 19 and t.ammo()[3] == 1
    print("PASS Adam NROs: WFL1 rapid/super/cancel, J extension, style switch, reverse =", reverse)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path, help="installed 0-mhgu-sdk NRO")
    parser.add_argument("--nro", type=Path, default=NX / "plugins/light_bowgun_extreme.nro")
    parser.add_argument("--adam", action="store_true", help="also load Adam SDK, paired weapons and sigils")
    parser.add_argument("--adam-sdk", type=Path, help="use an existing Adam SDK NRO for --adam")
    args = parser.parse_args()
    main = (REPO / "mhgu/main.elf").read_bytes()
    print("GU 1.4 SHA-256", hashlib.sha256(main).hexdigest())
    fixture = Network(main, args.sdk, args.nro)
    replay(fixture)
    burst(fixture)
    if args.adam or args.adam_sdk:
        adam_sdk = args.adam_sdk or ROOT.parent / "adam-sdk-runtime/adam_sdk_runtime.nro"
        for reverse in (False, True):
            adam(Network(main, args.sdk, args.nro), args.nro, adam_sdk, reverse)
