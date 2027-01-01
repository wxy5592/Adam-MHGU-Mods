"""Replay w06 R+Y through stock 27CA28, 2E9D54, 2F80F8 and 2F9238.
Replace pouch access, terrain/status providers, accepted change, audio, FX and
the optional HID1 provider. Item effect and inventory debit remain GU's job.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_j import Controller, PASS


def run(sdk):
    t = Controller(sdk)
    g, a = t.g, t.actor
    for addr in (0x2A2444, 0x2E9D54, 0x282F58):
        if addr in g.traps:
            g.cpu.hook_del(g.traps.pop(addr))
    for addr in (0x27D5C4, 0x5584A0, 0x27FE18, 0x2A702C, 0x283060,
                 0x2A98AC, 0x2A80E8, 0x2864D4):
        if addr not in g.traps:
            g.stub(addr, lambda *_: 0)
    for offset in (752, 756, 792, 796, 808, 812, 1992):
        addr = g.get(0x174C694 + offset)
        if addr not in g.traps:
            g.stub(addr, lambda *_: 0)
    g.put(a + 1188, 1)
    t.select()
    t.put(a + 5080, 'h', 150)
    item = g.alloc(16)
    changes = []

    def change(actor, group, slot, flags):
        changes.append((group, slot, flags))
        t.action(group, slot)
        g.put(actor + 9384, 0)
        g.put(actor + 9488, 0x20)
        return 1

    g.stub(0x2AB670, change)
    g.stub(0x287FEC, lambda actor, slot, kind, _: item if slot == 0 and kind == 2 else 0)
    g.stub(0x28813C, lambda actor, it, *_: left if it == g.half(item) else 0)
    g.stub(g.get(0x174C694 + 432), lambda _, __, test, ___: int(blocked and test == 2048))
    options = g.alloc(18000)
    g.put(0x1897F78, options)
    t.provide(b"adam::HidenV1", b"HID1", lambda w, *_: t.rank if w == 6 else 0, 8)
    for swapped in (0, 1):
        t.put(options + 17518, "B", swapped)
        chord = 0x10 | (0x800 if swapped else 0x40)
        for t.rank, keys, left, blocked, selector, drawn, it in [
            *((rank, chord, 2, False, False, True, 10) for rank in range(5)),
            (4, 0x10, 2, False, False, True, 10),
            (4, chord, 0, False, False, True, 10),
            (4, chord, 2, True, False, True, 10),
            (4, chord, 2, False, True, True, 10),
            (4, chord, 2, False, False, False, 10),
            (4, chord, 2, False, False, True, 101),
        ]:
            t.action(1, 0)
            t.put(item, "HH", it, left)
            t.put(a + 5, "B", 1)
            t.put(a + 10057, "B", drawn)
            t.put(a + 10004, "HB", 1, 1)
            g.put(a + 10096, int(selector))
            g.put(a + 9488, 0x80)
            g.put(a + 9504, 0)
            g.put(a + 5188, 0)
            g.cpu.mem_write(a + 5140, bytes(32))
            g.put(a + 5108, keys)
            g.put(a + 5112, 0x10)
            g.run(0x27CA28, a)
            g.run(0x118C920, a)
            changes.clear()
            active = t.rank == 4 and keys == chord and not selector and drawn
            used = active and left and not blocked and it == 10
            result = t.tick(common=g.get(a + 5140))
            assert result == (0 if active else PASS), (keys, t.rank, result)
            assert changes == ([(1, 109, 12)] if used else []), (keys, it, changes)
            assert g.half(a + 9504) == (10 if used else 0)
            assert g.get(a + 9488) == (0x20 if used else 0x80)
            assert t.get(a + 10004, "HB") == ((0, 0) if used else (1, 1))
            assert t.counters() == (3, 9) and not t.debits
    print("PASS R+Y: both control layouts, E341 only, native drawn item 109, empty, denied, ammo, selector, Y")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
