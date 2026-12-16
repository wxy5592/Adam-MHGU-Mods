"""Reproduce the style gates for 163 and 168 without installing a plugin."""
import argparse
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from azure_source import Machine, MEM, REPO


def program(plugin, name):
    b = (REPO / "plugins" / plugin / "target/assets" / name).read_bytes()
    assert b[:4] in (b"FDBA", b"FGSA")
    steps, branches, events = {}, {}, {}
    for state in range(struct.unpack_from("<H", b, 6)[0]):
        for i, (table, size) in enumerate(((steps, 12), (branches, 40), (events, 12))):
            count, at = struct.unpack_from("<II", b, 16 + state*24 + i*8)
            table[state] = [struct.unpack_from(f"<{size//2}H", b, at + size*j) for j in range(count)]
    return steps, branches, events


def verify(vita):
    m = Machine(vita, True)
    hunter = MEM + 0x10000
    m.put(0x823D43DC, 0x823D43E0)
    m.trap(0x817C5C40, lambda *_: 0)
    moves, clips, contacts = [], [], []
    m.trap(0x8182D1D8, lambda _, group, state, flags: moves.append((group, state, flags)))
    m.trap(0x8182DFB6, lambda *_: 0)
    m.trap(0x8183E574, lambda _, clip, mode, at: clips.append(clip))
    m.trap(0x817330BA, lambda *_: 1)
    m.trap(0x81DBC114, lambda _, row, a, b: contacts.append(row))
    m.trap(0x81ED0C16, lambda *_: 0)
    m.trap(0x8182B03C, lambda *_: 0)
    for style in range(4):
        # 8182E032 is the style discriminator. Keep the actual callers.
        m.trap(0x8182E032, lambda *_, mode=style: mode)
        moves.clear()
        for branch in range(100, 103):
            m.call(0x811EF3BA, hunter, branch)
        assert moves == [(1, 22 if style == 2 else 15, 12)] * 3, (style, moves)
        for landed in (0, 1):
            m.c.mem_write(hunter + 25, bytes([landed]))
            gates = [m.call(0x811D48BE, hunter, q) for q in (1, 3, 4)]
            assert gates == [[0, 0, 0], [2, 1+landed, 0], [2, 1+landed, 0], [0, 0, 2]][style]
    steps, branches, events = program("dual-blades-extreme", "dual_blades.fdba")
    for state in (22, 23, 44, 45, 48, 49):
        assert not steps[state] and not events[state]
        clips.clear()
        contacts.clear()
        m.put(hunter + 20, state)
        m.c.mem_write(hunter + 5, bytes(1))
        m.put(hunter + 468, 0)
        m.call(0x811ED96A, hunter)
        if state == 23:
            m.call(0x811ED96A, hunter)
        assert clips == ([1416, 1415] if state == 23 else [1415]), clips
        m.put(hunter + 468, 1)
        m.call(0x811ED96A, hunter)
        assert contacts == [146, 147], contacts
    assert not any(row[5] in (146, 147) for rows in events.values() for row in rows if row[4] == 11)
    assert {row[5] for s in (78, 80) for row in events[s] if row[4] == 11} == {242, 243, 244, 245}
    print("163: only style 2 selects state 22, 1415 -> 146/147, distinct from Extreme 78/80")
    steps, branches, events = program("great-sword-extreme", "great_sword.fgsa")
    gates = {(row[1], row[2], row[11]) for rows in branches.values() for row in rows
             if 33 <= row[11] <= 36}
    assert gates and {q for q, _, _ in gates} == {1, 3}, gates
    assert {cmd for _, cmd, _ in gates} == {18}
    for s in (33, 34, 35, 36):
        assert any(step[1] == 1432 for step in steps[s])
        assert any(row[4] == 19 for row in events[s])
    for s in (66, 72):
        assert steps[s][0][1] == 1474 and not any(row[4] == 19 for row in events[s])
    print("168: only styles 1/2 accept q1/q3, guard slash event 19, distinct from Extreme 66/72")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vita", type=Path)
    verify(parser.parse_args().vita)
