"""Optional offline GU 1.4 replay of the 4176/4194/4198 cosmetic ARC layers.

Run with the standard SDK NRO and 1-frontier-weapons/romfs/nativeNX/plugins.
Read the installed art only. No cosmetic controller, fork, old build directory,
external fixture, real save or output file is needed.
"""
import argparse
from pathlib import Path
import json
import re
import struct
import sys
from zipfile import ZipFile
import zlib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT), str(ROOT.parent / "great-sword-extreme/tests")]
import azure_sdk
import stock_replay
import verify_style as style
from companion_models import rows

PACKAGE = "Adam-1-边境武器配套"
PACKED = ROOT / "dist/hooks" / PACKAGE / "romfs/nativeNX"
HOOK = PACKED / "plugins/adam-weapon-hooks.nro"
ARC = "arc/frontier/magnet_spike.arc"
MODELS = {4176: "wk565", 4194: "m05", 4198: "m06"}
PREFIX = "weapon\\frontier\\magnet_spike\\"
MOTION = PREFIX + r"mot\1"
BASE, EVENT = 0x9200000, 0x3078B8
# 11a44ed2 stock magnet::LOCAL and motion::LOCAL_POSE.
MAGNET, POSE = BASE + 0xd0bd8, BASE + 0xd0f60


def asset(archive, name, kind):
    size, data = archive[name.encode().ljust(64, b"\0"), kind]
    size &= 0x1fffffff
    raw = data if len(data) == size else zlib.decompress(data)
    assert len(raw) == size
    return raw


def scene(blob, folder, item, hook=HOOK, *, merged_sdk=None):
    box = {"next_id": 2, "equipped": 1, "instances": {"1": {"equipment": item, "upgrade": 2}}}
    save = json.dumps({"version": 2, "slot": 0, "data": {"equipment_box": box}}).encode()
    if merged_sdk is None:
        g = style.boot(blob, save, ("registry",))
    else:
        g = style.boot(blob, save, order=())
        for path in (folder.parent / "table/equipment/weapon/w16").glob("*.json"):
            g.romfs["app:/nativeNX/" + path.relative_to(folder.parent).as_posix()] = path.read_bytes()
        ex = g.load(merged_sdk, style.PROVIDER_BASE)
        for cb in ("forge_onLoad", "forge_onInit"):
            g.run(ex[cb], style.MANAGER)
    controller = g.load(folder / "magnet_spike.nro", BASE)
    for callback in ("forge_onLoad", "forge_onInit"):
        g.run(controller[callback], style.MANAGER)
    stock_replay.activate(g, {16: BASE}, hook_path=hook)
    style.select_character(g, 0)
    assert g.get(POSE + 4) == 2 and g.get(MAGNET + 0xe4) == 0
    manager, actor, part, model, vt, pvt, dti = (
        g.alloc(size) for size in (40032, 14000, 5500, 256, 2224, 200, 32))
    g.cpu.mem_write(vt, bytes(g.cpu.mem_read(0x174D838, 2224)))
    for addr, value in (
        (0x1885B58, manager), (manager + 28, actor), (actor, vt),
        (actor + 5060, manager + 124), (actor + 5068, 1), (actor + 5104, 1),
        (actor + 9120, part), (part, pvt), (part + 48, actor),
        (part + 240, model), (dti + 16, 0x1886BB8),
    ):
        g.put(addr, value)
    g.cpu.mem_write(model + 8, (PREFIX + MODELS[item]).encode() + b"\0")
    g.cpu.mem_write(part + 272, b"\xff" * 64)
    for table, offset, fn in (
        (pvt, 72, lambda *_: 0), (vt, 20, lambda *_: dti),
        (vt, 376, lambda *_: g.cpu.mem_read(actor + 10057, 1)[0]), (vt, 192, lambda *_: 0),
    ):
        virtual(g, table, offset, fn)
    g.stub(0x3F8398, lambda *_: 0)
    g.stub(0x53A058, lambda *_: 0)
    calls = []
    g.stub(g.originals[EVENT], lambda *args: calls.append(args[:3]) or 1)

    def tick(drawn, bits=0, mode=0, dt=1.):
        g.put(MAGNET + 0xe4, actor)
        for index in range(2):
            g.cpu.mem_write(MAGNET + 0xa8 + 8*index, struct.pack("<If", bits >> index & 1, 300.))
        g.put(POSE, actor)
        g.put(POSE + 4, mode)
        g.cpu.mem_write(actor + 10057, bytes([drawn]))
        g.cpu.mem_write(part + 28, struct.pack("<f", dt))
        g.run(g.hooks[EVENT], part, actor, 16)
        assert calls == [(part, actor, 16)]
        calls.clear()
        return int.from_bytes(g.cpu.mem_read(part + 272, 64), "little")

    return g, part, manager, tick


def virtual(g, table, offset, fn):
    ptr = g.alloc(4)
    g.stub(ptr, fn)
    g.put(table + offset, ptr)


def eclipse(g, manager, tick, flames):
    def groups(*args):
        mask = tick(*args)
        visible = [i for i in range(109) if mask & (1 << i)]
        charging = any(37 <= group <= 48 for group in visible)
        # Group 109 belongs to the seven-material model only. For the old
        # model its sentinel (and every bit above it) must remain untouched.
        assert bool(mask & (1 << 109)) == (not flames or not charging), visible
        assert mask >> 110 == (1 << (512 - 110)) - 1
        return visible

    assert groups(False) == [0], g.logs[-8:]
    frame_step = 4 if flames else 2
    period = 60 * frame_step
    for n in range(1, period + 1):
        assert groups(True) == [0, 49 + (n % period) // frame_step]
    # The flow clock keeps advancing while the breath layer is visible.
    for n in range(1, 37):
        mask = groups(True, 1)
        assert mask == [0, 1 + (period + n) % 36, 36 + min(n, 12)], (n, mask)
    assert groups(True, 1, 1, 12.) == [0, 49 + 48 // frame_step]
    assert groups(True, 2, 1, 12.) == [0, 1 + (period + 60) % 36, 48]
    assert groups(False) == [0]
    # Interrupt a charge before the first whole frame and reverse it midway.
    # Exactly one flame pose must be visible, including on rounding boundaries.
    assert groups(True, 1, 0, .25) == [0, 1]
    assert groups(True, 1, 0, .25) == [0, 1, 37]
    assert groups(True, 1, 0, 6.) == [0, 7, 43]
    assert groups(True, 0, 0, 2.) == [0, 9, 40]
    assert groups(True, 1, 0, 3.) == [0, 12, 43]
    assert groups(True, 0, 0, 6.) == [0, 49 + 17 // frame_step]
    assert groups(False) == [0]
    print("4198 M06", "dual flames" if flames else "original flow",
          f"{period // 30}s / 60-pose breath, 36-frame flow, charge, reversal, form change and sheathing passed")

    # Reuse the bound equipment, but move its owner into peer slot 1. Inject
    # the pose *after* packet decoding. The local gauge is deliberately the
    # opposite of the remote state. Only the peer's active form should glow.
    actor, local = g.get(manager + 28), g.alloc(14000)
    g.put(local, g.get(actor))
    g.put(manager + 28, local)
    g.put(manager + 32, actor)
    g.put(actor + 5064, 1)
    peer = BASE + 0xd06e0 + 0x2c  # 11a44ed2 peer::POSES[1]
    assert g.get(peer + 4) == 0xffffffff
    g.put(peer, actor)
    g.put(peer + 4, 1)
    g.put(peer + 0x24, 0x02000001)  # Impact with impact boost.
    assert groups(True, 0) == [0, 2, 37]
    assert groups(True, 0, 0, 11.) == [0, 13, 48]
    g.put(peer + 0x24, 0x01000001)  # Impact with slash boost only.
    assert groups(True, 3, 0, 12.) == [0, 49 + 24 // frame_step]
    g.put(peer + 0x24, 0x01000000)
    assert groups(True, 0, 0, 12.) == [0, 1, 48]
    # A departed player must no longer consume the retained boost. Also
    # reject a reused slot that already belongs to a different hunter.
    g.put(manager + 32, 0)
    assert groups(True, 3) == [0, 49]
    assert groups(False) == [0]
    g.put(manager + 32, actor)
    g.put(peer, local)
    assert groups(True, 3) == [0, 49]
    assert groups(False) == [0]
    print("4198 peer charge, form mismatch, departure and stale pose passed")


def eclipse_layout(model):
    meshes, count, _, _, _, _, _, ng, _, table, _, draws, *_ = struct.unpack_from("<HH13I", model, 8)
    assert count in (5, 7) and ng == (110 if count == 7 else 109)
    groups = [[] for _ in range(ng)]
    for i in range(meshes):
        mask, = struct.unpack_from("<I", model, draws + i * 48 + 4)
        group, slot = mask & 4095, (mask >> 12) & 4095
        assert slot < count and struct.unpack_from("<I", model, table + group * 32) == (group,)
        groups[group].append(slot)
    assert groups[1:37] == [[1]] * 36
    assert groups[49:109] == [[1, 4]] * 60
    if count == 7:
        assert meshes in (196, 208, 221) and sorted(groups[0]) == [0, 3]
        # The 221-draw M06 shares the barrel atlas with the three rigid
        # connecting scales. One scale draw belongs to each flame pose.
        resting = [3, 5, 6] if meshes == 221 else [5, 6]
        assert sorted(groups[109]) == resting
        # The sparse model also carries the moving light boundary in slot 1
        # of each charge group, keeping the existing 36-step flow independent.
        charge = ([2] if meshes == 196 else [1, 2]) + resting
        assert all(sorted(row) == charge for row in groups[37:49])
        print(f"4198 M06 dual flames: {meshes} draws, 110 groups, 12 boost groups with slots {charge}")
    else:
        assert meshes == 181 and groups[0] == [0] and groups[37:49] == [[2, 3]] * 12


def legacy_eclipse(g, part, tick):
    g.put(part + 252, 6)
    for drawn, boost, expected in ((False, 0, 1), (True, 0, 3), (True, 1, 7), (False, 0, 1)):
        mask = tick(drawn, boost)
        assert mask & 7 == expected and mask >> 3 == (1 << 509) - 1
    g.cpu.mem_write(part + 272, b"\xff" * 64)
    print("4198 legacy three-group mask passed")


def bind_motion(g, part, lmt):
    # Feed the delivered LMT to GU's motion list loader with a memory stream.
    resource, stream, heap, manager = (g.alloc(160) for _ in range(4))
    for obj in (resource, stream, heap, manager):
        g.put(obj, g.alloc(120))
    for addr, fn in (
        (0x13EFD7C, lambda dst, byte, n, *_: g.cpu.mem_write(dst, bytes([byte & 255])*n) or dst),
        (0x13EFDD0, lambda dst, src, n, *_: g.cpu.mem_write(dst, bytes(g.cpu.mem_read(src, n))) or dst),
        (0x7AA47C, lambda *_: heap),
    ):
        if addr in g.traps:
            g.cpu.hook_del(g.traps.pop(addr))
        g.stub(addr, fn)
    virtual(g, g.get(heap), 28, lambda _, size, *args: g.alloc(size))
    virtual(g, g.get(heap), 52, lambda *_: 0)
    virtual(g, g.get(stream), 76, lambda *_: len(lmt))
    virtual(g, g.get(stream), 52, lambda _, dst, n, *args: g.cpu.mem_write(dst, lmt[:n]) or n)
    virtual(g, g.get(resource), 60, lambda *_: 0)
    g.put(resource + 80, 1)
    assert g.run(0xB49E78, resource, stream) == 1
    row = g.run(0xB49E54, resource, 69)
    assert row and g.get(row + 4) == 6 and g.get(row + 8) == 32
    g.put(0x2126A64, manager)
    virtual(g, g.get(manager), 48, lambda _, kind, path, flags:
            resource if kind == 0x2125210 and g.string(path) == MOTION else 0)
    virtual(g, g.get(manager), 60, lambda *_: 0)
    g.put(part + 1172, g.alloc(160*17))
    g.put(part + 1176, g.alloc(256))
    g.cpu.mem_write(g.get(part + 1176), bytes(range(17)) + b"\xff"*239)
    g.put(part + 1188, 1)
    g.put(part + 1204, 0x0e01)
    g.put(part + 1524, 0xffff)
    g.put(part + 1844, 0xffff)


def materials(g, part, mrl):
    # Relocate each MRL track and both native constant buffer commands. GU
    # clones and samples these instances in its normal part material pass.
    def u32(pos):
        return struct.unpack_from("<I", mrl, pos)[0]

    def aligned(n):
        return (g.alloc(n + 16) + 15) & ~15

    table = g.alloc(55*4)
    g.put(part + 248, table)
    g.cpu.mem_write(part + 360, b"\1")
    g.put(part + 5052, part)
    g.put(table, aligned(180))
    buffers = []
    for i in range(1, 55):
        row = u32(24) + 60*i
        mat, ctrl = aligned(180), g.alloc(32)
        g.put(table + 4*i, mat)
        g.put(mat, 0x17915BC)
        g.put(mat + 32, 0x3f800000)
        g.put(mat + 116, ctrl)
        off, size = u32(row + 56), u32(row + 48)
        block, copy = aligned(size), aligned(size)
        g.cpu.mem_write(block, mrl[off:off+size])
        for ptr in (4, 16, 24):
            g.put(block + ptr, block + u32(off + ptr))
        assert g.run(0xB0B5EC, ctrl, block) == size
        assert g.run(0xB0B718, ctrl, copy, size, block) == copy
        g.put(ctrl + 16, copy)
        off, size = u32(row + 52), u32(row + 8)
        cmd = aligned(size)
        g.cpu.mem_write(cmd, mrl[off:off+size])
        for ptr in (16, 64):
            assert g.get(cmd + ptr) < size
            g.put(cmd + ptr, cmd + g.get(cmd + ptr))
        index = g.alloc(8)
        g.put(index, 5)
        g.put(index + 4, 1)
        g.put(mat + 52, cmd)
        g.put(mat + 132, index)
        g.put(mat + 148, 2)
        g.run(0xB0CA04, mat)
        assert g.run(0xB0DA88, mat, 0x6c801214) == g.get(cmd + 16)
        buffers.append(g.get(cmd + 16) + (44 if i == 1 else 12))
    return buffers


def magnetic_actions(folder):
    # Derive the paid entries from the tested controller's actual FMSA,
    # independently of the visual filter. Shots, impacts and finishers are free.
    data = (folder / "magnet_spike.nro").read_bytes()
    header = data.index(b"FMSA")
    version, count = struct.unpack_from("<HH", data, header + 4)
    assert (version, count) == (7, 165)
    costs = data.index(b"MSCT", header) + 4
    params = costs + count
    assert data[params:params+4] == b"MSPR"
    paid = {i for i in range(count) if data[costs+i]}
    free = {82, 84, 95, 96, 105, 157, 159, 160, 161, 162}
    assert len(paid) == 26 and paid.isdisjoint(free)
    modes = params + 4 + 83*2
    return paid | free, data[modes:modes+count]


def wolf_flash(g, part, actor, item, actions, render, sample):
    expected, modes = actions
    clock = g.alloc(512)
    g.put(0x2126764, clock)
    g.put(clock + 56, 0x42700000)  # 60 Hz
    now = 10000
    flow = g.get(g.get(part + 248) + 4)

    def step(slot, ms, frame=0., *, phase=1, group=16, bits=0, dt=None, short=True):
        nonlocal now
        now += ms
        g.put(clock + 32, now)
        g.cpu.mem_write(actor + 9478, struct.pack("<H2xH", group, 0x8000 + slot))
        g.cpu.mem_write(actor + 5, bytes([phase]))
        g.cpu.mem_write(actor + 1280, struct.pack("<f", frame))
        mode = int(modes[slot] == 1)
        result = render(True, bits, mode, dt if dt is not None else max(1., ms * .06), 7)
        if short:
            assert sample(part + 1916) == 0 and max(result[2]) == 0, (item, slot, ms)
        return result

    # Check every slot, including ordinary attacks, guard, boost activation,
    # automatic landings and sustained binds. Let each pulse expire before
    # evaluating a new entry so one bright move cannot mask a missing one.
    for slot in range(len(modes)):
        step(slot, 20)
        peak = max(step(slot, 80, 5)[1])
        assert (peak > .60 if slot in expected else peak < .50), (item, slot, peak)
        if slot in expected:
            step(slot, 150, 14)
            assert max(step(slot, 160, 24)[1]) < .50, (item, slot)

    # Neither a foreign group nor an undispatched action may start the flash.
    for guard in (dict(group=1), dict(phase=0)):
        step(39, 16, **guard)
        assert max(step(39, 80, **guard)[1]) < .50
    start = step(39, 16, 10, bits=1)  # only the opposite form has boost
    rise = step(39, 25, 12)
    assert step(39, 0, 12) == rise == step(39, 80, 12, dt=0.)
    assert step(39, 1000, 12) == rise
    peak = step(39, 25, 13)
    hold = step(39, 70, 17)
    fade = step(39, 130, 25)
    end = step(39, 130, 28)
    # 1060 -> 1424 changes clips within one impact double swing.
    step(39, 16, 0)
    assert max(step(39, 80, 5)[1]) < .50
    for ms, (uv, trunk, _) in zip((0, 25, 50, 120, 250, 380), (start, rise, peak, hold, fade, end)):
        assert abs((uv - start[0] + ms / 2200 + .5) % 1 - .5) < .00001
        # Rebind the UV at this exact point on both normal and fully extended
        # blades. Compare GU's sampled constant buffers, not synthetic curves.
        refs = []
        for boost in (0, 1):
            render(False, 0, 0, 12., 1)
            g.cpu.mem_write(flow + 84, struct.pack("<f", -64 * uv))
            u, bands, veins = step(0, 16, bits=boost, dt=12., short=not boost)
            assert abs(u - uv) < .00001 and (not boost or max(veins) > .89)
            refs.append(bands)
        if ms in (25, 250):
            assert sum(refs[0]) < sum(trunk) < sum(refs[1])
        else:
            reference = refs[int(ms in (50, 120))]
            assert max(abs(a-b) for a, b in zip(trunk, reference)) < .0001, (item, ms)

    # A move started under boost cannot start flashing on expiry. A new
    # move during retraction suppresses even the remaining branch light.
    step(11, 16, bits=1, short=False)
    step(11, 160, 10)
    assert max(step(11, 80, 15)[1]) < .50
    step(0, 200, bits=1, short=False)
    assert max(step(107, 16, short=False)[2]) == 0
    _, bands, veins = step(107, 80, 5, short=False)
    assert max(bands) > .60 and max(veins) == 0 and 0 < sample(part + 1916) < 30
    assert max(step(107, 200, 18, bits=1, short=False)[2]) > .89
    render(False, 0, 0, 12., 1)

    for slot in (106, 107, 108, 116, 117, 158):
        step(slot, 16)
        step(slot, 200, 20)
        assert max(step(slot, 200, 52)[1]) < .50
        step(slot, 16, 1)
        assert max(step(slot, 80, 6)[1]) > .60, (item, slot)
    assert max(render(False, 0, 0, 1., 1)[1]) == 0
    assert max(step(0, 80)[1]) < .50
    print(item, "165 slots, 36 magnetic starts, 6 chained dodges, 50/120/380 ms, "
          "normal UV speed, boost-matched bands, no branch or blade activation passed")


def wolf(g, part, manager, tick, item, mrl, lmt, actions):
    bind_motion(g, part, lmt)
    buffers = materials(g, part, mrl)

    def sample(addr):
        return struct.unpack("<f", g.cpu.mem_read(addr, 4))[0]

    def render(drawn, bits, mode, dt, mask):
        assert tick(drawn, bits, mode, dt) & 7 == mask, g.logs[-8:]
        assert g.half(part + 1844) & 255 == 69 and g.half(part + 1204) & 255 in (0, 1, 2), (
            g.half(part + 1844), g.half(part + 1204), g.logs[-20:])
        assert g.half(part + 1524) == 0xffff
        g.run(0x88F45C, part)
        values = [sample(b) for b in buffers]
        assert -1 <= values[0] <= 0 and all(0 <= a <= 1 for a in values[1:])
        return values[0], values[1:18], values[18:]

    u, trunk, branches = render(True, 0, 0, 1., 7)
    assert .30 < max(trunk) < .50 and max(branches) == 0
    ring = trunk[:16]
    assert sum(ring[i-1] < a >= ring[(i+1) % 16] for i, a in enumerate(ring)) == 3
    assert render(True, 0, 0, 1., 7)[0] != u
    _, trunk, branches = render(True, 1, 0, 12., 7)
    assert max(trunk) > .60 and max(branches) > .89
    assert branches[:12] == branches[12:24] == branches[24:]
    for drawn, bits, dt, mask, frame in (
        (True, 1, 4.8, 7, 15.), (True, 2, 5.4, 7, 30.),
        (False, 0, 4.8, 5, 15.), (False, 0, 4.8, 1, 0.),
    ):
        _, trunk, branches = render(drawn, bits, 1, dt, mask)
        assert abs(sample(part + 1916) - frame) < .001
    assert max(trunk + branches) == 0
    wolf_flash(g, part, g.get(manager + 28), item, actions, render, sample)
    # The twin blades are intentionally local-only. Never carry a lit blade
    # into a preview or another player's part.
    g.put(manager + 28, g.alloc(14000))
    assert tick(True, 3) & 7 == 1 and g.half(part + 1844) == 0xffff
    print(item, "mot1/69, 17 wave and 36 branch tracks, reversal, sheathing and peer filter passed")


def check(sdk, folder, hook=HOOK, eclipse_arc=None):
    azure_sdk.use_sdk(style, sdk)
    version = re.search(r'^version = "([0-9.]+)"', (ROOT / "Cargo.toml").read_text("utf8"), re.M)[1]
    archive = ROOT / f"dist/发布/v{version}-Adam-012" / f"{PACKAGE}-v{version}.zip"
    with ZipFile(archive) as bundle:
        for path in (HOOK, PACKED / ARC):
            assert path.read_bytes() == bundle.read(f"mods/{PACKAGE}/romfs/nativeNX/{path.relative_to(PACKED).as_posix()}")
    blob = (ROOT.parents[1] / "mhgu/main.elf").read_bytes()
    original = rows((PACKED / ARC).read_bytes())
    layers = {}
    for name in ("Twin-MS-4194-Wave", "Twin-MS-4194-Vein", "Twin-MS-4194-Center",
                 "Zin-MS-4176", "Eclipse-MS-4198-Flow"):
        layers.update(rows((folder.parents[3] / name / "romfs/nativeNX" / ARC).read_bytes()))
    if eclipse_arc:
        layers.update(rows(eclipse_arc.read_bytes()))
    lmt = asset(layers, MOTION, 0x76820d81)
    actions = magnetic_actions(folder)
    for item, stem in MODELS.items():
        g, part, manager, tick = scene(blob, folder, item, hook)
        for bank in (original, layers):
            model = asset(bank, PREFIX + stem, 0x58a15856)
            mrl = asset(bank, PREFIX + stem, 0x2749c8a8)
            bones, meshes, count = struct.unpack_from("<3H", model, 6)
            assert struct.unpack_from("<I", mrl, 8)[0] == count
            g.put(part + 1168, bones)
            g.put(part + 252, count)
            if bank is original:
                for drawn in (False, True, False):
                    assert tick(drawn, 3) == (1 << 512) - 1, item
            elif item == 4198:
                assert bones == 11
                eclipse_layout(model)
                legacy_eclipse(g, part, tick)
                g.put(part + 252, count)
                eclipse(g, manager, tick, count == 7)
            else:
                assert (bones, meshes, count) == (17, 55, 55)
                wolf(g, part, manager, tick, item, mrl, lmt, actions)
    print("All three ordinary model masks unchanged. Stock controller passed with", hook)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--hook", type=Path, default=HOOK, help="Use this local build for replay")
    parser.add_argument("--eclipse-arc", type=Path, help="Overlay a candidate M06 ARC in memory")
    check(**vars(parser.parse_args()))
