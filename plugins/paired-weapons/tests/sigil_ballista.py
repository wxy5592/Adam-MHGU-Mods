"""Exercise both GU fire handlers, the inventory virtual call and shell queue."""
from struct import unpack
from unicorn import UC_HOOK_CODE, arm_const as arm


def check(g, actor, eq, frame, toggle, write):
    rolls, debits, shells, stubs, hooks, returned = [], [], [], [], [], []
    manager = g.get(0x1885b58)
    saved = [(p, bytes(g.cpu.mem_read(p, n))) for p, n in (
        (actor+4, 4), (actor+5292, 4), (actor+9504, 12),
        (actor+13008, 4), (eq+1236, 1))]
    kinds = {1730: (28, 0), 1731: (29, 0), 2637: (28, 1)}
    shell = g.alloc(20)
    balance = 1
    bypass = False
    value = 0

    def stub(pc, body):
        assert pc not in g.traps, hex(pc)
        g.stub(pc, body)
        stubs.append(pc)

    def fire(start, item, sample, debit, roll):
        nonlocal value
        value = sample
        rolls.clear()
        debits.clear()
        shells.clear()
        returned.clear()
        write(actor+5, "B", 0)
        write(actor+9504, "H", item)
        g.run(start, actor)
        assert rolls == ([sample] if roll else []), (hex(start), item, rolls)
        assert debits == ([(actor, item, 0xffffffff, 0)] if debit else []), (item, debits)
        if roll:
            assert returned == [0 if debit else 7], (item, sample, returned)
        assert shells == ([(*kinds[item], actor)] if item in kinds and balance else []), (item, shells)
        assert g.cpu.mem_read(actor+5, 1)[0] == 1

    try:
        assert g.get(g.get(actor)+864) == 0x3015e0
        g.put(actor+13008, 0)
        for ret in (0x2d9d60, 0x1210564):
            hooks.append(g.cpu.hook_add(UC_HOOK_CODE,
                lambda cpu, *_: returned.append(cpu.reg_read(arm.UC_ARM_REG_R0)),
                begin=ret, end=ret))
        write(eq+1236, "B", 1)
        frame()
        stub(0x282fd8, lambda *_: 0)
        stub(0x281998, lambda *_: 0)
        stub(0x27bcd0, lambda *_: 1)
        stub(0x28813c, lambda *_: balance)
        stub(0x3a5ed0, lambda *_: int(bypass))
        stub(0x27c8f8, lambda *_: rolls.append(value) or value)
        stub(0x28806c, lambda *args: debits.append(args))
        for alloc in (0x4628f8, 0x4632ec):
            stub(alloc, lambda *_: shell)
        stub(0x48c4f0, lambda _, s, *__: shells.append(unpack("<III", g.cpu.mem_read(s+4, 12))))
        for start in (0x2d9ad8, 0x12102e8):
            fire(start, 1730, 0, True, False)
            toggle(449, 1)
            for item in kinds:
                for sample in (0, 99, 100, 299, 300, 400):
                    fire(start, item, sample, sample % 300 >= 100, True)
            balance = 0
            fire(start, 1730, 0, False, False)
            balance = 1
            bypass = True
            fire(start, 1730, 0, False, False)
            bypass = False
            fire(start, 2115, 0, True, False)
            write(eq+1236, "B", 7)
            frame()
            fire(start, 1730, 0, True, False)
            write(eq+1236, "B", 1)
            frame()
            g.put(manager+28, g.get(manager+32))
            fire(start, 1730, 0, True, False)
            g.put(manager+28, actor)
            # Same item, amount and actor outside the two firing returns.
            debits.clear()
            rolls.clear()
            g.run(0x3015e0, actor, 1730, 0xffffffff, 0, 0)
            assert debits == [(actor, 1730, 0xffffffff, 0)] and not rolls
            toggle(449, 0)
            fire(start, 1730, 0, True, False)
        print("07: two GU ballista handlers, three ammo IDs, RNG bounds, shell and inventory gates passed")
    finally:
        g.put(manager+28, actor)
        for hook in hooks:
            g.cpu.hook_del(hook)
        for pc in stubs:
            g.cpu.hook_del(g.traps.pop(pc))
        for addr, data in saved:
            g.cpu.mem_write(addr, data)
