"""Exercise registered controller against GU 1.4 and the packaged ARM NRO.
Extends verify_fire's fixtures. Motion layer, action acceptance, blight, stamina,
FX and optional skill query providers are test doubles. Launch, ballistics,
chamber, pouch accounting and reload use the real GU paths in verify_fire.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_fire import LightBowgun, BASE, REPO, ROOT
if __name__ == "__main__":
    from verify_assets import host, hud_symbol

sys.path.insert(0, str(REPO / "plugins/great-sword-extreme/tests"))
from verify_style import setup_controller, load_registered_style

PASS = 0xFFFFFFFF
NRO = ROOT / "dist/light-bowgun-extreme/romfs/nativeNX/plugins/light_bowgun_extreme.nro"


class Controller(LightBowgun):
    rank = gap = just = 0
    accept = True

    def __init__(self, sdk, render=None):
        super().__init__((REPO / "mhgu/main.elf").read_bytes())
        g, a = self.g, self.actor
        self.boot(sdk, 0x9000000)
        load = g.load
        if render is not None:
            g.load = lambda path, base: load(path, base, render(g))
        try:
            self.descriptor = load_registered_style(g, NRO, base=BASE)
        finally:
            g.load = load
        assert not any("LBG" in msg for _, msg in g.logs), g.logs
        self.update = g.style_update(self.descriptor)
        self.input = g.alloc(40)
        for addr in (0x2864C4, 0x2E9B7C):
            g.cpu.hook_del(g.traps.pop(addr))
        self.action = setup_controller(g, a, accept_transition=lambda: self.accept)
        for addr in (0x2B6E5C, 0x2A645C, 0x2DF9D0, 0x2DF834):
            g.stub(addr, lambda *_: 0)
        g.put(a + 240, g.alloc(128))
        self.put(a + 10057, "B", 1)
        self.put(a + 28, "f", 1.)
        self.put(a + 5078, "h", 100)
        g.put(a + 10068, 3)
        self.put(a + 5088, "ff", 1000., 1000.)
        self.put(a + 1292, "f", 1.)

    def provide(self, service, tag, fn, offset=0):
        g = self.g
        dti, name, api, query = (g.alloc(n) for n in (40, len(service)+1, 12, 4))
        g.cpu.mem_write(name, service + b"\0")
        g.cpu.mem_write(dti + 32, tag)
        g.put(dti + 36, api)
        g.put(api + offset, query)
        g.stub(query, fn)
        g.run(0x7AEDCC, dti, name, 0, 0, 0, 0, 0)

    def tick(self, frame=0, weapon=0, angle=0, common=0, *, strength=None):
        self.put(self.actor + 1280, "f", float(frame))
        if strength is None:
            strength = 100 if angle else 0
        self.put(self.input, "I12xI12xHhI", common, weapon, angle, strength, 0)
        return self.g.run(self.update, self.actor, self.input)

    def state(self, slot):
        pair = self.get(self.actor + 9478, "H2xH")
        assert pair == (16, slot | 0x8000), (slot, pair, self.g.logs[-2:])

    def open(self, *, valid=True, **kwargs):
        a, g = self.actor, self.g
        g.exit_controller(self.update, a)
        self.select(**kwargs)
        aim = self.aim()
        assert self.tick() == PASS
        self.frame(4)
        self.check(aim, 1.0)
        assert self.tick() == (0 if valid else PASS)
        if valid:
            self.state(1)
            assert g.half(a + 1204) == 1405
        self.empty()
        return aim


def timing(t):
    """GU shot -> real NRO snapshot -> draw, without injecting a gauge value."""
    a, g = t.actor, t.g
    addr, callback = hud_symbol(NRO.read_bytes())
    t.put(g.skill_hud_io + 8, "ff", 2560., 1600.)

    def draw(want):
        assert g.get(BASE + addr) == want, (want, g.get(BASE + addr))
        spans = g.skill_hud_spans
        spans.clear()
        g.run(BASE + callback)
        assert len(spans) == (478 if want else 0)
        assert all(0 <= x < r <= 2560 and 0 <= y < b <= 1600 for x, y, r, b, _ in spans)
        return list(spans)

    for slot, (cost, clip, first) in enumerate(((8, 1405, 24), (9, 1401, 50), (11, 1408, 80)), 100):
        g.exit_controller(t.update, a)
        t.select(recoil=cost)
        t.put(a + 9482, "H", slot)
        assert t.tick() == PASS
        t.frame(3)
        t.empty()
        draw(0)
        aim = t.aim()
        t.frame(4)
        t.check(aim, 1.)
        assert t.tick() == 0 and g.half(a + 1204) == clip
        initial = draw(1)
        for frame in (0, first - 13, first - 12, first - 12):
            t.tick(frame)
            assert draw(1) == initial
        t.tick(first - 11)
        assert draw(2) != initial
        t.tick(first)
        draw(13)
        t.tick(first, 16)
        t.check(aim, 1.3)
        assert draw(1) == initial
        t.tick(first - 1, 16)
        t.empty()
        draw(0)
        assert t.counters() == (1, 7)
    t.open()
    draw(1)
    g.exit_controller(t.update, a)
    draw(0)
    t.open(valid=False, loaded=1, capacity=1)
    draw(0)
    t.select(rapid=True)
    assert t.tick() == PASS
    t.frame(4)
    t.check(t.aim(), 0.7)
    assert t.tick() == PASS
    draw(0)
    print("PASS J HUD: first shot, three recoils, duplicate frames, repeat, miss, exit, single capacity, rapid")


def run(t):
    a, g = t.actor, t.g
    lock = t.open(loaded=5, capacity=5)
    g.put(a + 5280, 0x5000)
    t.put(a + 5304, "f", 200.)
    assert t.aim() != lock
    for n, slot in enumerate((26, 77, 26, 49)):
        t.tick(24, 1 << (23 if slot == 49 else 4))
        t.state(slot)
        t.check(lock, 2.6 if slot == 49 else 1.3)
        assert t.counters() == (3-n, 7-n), t.counters()
        t.tick(1)
        t.empty()
    t.tick(24, 16)
    t.empty()
    assert len(t.debits) == 5
    t.open(valid=False, loaded=1, capacity=1)
    t.open(loaded=1)
    t.tick(24, 16)
    t.state(8)
    t.empty()
    assert t.counters() == (0, 8)
    t.open()
    t.tick(24, 32)
    t.state(5)
    assert t.counters() == (4, 8)
    t.tick(25, 32)
    assert t.counters() == (4, 8)
    for frame in (23, 40):
        t.open()
        t.tick(frame, 16)
        t.tick(26, 16)
        t.empty()
        assert t.counters() == (2, 8)
    t.open()
    t.accept = False
    t.tick(24, 16)
    t.accept = True
    t.empty()
    assert t.counters() == (2, 8)
    t.open()
    g.exit_controller(t.update, a)
    t.tick(24, 16)
    t.empty()
    assert t.counters() == (2, 8)
    # Use real GU stick strength and fixed directional controls. The angle
    # stored by the game is not the yaw already normalized by the SDK.
    g.cpu.hook_del(g.traps.pop(0x27E608))
    for angle, slot in ((0, 51), (0x8000, 50)):
        lock = t.open()
        g.put(a + 9536, 1)
        t.put(a + 5132, "H2xh", angle, 100)
        t.tick(24, 16, angle, strength=100)
        t.put(a + 5136, "h", 0)
        g.put(a + 9536, 0)
        t.state(slot)
        t.check((0, lock[1], 0), 0.78)
        t.tick(24, 16)
        t.empty()
    print("PASS standalone: lock, repeated singles, finish, dodge, capacity, dry, reload, miss, interrupt")
    t.provide(b"frontier::WeaponFlavorV1", b"WFL1", lambda i, *_: t.just if i == 758 else 0)
    t.provide(b"adam::HidenV1", b"HID1", lambda w, *_: t.rank if w == 6 else 0, 8)
    t.provide(b"adam::RangedGapV1", b"RGP1", lambda *_: t.gap)
    for t.rank in range(5):
        for t.just in (0, 1):
            for t.gap in (0, 1):
                for f in (23, 24, 25, 26, 27, 28, 31, 32, 33, 34, 39, 40, 47, 48):
                    lock = t.open()
                    t.tick(f, 16)
                    if 24 <= f < (48 if t.just else 40):
                        perfect = t.rank == 4 and (26 <= f < 34 if t.gap else 28 <= f < 32)
                        t.state(69 if perfect else 26)
                        t.check(lock, 1.4 if perfect else 1.3)
                    else:
                        t.empty()
    print("PASS WFL1/HID1/RGP1: 280 controller cases, all ranks, normal/extended/perfect/charged edges")


if __name__ == "__main__":
    controller = Controller(Path(sys.argv[1]), host)
    timing(controller)
    run(controller)
