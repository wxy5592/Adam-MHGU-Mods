"""Replay E518's guard flash and type-44 impact as separate world particles."""
import struct

from unicorn import UC_HOOK_CODE, arm_const as arm
from gu_replay import STACK
from lion_fx import NX, COMBAT_NX, ROOT
import hit
import menu

PATH = r"effect\frontier_reflect\particles"
ORIGIN = (40., 80., 10.)  # Joint 6 in hit.verify, before the attack's +260 offset.
POINT = (40., 80., 300.)  # Closest point on part 3, not the sphere center at Z=270.
# Nine source layers. Two mesh animations expand into 8 and 15 keyed segments.
FLASH = list(range(7 + 8 + 15))


def particle_list(g):
    routes = (ROOT / "target/skills-fx/reflect.bin").read_bytes()
    assert list(struct.iter_unpack("<HH", routes)) == [(0, 30), (30, 1), (31, 1), (32, 1), (33, 1), (34, 20)]
    return load_pel(g, "frontier_reflect", 54)


def load_pel(g, namespace, count):
    source = COMBAT_NX if namespace == "frontier_reflect" else NX
    directory = source / "effect" / namespace
    data = (directory / "particles.pel").read_bytes()
    assert struct.unpack_from("<4s3I", data) == (b"PEL\0", 15, 0, count)
    # Supply the resource loader's parsed rows. Keep GU's handle lookup,
    # per-selector search, unit binding and release intact.
    pel, rows = g.alloc(176), g.alloc(4 * count)
    g.put(pel + 124, count)
    g.put(pel + 136, rows)
    pos = 16
    for i in range(count):
        end = pos + 1 + data[pos]
        path = data[pos + 1:end].decode().replace("\\", "/")
        assert path == f"effect/{namespace}/e{i}" and data[end] == 0
        layer = (source / (path + ".efl")).read_bytes()
        assert layer[:8] == b"EFL\0\x06\x03\x12\x20"
        if namespace == "frontier_reflect" and 30 <= i < 34:
            model, = struct.unpack_from("<I", layer, 52)
            start = 48 + (model >> 8) + 80
            mesh = (76, 32, 33, 34)[i - 30]
            assert layer[start:start + 48].split(b"\0", 1)[0] == rf"effect\frontier_reflect\m{mesh}".encode()
        row = g.alloc(192)
        pos = end + 1
        g.cpu.mem_write(row + 32, data[pos:pos + 160])
        assert g.half(row + 80) == i
        g.put(rows + i * 4, row)
        pos += 160
    assert data[pos:] == bytes(4)
    return pel


def verify(g):
    pel = particle_list(g)
    actor = g.actor
    requests, units, calls, impacts = [], [], [], []
    emit, impact = (g.symbols[name] for name in ("reflect_emit", "reflect_impact"))

    def load(_, kind, path, flags):
        assert (kind, g.string(path), flags) == (0x1889FDC, PATH, 1)
        requests.append(path)
        return pel

    def xyz(address):
        return struct.unpack("<3f", g.cpu.mem_read(address, 12))

    def observe(cpu, pc, *_):
        assert cpu.reg_read(arm.UC_ARM_REG_R0) == actor
        point = xyz(cpu.reg_read(arm.UC_ARM_REG_R1))
        if pc == emit:
            calls.append((point, cpu.reg_read(arm.UC_ARM_REG_R2) & 0xFFFF))
        else:
            impacts.append(point)

    def replay(collision, check):
        scene, manager = scene_queue(g, units, load)

        def guard(damage, *, flash=False, visible=False, yaw=0, source=1, cancel=False):
            calls.clear()
            units.clear()
            impacts.clear()
            g.put(actor + 4076, yaw)
            g.cpu.mem_write(actor + 12820, struct.pack("<HBBHHh", 0, 37, 0, yaw, source, 0))
            assert g.run(0x2EE508, actor) == 1
            assert g.cpu.reg_read(arm.UC_ARM_REG_SP) == STACK
            assert calls == ([(ORIGIN, yaw)] if flash else []) and not impacts
            assert [g.get(u + 68) for u in units] == (FLASH if visible else [])
            if cancel:
                menu.set_enabled(g, False)
            check(damage)
            assert calls == ([(ORIGIN, yaw)] if flash else [])
            assert impacts == ([POINT] if damage else []), impacts
            selectors = [g.get(u + 68) for u in units]
            if visible and damage:
                # The fixed model 76 and exactly one of the three 32–34 variants.
                assert selectors[:-2] == FLASH, selectors
                assert sorted(selectors[-2:]) in ([30, 31], [30, 32], [30, 33]), selectors
            else:
                assert selectors == (FLASH if visible else []), selectors
            for unit in units:
                assert g.get(unit + 52) == pel and g.get(unit + 64) == 1
                proof = unit + 128
                assert g.get(proof + 12) == 1 and g.get(proof + 192) == 0
                if g.get(unit + 68) in FLASH:
                    assert g.get(proof + 4) == 0xA and xyz(proof + 176) == ORIGIN
                    assert xyz(proof + 32) == (0., yaw * 360. / 65536., 0.)
                else:
                    assert xyz(proof + 176) == POINT

        guard([])  # Default off.
        menu.set_enabled(g, True)
        guard([], source=0xFFFF)
        g.put(actor + 10104, 0)
        guard([])
        g.put(actor + 10104, 240)
        g.put(0x188A0D4, manager)
        guard([102], flash=True)  # No particle scene. Damage must still settle.
        g.put(0x2126F48, g.alloc(16))
        g.put(0x188A0D4, 0)
        guard([102], flash=True)  # No PEL manager.
        assert not requests
        g.put(0x188A0D4, manager)
        guard([102], flash=True)  # PEL still loading.
        assert len(requests) == 1
        g.put(pel + 80, 1)
        guard([102], flash=True, visible=True)  # No particle RNG, zero fallback.
        assert [g.get(u + 68) for u in units[-2:]] == [30, 31]
        # Real GU B91E68(stream=1) -> 7CC110. With three zero words and a
        # fourth word below 2^21, the first three draws each return that word.
        rng = g.alloc(640)
        g.put(0x2126554, rng)
        for seed in (0x4000, 0x81FF, 0xC3FE):
            g.cpu.mem_write(rng + 32, struct.pack("<4I", 0, 0, 0, seed))
            guard([102], flash=True, visible=True)
            assert g.get(rng + 32) == seed
            assert [g.get(u + 68) for u in units[-2:]] == [30, 31 + seed % 3]
            rays = units[-2] + 128
            assert xyz(rays + 32) == (0., seed * 360. / 65536., 0.)
            assert all(abs(v - (0.8 + (seed & 1023) * 0.0004)) < 1e-6 for v in xyz(rays + 48))
        g.put(collision + 8220, 0)
        guard([], flash=True, visible=True, yaw=0x4000)  # No target in range.
        g.put(collision + 8220, 4)
        g.cpu.mem_write(scene + 77, b"\x08")
        guard([102], flash=True)  # Another area displayed.
        g.cpu.mem_write(scene + 77, b"\x07")
        guard([], flash=True, visible=True, cancel=True)  # Off before 17C11C.
        guard([])
        assert len(requests) == 1

    saved = {addr: g.get(addr) for addr in (0x188A0D4, 0x2126F48, 0x2126A64, 0x2126554)}
    spies = [g.cpu.hook_add(UC_HOOK_CODE, observe, begin=p, end=p) for p in (emit, impact)]
    try:
        hit.verify(g, guard_scene=replay)
    finally:
        for spy in spies:
            g.cpu.hook_del(spy)
        for addr, value in saved.items():
            g.put(addr, value)
    if 0xC90380 in g.hooks:
        from verify_weapon_styles import verify_effects
        verify_effects(g, COMBAT_NX, "reflect")
    print("E518 GU 3010:32 at joint 6, all three type-44 variants, miss, cancel and resource gates passed")


def scene_queue(g, units, load):
    scene, manager = g.alloc(96), g.alloc(128)
    g.put(0x188CA48, scene)
    g.cpu.mem_write(scene + 77, b"\x07")
    resources, vt, loader = g.alloc(16), g.alloc(64), g.alloc(4)
    g.put(0x2126A64, resources)
    g.put(resources, vt)
    g.put(vt + 48, loader)
    g.stub(loader, load)
    g.stub(0x887648, lambda *_: 0)
    g.stub(0x887660, lambda *_: 0)
    g.stub(0x3288C4, g.alloc)
    g.stub(0x328900, lambda unit, *_: g.put(unit, 0x17529CC))
    g.stub(0xC067EC, lambda _, layer, unit, _arg: units.append(unit))
    g.put(0x188A0D4, 0)
    g.put(0x2126F48, 0)
    g.put(0x2126554, 0)
    g.put(manager + 92, 16)
    for offset, size in ((96, 64), (100, 128), (104, 64), (108, 8)):
        g.put(manager + offset, g.alloc(size))
    g.put(g.get(manager + 108) + 4, 0xFFFFFFFF)
    return scene, manager
