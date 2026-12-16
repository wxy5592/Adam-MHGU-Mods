"""83/231 evidence only. GU meal and resting gains are not FZ's quest rewards."""
from pathlib import Path
from collections import Counter
import os
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from azure_lance import arguments, scene
from azure_source import Machine, MEM


def vita(args):
    m = Machine(args.vita, thumb=True)
    ctx = MEM + 0x2000
    actor = 0x83A28E70
    m.put(0x82C3B320, ctx)
    m.trap(0x817245E4, lambda *_: 1)  # Has an active partner.
    m.trap(0x81F7CF48, lambda *_: 0)  # Partner record 0.
    m.trap(0x8182B54E, lambda p, *_: int(p < actor + 2*4176))
    m.trap(0x816D699A, lambda p, k, v, _: int(on and (p, k, v) == (actor, 83, 1)))
    for i in range(3):
        m.c.mem_write(actor + i * 4176 + 1041, bytes([int(i > 0)]))
    mood = 0x83514ECC + 45
    for on in (False, True):
        for other in (False, True):
            for state in (0, 3, 4, 7):
                for carts in (0, 2):
                    for initial in (0, 16, 96):
                        m.c.mem_write(ctx+9210, bytes([2+other]))
                        m.c.mem_write(ctx+9214, bytes([state]))
                        m.c.mem_write(actor+3083, bytes([carts]))
                        m.c.mem_write(mood, bytes([initial]))
                        m.call(0x818B888C)
                        n = min(100, initial + 20 * other * (1+on))
                        n = min(100, n + (10*(1+on) if state in (3, 4) else -5))
                        n = initial if state == 7 else max(0, n - 2*carts)
                        assert m.c.mem_read(mood, 1) == bytes([n]), (on, other, state, carts, initial, n)
    print("Vita 818B888C: 96 settlements, +20 other partner, +10 success, losses and limits passed")


def gu(args):
    b = (Path(os.environ["MHGU_ROMFS"]) / "nativeNX/table/kitchenListMenu.kcm").read_bytes()
    assert struct.unpack_from("<fI", b) == (1., 99) and len(b) == 8 + 35 * 99
    # 19F6FC loads packed +12 into mOtomoTension (+16), 1A5D5C stores it in +5.
    assert Counter(b[20::35]) == {40: 44, 20: 28, 10: 27}
    s = scene(args, 3)
    g = s.g
    roster, levels, table = g.alloc(305000), g.alloc(128), g.alloc(48)
    g.put(0x1885468, roster)
    g.put(roster+11056, levels)
    g.put(levels+100, 2)
    g.put(levels+108, table)
    s.write(table+18, "B", 5)
    s.write(table+24+18, "B", 3)
    meal, quest, party = g.alloc(16), g.alloc(6000), g.alloc(3000)
    g.put(0x188AD90, quest)
    g.put(0x188B458, party)
    g.put(0x1897F78, g.alloc(2600))
    for pc in (0x3A75B0, 0x3AE744, 0x3905C8):
        g.stub(pc, lambda *_: 0)
    s.write(roster+79944, "3B", 255, 0, 1)
    s.write(roster+79950, "24B", *range(24))
    cats = [roster+80188+1376*i for i in range(3)]
    s.write(party+2839, "3B", 2, 0, 1)
    for cat, flag in zip(cats, (1, 2, 0)):
        s.write(cat+625, "B", 1)
        g.put(cat-4+768, flag)
    # The actual ARM movw/movt loads 0x13849, not IDA's &loc_13848.
    assert [g.run(0x25F840, roster, i)+4 for i in (0, 1)] == cats[:2]
    for add in (0, 10, 20, 40):
        s.write(meal+5, "B", add)
        for level, cap in ((0, 99), (1, 74)):
            for cost, loss in enumerate((0, 10, 10, 15, 15, 25, 25, 25, 25, 25, 50, 50)):
                for cat in cats:
                    s.write(cat+576, "B", level)
                    g.run(0xE7EC0, cat, 60, meal)
                    assert g.half(cat+860) == min(60+add, cap)
                s.write(quest+5748, "2H", cost, cost)
                g.run(0x38B808, 0)
                expected = min(60+add, cap) - loss
                assert [g.half(cat+860) for cat in cats[:2]] == [expected]*2
                g.run(0x262ACC, roster)
                assert [g.cpu.mem_read(cat+578, 1)[0] for cat in cats] == [expected, expected, min(85, cap)]
    print("GU 38B808/264ED8: 96 settlements, meal and native penalties; 262ACC +25 excludes both companions")


if __name__ == "__main__":
    args = arguments()
    vita(args)
    gu(args)
