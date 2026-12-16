"""GU 1.4 command evaluation with the installed w08 style and retail B rows."""
import struct
import zlib

from unicorn import arm_const as arm

from verify_skills import start
from verify_style import (SAVE, CHANGE_ACTION, COMMAND_UPDATE, character_save,
                          load_registered_style, setup_controller)
from zetsurin import setup, skill, write, menu


def commands(folder):
    result = {}
    for weapon in ("w08", "w03", "w06"):
        data = (folder / (weapon + "_m0.arc")).read_bytes()
        for i in range(struct.unpack_from("<H", data, 6)[0]):
            name, kind, size, _, off = struct.unpack_from("<64s4I", data, 12 + 80 * i)
            if kind != 0x5139901D:
                continue
            raw = zlib.decompress(data[off:off + size])
            fields = tuple(struct.unpack_from("<H", raw, j)[0] for j in (504, 510, 516, 522))
            args = tuple(struct.unpack_from("<I", raw, j)[0] for j in (528, 536, 544, 552))
            if (fields[0] == 1 and fields[3] == 0x8006 and args[3] == 1
                    and args[0] in (4, 48, 49, 50)):
                result.setdefault(fields[1], fields + args)
    return result


def verify(sdk, path, folder, *, debit=75., gate=75.):
    rows = commands(folder)
    g = start(sdk, files={SAVE: character_save({8: 13})})
    a = g.actor
    g.put(a, 0x174D838)
    setup(g)
    menu.set_garou(g)
    menu.set_batsunou(g)
    g.put(a + 240, g.alloc(128))
    g.put(0x2126504, g.alloc(128))
    g.put(0x188AD90, g.alloc(512))
    g.put(g.get(0x188AD90) + 164, g.alloc(4096))
    g.put(a + 1188, 1)
    write(g, a + 4, "B", 1)
    write(g, a + 5078, "hhh", 100, 150, 100)
    write(g, g.eq + 1236, "B", 8)
    g.put(a + 13100, 100)
    write(g, a + 28, "f", 2.)
    load_registered_style(g, path, base=0x9500000)
    set_action = setup_controller(g, a)
    for x in (0x2864C4, 0x2A2560, COMMAND_UPDATE, 0x27E608, 0x27F5D0):
        g.cpu.hook_del(g.traps.pop(x))
    for x in (0x27D5C4, 0x3A5ED0, 0x5584A0, 0x27FE18, 0x2A81DC):
        g.stub(x, lambda *_: 0)
    for off in (752, 756, 792, 796, 808, 812):
        g.stub(g.get(g.get(a) + off), lambda *_: 0)

    def change(_, group, slot, flags):
        set_action(group, slot)
        g.cpu.mem_write(a + 9384, bytes(64))
        return 1

    g.stub(g.originals[CHANGE_ACTION], change)
    table, entries, entry, resource = [g.alloc(n) for n in (24, 4, 24, 124)]
    write(g, table, "6I", 0, 0, 1, 1, 0, entries)
    g.put(entries, entry)
    write(g, entry, "3I3f", 0, 1, resource, 0., 0., 0.)

    def press(slot):
        # Return to an open input window. Preserve stamina across rolls.
        set_action(1, 0)
        write(g, a + 5, "B", 1)
        write(g, a + 1276, "fff", 1., 0., 180.)
        g.put(a + 5332, 0)
        g.cpu.mem_write(a + 9384, bytes(64))
        g.put(a + 9384, table)
        write(g, resource + 100, "4H4I", *rows[slot])
        g.put(a + 5188, 0)
        g.put(a + 5192, 0)
        g.cpu.mem_write(a + 5140, bytes(32))
        if slot == 6:
            # Raw B through the common and w08 mappers.
            write(g, a + 5108, "3H", 128, 0, 128)
            g.run(0x27CA28, a)
            g.run(0x11A03A8, a)
        else:
            # Supply a mapped directional bit, keeping GU's actual evaluator.
            bank, bit = divmod(rows[slot][4], 32)
            g.put(a + 5140 + bank * 4, 1 << bit)
        g.run(COMMAND_UPDATE, a)
        return (g.half(a + 9478), g.half(a + 9482)) == (1, slot)

    write(g, a + 5088, "ff", 150., 150.)
    for left in (150. - debit, 150. - 2 * debit):
        assert press(6)
        g.cpu.reg_write(arm.UC_ARM_REG_R4, a)
        g.cpu.reg_write(arm.UC_ARM_REG_R5, a + 10296)
        g.cpu.reg_write(arm.UC_ARM_REG_R6, 0)
        g.run(0x2CFD34, until=0x2CFD94)
        assert struct.unpack("<ff", g.cpu.mem_read(a + 5088, 8)) == (left, 150.)
    assert not press(6)
    for slot in (6, 13, 14, *range(55, 64)):
        # The SDK rejects weapon-specific jumps if replayed as w08.
        write(g, g.eq + 1236, "B", 8 if slot < 55 else 3 if slot < 63 else 6)
        for left in (73.99, 74., 74.5, 74.99, 75., 76., 149., 150.):
            write(g, a + 5088, "ff", left, 150.)
            assert press(slot) == (left >= gate), (slot, left)
    write(g, a + 5088, "ff", 76., 150.)
    write(g, g.eq + 1236, "B", 8)
    # Unrelated native caller, guard call, non-evade command, remote.
    assert not g.run(0x2A5CBC, a, 150)
    assert not g.run(0x2F2D5C, a, 150, until=0x2F2D60)
    frame = g.alloc(256)
    check = g.symbols["skills_check_threshold"]
    for site in (0x2EC750, 0x2ECA20):
        for group, slot, op, button, expected in (
                (1, 13, 6, 49, 1), (1, 64, 6, 24, 1), (16, 76, 6, 49, 1),
                (16, 18, 8, 5, 0), (1, 166, 6, 72, 0)):
            write(g, frame + 0xdc, "4HI", group, slot, 0, 0x8000 | op, button)
            assert g.run(check, a, 150, site + 4, frame) == expected
            write(g, g.remote + 5088, "ff", 76., 150.)
            assert not g.run(check, g.remote, 150, site + 4, frame)
    g.run(0x2A2560, a, 0)
    assert not press(6)
    g.run(0x2A2560, a, 1)
    menu.set_batsunou(g, False)
    skill(g, 156, True)
    for left in (74.5, 75., 76., 149.99):
        write(g, a + 5088, "ff", left, 150.)
        assert not press(6), left
    write(g, a + 5088, "ff", 150., 150.)
    assert press(6)
    print(f"GU raw w08 B twice 150 -> {150-debit:g} -> {150-2*debit:g}, directional commands, guard and native exclusions passed")
