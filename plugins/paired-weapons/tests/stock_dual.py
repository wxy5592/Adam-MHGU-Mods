"""Run real Dual Blades upkeep, polish and peer packets with the stock NRO."""
from pathlib import Path
import json
import struct
import sys
from unicorn import UC_HOOK_CODE, arm_const as arm

sys.path.insert(0, str(Path(__file__).resolve().parent))
import azure_sdk
import stock_replay

PLUGINS = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(PLUGINS / name / "tests") for name in
                ("dual-blades-extreme", "great-sword-extreme")]
import verify_style as style


def save(weapons, *, slot=0):
    data = json.loads(azure_sdk.selected_styles(weapons))
    data["slot"] = slot
    return json.dumps(data).encode()


def sweep(polish):
    g, _, desc, manager, _, packet, actor, peer, *_ = polish.network_scene(
        11, "dual-blades-extreme", 0x174F2B4)
    gear = g.get(actor + 5060)
    g.cpu.mem_write(gear + 1236, b"\x0b")
    for pc in (0x282FD8, 0x2A2560, 0x2E9B7C, 0x2864C4, 0x2A2444, 0x53A06C):
        if pc in g.traps:
            g.cpu.hook_del(g.traps.pop(pc))
    action = style.setup_controller(g, actor)
    for pc in (0x2B6E5C, 0x2AD288, 0x2864D4, 0xDD4C4):
        g.stub(pc, lambda *_: 0)
    g.stub(0xDF814, lambda *_: gear)
    update, inputs = g.style_update(desc), g.alloc(40)
    toggle = polish.install_flavor(g, 15)
    submit = g.stock_dual + 0x12f70
    fx = g.get(style.api_for(g, b"frontier::SigilFxV1", b"SFX1"))
    hits, flashes = [], []

    def sample(cpu, *_):
        hits.append((cpu.reg_read(arm.UC_ARM_REG_R1), g.half(cpu.reg_read(arm.UC_ARM_REG_R0) + 2)))

    def flash(cpu, *_):
        flashes.append(cpu.reg_read(arm.UC_ARM_REG_R0))

    g.cpu.hook_add(UC_HOOK_CODE, sample, begin=submit, end=submit)
    g.cpu.hook_add(UC_HOOK_CODE, flash, begin=fx, end=fx)

    def tick(frame):
        g.cpu.mem_write(actor + 1276, struct.pack("<2f", frame + 1, frame))
        g.run(update, actor, inputs)

    for enabled in (False, True, False):
        toggle(enabled)
        action(1, 0)
        tick(0)
        hits.clear()
        flashes.clear()
        action(16, 0x800f)
        for frame in (0, 36, 72):
            tick(frame)
        expected = [16, 7] if enabled else [11, 5]
        assert hits == [(actor, n) for n in expected], (enabled, hits)
        assert flashes == [actor] * enabled, flashes
    print("GU Dual Blades sweep rows 43/56, both multipliers and one FX cue passed")

    process, position = g.alloc(48), g.alloc(64)
    g.put(process + 36, 1)
    g.put(0x1897F78, g.alloc(17600))
    g.stub(0x9FBA6C, lambda *_: 0)
    g.stub(g.originals[0x9FC3D8], lambda _, __, payload, ___:
           g.cpu.mem_write(position, bytes(g.cpu.mem_read(payload, 48))) or 1)

    def remote_sweep(enabled, *, snapshot=True):
        action(1, 0)
        tick(0)
        action(16, 0x800f)
        tick(0)
        g.run(0x1FED90, packet, actor, 0)
        g.run(0x1FF308, packet, peer)
        if snapshot:
            toggle(enabled)
            g.run(0x200438, process, actor)
            g.run(0x1FFFF4, position, peer)
        toggle(not enabled)
        hits.clear()
        flashes.clear()
        for frame in (0, 36, 72):
            g.cpu.mem_write(peer + 1280, struct.pack("<f", frame))
            g.run(0x282DA8, peer)
        expected = [16, 7] if enabled else [11, 5]
        assert hits == [(peer, n) for n in expected], (enabled, hits)
        assert flashes == [peer] * enabled, flashes

    remote_sweep(False)
    remote_sweep(True)
    g.put(manager + 32, 0)
    g.stub(g.originals[0x282DA8], lambda *_: 0)
    g.run(g.hooks[0x282DA8], actor)
    g.cpu.hook_del(g.traps.pop(g.originals[0x282DA8]))
    g.put(manager + 32, peer)
    remote_sweep(False, snapshot=False)
    print("GU peer sweep uses sender only and forgets a departed player")


def check(sdk, folder):
    azure_sdk.use_sdk(style, sdk)
    style.character_save = save
    import verify_weapon_day as day
    import verify_polish as polish
    import verify_gs_db_multiplayer as network

    install = polish.install_flavor
    register = style.load_registered_style

    def load(g, nro, *, base=0x9200000):
        assert nro.name == "dual_blades_extreme.nro"
        g.stock_dual = base
        return register(g, folder / nro.name, base=base)

    def flavor(g, *args, **kw):
        toggle = install(g, *args, **kw)
        stock_replay.activate(g, {11: g.stock_dual})
        return toggle

    network.load_registered_style = style.load_registered_style = load
    day.install_flavor = polish.install_flavor = flavor
    day.check(sdk)
    polish.check()
    sweep(polish)


if __name__ == "__main__":
    check(*map(Path, sys.argv[1:]))
