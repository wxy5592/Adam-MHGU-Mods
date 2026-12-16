"""E494 drawn displacement with a fixed root step and the actual GU detour."""
import struct
from unicorn import UC_HOOK_CODE, arm_const as arm

import menu
import udeki
from lion import tick, write
from verify_hiden import api
from verify_skills import ROOT, TRAVEL, symbols


def fixture(g):
    assert TRAVEL in g.hooks
    # 281EF8 retains both pushes. The trampoline executes both displaced
    # instructions. Replace only the native step after them, once per call.
    write(g, 0x281F08, "2I", 0xECBD8B04, 0xE8BD88F0)
    g.cpu.ctl_remove_cache(0x281EF8, 0x281F10)
    steps = []

    def root(cpu, *_):
        actor = cpu.reg_read(arm.UC_ARM_REG_R4)
        steps.append(actor)
        write(g, actor + 64, "3f", 21, 26, 27)

    g.cpu.hook_add(UC_HOOK_CODE, root, begin=0x281F08, end=0x281F08)

    def frame(extra, slot=30, group=2, drawn=1, actor=g.actor):
        write(g, actor + 9478, "H2xH", group, slot)
        write(g, actor + 10057, "B", drawn)
        write(g, actor + 64, "3f", 11, 19, 32)
        steps.clear()
        g.run(0x281EF8, actor)
        assert steps == [actor]
        actual = struct.unpack("<3f", g.cpu.mem_read(actor + 64, 12))
        assert actual == (21 + extra, 26, 27 - extra / 2), (group, slot, extra, actual)

    return frame


def verify(g, paired):
    from thunder import activate, dodge, state
    frame = fixture(g)
    if paired:
        path = ROOT.parent / "paired-weapons/target/armv7a-none-eabi/release/libpaired_weapons.so"
        setter = dict(symbols(path, 0x9400000))["flavor_set"]

    for w in (0, 7, 11, 2, 12, 3, 9, 8, 14, 13, 6, 4, 10, 16, 17, 18, 1):
        write(g, g.eq + 1236, "B", w)
        tick(g)
        assert state(g)[1] == 0
        frame(0)
        if paired:
            assert g.run(setter, 64 + w, 1)
            frame(2)
        dodge(g, 4 if w in (4, 6) else 5)
        tick(g, 1)
        assert state(g) == (250000, 0)
        frame(2 if paired else 0)
        tick(g, 1)
        assert state(g) == (250000, 2400)
        assert udeki.rate(g, (2, 0)) == 1.
        frame(5, 0)
        frame(5)
        frame(5 if w == 1 else 0, 16)
        frame(0, drawn=0)
        frame(0, actor=g.remote)
        if paired:
            assert g.run(setter, 64 + w, 0)
            frame(5)
        if w == 2:
            write(g, g.actor + 5, "B", 2)
            frame(5, 7, 16)
            write(g, g.actor + 5, "B", 0)
            frame(0, 7, 16)

    # SnS: max(0.5, 0.2) + 0.2, check the threshold at rank 4.
    if paired:
        _, change, rank = api(g)
        for raw in (3, 4):
            assert change(1, raw)
            assert rank(1) == raw
            for enabled in (0, 1):
                assert g.run(setter, 65, enabled)
                for slot in (0, 16, 30):
                    frame(5 if raw == 3 else 7, slot)
    for group, slot in ((2, 1), (2, 2), (1, 1), (32, 0), (16, 13), (16, 0x8002)):
        frame(0, slot, group)
    for _ in range(39):
        tick(g, 120)
    tick(g, 118)
    assert state(g)[1] == 1
    frame(7 if paired else 5)
    tick(g)
    assert state(g) == (0, 0)
    frame(4 if paired else 0)
    activate(g)
    frame(7 if paired else 5)
    menu.set_thunder(g, False)
    frame(4 if paired else 0)
    print("E494: 17 weapons, single XZ step, timer, stance, peer, SnS and sigil passed", bool(paired))
