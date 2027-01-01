"""Real HunterDamageV2, MHGU Utilities, and optional DPS / hit sync."""
import struct
from unicorn import UC_HOOK_CODE, arm_const as arm
from verify_style import MANAGER, api_for

import kaiki
import kenshin
import menu

BASE = 0x9800000
NS = int.from_bytes(b"FSK1", "little")
EVENT = struct.Struct("<3ffIHBBBBBBII")
BLUE = (64, 159, 255)
LABELS = {k: f"{name}##{NS:08x}:{k:x}" for k, name in (
    (522, "怪奇追伤"), (525, "剑神 第二击"), (518, "反射"), (480, "巧流"))}


def prepare(g, path, reverse):
    sites = {0x170968, 0x17885C, 0x9D6F8}
    g.inline_hooks |= sites
    g.grid_hooks |= sites
    if reverse:
        load(g, path)


def sdk_hook(g):
    original = g.hook

    def install(ret, address, detour, saved):
        if address not in (0x170968, 0x9D6F8):
            return original(ret, address, detour, saved)
        # Preserve the actual two-word Forge jump for the outer DPS hook.
        tr = g.alloc(16)
        g.cpu.mem_write(tr, bytes(g.cpu.mem_read(address, 8)) + struct.pack("<II", 0xE51FF004, address+8))
        g.cpu.mem_write(address, struct.pack("<II", 0xE51FF004, detour))
        g.hooks[address], g.trampolines[address] = detour, tr
        g.put(saved, tr)
        g.cpu.mem_write(ret, struct.pack("<6I", address, detour, tr, 0, 0, 0))
        return ret

    return install


def load(g, path):
    g.io = g.alloc(2048)
    g.strokes = []

    def draw(_, points, count, color):
        assert 2 <= count <= 22
        g.strokes.append(color.to_bytes(4, "little"))

    g.labels, g.toggle = [], set()

    def checkbox(name, value, *_):
        label = g.string(name)
        g.labels.append(label)
        if label in g.toggle:
            g.cpu.mem_write(value, bytes([(g.get(value) & 1) ^ 1]))
            return 1
        return 0

    g.hud = g.load(path, BASE, {
        "igTreeNodeEx_Str": lambda *_: 1,
        "igTreePop": lambda *_: 0,
        "igCheckbox": checkbox,
        "igSliderInt": lambda *_: 0,
        "igGetIO_Nil": lambda *_: g.io,
        "igGetBackgroundDrawList_Nil": lambda *_: g.io + 1024,
        "ImDrawList_AddPolyline": draw,
        "ImDrawList_AddConvexPolyFilled": draw,
        "ImDrawList_AddConcavePolyFilled": draw,
    })
    for entry in ("forge_onLoad", "forge_onInit"):
        g.run(g.hud[entry], MANAGER)


def listen(g):
    api = api_for(g, b"mhgu::HunterDamageV2", b"HDM2")
    reports = []
    listener = g.alloc(4)
    g.stub(listener, lambda ptr, *_: reports.append(EVENT.unpack(g.cpu.mem_read(ptr, EVENT.size))))
    assert g.run(g.get(api), listener)
    return reports


def verify(args):
    from verify_skills import start
    poison = (True, 0, 2, 2, (69, 6))

    def run(case, pairs, before=None, reverse=False, scale=1., network=False, rejected=None,
            disabled=None, crit=None, top=0., physical=50, hz=None, merged=(), rows=None):
        g = start(args.sdk, reverse=reverse, utilities=args.utilities, rejected=rejected, sdk_hook=sdk_hook,
                  paired=args.paired if before is kaiki.dual else None)
        assert {0x170968, 0x9D6F8, 0x177290, 0x177334} <= g.hooks.keys()
        reports = listen(g)
        for e in merged:
            menu.preference(g, {522:"怪奇", 525:"剑神"}[e], "伤害显示", "独立显示", "合并显示")
        if disabled:
            g.toggle.add(LABELS[disabled])
        g.run(g.hud["forge_onImGuiRender"])
        assert set(LABELS.values()) <= set(g.labels), g.labels
        counted = []
        if args.dps:
            import dps
            dps.install_dps(g, args.dps)
            pc = dps.DPS_BASE + 0x3D80
            g.cpu.hook_add(UC_HOOK_CODE, lambda c, *_: counted.append(c.reg_read(arm.UC_ARM_REG_R10)),
                           begin=pc, end=pc)
        cameras, camera = g.alloc(128), g.alloc(512)
        g.put(0x2126504, cameras)
        g.put(cameras + 84, camera)
        y = -top
        g.cpu.mem_write(camera + 60, struct.pack("<4f", 90., 0., y, 100.))
        g.cpu.mem_write(camera + 100, struct.pack("<f", y))
        scene = g.alloc(256)

        def setup(g, hit, zone):
            if before:
                before(g, hit, zone)
            g.put(0x188CA48, scene)
            g.put(scene + 28, 5)
            g.put(g.get(g.quest + 164) + 8, 1234)

        kenshin.settlement(g, args.recomp.read_bytes() if network else None, case, setup, scale,
                           physical=physical)
        if before is kaiki.dual:
            g.release_pair()
        if args.dps:
            assert counted == [sum(pair) for pair in pairs], (case, counted)
        # Native HDM2 publishes at 170968 return. Explicit reports may precede it.
        expected = []
        for n, (main, extra) in enumerate(pairs):
            expected.append((main, NS if n else 0, 525 if n else 0))
            if extra:
                expected.append((extra, NS, 522))
        if rows is not None:
            expected = [(n, NS if source else 0, source) for n, source in rows]
        if rejected:
            expected = [(sum(pairs[-1]), 0, 0)]
        assert sorted((r[4], *r[12:]) for r in reports) == sorted(expected), (case, reports, expected)
        if not rejected:
            assert sum(r[4] for r in reports) == sum(map(sum, pairs))
        for r in reports:
            assert r[6:9] == (3, 2, 1), r
            if hz is not None:
                assert r[9] == hz, r
            if r[13] == 522:
                assert r[3] == 1 and not any(r[10:12]), r
            elif crit is not None:
                assert (2 if r[3] > 1 else 1 if r[3] < 1 else 0) == crit, r
        assert not any(pc >= 0x9000000 for pc in g.skill_attempts)
        g.cpu.mem_write(g.io + 8, struct.pack("<5f", 1280., 720., 1., 1., 1/60))
        g.run(g.hud["forge_onImGuiFreeRender"])
        blue = disabled != 522 and any(k == 522 for _, _, k in expected)
        assert (bytes(BLUE) + b"\xff" in g.strokes) == blue, (reports, set(g.strokes))
        assert g.strokes
        return len(g.strokes)

    def single(g, *_):
        menu.set_kenshin(g, False)

    def adaptive(g, hit, zone):
        import adapt
        adapt.configure(g, 1, 0)
        adapt.write(g, g.actor + 5078, "h", 100)
        adapt.write(g, g.actor + 11120, "BB", 100, 0)
        adapt.write(g, zone, "3B", 30, 60, 50)
        g.put(hit + 64, 0x102)

    for reverse in (False, True):
        run((False, 0, 0, 0, (45, 9)), [(45, 0), (9, 0)], adaptive, reverse, hz=43,
            network=bool(args.recomp), merged=(525,) if reverse else (),
            rows=[(54, 0)] if reverse else None)
        both = run(None, [(31, 0), (6, 0)], reverse=reverse)
        assert run(None, [(31, 0), (6, 0)], reverse=reverse, disabled=525) < both
        run(poison, [(26, 43), (5, 1)], reverse=reverse)
        run((True, 0, 4, 4, (140, 11)), [(28, 126), (5, 7)], reverse=reverse)
        run((True, 0, 2, 0, (26, 5)), [(26, 0), (5, 0)], reverse=reverse)
        run((True, 0, 1, 1, (31, 6)), [(31, 0), (6, 0)], reverse=reverse)
        if args.paired:
            run((True, 11, 2, 4, (74, 11)), [(28, 53), (5, 7)], kaiki.dual, reverse)
            run((True, 11, 2, 4, (74, 11)), [(28, 53), (5, 7)], kaiki.dual, reverse,
                merged=(522, 525), rows=[(93, 0)])
        run(None, [(31, 0), (6, 0)], reverse=reverse, merged=(525,), rows=[(37, 0)])
        for merged, rows in (
            ((522,), [(69, 0), (6, 525)]),
            ((525,), [(31, 0), (43, 522), (1, 522)]),
            ((522, 525), [(75, 0)]),
        ):
            run(poison, [(26, 43), (5, 1)], merged=merged, rows=rows,
                reverse=reverse, network=bool(args.recomp) and reverse)
    run(poison, [(1, 0), (1, 0)], scale=.01, merged=(522, 525), rows=[(2, 0)])
    run((True, 0, 2, 2, (69,)), [(19, 32)], single, scale=.75, merged=(522,), rows=[(51, 0)])
    run((True, 10, 2, 2, (66,)), [(51, 15)], kaiki.projectile(10, 5, 9, 2.05),
        merged=(522, 525), rows=[(66, 0)])
    for case, before, pair, crit in kaiki.affinity_cases():
        run(case, [pair], before, crit=crit)
        run(case, [pair], before, crit=crit, merged=(522,), rows=[(sum(pair), 0)])
    # The same row crosses Utilities' weak-point threshold only on a sleeping target.
    run((True, 0, 1, 1, (26, 5)), [(26, 0), (5, 0)], physical=40, hz=50)
    run((True, 0, 1, 0, (21, 4)), [(21, 0), (4, 0)], physical=40, hz=40)
    for y in (65., 99.):
        run((True, 0, 2, 2, (69,)), [(19, 32)], single, scale=.75, top=y)
    run((False, 0, 2, 2, (26,)), [(26, 0)], single)
    run(poison, [(1, 0), (1, 0)], scale=.01)
    for site in (0x9D89C, 0x1770AC):
        run(poison, [(69, 0), (6, 0)], rejected=site)
        run(poison, [(69, 0), (6, 0)], rejected=site, merged=(522, 525))
    run(poison, [(26, 43), (5, 1)], disabled=522)
    for network in ([False, True] if args.recomp else [False]):
        run(poison, [(26, 43), (5, 1)], network=network)
        run((True, 8, 0, 2, (56, 6)), [(26, 30), (5, 1)], kaiki.phial_attack(5), network=network)
        for weapon, item, base in [(10, 5, 51), (4, 22, 75), (6, 22, 66)]:
            run((True, weapon, 2, 2, (base+15,)), [(base, 15)],
                kaiki.projectile(weapon, item, 9, 2.05), network=network)
    # Without DMN1, even a live HDM2 subscriber sees only the native final event.
    g = start(args.sdk, sdk_hook=sdk_hook)
    g.inline_hooks |= {0x170968, 0x17885C, 0x9D6F8}
    g.grid_hooks |= {0x170968, 0x17885C, 0x9D6F8}
    native = listen(g)
    menu.preference(g, "剑神", "伤害显示", "独立显示", "合并显示")
    menu.preference(g, "怪奇", "伤害显示", "独立显示", "合并显示")
    kenshin.settlement(g, None, poison)
    assert [(r[4], *r[12:]) for r in native] == [(6, 0, 0)], native
    import hit
    g = start(args.sdk, utilities=args.utilities, sdk_hook=sdk_hook)
    reports = listen(g)
    hit.verify(g)
    assert reports and all(r[12:] == (NS, 518) and r[4] > 0 for r in reports), reports
    g = start(args.sdk, utilities=args.utilities, sdk_hook=sdk_hook)
    menu.preference(g, "反射", "伤害显示", "开", "关")
    reports = listen(g)
    hit.verify(g)
    assert not reports, reports
    import evasion
    for visible in (True, False):
        g = start(args.sdk, utilities=args.utilities, sdk_hook=sdk_hook, reverse=visible)
        if not visible:
            menu.preference(g, "巧流", "伤害显示", "开", "关")
        reports = listen(g)
        evasion.counter(g)
        assert [(r[4],*r[12:]) for r in reports] == ([(39, NS, 480)] if visible else []), reports
    print("MHGU Utilities: separate/merged E525 and E522, E518, E480, HUD, both load orders and fallback passed")
