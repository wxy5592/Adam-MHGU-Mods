"""Replay ACB1 with real HXR1/HXE1, GU native damage and optional Utilities."""
import argparse
from pathlib import Path
import struct
import sys

from unicorn import UC_HOOK_CODE, arm_const as arm

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_skills as skills
from verify_style import MANAGER, api_for
import adapt
import futai
import kenshin
import menu

LEGACY = {0x176AD0, 0x16DC80}
SHARED = {0x170A98, 0x16DC78}


def content_first(sdk):
    # Both Adam NROs can have completed initialization before the SDK loads.
    # Do not claim either fallback site during that temporary gap.
    g = skills.boot(skills.ELF, None, order=())
    g.inline_hooks |= skills.SITES | {0x170968, 0x9D6F8}
    g.grid_hooks |= skills.SITES | {0x170968, 0x9D6F8}
    g.put(0x188C76C, MANAGER)
    skills.adam.load(g)
    skills.load_registration(g)
    combat = g.load(skills.PLUGIN, skills.BASE)
    for callback in ("forge_onLoad", "forge_onInit"):
        g.run(combat[callback], MANAGER)
    assert not (LEGACY | SHARED) & g.hooks.keys()
    runtime = g.load(sdk, 0x9000000)
    for callback in ("forge_onLoad", "forge_onInit"):
        g.run(runtime[callback], MANAGER)
    for _ in range(2):
        g.run(combat["forge_onUpdate"], MANAGER)
    assert SHARED <= g.hooks.keys() and not LEGACY & g.hooks.keys()


def combined(sdk, reverse, utilities):
    g = skills.start(sdk, reverse=reverse, utilities=utilities)
    assert SHARED <= g.hooks.keys() and not LEGACY & g.hooks.keys()
    assert not (LEGACY & g.skill_attempts.keys())
    if utilities and reverse:
        menu.preference(g, "剑神", "伤害显示", "独立显示", "合并显示")
    calls, reports, rows = [], [], []

    def before(ctx, attack, *_):
        calls.append(("before", g.get(ctx + 4), g.half(attack + 4)))
        # Simulate an earlier weapon modifier; GU must see the edit exactly
        # once, and the second sword strike must scale that edited motion.
        g.cpu.mem_write(attack + 4, struct.pack("<h", 60))
        return 19

    def physical(ctx, inputs, *_):
        calls.append(("row", g.get(ctx + 4), g.get(inputs)))
        g.put(inputs, 55)

    def after(ctx, token, result, event):
        hit = g.get(ctx + 4)
        calls.append(("after", token, g.half(hit + 56), g.half(hit + 80)))
        assert event and g.get(event + 16) > 0, "accepted hit lost to a custom display"

    callbacks = [g.alloc(4) for _ in range(3)]
    for address, fn in zip(callbacks, (before, physical, after)):
        g.stub(address, fn)
    desc = g.alloc(20)
    g.cpu.mem_write(desc, struct.pack("<4siIII", b"TEST", 100, *callbacks))
    assert g.run(skills.hit_services(g)[0x16DC80], desc)
    listener = g.alloc(4)
    g.stub(listener, lambda event, *_: reports.append(g.get(event + 16)))
    assert g.run(g.get(api_for(g, b"mhgu::HunterDamageV2", b"HDM2")), listener)

    def row(cpu, *_):
        rows.append((cpu.reg_read(arm.UC_ARM_REG_R0), cpu.reg_read(arm.UC_ARM_REG_R1)))

    g.cpu.hook_add(UC_HOOK_CODE, row, begin=0x16DC80, end=0x16DC80)
    # This also checks two native credits and a single HP/stagger flush.
    kenshin.settlement(g, case=(False, 0, 16, 0, (40, 7)), before=futai.strike(0))
    hit = g.actor + 12320
    assert calls == [("before", hit, 50), ("row", hit, 50), ("row", hit, 50),
                     ("after", 19, 50, 9)], calls
    assert rows == [(60, 55)] * 2, rows
    if utilities:
        assert reports == ([47] if reverse else [40, 7]), reports
    else:
        assert len(reports) == 1, reports


def mixed_display(sdk, reverse, utilities):
    """A manually reported second strike must not swallow the first GU event."""
    import utilities_display
    g = skills.start(sdk, reverse=reverse, utilities=utilities)
    reports = utilities_display.listen(g)
    finished = []
    after = g.alloc(4)
    g.stub(after, lambda _, token, result, event: finished.append(
        g.get(event + 16) if event else None))
    desc = g.alloc(20)
    g.cpu.mem_write(desc, struct.pack("<4siIII", b"POST", 0, 0, 0, after))
    assert g.run(skills.hit_services(g)[0x16DC80], desc)
    kenshin.settlement(g)
    assert finished == [6], finished
    assert sorted((r[4], *r[12:]) for r in reports) == [
        (6, utilities_display.NS, 525), (31, 0, 0)], reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("--legacy", type=Path, help="older standard SDK without HXR1/HXE1")
    parser.add_argument("--utilities", type=Path)
    args = parser.parse_args()
    content_first(args.sdk)
    for reverse in (False, True):
        combined(args.sdk, reverse, None)
        if args.utilities:
            combined(args.sdk, reverse, args.utilities)
            mixed_display(args.sdk, reverse, args.utilities)
        adapt.strike(skills.start(args.sdk, reverse=reverse), 1, 0, (45, 9), [1, 0])
        if args.legacy:
            g = skills.start(args.legacy, reverse=reverse, utilities=args.utilities)
            assert LEGACY <= g.hooks.keys() and not SHARED & g.hooks.keys()
            if args.utilities:
                if reverse:
                    menu.preference(g, "剑神", "伤害显示", "独立显示", "合并显示")
                import utilities_display
                events = utilities_display.listen(g)
            kenshin.settlement(g, case=(False, 0, 16, 0, (43, 8)),
                               before=futai.strike(0, element=16))
            if args.utilities:
                assert [evt[4] for evt in events] == ([51] if reverse else [43, 8])
    for failure in ("missing", "rejected"):
        for site in LEGACY:
            g = skills.start(args.sdk, **{failure: site})
            assert not LEGACY & g.hooks.keys()
            assert any(f"SDK refused event for {site:x}" in line for _, line in g.logs)
            if site == 0x16DC80:
                adapt.strike(g, 2, 2, (31, 6), [1])
    print("HXR1/HXE1: SDK and content first, E501/E525, adaptation, restored inputs and denial passed")


if __name__ == "__main__":
    main()
