"""T134. Replay Vita note timing, GU w12 dispatch and the combat detour."""
from pathlib import Path
import re
import struct
import sys
import zlib

sys.path.insert(0, str(Path(__file__).parent))
from verify_hiden import api, start
from verify_style import quest_entries
from verify_assets import Machine, MEM
from verify_levels import select
from lion import write
import kenshin


def frontier(vita):
    m = Machine(vita, True)
    a = MEM + 0x10000
    m.put(0x823D43DC, 0x823D43E0)
    commits = []
    m.trap(0x8182C996, lambda actor, w, *_: level if (actor, w) == (a, 8) else 0)
    m.trap(0x8182B54E, lambda *_: 1)
    for pc in (0x8183E574, 0x8182DFB6, 0x812908D4, 0x812908CC, 0x811FDF80, 0x81FC8398):
        m.trap(pc, lambda *_: 0)
    m.trap(0x811FE2A8, lambda *_: commits.append(frame))
    for level in range(5):
        first, repeat = (20, 40) if level == 4 else (40, 60)
        commits.clear()
        m.put(a + 4, 0)
        for frame in range(first + repeat * 2 + 1):
            # Hold the separate exit/input cooldown above zero.
            m.put(a + 8, 10)
            m.call(0x811FE59A, a, 0, 0)
        assert commits == [first, first + repeat, first + 2 * repeat], (level, commits)
    print("Vita w08: initial and two subsequent note commits, ranks 0–4 passed")


def routes(style):
    rows = list(quest_entries(f"w12_m{style}.arc"))
    table, = (zlib.decompress(b) for _, k, b in rows if k == 0x4B4C2BD3)
    common = {6: 75, 9: 75, 11: 76, 12: 77, 22: 77}
    expected = dict(common)
    if style == 2:
        expected[81] = 76
    if style == 5:
        expected[114] = 115
    matches = {}
    for name, _, b in rows:
        cmd = name.split(b"\\")[-1]
        if cmd in table and re.fullmatch(rb"plcmd_w12_0x0010_\d+[a-z]", cmd):
            group, action = struct.unpack_from("<H4xH", zlib.decompress(b), 504)
            if group == 16 and action in (6, 9, 11, 12, 15, 16, 22, 81, 114, 117, 127):
                matches[action] = cmd
    assert matches.keys() == expected.keys(), (style, matches)
    return expected


def gu(sdk, reverse):
    g = start(sdk, reverse=reverse)
    kenshin.setup(g)
    _, change, rank = api(g)
    a = g.actor
    vt = g.get(a)
    write(g, g.eq + 1236, "B", 12)
    g.put(g.remote, vt)
    g.rng = 1
    g.put(0x18509E8, g.alloc(72))
    g.put(g.get(0x18509E8) + 64, g.alloc(8))
    melody, duration = g.alloc(32), g.alloc(32)
    write(g, melody + 4, "5B", 1, 1, 0, 0, 0)
    write(g, duration + 8, "4H", 3000, 600, 4800, 900)
    g.stub(0x13F2B8, lambda *_: melody)
    g.stub(0x13F2B0, lambda *_: duration)
    g.stub(0x27BCD0, lambda actor, *_: int(actor == a))
    actions, commits, sends, attacks = [], [], [], []
    g.stub(0x2831E0, lambda actor, group, action, flags: actions.append((group, action, flags)))
    g.stub(0x278460, lambda _, row, prev, slot: commits.append((row, prev, slot)))
    g.stub(0x227B3C, lambda *_: 1)
    g.stub(0x2038AC, lambda _, actor, row, prev: sends.append((actor, row, prev)))
    g.stub(0x950BCC, lambda *_: 1)
    g.stub(0x2B7240, lambda actor, slot, hit, kind: attacks.append((slot, hit, kind)))
    for pc in (0x282FD8, 0x281998, 0x281B4C, 0x281C30, 0x283238,
               0x2E9B7C, 0x666DEC, 0x40B10, 0x40B50):
        g.stub(pc, lambda *_: 0)
    for offset, fn in ((304, lambda *_: 0), (360, lambda *_: style),
                       (432, lambda *_: 1), (520, lambda *_: 0), (1132, lambda *_: 0)):
        code = g.alloc(4)
        g.put(vt + offset, code)
        g.stub(code, fn)

    def state(actor, action, stage=0):
        write(g, actor + 4, "4B", 1, stage, 0, 0)
        write(g, actor + 0x250A, "H", action)
        write(g, actor + 0x2B04, "3H", 3, 0x102, 0xFFFF)
        write(g, actor + 0x3338, "HB", 5, 1)
        write(g, actor + 4180, "B", 7)
        actions.clear()
        commits.clear()
        sends.clear()
        g.rolls.clear()

    def tick(actor, step=1.):
        write(g, actor + 28, "f", step)
        g.run(0x11C307C, actor)

    def left(actor):
        return struct.unpack("<f", g.cpu.mem_read(actor + 0x2528, 4))[0]

    def play(action, wait, maestro=False, actor=a):
        state(actor, action)
        tick(actor)
        assert left(actor) == 150
        tick(actor, wait - .5)
        assert not commits and left(actor) == 150.5 - wait
        tick(actor, .5)
        if actor == a:
            encore = action in (29, 30)
            row, prev = (0x102, 0xFFFF) if encore else (3 + 256 * maestro, 5)
            assert commits == [(row, prev, 7)] and sends == [(actor, row, prev)], (action, commits, sends)
            assert g.rolls == ([] if encore else [1])
            assert g.half(actor + 0x2B06) == (0xFFFF if encore else row)
        else:
            assert not commits and not sends
        assert left(actor) == 150 - wait and not actions
        tick(actor, 149 - wait)
        assert left(actor) == 1 and not actions
        tick(actor)
        ending = {75: 7, 77: 21, 30: 21}.get(action, 20)
        assert left(actor) == 0 and actions == ([(16, ending, 4)] if actor == a else [])
        assert len(commits) == len(sends) == int(actor == a)

    for style in range(6):
        for initial, target in routes(style).items():
            for value in (0, 4):
                assert change(12, value)
                attacks.clear()
                state(a, initial)
                write(g, a + 0x3325, "8B", 1, 1, 0, 0, 1, 1, 0, 0)
                tick(a)
                assert g.half(a + 0x2B04) == 0 and g.cpu.mem_read(a + 0x333A, 1)[0] == 1
                hit = {9: 14, 11: 15, 12: 16, 22: 18}.get(initial)
                assert attacks == ([(0, hit, 0)] if hit else [])
                for _ in range(2):
                    tick(a)
                    if actions:
                        break
                assert actions == [(16, target, 4)] and not commits
            play(target, 20)
        for value in (0, 1, 2, 3, 4, 0):
            assert change(12, value)
            for action in (29, 30, 75):
                play(action, 20 if value == 4 else 60)
    assert change(12, 4)
    # GU-only actions commit at entry with no countdown. Do not synthesize
    # an extra application on top of those or rewind their preceding attacks.
    for action in (129, 159, 131, *range(146, 152), 175):
        state(a, action)
        tick(a)
        assert len(commits) == len(sends) == 1
        assert commits[0][0] == (0x102 if action in (131, 149, 150, 151) else 3)
    play(75, 60, actor=g.remote)
    write(g, g.eq + 1236, "B", 2)
    play(75, 60)
    write(g, g.eq + 1236, "B", 12)
    for native, encourage in ((0, False), (174, False), (265, False), (0, True), (174, True)):
        if encourage and not native:
            select(g, "激励", "激励+1")
        for skill in (174, 265):
            g.put(g.skills + 988 + 4 * (skill // 32), int(skill == native) << (skill % 32))
        expert = bool(native or encourage)
        play(75, 20, expert)
        # Feed GU's actual song ID to its native duration branch, with a
        # synthetic type-0 row. No message popup or networking in this step.
        g.put(a + 10864, 0)
        g.run(0x2AFF84, a, commits[0][0], 0)
        assert g.get(a + 10748) == int.from_bytes(struct.pack("<f", 4800 if expert else 3000), "little")
    print("GU six w12 command archives, countdown, encore, Maestro, duration and isolation passed", reverse)


if __name__ == "__main__":
    sdk, vita = map(Path, sys.argv[1:])
    frontier(vita)
    for reverse in (False, True):
        gu(sdk, reverse)
    for failure in ("missing", "rejected"):
        g = start(sdk, **{failure: 0x11C4D70})
        read, change, rank = api(g)
        write(g, g.eq + 1236, "B", 12)
        assert change(12, 4) and read(12) == 4 and rank(12) == 0
        assert change(12, 3) and rank(12) == 3
    print("Signature and registration failures preserve lower ranks")
