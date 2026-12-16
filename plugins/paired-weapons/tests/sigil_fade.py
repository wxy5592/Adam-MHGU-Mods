"""171. Prove the first-stage stamina decision runs before the delayed w07 HDP."""
from pathlib import Path
import struct
import sys
from unittest.mock import patch
from unicorn import arm_const as arm

sys.path.insert(0, str(Path(__file__).resolve().parent))
from azure_great import Combat, Machine, options, style, load_dat
from verify_assets import MEM


# FZ 811F7126 argument, lead clip, 1403 start. Variant zero has no evasion.
STEPS = ((1410, 18), (1410, 18), (1417, 20), (1418, 20), (1421, 16), (1422, 12))
ACTIONS = (8, 9, 10, 11, 12, 13, 14, 93, 94, 99, 110, 113, 120, 121, 122,
           142, 143, 144, 145, 146, 147)


def source(args):
    m = Machine(args.elf, True)
    data = load_dat(args.dat)
    table, = struct.unpack_from("<I", data, 0x72C)
    actor, state, params = MEM+0x10000, MEM+0x20000, MEM+0x30000
    m.c.mem_write(params, data[table:table+198*32])
    m.trap(0x817C3E88, lambda i, *_: params+32*i)
    m.trap(0x81818BF8, lambda *_: state)
    m.trap(0x8184373A, lambda *_: 75)
    m.trap(0x81818AAC, lambda *_: 76)
    m.trap(0x816D699A, lambda a, c, v, _: int((a, c, v) == (actor, 58, 3)))
    for pc in (0x8114690C, 0x81812D3E, 0x81FC8398, 0x8182DFB6, 0x8183EF12):
        m.trap(pc, lambda *_: 0)
    m.trap(0x8184390A, lambda _, n, *_args: events.append(("cost", n & 65535)))
    m.trap(0x8183E574, lambda _, clip, blend, frame: events.append(("clip", clip, frame)))
    m.trap(0x81DBC114, lambda _, row, *_args: events.append(("hit", row)))
    for index, (lead, start) in enumerate(((0, 0),) + STEPS):
        events = []
        m.put(actor+4, 0)
        m.put(actor+1262, 0)
        m.put(actor+468, 1)
        m.call(0x811F7126, actor, index)
        if index:
            assert events == [("cost", 65536-75), ("clip", lead, 0)], events
            assert m.c.mem_read(actor+1262, 1) == b"\x07"
            events.clear()
            m.call(0x811F7126, actor, index)
            assert not events
            m.put(actor+468, 0)
            m.call(0x811F7126, actor, index)
        assert events == [("clip", 1403, start), ("hit", 59)], events
    print("Vita 811F7126: six steps cost once on entry, SDT59 waits for 1403, direct clip exempt")


def replay(args):
    sites = {0x119AA60, 0x119AA68}
    with patch.object(style.Game, "grid_hooks", style.Game.grid_hooks | sites), \
            patch.object(style.Game, "inline_hooks", style.Game.inline_hooks | sites):
        c = Combat(7, True, args.live)
    g, actor = c.g, c.a
    if args.live:
        assert 0x119AA68 in g.hooks
    clips, costs = [], []
    vt = g.get(actor)
    g.stub(g.get(vt+1132), lambda *_: 0)
    g.stub(0x950BCC, lambda *_: int(ended))
    for pc in (0x281998, 0x281C30):
        g.stub(pc, lambda _, clip, *_args: clips.append((clip, g.get(actor+11072))))
    g.stub(0x2A5EBC, lambda *_: costs.append(g.cpu.reg_read(arm.UC_ARM_REG_S0)))
    g.stub(0x2A69DC, lambda *_: skill)
    bank = g.get(g.get(actor+12696)+104)
    for row in (7, 71):
        assert struct.unpack("<3H", g.cpu.mem_read(bank+56*row, 6)) == (28, 14, 24)

    def tick(done):
        nonlocal ended
        ended = done
        g.run(0x11998B0, actor)

    def begin(slot, stamina):
        clips.clear()
        costs.clear()
        c.action(16, slot)
        g.cpu.mem_write(actor+5088, struct.pack("<f", stamina))
        g.put(actor+11072, 0)
        tick(False)

    ended = False
    for enabled, reserve, skill in ((False, 151., 0), (True, 150., 0),
                                    (True, 151., 0), (True, 151., 1), (True, 151., 2)):
        if args.live:
            c.toggle(18, enabled)
        for variant, slot in enumerate(ACTIONS):
            idx = variant if 1 <= variant <= 6 else variant-13 if 15 <= variant <= 19 else 0
            applies = bool(args.live and enabled and idx and reserve > 150.)
            clock = (14., 20., 24.)[skill] if applies else 0.
            value, = struct.unpack("<I", struct.pack("<f", clock))
            serial = g.half(c.hit+52)
            begin(slot, reserve)
            assert g.get(actor+11072) == value, (slot, clock, costs)
            cost, = struct.unpack("<I", struct.pack("<f", -150.))
            assert costs == ([cost] if applies else []), (slot, costs)
            if idx:
                lead, start = STEPS[idx-1]
                assert clips == [(lead+3700, value)]
                assert g.get(0x1826444+variant*24+8) == start
                assert g.half(c.hit+52) == serial
                tick(False)
                assert len(clips) == 1 and len(costs) == int(applies)
                # The payment and its decision survive changes before the hit.
                g.cpu.mem_write(actor+5088, struct.pack("<f", 0. if applies else 900.))
            if g.cpu.mem_read(actor+5, 1) == b"\x01":
                tick(True)
            assert g.half(c.hit+52) != serial and clips[-1][0] == 5103, (slot, clips)
            assert g.half(c.hit+56) == (28 if applies else 24), (slot, costs, g.half(c.hit+56))
            assert len(costs) == int(applies)
    if args.live:
        skill = 0
        # A remote hunter cannot obtain the local player's invulnerability
        # or use the local payment for the follow-up.
        manager = g.get(0x1885B58)
        assert g.get(manager+28) == actor
        g.put(manager+28, g.alloc(15000))
        begin(9, 151.)
        tick(True)
        assert not costs and not g.get(actor+11072) and g.half(c.hit+56) == 24
        g.put(manager+28, actor)
        begin(9, 151.)
        c.toggle(18, False)
        tick(True)
        assert g.half(c.hit+56) == 24
        c.toggle(18, True)
        begin(9, 151.)
        begin(9, 150.)
        tick(True)
        assert not costs and g.half(c.hit+56) == 24
        begin(9, 151.)
        g.run(0x2B7240, actor, 0, 7, 0)
        assert g.half(c.hit+56) == 24
        tick(True)
        assert g.half(c.hit+56) == 28
        g.run(0x2B7240, actor, 0, 7, 0)
        assert g.half(c.hit+56) == 24
        for slot in (0x8005, 0x8042):
            c.action(16, slot)
            costs.clear()
            g.put(actor+11072, 0)
            g.run(0x119AA60, actor, 1)
            assert not costs and g.get(actor+11072) == 0
    print("GU 11998B0: 21 variants, first-frame gate, HDP 7/71, stamina and i-frames passed")


if __name__ == "__main__":
    args = options()
    source(args)
    replay(args)
