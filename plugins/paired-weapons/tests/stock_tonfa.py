"""Run the existing w11 GU scenarios against the untouched tonfa.nro."""
import os
from pathlib import Path
import struct
import sys

from unicorn import UC_HOOK_CODE, arm_const as arm

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stock_replay import activate

BASE = 0x9200000


def guard_test(g, actor, contact, callbacks, charge, dispatch_time, sprite, set_action, pad):
    """Replay normal guard and the private slot 14 GP through the standard SDK."""
    import verify_port as port
    tick = g.style_update(callbacks[b"descriptor"])
    register = g.get(port.api_for(g, b"mhgu::GuardStanceV2", b"GST2"))
    stance = callbacks[b"GuardStanceV2"]
    assert stance == BASE + 0x872b4 and g.get(stance + 4) == BASE + 0x9bfc
    g.cpu.mem_write(actor + 5078, struct.pack("<h", 100))
    # Baseline has no GuardBoostV1 provider. Exercise stamina and GU guard
    # skill extensions first, then use the existing FGB1-only replay.
    port.verify_guard_points(g, actor, pad, set_action, g.get(0x2126764), register, stance, True)
    port.verify_stance_boost(g, actor, set_action, tick)
    query = g.get(port.api_for(g, b"frontier::GuardBoostV1", b"FGB1"))
    g.cpu.hook_del(g.traps.pop(query))
    boosted = True
    g.stub(query, lambda owner, *_: int(boosted and owner == actor))
    inputs = g.alloc(40)
    set_action(32, 0)
    g.run(tick, actor, inputs)
    wide = callbacks[b"GuardStanceV2"]
    assert g.half(wide) == 21845
    # Check the widened descriptor still calls the original effect and sound
    # callback. A null actor takes its own safe not-displayed branch.
    observed = []
    original = g.get(stance + 4)
    hook = g.cpu.hook_add(UC_HOOK_CODE, lambda cpu, *_: observed.append(
        tuple(cpu.reg_read(reg) for reg in (arm.UC_ARM_REG_R0, arm.UC_ARM_REG_R1, arm.UC_ARM_REG_R2))),
        begin=original, end=original)
    point = g.alloc(12)
    g.run(g.get(wide + 4), 0, point, 1234)
    g.cpu.hook_del(hook)
    assert observed == [(0, point, 1234)]
    # Only the three guard slots select a descriptor. Non-guard actions
    # do not consume it, and a return to guard resamples FGB1.
    boosted = False
    set_action(1, 0)
    g.run(tick, actor, inputs)
    assert callbacks[b"GuardStanceV2"] == wide
    set_action(32, 1)
    g.run(tick, actor, inputs)
    assert callbacks[b"GuardStanceV2"] == stance
    # Isolate the GP's default 16..21 window without GU Guard +1/+2.
    g.cpu.hook_del(g.traps.pop(0x2864C4))
    g.stub(0x2864C4, lambda *_: 0)
    g.stub(0x2F4A2C, lambda *_: 30)
    g.cpu.mem_write(actor + 1276, struct.pack("<3f", 0., 0., 90.))
    set_action(1, 0)
    g.put(actor + 10057, 1)
    for buttons in (0, 0x20, 0x20, 0x20, 0):
        pad.poll(buttons)
        pad.dispatch()
    assert g.half(actor + 9482) == 0x800e
    g.put(actor + 1268, 0)
    damage, special = g.alloc(4), g.alloc(4)
    for frame in (15, 16, 21, 22):
        g.cpu.mem_write(actor + 1276, struct.pack("<3f", frame + 1., frame, 90.))
        pad.poll(0)
        pad.dispatch()
        for boosted in (False, True, False):
            for angle in (20025, 20026, 21845, 21846, -21845, -21846):
                inside = abs(angle) <= (21845 if boosted else 20025)
                result = g.run(g.hooks[0x2F2BA0], actor, angle & 0xffff)
                assert result == int(inside and 16 <= frame < 22), (frame, boosted, angle, result)
            if frame == 16 and boosted:
                g.put(actor + 12820, 0x100)
                assert not g.run(g.hooks[0x2F2BA0], actor, 21845)
                g.put(actor + 12820, 0)
                for angle in (21846, 21845):
                    g.put(actor + 12824, angle)
                    g.put(damage, 55)
                    g.put(special, 1)
                    ok = g.run(g.hooks[0x2F0670], actor, 0, damage, special)
                    assert ok == int(angle == 21845)
                    assert (g.get(damage), g.get(special)) == ((0, 0) if ok else (55, 1))
                assert g.half(actor + 9482) == 0x800e
    print("Tonfa FGB1 private guard window, exclusions, both cones and settlement passed")


def peer_tags(g, actor, callbacks):
    """Decode on a real peer, then execute stock strike through tag assembly."""
    manager = g.get(0x1885B58)
    peer = g.alloc(14000)
    g.put(manager + 32, peer)
    g.put(peer, g.get(actor))
    position = g.get(callbacks[b"StylePositionState"] + 4)
    adjust = g.get(callbacks[b"StylePhysicalPowerV1"] + 4)
    row = g.alloc(40)
    for code, tier, featured in ((7, 6, False), (6, 6, True), (255, 6, True), (1, 1, False)):
        g.run(position, peer, 0xff00 | code)
        assert g.run(adjust, peer, 100) == 100 + 10 * tier
        for hit in (12, 14, 27, 28, 36):
            for reg, value in (
                (arm.UC_ARM_REG_R4, 0),
                (arm.UC_ARM_REG_R6, g.cpu.mem_read(BASE + 0x885f8 + 0x144 + 0x13b, 1)[0]),
                (arm.UC_ARM_REG_R7, row),
                (arm.UC_ARM_REG_R8, 0),
                (arm.UC_ARM_REG_R9, hit),
            ):
                g.cpu.reg_write(reg, value)
            tag = g.run(BASE + 0x6df4, until=BASE + 0x6e9c)
            flag = 0x8000 if featured and hit != 36 else 0
            assert tag == (flag | tier << 8 | hit), hex(tag)
            sp = g.cpu.reg_read(arm.UC_ARM_REG_SP)
            assert g.cpu.mem_read(sp + 0x16, 1)[0] == 0  # No second motion bonus.
    g.put(manager + 32, 0)
    assert g.run(adjust, peer, 100) == 100
    print("Tonfa remote day tags, C6, normal strikes and expired peer slot passed")


def main(sdk, folder, selected):
    workspace = Path(__file__).resolve().parents[4]
    vita = workspace / "mhfz主文件.elf"
    dat = Path(os.environ.get("MHFZ_DAT", workspace / "MHF/dat")) / "mhfdat.bin"
    os.environ["MHGU_SDK"] = str(sdk)
    os.environ["MHFZ_ELF"] = str(vita)
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tonfa/tests"))
    import verify_hiden as hiden
    import verify_weapon_day as day
    import verify_port as port
    # load_settings uses the symbol reader in switch-axe-extreme/tests.
    del sys.modules["verify_weapon_day"]

    port.PLUGIN = folder / "tonfa.nro"
    # The local manual and smithy contain Adam-only text and equipment.
    # Neither is supplied by the stock controller or the battle hooks.
    port.verify_guide = lambda g: None
    port.verify_smithy = lambda g, api: None
    select = port.select_character

    def initialized(g, *args):
        additions = activate(g, {17: BASE})
        assert sum(BASE <= pc < BASE + 0x2d000 for pc in additions) == 24
        return select(g, *args)

    port.select_character = initialized
    if "guard" in selected:
        port.replay(gauge_test=guard_test)
    if "day" in selected:
        def featured(g, actor, *args):
            details = []

            def observe(cpu, *_):
                if cpu.reg_read(arm.UC_ARM_REG_R1) & ~255 == 0x50000:
                    details.append(cpu.reg_read(arm.UC_ARM_REG_R0))

            g.cpu.hook_add(UC_HOOK_CODE, observe, begin=BASE + 0x940, end=BASE + 0x940)
            day.scenario(g, actor, *args)
            slot = g.cpu.mem_read(actor + 4177, 1)[0]
            assert details and all(d >> 16 == 0x100 | (slot + 1) for d in details), details
        port.replay(day_test=featured)
    if "sigils" in selected:
        port.replay(gauge_test=day.gauges)
    if "hiden" in selected:
        hiden.source = hiden.reference(vita, dat)

        def tiers(g, actor, callbacks, *args):
            hiden.scenario(g, actor, callbacks, *args)
            peer_tags(g, actor, callbacks)
        port.replay(hiden_test=tiers)
    if "combat" in selected:
        # Reuse the real Adam combat component instead of the tier mock.
        from unittest.mock import patch
        with patch.object(sys, "argv", [sys.argv[0], str(sdk), str(vita)]):
            import verify_hiden_tonfa as combat
        combat.boot = port.boot
        with patch.object(port, "boot", combat.start):
            port.replay(hiden_test=combat.scenario)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:3]), sys.argv[3:] or ("day", "sigils", "hiden", "guard"))
