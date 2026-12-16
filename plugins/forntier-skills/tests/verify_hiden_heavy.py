"""T137. Vita's original rank checks and GU 1.4 HDP/HDS contacts."""
from pathlib import Path
import struct
import sys
import zlib

from unicorn import arm_const as arm

sys.path.insert(0, str(Path(__file__).parent))
from verify_hiden import api, start
from verify_assets import Machine, MEM
from verify_style import quest_entries
from verify_hiden_great import setup
from lion import write, set_level
import menu


def source(vita):
    m = Machine(vita, True)
    hit, work, actor, bank = (MEM + n * 0x10000 for n in range(1, 5))
    m.put(hit + 28, work)
    m.put(hit + 172, actor)
    m.put(0x82BB48C0, bank)
    m.c.mem_write(work + 24, struct.pack("<ff", 1., 1.))
    m.c.mem_write(actor + 3, b"\x01")
    m.trap(0x8182C996, lambda a, w, *_: rank if (a, w) == (actor, 1) else 0)
    # Neutral affinity, other skills and weapon modifiers.
    for site in (0x8192D78E, 0x8114690C, 0x816BCF6E, 0x8183909A):
        m.trap(site, lambda *_: 0)
    m.trap(0x816D799C, lambda a, n, *_: n)
    m.trap(0x8122A414, lambda *_: 100)
    # Seed the explosion rows from the ELF, skipping the scene builders.
    for site in (0x8182D3CC, 0x8183F946, 0x8183F9B2):
        m.trap(site, lambda *_: 0)

    def run(pc, end):
        for register, value in ((4, hit), (5, work), (10, actor)):
            m.c.reg_write(arm.UC_ARM_REG_R0 + register, value)
        m.c.reg_write(arm.UC_ARM_REG_SP, MEM + 0x300000)
        m.c.emu_start(pc | 1, end, count=1000)
        assert m.c.reg_read(arm.UC_ARM_REG_PC) == end

    for rank in (3, 4):
        for ammo in (9, 14, 15, 16, 17, 18, 19, 46, 49):
            row = bytes(m.c.mem_read(0x8270E96C + (ammo + 1) * 40, 40))
            m.c.mem_write(hit + 104, row)
            m.c.mem_write(hit + 4, struct.pack("<HH", 6, ammo))
            m.call(0x81DC5FAE, hit)
            assert m.c.mem_read(hit + 108, 2) == row[4:6]
            expected = (65, 32, 35, 32, 116) if rank == 4 else (50, 25, 27, 25, 90)
            assert m.c.mem_read(hit + 128, 4) == struct.pack(
                "<I", expected[ammo - 15] if 15 <= ammo <= 19 else 0)
        for row in (28, 29, 30, 133, 134, 135, 136, 137):
            m.put(hit + 6, row)
            m.put(hit + 137, 6)
            run(0x81DBED4A, 0x81DBED6A)
            assert m.c.mem_read(hit + 137, 1)[0] == (15 if rank == 4 and row in (29, 134, 136) else 6)
        for index in (7, 8, 14, 15, 16, *range(77, 84)):
            m.put(hit + 6, index)
            row = bytes(m.c.mem_read(0x82713EB8 + 40 * (index + 1), 40))
            m.c.mem_write(hit + 104, row)
            run(0x81DDBE46, 0x81DDBF74)
            bonus = rank == 4 and (index in (8, 14, 15) or 77 <= index <= 82)
            assert m.c.mem_read(hit + 137, 1)[0] == row[33] + 5 * bonus
    print("Vita 81DC5FAE element, 81DBED4A melee and 81DDBE46 explosion selectors passed")


def gu(sdk):
    g = setup(sdk)
    _, change, rank = api(g)
    a = g.actor
    g.put(a + 12, 1)
    write(g, g.eq + 1236, "B", 4)
    assert change(4, 4) and rank(4) == 4
    shots = {name.split(b"\\")[-1]: zlib.decompress(data)
             for name, _, data in quest_entries("wbc.arc") if b"pl_w04_000_hit" in name}
    hds = shots[b"pl_w04_000_hitdata"]
    rows = g.alloc(len(hds))
    g.cpu.mem_write(rows, hds)
    shell, settings, shape = g.alloc(5900), g.alloc(128), g.alloc(256)
    hit = shell + 5032
    g.put(shell, 0x1760820)
    g.put(shell + 4972, settings)
    write(g, shell + 5540, "ff", 1., 1.)
    g.run(0xE105C, 0x1853F30)
    g.put(0x1853F3C, 1)
    seen = []

    def snapshot(c):
        return (g.half(c + 56), g.get(c + 72), g.half(c + 80), g.cpu.mem_read(c + 86, 1)[0])

    g.stub(g.trampolines[0x176AD0], lambda _, c, *_args: seen.append(snapshot(c)) or 42)

    def shot(ammo, phase=0):
        write(g, settings + 4, "III", 42, ammo, a)
        row, = struct.unpack_from("<i", shots[b"pl_w04_000_hit%03d" % ammo], 20 + phase * 4)
        assert row >= 0
        g.cpu.mem_write(hit, bytes(184))
        g.run(0x168E98, hit, 2, shell, rows + 16 + row * 56, shape, 0, 31 if phase else 15, 1)
        write(g, hit + 110, "BxI", 0, a)
        g.put(a + 11128, ammo)
        if phase or ammo == 79:
            g.run(0x4718CC, shell)
        elif ammo in elements:
            g.run(0x470E70, shell)
        g.put(a + 11128, 7)  # reloaded before impact
        return snapshot(hit)

    def check(amount=None, stun=None):
        original = snapshot(hit)
        raw, flags, value, ko = original
        assert g.run(0x176AD0, g.collision, hit, g.enemy, 0, 0, 0, 0, 0) == 42
        expected = raw, flags, value if amount is None else amount, ko if stun is None else stun
        assert seen == [expected], (g.get(settings + 8), original, seen, expected)
        seen.clear()
        assert snapshot(hit) == original

    elements = (*range(15, 20), *range(50, 63))
    for value in (0, 1, 2, 3, 4):
        assert change(4, value)
        full = value == 4
        for ammo in elements:
            _, flags, amount, ko = shot(ammo)
            assert amount > 0 and ko == 0 and flags in (16, 32, 64, 128, 512)
            check(int(amount * 1.3) if full else amount)
        for ammo in (9, 10, 11, 79):
            if ammo != 79:
                assert shot(ammo)[3] == 0
                check()
            _, flags, amount, ko = shot(ammo, int(ammo != 79))
            assert (flags, ko) == (16, {9: 25, 10: 30, 11: 40, 79: 25}[ammo])
            check(stun=ko + 5 * full)
            check(stun=ko + 5 * full)
        for ammo in (0, 6, 12, 22, 28, 30, 36, 38, 63, 68):
            shot(ammo)
            check()

    shot(15)
    write(g, hit + 80, "H", 390)
    check(400)
    g.put(settings + 12, g.remote)
    check()
    g.put(settings + 12, a)
    g.put(hit + 112, g.remote)
    check()
    g.put(hit + 112, a)
    g.put(hit + 72, 32)
    check()
    shot(9, 1)
    write(g, hit + 86, "B", 125)
    check(stun=127)
    write(g, g.eq + 1236, "B", 6)
    check()
    write(g, g.eq + 1236, "B", 4)
    menu.set_lion(g)
    set_level(g, 3)
    shot(15)
    write(g, hit + 80, "H", 36)
    check(56)  # truncating either multiplier separately would produce 55
    assert change(4, 0)
    check(43)
    menu.set_lion(g, False)
    print("GU 18 elemental shots, Crag direct/explosion, repeated hits, caps, E529 and owners passed")

    hdp, = (zlib.decompress(data) for _, k, data in quest_entries("w04.arc") if k == 0x4E2EF008)
    assert hdp[:4] == b"HDP\0" and len(hdp) == 16 + 6 * 56
    resource, data = g.alloc(112), g.alloc(len(hdp))
    g.put(a + 12696, resource)
    g.put(resource + 104, data + 16)
    g.cpu.mem_write(data, hdp)
    hand = a + 12320
    g.stub(g.trampolines[0x2B76CC], lambda *_: 17)
    for style in range(6):
        entries = list(quest_entries(f"w04_m{style}.arc"))
        assert any(k == 0x4B4C2BD3 for _, k, _ in entries)
        assert all(k != 0x4E2EF008 for _, k, _ in entries)
    for value in (3, 4):
        assert change(4, value)
        for row in range(1, 6):
            desc = data + 16 + row * 56
            g.cpu.mem_write(hand, bytes(184))
            g.run(0x168960, hand, 0, a, desc, shape, 0, 15, 1)
            assert snapshot(hand)[3] == (15 if row <= 2 else 0)
            for n in (5, 15, 21):
                write(g, hand + 86, "B", n)
                assert g.run(0x2B76CC, a, hand, desc, 0) == 17
                assert snapshot(hand)[3] == (max(15, n) if row <= 2 and value != 3 else n)
    print("GU six style archives, shared w04 rows, native KO and higher KO passed")


if __name__ == "__main__":
    sdk, vita = map(Path, sys.argv[1:])
    source(vita)
    gu(sdk)
    for missing in (0x176AD0, 0x2B76CC):
        g = start(sdk, missing=missing)
        write(g, g.eq + 1236, "B", 4)
        read, change, rank = api(g)
        assert change(4, 4) and read(4) == 4 and rank(4) == 0
        assert change(4, 3) and rank(4) == 3
    print("Missing contacts or hand attack leave lower ranks available")
