"""Replay temporary skill graphs and menus without changing the release plugin."""
import shutil
import struct
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_skills as replay
import guard
import hit
import menu


def register(root, modules, nodes=(), rows=(), extra=""):
    """Use the real graph compiler with alternate declarations and menu roots."""
    code = (replay.ROOT / "src/skills/mod.rs").read_text(encoding="utf8")
    start = code.index("// Skill registry")
    end = code.index("const fn ordered", start)
    # Keep the real module declarations for dependencies of shared handlers
    # (e.g. lion::adjusted_element). Only the fixture's E nodes are registered.
    registry = "".join(line for line in code[start:end].splitlines(keepends=True)
                       if line.startswith(("mod ", "pub(crate) mod ")))
    for module in modules:
        if f"mod {module};" not in registry:
            registry += f"mod {module};\n"
    registry += extra
    skills = [f"{module}::SKILL" for module in modules] + list(nodes)
    menu_rows = [f"{module}::MENU" for module in modules] + list(rows)
    states = "batsunou::STATES" if "batsunou" in modules else "&[]"
    # These fixtures intentionally register one rank only. Keep the full graph in verify_thunder.
    ranks = root / "src/skills/levels.rs"
    source = (replay.ROOT / "src/skills/levels.rs").read_text(encoding="utf8")
    source = source[:source.index("const fn lower")] + r"""
const fn lower(_:u16)->&'static [u16]{&[]}
impl MenuEntry {
    pub(crate) const fn max(&self)->u32 {1}
    pub(crate) fn effective(&self,level:u32)->u16 {if level==0{0}else{self.effect_id}}
    pub(crate) fn labels(&self)-> &'static [&'static CStr] { &[c"关",c"开"] }
    pub(crate) fn list_label(&self,level:u32)-> &'static CStr { self.labels()[level as usize] }
    pub(crate) fn title(&self)-> &'static CStr { self.name }
    pub(crate) fn describe(&self,_:u32)-> &'static CStr { self.help }
}
""" + source[source.index("const fn count"):]
    ranks.write_text(source,encoding="utf8")
    if "batsunou" in modules:
        states = "batsunou::STATES.split_at(4).0"
    registry += "const TIMED_PARENT: Option<(u16, fn() -> bool)> = None;\n"
    registry += f"const CHILD_STATES: &[(u16, u16, graph::Stance)] = {states};\n"
    registry += "const HIDDEN: &[Skill] = &[];\n"
    registry += "const NODES: &[Skill] = &ordered([" + ", ".join(skills) + "]);\n"
    registry += "pub(crate) const MENU: &[MenuEntry] = &menu_order([" + ", ".join(menu_rows) + "]);\n"
    (root / "src/skills/mod.rs").write_text(code[:start] + registry + code[end:], encoding="utf8")


def reject(root, error):
    result = subprocess.run(["cargo", "build", "--release"], cwd=root,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    assert result.returncode and error.encode() in result.stdout, result.stdout[-3500:]


def copy_project(root):
    source = replay.ROOT
    for folder in (".cargo", "link", "src"):
        shutil.copytree(source / folder, root / folder)
    for file in ("Cargo.lock", "build.rs", "armv7a-none-eabi.json", "rust-toolchain.toml",
                 "package.py", "README.md", "combat.md"):
        shutil.copyfile(source / file, root / file)
    reg = source / "registration"
    shutil.copytree(reg, root / "registration", ignore=shutil.ignore_patterns("target", "*.nro"))
    reg_manifest = root / "registration/Cargo.toml"
    reg_manifest.write_text(reg_manifest.read_text("utf8").replace("../../../crates/", "../../../../../crates/"), encoding="utf8")
    manifest = (source / "Cargo.toml").read_text(encoding="utf8")
    (root / "Cargo.toml").write_text(manifest.replace("../../crates/", "../../../../crates/"),
                                     encoding="utf8")


def build_fixture(root):
    source = replay.ROOT
    copy_project(root)
    skills = root / "src/skills"
    register(root, ("extra", "reflect", "probe"))
    for module in ("extra", "probe"):
        shutil.copytree(source / "templates/skill", skills / module)
    template = (source / "templates/skill/mod.rs").read_text(encoding="utf8")

    def define(module, system, effect, bit):
        skill = (template.replace("system_id: 0", f"system_id: {system}")
                 .replace("effect_id: 0", f"effect_id: {effect}")
                 .replace("usize::MAX", str(bit))
                 .replace("技能名称", f"T{system} E{effect}"))
        (skills / module / "mod.rs").write_text(skill, encoding="utf8")

    # E501 belongs after E518 because T206 follows T157. Synthetic E405 and E518 share T157.
    define("extra", 206, 501, 72)
    for system, effect, bit, error in [(0, 402, 37, "missing skill system ID"),
                                       (157, 0, 37, "missing skill effect ID"),
                                       (223, 518, 37, "duplicate skill effect ID"),
                                       (157, 402, 0, "duplicate skill bit"),
                                       (157, 402, 507, "skill bit outside FSK1"),
                                       (157, 402, 1013, "skill bit outside FSK1"),
                                       (157, 402, 1024, "skill bit outside FSK1")]:
        define("probe", system, effect, bit)
        reject(root, error)
    for children, error in (("999", "unknown skill effect ID"), ("402", "cyclic skill reference"),
                            ("501, 501", "duplicate child effect ID"), ("501", "cyclic skill reference")):
        define("probe", 157, 402, 37)
        define("extra", 206, 501, 72)
        def link(module, refs):
            path = skills / module / "mod.rs"
            path.write_text(path.read_text(encoding="utf8").replace("children: &[]", f"children: &[{refs}]"),
                            encoding="utf8")
        link("probe", children)
        if children == "501":
            link("extra", "402")
        reject(root, error)
    define("extra", 206, 501, 72)
    print("Invalid references, self-links, indirect cycles and duplicate direct children rejected")
    print("Missing system/effect IDs, duplicate effect IDs and duplicate/out-of-range save bits rejected")
    define("probe", 157, 405, 37)
    subprocess.run([sys.executable, "-X", "utf8", "package.py", "--no-fx"], cwd=root, check=True)


def verify():
    # A v1.0.0 slot with only reflection enabled, including its original checksum.
    path = "savedata:/05-forntier-skills-0.bin"
    legacy = struct.pack("<4sII124xI", b"FSK1", 0, 1, 0x394B5346)
    vm = replay.start(files={path: legacy})
    saved = dict(vm.files)
    with menu.window(vm, 0) as (press, _, panel, text):
        menu.open_list(vm, press, panel, text)
        assert (text[3, 1], text[4, 1], text[5, 1]) == ("T157 E405", "反射", "T206 E501")
        assert (text[3, 2], text[4, 2], text[5, 2]) == ("关", "开", "关") and menu.enabled(vm)
        assert "触发条件" in text["help"]
        press(menu.A)
        press(menu.A)
        press(menu.RIGHT)
        assert text[3, 2] == "开" and vm.files == saved
        press(menu.B)
        assert text[3, 2] == "关" and vm.files == saved
        press(menu.A)
        press(menu.RIGHT)
        press(menu.A)
        assert menu.enabled(vm) and text[3, 2] == "开"
        assert struct.unpack_from("<II", vm.files[path], 8) == (1, 1 << 5)
        press(menu.B)
        press(menu.DOWN)
        assert "太刀化解" in text["help"]
        press(menu.A)
        press(menu.A)
        press(menu.RIGHT)
        press(menu.A)
        press(menu.B)
        assert not menu.enabled(vm) and text[4, 2] == "关", (menu.enabled(vm),text)
        press(menu.DOWN)
        press(menu.A)
        press(menu.A)
        press(menu.RIGHT)
        press(menu.A)
        press(menu.B)
        assert text[5, 2] == "开"
        assert menu.leave(press) == 2
    data = vm.files[path]
    assert len(data) == 140 and data[:4] == b"FSK1"
    assert struct.unpack_from("<III", data, 8) == (0, 1 << 5, 1 << 8)
    cold = vm.reboot(vm.files)
    for slot, expected in [(0, "开"), (1, "关")]:
        with menu.window(cold, slot) as (press, _, panel, text):
            menu.open_list(cold, press, panel, text)
            assert (text[3, 2], text[4, 2], text[5, 2]) == (expected, "关", expected)
            assert menu.leave(press) == 2
    print("T157 E405/E518 before T206 E501, legacy FSK1 bits 0/37/72, cancel, reload and slots passed")


def verify_shared_events(root, plugin):
    """Two temporary listeners, two sites. Reverse registration tests T/E dispatch."""
    skills = root / "src/skills"
    register(root, ("extra", "probe"))
    for module, digit in (("extra", 2), ("probe", 1)):
        path = skills / module / "mod.rs"
        text = path.read_text(encoding="utf8").replace(
            "events: None,", "events: Some(Subscription::new(&[Source::CollisionStart, Source::Stats], listen)),")
        # Intentionally observe lifecycle callbacks independently of the save settings.
        text += """
use super::events::{Event, Source, Subscription};
unsafe fn listen(event: Event<'_>) {
    match event {
        Event::CollisionStart { manager } => unsafe {
            let log = manager as *mut u32;
            log.write(log.read() * 10 + DIGIT);
        },
        Event::Stats { modifiers, .. } => {
            modifiers.add_attack(10 * DIGIT);
            modifiers.add_affinity(DIGIT);
            modifiers.scale_elements(1.5);
        },
        _ => {}
    }
}
""".replace("DIGIT", str(digit))
        path.write_text(text, encoding="utf8")
    subprocess.run([sys.executable, "-X", "utf8", "package.py", "--no-fx"], cwd=root, check=True)
    with patch.multiple(replay, ROOT=root, PLUGIN=plugin, SITES={0x17260C, 0xE3FF8}):
        g = replay.start()
    log, calc = g.alloc(4), g.alloc(1024)
    calls = []

    def collision(manager, *_):
        calls.append(manager)
        g.put(manager, 5)
        return 77

    def stats(addr, actor, *_):
        calls.append((addr, actor, g.half(addr + 334)))
        return g.half(addr + 334)

    g.stub(g.trampolines[0x17260C], collision)
    g.stub(g.trampolines[0xE3FF8], stats)
    assert g.run(0x17260C, log) == 77 and g.get(log) == 512
    g.cpu.mem_write(calc + 334, struct.pack("<h", 7))
    g.cpu.mem_write(calc + 826, struct.pack("<6h", 200, 0, 1, 0, 3, 0))
    assert g.run(0xE3FF8, calc, g.actor) == 7
    assert calls == [log, (calc, g.actor, 10)], calls
    assert (g.half(calc + 334), g.half(calc + 826), g.half(calc + 834)) == (7, 230, 6)
    print("Two listeners share two hooks, T/E order, combined stats, base restore and one native call passed")


def skill_fixture(root, plugin, parent, singles, sites):
    """Expose existing E definitions directly without creating wrapper skills."""
    rows = [f'MenuEntry {{ effect_id: {effect}, bit: {bit}, name: c"{module}", help: c"test", sections: sections!("a", "b", "c") }}'
            for bit, (module, effect, _) in enumerate(singles, 32)]
    nodes = [path for _, _, path in reversed(singles)]
    extra = "use components::*;\n"
    if parent == "futai":
        nodes.append("Skill { system_id: 400, effect_id: 635, children: &[501,180], "
                     "events: None, changed: None, install: None }")
        rows.append('MenuEntry { effect_id: 635, bit: 48, name: c"outer", help: c"test", '
                    'sections: sections!("a", "b", "c") }')
    if parent == "batsunou":
        nodes.extend(["RUNNER", "CONSTITUTION_2"])
        rows.append('MenuEntry { effect_id: RUNNER.effect_id, bit: 50, name: c"run", '
                    'help: c"test", sections: sections!("a", "b", "c") }')
        rows.append('MenuEntry { effect_id: CONSTITUTION_2.effect_id, bit: 49, name: c"gu", '
                    'help: c"test", sections: sections!("a", "b", "c") }')
        nodes.append("Skill { system_id: 400, effect_id: 635, children: &[497], "
                     "events: None, changed: None, install: None }")
        rows.append('MenuEntry { effect_id: 635, bit: 48, name: c"outer", help: c"test", '
                    'sections: sections!("a", "b", "c") }')
    register(root, (parent,), nodes, rows, extra)
    subprocess.run([sys.executable, "-X", "utf8", "package.py", "--no-fx"], cwd=root, check=True)
    with patch.multiple(replay, ROOT=root, PLUGIN=plugin, SITES=sites):
        return replay.start()


def toggle(g, index):
    with menu.window(g, 0) as (press, _, panel, text):
        menu.open_list(g, press, panel, text)
        for _ in range(index // 8):
            press(menu.RIGHT)
        for _ in range(index % 8):
            press(menu.DOWN)
        press(menu.A)
        press(menu.A)
        press(menu.RIGHT)
        press(menu.A)
        press(menu.B)
        assert menu.leave(press) == 2


def exercise(g, size, parent, check):
    indices = set(range(size + 1)) - {parent}
    check(set())
    for index in sorted(indices):
        toggle(g, index)
        check({index})
        toggle(g, parent)
        check(indices)
        toggle(g, parent)
        check({index})
        toggle(g, index)
    for index in range(size + 1):
        toggle(g, index)
    check(indices)
    toggle(g, parent)
    check(indices)


def verify_encourage(root, plugin):
    """E007/E008/E212 can be direct roots or nested, overlapping descendants."""
    import batsunou
    from encourage import dose

    nodes = ["encourage::HALF", "encourage::IMMUNE", "encourage::MAESTRO"]
    for effect, children in [(630, "7,212"), (631, "630,7")]:
        nodes.append(f"Skill {{ system_id: 400, effect_id: {effect}, children: &[{children}], "
                     "events: None, changed: None, install: None }")
    rows = [f'MenuEntry {{ effect_id: {e}, bit: {32+i}, name: c"x{e}", '
            'help: c"test", sections: sections!("a", "b", "c") }'
            for i,e in enumerate((7,8,212,630,631))]
    register(root, (), nodes, rows)
    subprocess.run([sys.executable, "-X", "utf8", "package.py", "--no-fx"], cwd=root, check=True)
    with patch.multiple(replay, ROOT=root, PLUGIN=plugin, SITES={0x2F42D0, 0x2864C4}):
        g = replay.start()
    a = batsunou.prepare(g)
    callback = g.alloc(4)
    g.stub(callback, lambda *_: 0)
    g.put(g.get(a)+520, callback)
    g.stub(0x2864E0, lambda *_: 0)
    for i, stun, horn in [(0,9,0), (1,0,0), (0,0,0), (1,19,0), (2,19,1),
                          (4,9,1), (2,9,1), (3,9,1), (4,9,1), (3,19,0)]:
        toggle(g, i)
        assert dose(g, 19) == stun
        assert g.run(0x11C9ADC, a, 174, until=0x11C9AE0) == horn
    print("Standalone E007/E008/E212, nested grants, diamond, immunity priority and final removal passed")


def verify_children(root, plugin):
    import udeki
    import gouhou
    import immunity
    import batsunou
    import zetsurin
    singles = (("red", 28, "batsunou::RECOVERY"), ("evade", 178, "batsunou::EVASION"),
               ("cost", 289, "zetsurin::SKILL"), ("draw", 353, "WEAPON_HANDLING"),
               ("stamina", 356, "batsunou::STAMINA_RECOVERY"))
    g = skill_fixture(root, plugin, "batsunou", singles, batsunou.sites)
    a = batsunou.prepare(g)

    def check_stance(active):
        for drawn in (0, 1):
            g.run(0x2A2560, a, drawn)
            assert zetsurin.costs(g) == (zetsurin.ZETSURIN if 2 in active else zetsurin.BASE)
            assert g.run(0x2A69DC, a) == (2 if 1 in active else 0)
            assert batsunou.sample(g, a) == (4 if 4 in active else 2, 30 if 0 in active else 120)
            assert udeki.rate(g, (1, 1)) == (1.333 if 3 in active else 1)

    for i in range(5):
        toggle(g, i)
        check_stance({i})
        toggle(g, 5)
        for drawn in (0, 1):
            g.run(0x2A2560, a, drawn)
            assert zetsurin.costs(g) == (zetsurin.ZETSURIN if drawn or i == 2 else zetsurin.BASE)
            assert g.run(0x2A69DC, a) == (2 if drawn or i == 1 else 0)
            assert batsunou.sample(g, a) == (4 if not drawn or i == 4 else 2, 30 if not drawn or i == 0 else 120)
        toggle(g, 5)
        check_stance({i})
        toggle(g, i)
    check_stance(set())
    # Runner alone and combined with Constitution still use GU's 75.
    toggle(g, 7)
    assert zetsurin.costs(g) == (150., 150., .5, .5)
    toggle(g, 8)
    assert zetsurin.costs(g) == (75., 75., .5, .5)
    toggle(g, 2)
    assert zetsurin.costs(g) == zetsurin.ZETSURIN
    toggle(g, 2)
    assert zetsurin.costs(g) == (75., 75., .5, .5)
    toggle(g, 8)
    toggle(g, 7)
    # The GU child alone grants 156 at both GU callers. It must never
    # import E289 rounding or Runner, even after losing the last parent.
    for parent in (2, 5, 6):
        toggle(g, 8)
        for step, enabled in enumerate((False, True, False)):
            if step:
                toggle(g, parent)
            for drawn in (0, 1):
                g.run(0x2A2560, a, drawn)
                expected = zetsurin.ZETSURIN if enabled and (parent == 2 or drawn) else zetsurin.CONSTITUTION
                assert zetsurin.costs(g) == expected
                assert zetsurin.command_skill(g) == 1
                assert g.run(0x2864C4, g.remote, 156) == 0
        toggle(g, 8)
        assert zetsurin.command_skill(g) == 0
        check_stance(set())
    # The outer fixture provides only E497. Removing the inner menu source
    # must leave all five conditional grants reachable through the outer one.
    for row in (6, 5, 5):
        toggle(g, row)
        for drawn in (0, 1):
            g.run(0x2A2560, a, drawn)
            assert zetsurin.costs(g) == (zetsurin.ZETSURIN if drawn else zetsurin.BASE)
            assert g.run(0x2A69DC, a) == 2 * drawn
            assert batsunou.sample(g, a) == ((2, 120) if drawn else (4, 30))
            assert udeki.rate(g, (1, 2)) == 1.333
    toggle(g, 6)
    check_stance(set())
    with patch.multiple(replay, ROOT=root, PLUGIN=plugin, SITES=batsunou.sites):
        g = replay.start(missing=0x29BF34, fixture_sites={0x2864C4, 0x2A5CBC})
    a = batsunou.prepare(g)
    toggle(g, 6)
    check_stance(set())
    toggle(g, 2)
    check_stance({2})
    with patch.multiple(replay, ROOT=root, PLUGIN=plugin, SITES=batsunou.sites):
        g = replay.start(missing=0x2A5CBC, fixture_sites={0x2864C4, 0x29BF34})
    a = batsunou.prepare(g)
    toggle(g, 2)
    check_stance(set())
    toggle(g, 7)
    toggle(g, 8)
    assert zetsurin.costs(g) == (75., 75., .5, .5)
    print("E497/E289, GU Runner and Constitution, shared paths, removal and missing hooks passed")

    singles = (("fast", 190, "FAST_EATING"), ("life", 232, "TRUE_GUTS"),
               ("draw", 353, "WEAPON_HANDLING"), ("run", 452, "MOVEMENT_SPEED_2"))
    g = skill_fixture(root, plugin, "udeki", singles, udeki.sites)
    gouhou.setup(g)

    def check(active):
        values = [udeki.food(g, 0), udeki.damage(g), udeki.rate(g, (1, 1)), udeki.rate(g, (2, 1))]
        off, on = [1., (0, 0), 1., 1.], [1.7, (1, 1), 1.333, 1.265]
        assert values == [on[i] if i in active else off[i] for i in range(4)], values

    exercise(g, len(singles), 4, check)
    print("Four standalone skills, overlapping providers and compound removal passed")

    singles = (("ears", 288, "SUPER_EARPLUGS"), ("wind", 349, "STORM_WIND"),
               ("quake", 350, "TREMOR_RESISTANCE_2"))
    g = skill_fixture(root, plugin, "gouhou", singles, gouhou.sites)
    gouhou.setup(g)

    def reactions(active):
        for index, kinds in enumerate((gouhou.ROARS, gouhou.WIND, gouhou.TREMORS)):
            for kind in kinds:
                assert bool(gouhou.hit(g, kind, 23)) == (index not in active), (kind, active)
        gouhou.mount(g, 0 in active)

    exercise(g, len(singles), 3, reactions)
    with patch.multiple(replay, ROOT=root, PLUGIN=plugin, SITES=gouhou.sites):
        g = replay.start(missing=0x2F1918, fixture_sites={0x2F0F04})
    gouhou.setup(g)
    toggle(g, 3)
    assert any("E401 disabled" in msg for _, msg in g.logs)
    assert gouhou.hit(g, 7) and gouhou.hit(g, 18)
    toggle(g, 1)
    assert not gouhou.hit(g, 7) and gouhou.hit(g, 18)
    print("E288/E349/E350 standalone, mounted roar, wind, tremor and E401 overlap passed")

    singles = (("sleep", 5, "SLEEP"), ("poison", 11, "POISON"),
               ("paralysis", 2, "PARALYSIS"), ("stench", 14, "DEODORANT"),
               ("snow", 17, "SNOW"), ("iron", 366, "IRON_SKIN"),
               ("blast", 498, "BLAST_RESISTANCE"))
    g = skill_fixture(root, plugin, "immunity", singles, immunity.sites)
    immunity.setup(g)

    def ailments(active):
        # T148 occupies index 6, before the standalone T204.
        for src, dst in immunity.CASES:
            index = {10380: 1, 10412: 2, 10404: 0, 10460: 3, 10464: 7,
                     10440: 5, 10444: 5, 10560: 4}[dst]
            immunity.hit(g, src)
            assert bool(g.get(g.actor + dst)) == (index not in active), (src, active)
        for kind, dst in immunity.SNOW:
            immunity.hit(g, 0, kind=kind)
            assert bool(g.get(g.actor + dst)) == (4 not in active), (kind, active)
        for lr, index in ((0x2F3208, 3), (0x2FC83C, 3), (0x2F3A64, 7)):
            assert g.run(g.symbols["skills_lookup"], g.actor, 26, lr) == int(index in active)
        assert not g.run(0x2864C4, g.actor, 26)

    exercise(g, len(singles), 6, ailments)
    with patch.multiple(replay, ROOT=root, PLUGIN=plugin, SITES=immunity.sites):
        g = replay.start(missing=0x2F0F04, fixture_sites={0x2864C4})
    immunity.setup(g)
    for index in (1, 2, 6):
        toggle(g, index)
    # Poison needs both sources, paralysis only one. The incomplete parent stays silent.
    for effect in (11, 491):
        assert any(f"E{effect} disabled" in msg for _, msg in g.logs)
    ailments({2})
    print("Missing roar/unguarded source isolated E401, E011 and E491 as expected")
    print("Seven E491 children, three poison grades, separate stench/blast and overlap passed")


    import shuren
    from lion import write
    singles = (("martial", 359, "shuren::MARTIAL_KING"), ("focus", 302, "shuren::FOCUS"))
    g = skill_fixture(root, plugin, "shuren", singles, shuren.sites)
    with patch.object(shuren.lion_stats, "_refresh", lambda vm: vm.run(0xE1FE4, vm.eq + 4, vm.actor, 0, 0, 0)):
        shuren.setup(g)
    contact, row = g.actor + 12320, g.alloc(64)
    g.put(contact + 12, g.actor)
    write(g, g.actor + 10057, "B", 1)
    packets = []
    net = g.alloc(64)
    g.stub(0x9FC3D8, lambda _, __, packet, size: packets.append(g.get(packet + 20) & 0xffff8000))

    def martial(active):
        write(g, contact + 56, "h", 2)
        g.put(contact + 116, 2207)
        g.run(0x2B76CC, g.actor, contact, row, 68)
        assert g.half(contact + 56) == (10 if 0 in active else 2)
        assert g.run(0x2864C4, g.actor, 152) == int(1 in active)
        g.run(0x203ADC, net, g.actor)
        assert (packets.pop() == 0xa6528000) == (2 in active)

    active = set()
    martial(active)
    for index in (0, 1, 2, 2, 0, 1, 2, 2):
        toggle(g, index)
        active.symmetric_difference_update({index})
        martial({0, 1, 2} if 2 in active else active)
    print("E302 and E359 independently granted, only E528 advertises party protection")


    import kenshin
    import lion_stats
    singles = (("sharp",33,"kenshin::HANDICRAFT"), ("fire",180,"futai::HEROICS"))
    g = skill_fixture(root, plugin, "futai", singles, replay.FUTAI)
    for missing in [False, True]:
        if missing:
            with patch.multiple(replay, ROOT=root, PLUGIN=plugin, SITES=replay.FUTAI):
                g = replay.start(missing=0x173944,fixture_sites={0xE0DA0,0xE3FF8,0x17260C})
        lion_stats.prepare(g)
        write(g, g.actor+4, "B", 1)
        g.put(g.actor+5068,1)
        write(g, g.actor+5078, "h",40)
        for row, raw in [(1,360),(2,510),(3,510),(1,510),(2,510),(3,240)]:
            toggle(g,row)
            if missing:
                # Only E180 remains available when the common E501 root fails.
                raw = 360 if int.from_bytes(next(iter(g.files.values()))[12:16],"little") & 2 else 240
            assert lion_stats._refresh(g)[0] == raw
    print("Standalone E180, shared and nested E501, final source cleanup and missing element passed")

    singles = (("razor", 293, "kenshin::RAZOR"), ("handicraft", 33, "kenshin::HANDICRAFT"),
               ("speed", 38, "kenshin::SPEED"), ("sword", 368, "kenshin::SWORD"))
    g = skill_fixture(root, plugin, "kenshin", singles, kenshin.sites)
    kenshin.setup(g)

    def check_blade(active):
        assert kenshin.abilities(g) == tuple(int(i in active) for i in (1, 3, 2, 0))

    exercise(g, len(singles), 4, check_blade)
    with patch.multiple(replay, ROOT=root, PLUGIN=plugin, SITES=kenshin.sites):
        g = replay.start(missing=0x2AD2D8, fixture_sites=kenshin.sites - {0x2AD2D8})
    kenshin.setup(g)
    toggle(g, 4)
    check_blade(set())
    toggle(g, 3)
    check_blade({3})
    print("E033/E293/E368/E038 independently, shared with E525 and missing debit passed")


    import kaiki
    import lion_stats
    singles = (("boost", 71, "kaiki::BOOST"), ("expert", 474, "kaiki::EXPERT"),
               ("pursuit", 495, "kaiki::PURSUIT"))
    g = skill_fixture(root, plugin, "kaiki", singles, kaiki.sites)
    kaiki.prepare(g)

    def check_kaiki(active):
        # All children sort before T220. E071 alone scales, E474 alone converts.
        expected = {(False, False): (240,22), (True, False): (240,24),
                    (False, True): (245,9), (True, True): (246,10)}
        raw, status = expected[0 in active, 1 in active]
        g.forced_status = 1 in active
        assert lion_stats._refresh(g) == (raw, -10, 37, status)

    exercise(g, 3, 3, check_kaiki)
    with patch.multiple(replay, ROOT=root, PLUGIN=plugin, SITES=kaiki.sites):
        # E474 alone still converts projectiles even when E495 is unavailable.
        g = replay.start(missing=0x177554, fixture_sites={0x176AD0, 0xE3FF8, 0x2ACFB8, 0x2B76CC, 0x1786A4})
    kaiki.prepare(g)
    toggle(g, 3)
    check_kaiki(set())
    toggle(g, 0)
    check_kaiki({0})
    toggle(g, 1)
    check_kaiki({0, 1})
    with patch.multiple(replay, ROOT=root, PLUGIN=plugin, SITES=kaiki.sites):
        g = replay.start(missing=0x1786A4, fixture_sites={0x176AD0, 0xE3FF8, 0x2B76CC})
    kaiki.prepare(g)
    toggle(g, 3)
    check_kaiki(set())
    toggle(g, 0)
    check_kaiki({0})
    print("E071/E474/E495 and E522 overlap, closure and missing damage/shot sources passed")


def verify_nested(root, plugin):
    # A long chain, a second branch and a direct edge all grant E405. The root
    # has its own handler. Count actual calls and effective-state transitions.
    for module, children, digit in (("probe", "", 1), ("extra", "610, 634, 405", 2)):
        path = root / "src/skills" / module / "mod.rs"
        code = path.read_text(encoding="utf8")
        code = code[:code.index("use super::events")] + """
use super::events::{Event, Source, Subscription};
use core::sync::atomic::{AtomicU32, Ordering};
static CHANGES: AtomicU32 = AtomicU32::new(0);
fn changed() { CHANGES.fetch_add(1, Ordering::Relaxed); }
unsafe fn listen(event: Event<'_>) {
    if let Event::CollisionStart { manager } = event {
        let log = manager as *mut u32;
        unsafe {
            log.write(log.read() * 10 + DIGIT);
            log.add(DIGIT).write(CHANGES.load(Ordering::Relaxed));
        }
    }
}
""".replace("DIGIT", str(digit))
        code = (code.replace("children: &[]", f"children: &[{children}]")
                .replace("changed: None", "changed: Some(changed)")
                .replace("Subscription::new", "Subscription::active"))
        code = code.replace("Source::CollisionStart, Source::Stats", "Source::CollisionStart")
        path.write_text(code, encoding="utf8")
    hidden = [f"Skill {{ system_id: 400, effect_id: {e}, children: &[{e+1 if e < 633 else 405}], "
              "events: None, changed: None, install: None }" for e in range(610, 635)]
    # Only the deepest intermediate node requires Stats. Losing it must disable
    # the entire root, including the shorter branch, while preserving direct E405.
    hidden[23] = hidden[23].replace("events: None", "events: Some(events::Subscription::active("
                                    "&[events::Source::Stats], |_| {}))")
    register(root, ("extra", "probe"), hidden)
    subprocess.run([sys.executable, "-X", "utf8", "package.py", "--no-fx"], cwd=root, check=True)
    with patch.multiple(replay, ROOT=root, PLUGIN=plugin, SITES={0x17260C, 0xE3FF8}):
        g = replay.start()
        partial = replay.start(missing=0xE3FF8, fixture_sites={0x17260C})
    for vm in (g, partial):
        vm.stub(vm.trampolines[0x17260C], lambda *_: 77)

    def check(vm, digit, child=0, parent=0):
        log = vm.alloc(12)
        vm.cpu.mem_write(log, bytes(12))
        assert vm.run(0x17260C, log) == 77
        values = struct.unpack("<3I", vm.cpu.mem_read(log, 12))
        assert values == (digit, child, parent), values

    check(g, 0)
    for row, expected in ((1, (12, 1, 1)), (0, (12, 1, 1)), (1, (1, 1, 0)),
                          (0, (0,)), (0, (1, 3, 0)), (1, (12, 3, 3)),
                          (0, (12, 3, 3)), (1, (0,))):
        toggle(g, row)
        check(g, *expected)
    toggle(partial, 1)
    check(partial, 0)
    toggle(partial, 0)
    check(partial, 1, 1)
    print("26 levels, diamond, parent handler, once per E, first/last toggle and missing hook passed")


def verify_thunder(root,plugin):
    """Expose E370 and E457 as independent roots plus an outer E494 provider."""
    import thunder, garou, immunity
    shutil.copyfile(replay.ROOT/"src/skills/levels.rs",root/"src/skills/levels.rs")
    code = (replay.ROOT / "src/skills/mod.rs").read_text(encoding="utf8")
    code = code.replace("    thunder::SKILL,", """    thunder::SKILL,
    Skill { system_id: 400, effect_id: 635, children: &[494, 457],
        install: None, changed: None, events: None },""")
    code = code.replace("    fortress::FIRST,", """    fortress::FIRST,
    Skill { system_id: 401, effect_id: 636, children: &[511, 40],
        install: None, changed: None, events: None },""")
    for i, effect in enumerate((370, 457, 635, 40, 41, 636)):
        code = code.replace("    thunder::MENU,", "    thunder::MENU,\n" +
            f'    MenuEntry {{ effect_id: {effect}, bit: {80+i}, name: c"x{effect}", '
            'help: c"test", sections: sections!("a", "b", "c") },')
    (root / "src/skills/mod.rs").write_text(code, encoding="utf8")
    subprocess.run([sys.executable,"-X","utf8","package.py","--no-fx"],cwd=root,check=True)
    with patch.multiple(replay,ROOT=root,PLUGIN=plugin):
        g=garou.setup(replay.start())
        partial=garou.setup(replay.start(missing=0x1786A4))
        guards = replay.start()
        unavailable = replay.start(missing=0x2F4A2C)
    immunity.setup(g)
    def check(distance, normal):
        assert g.run(0x2864C4,g.actor,166)==distance
        for src,dest in immunity.CASES[:5]:
            immunity.hit(g,src)
            assert bool(g.get(g.actor+dest)) != normal
    def choose(effect, enabled=True, vm=g):
        menu.choose(vm, f"x{effect}", enabled, 0, ("test",))
    from verify_fortress import setup
    actor = setup(guards)
    def power():
        return guards.run(0x2F4A2C, actor)
    choose(40, vm=guards)
    assert power() == 45  # E040 + default Z017
    choose(636, vm=guards)
    choose(40, False, guards)
    assert power() == 45  # E511 and E040 do not stack
    choose(41, vm=guards)
    assert power() == 35
    choose(636, False, guards)
    guards.run(0x2C535C, actor, until=0x2C5360)
    assert struct.unpack("<f", guards.cpu.mem_read(actor + 5088, 4))[0] == 850.
    choose(636, True, guards)
    choose(41, False, guards)
    assert power() == 45
    choose(636, False, guards)
    assert power() == 65
    actor = setup(unavailable)
    choose(636, vm=unavailable)
    assert unavailable.run(0x2864C4, actor, 168) == 0
    assert unavailable.run(0x2864C4, actor, 157) == 0
    print("Standalone E040/E041, nested E511, Z017, shared path and missing guard source passed")
    choose(370)
    check(False,True)
    choose(370,False)
    choose(457)
    check(True,False)
    choose(457,False)
    thunder.watch(g)
    check(False,False)
    choose(635)
    check(True,False)
    thunder.activate(g)
    menu.set_thunder(g,False)
    check(True,True)
    choose(370)
    choose(635,False)
    check(False,True)
    choose(370,False)
    check(False,False)
    partial.put(partial.eq+396,partial.skills)
    choose(635,vm=partial)
    assert not partial.run(0x2864C4,partial.actor,166)
    choose(457,vm=partial)
    assert partial.run(0x2864C4,partial.actor,166)
    print("E370/E457 standalone, nested E494, shared paths, cleanup and missing shot hook passed")


if __name__ == "__main__":
    target = replay.ROOT / "target"
    target.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=target) as tmp, patch.multiple(
        replay, BUILD=Path(tmp), REGISTRATION=Path(tmp) / replay.REGISTRATION.relative_to(replay.ROOT)
    ):
        root = Path(tmp)
        build_fixture(root)
        plugin = root / replay.PLUGIN.relative_to(replay.ROOT)
        with patch.multiple(replay, ROOT=root, PLUGIN=plugin, SITES=guard.sites | hit.sites | {0x17260C,0x2F0888}):
            verify()
        verify_shared_events(root, plugin)
        verify_nested(root, plugin)
        verify_children(root, plugin)
        verify_thunder(root, plugin)
        verify_encourage(root, plugin)
