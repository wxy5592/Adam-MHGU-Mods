"""GU 1.4 harness for the packaged w02 controller and the standard SDK.
Motion clock, transitions, terrain, presentation and the stamina debit are
fixtures. GU loads the actual HDP and private HTS, and constructs the attack.
"""

import itertools
import struct
import sys
import zlib
from pathlib import Path

from unicorn import UC_HOOK_CODE, arm_const as arm

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
for sub in ("great-sword-extreme", "paired-weapons", "zin-weapons"):
    sys.path.insert(0, str(REPO / "plugins" / sub / "tests"))
from standard import use_sdk
from azure_sdk import selected_styles
import verify_style as s

NX = ROOT / "dist/hammer-extreme/romfs/nativeNX"
NRO = NX / "plugins/hammer_extreme.nro"
VT = 0x174AC20
X, A = 0x20, 0x100
R = 1 << 27
PRESS_R = R | 1 << 70
PASS = 0xFFFFFFFF


class Controller:
    accept = True

    def __init__(self, sdk, before=None, after=None):
        use_sdk(Path(sdk))
        s.PROVIDER_BASE = 0x8C00000
        main = (REPO / "mhgu/main.elf").read_bytes()
        g = self.g = s.boot(main, selected_styles({2: 20}), ("registry",))
        g.inline_hooks |= {0x170968, 0x170A98, 0x16DC78, 0x9D6F8}
        g.grid_hooks |= {0x170968, 0x9D6F8}
        if before:
            before(g)
        self.descriptor = s.load_registered_style(g, NRO)
        if after:
            after(g)
        self.update = g.style_update(self.descriptor)
        self.input = g.alloc(40)
        self.query = g.get(s.api_for(g, b"frontier::HammerSnapshotV1", b"HMS1"))
        self.actor, self.eq, self.peer = s.hunters(g)
        a = self.actor
        g.put(g.run(g.get(VT + 20)) + 16, 0x1886BB8)
        self.put(self.eq + 1236, "B", 2)
        self.put(self.eq + 800, "h", 100)
        self.action = s.setup_controller(g, a, accept_transition=lambda: self.accept)
        self.spent = []
        self.constructed = []
        self.shapes = {}
        self.assets = {}
        self.hit = a + 12320

        def debit(*_):
            bits = g.cpu.reg_read(arm.UC_ARM_REG_S0)
            self.spent.append(struct.unpack("<f", struct.pack("<I", bits))[0])

        for pc in (0x887648, 0x887660, 0x13EFDC4, 0x2B6E5C, 0x2A645C,
                   0x2DF9D0, 0x2DF834, 0x2A98AC, 0x2F1900, 0x2A264C):
            if pc not in g.traps:
                g.stub(pc, lambda *_: 0)
        for pc in (0x7AF3A0, 0x7AF37C):
            g.stub(pc, lambda size, *_: g.alloc(size))
        serial = itertools.count(1)
        g.stub(0x16B920, lambda *_: next(serial))
        self.replace(0x2A5EBC, debit)
        self.replace(0x2A5CE4, debit)
        self.replace(0x27E608, lambda *_: int(g.half(self.input + 34) >= 48))
        self.replace(0x27F678, lambda *_: 0x3100)
        self.replace(0x27F5D0, lambda *_: 0x3100 - g.half(self.input + 32))
        self.replace(0x2A2560, lambda actor, val, *_: self.put(actor + 10057, "B", val))
        self.replace(0x2A2444, lambda actor, *_: g.half(actor + 10057) & 1)
        manager, vtable, loader = (g.alloc(n) for n in (16, 52, 4))
        g.put(manager, vtable)
        g.put(vtable + 48, loader)
        g.put(0x2126A64, manager)
        g.stub(loader, self.load_resource)
        resources = {kind: zlib.decompress(raw) for _, kind, raw in s.quest_entries("w02.arc")
                     if kind in (0x4E2EF008, 0x5653C1B0)}
        for actor in (a, self.peer):
            g.put(actor, VT)
            g.put(actor + 240, g.alloc(128))
            g.put(actor + 1188, 1)
            g.put(actor + 5078, 100)
            g.put(actor + 5068, 1)
            self.put(actor + 1292, "f", 1.)
            self.put(actor + 28, "f", 1.)
            self.put(actor + 5088, "ff", 1000., 1000.)
            self.put(actor + 4180, "B", 7)
            self.put(actor + 10057, "B", 1)
            g.run(0x1687A8, actor + 12320)
            g.put(actor + 12696, self.resource(resources[0x4E2EF008], hdp=True))
            g.put(actor + 12700, self.resource(resources[0x5653C1B0]))
        for path in sorted((NX / "player/hit/frontier_hm").glob("*.hts")):
            obj = self.resource(path.read_bytes())
            self.assets[path.stem] = obj
            self.shapes[obj] = path.stem

        def trace(cpu, pc, *_):
            owner = cpu.reg_read(arm.UC_ARM_REG_R0)
            self.constructed.append((owner, self.shapes.get(g.get(owner + 12700))))

        g.cpu.hook_add(UC_HOOK_CODE, trace, begin=0x2B72D4, end=0x2B72D4)
        assert g.run(s.GAME_STYLE, a) == 0
        self.idle()

    def resource(self, content, hdp=False):
        g = self.g
        obj, methods, data = g.alloc(112), g.alloc(72), g.alloc(len(content))
        g.put(obj, methods)
        g.put(obj + 80, 1)
        g.put(obj + 100, data)
        g.cpu.mem_write(data, content)
        if hdp:
            g.put(methods + 64, 0x270D8C)
            g.put(methods + 68, 0x270D98)
            g.put(obj + 104, data + 16)
        else:
            g.put(methods + 64, 0x16A4D8)
            g.put(methods + 68, 0x16A4E4)
            assert g.run(0x16A1D8, obj) == 1
        return obj

    def load_resource(self, _, kind, path, flags):
        if kind == 0x1857810:
            return self.assets[self.g.string(path).split("\\")[-1]]
        return 0

    def replace(self, pc, fn):
        g = self.g
        if pc in g.traps:
            g.cpu.hook_del(g.traps.pop(pc))
        g.stub(pc, fn)

    def put(self, addr, fmt, *values):
        self.g.cpu.mem_write(addr, struct.pack("<" + fmt, *values))

    def get(self, addr, fmt):
        return struct.unpack("<" + fmt, self.g.cpu.mem_read(addr, struct.calcsize("<" + fmt)))

    def idle(self, drawn=True):
        a = self.actor
        self.g.exit_controller(self.update, a)
        self.action(1, 0)
        self.put(a + 5, "B", 1)
        self.g.put(a + 9488, 0)
        self.put(a + 10057, "B", drawn)
        self.put(a + 1206, "B", 0)
        self.spent.clear()
        self.constructed.clear()
        assert self.snapshot() == 0

    def snapshot(self):
        return self.g.run(self.query, self.actor)

    def tick(self, frame=0, pressed=0, held=0, angle=0, common=0, dt=1, ended=False):
        a = self.actor
        self.put(a + 1280, "f", float(frame))
        self.put(a + 1206, "B", 4 if ended else 0)
        self.put(a + 28, "f", float(dt))
        self.g.put(a + 5116, held | pressed)
        self.g.put(a + 5124, pressed)
        self.g.cpu.mem_write(self.input, common.to_bytes(16, "little"))
        self.put(self.input + 32, "HhI", angle, 100 if angle else 0, 0)
        return self.g.run(self.update, a, self.input)

    def state(self, slot):
        pair = self.get(self.actor + 9478, "H2xH")
        assert pair == (16, slot | 0x8000), (slot, pair, self.g.logs[-2:])
