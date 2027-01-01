"""Exercise the standalone controller on GU 1.4; no Adam runtime loaded."""
import struct
import sys
from pathlib import Path

from unicorn import UC_HOOK_CODE, arm_const as arm

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hammer_fixture import A, X, R, PRESS_R, PASS, VT, Controller, NX, REPO, ROOT
from damage_target import damage_target


def sprint(t):
    t.idle()
    for angle in (0, 1, 0, 1):
        t.tick(angle=angle)
    t.state(64)


def actions(t):
    a, g = t.actor, t.g
    t.idle()
    assert t.tick() == PASS
    t.tick(pressed=X)
    t.state(1)
    assert t.constructed == [(a, "hit_3_0")]
    assert t.get(t.hit + 56, "H") == (52,) and t.get(t.hit + 86, "B") == (25,)
    t.tick(30, pressed=X)
    t.state(1)
    t.tick(70)
    t.state(2)
    t.tick(44)
    t.tick(44)
    assert len(t.constructed) == 2
    t.idle()
    t.tick(pressed=A)
    t.state(0)
    t.tick(26)
    t.tick(26)
    assert len(t.constructed) == 1 and g.half(t.hit + 56) == 30
    t.idle(drawn=False)
    t.tick(pressed=X, angle=1)
    t.state(8)
    t.tick(60, ended=True)
    t.tick(56)
    assert g.half(t.hit + 56) == 32
    t.idle()
    t.accept = False
    t.tick(pressed=X)
    t.accept = True
    assert not t.constructed and not t.snapshot()
    g.put(a + 10096, 1)
    assert t.tick(pressed=X) == PASS
    g.put(a + 10096, 0)
    for button, state in [(X, 36), (A, 39)]:
        t.idle()
        t.action(1, 6)
        t.put(a + 5, "B", 1)
        t.tick(10, pressed=button)
        t.tick(40)
        t.state(state)
    sprint(t)
    t.tick(31, pressed=X, angle=1)
    t.state(50)
    sprint(t)
    t.tick(31)
    t.state(65)
    sprint(t)
    t.tick(31, common=1 << 13)
    assert t.get(a + 9478, "H2xH") == (1, 2)
    assert t.snapshot() == 0
    print("PASS idle, buffered X, A, draw, evade chains, rejection, double flick, dash X, brake and sheathe")


def charge(t):
    for route, ids in enumerate(((15, 6, 7, 25, 46, 6), (16, 17, 20, 25, 46, 17),
                                 (51, 52, 53, 54, 55, 52))):
        for n, expected in enumerate(ids):
            if route == 2:
                sprint(t)
                t.tick(30, angle=1, common=PRESS_R)
                t.state(49)
            else:
                t.idle()
                t.tick(angle=1, common=PRESS_R)
                t.state(3)
                t.tick(100, angle=1, common=R, ended=True)
                t.state(4)
                if route == 0:
                    t.tick(1, common=R, dt=0)
                    t.state(12)
            angle = int(route != 0)
            assert bool(t.snapshot() & 512) == bool(angle)
            t.tick(2, angle=angle, common=R, dt=n * 60)
            t.tick(4, angle=angle, dt=0)
            t.state(expected)
            assert bool(t.snapshot() & 256) == (2 <= n <= 4)
            assert t.snapshot() >> 16 == 0
    t.idle()
    t.tick(common=PRESS_R, angle=1)
    t.tick(100, angle=1, common=R, ended=True)
    t.tick(2, angle=1, common=R, pressed=A)
    t.state(28)
    assert t.spent
    t.idle()
    t.tick(common=PRESS_R, angle=1)
    t.tick(100, angle=1, common=R, ended=True)
    t.state(4)
    t.idle()
    # Suspending or changing style never replays a pending stored hit.
    assert t.snapshot() == 0 and t.tick() == PASS
    print("PASS charge walk, stand, run, levels 0..4, overcharge, A, stamina and exit")


def spin_endurance(t):
    a = t.actor
    t.idle()
    t.put(a + 5088, "f", 0.)
    t.tick(common=PRESS_R)
    t.state(42)
    t.idle()
    t.action(1, 6)
    t.put(a + 5, "B", 1)
    t.tick(40, common=R)
    t.state(42)
    t.idle()
    t.put(a + 5088, "f", 1.)
    t.tick(common=PRESS_R)
    for lap in range(12):
        if lap == 1:
            t.put(a + 5088, "f", 0.)
        for frame in range(0 if lap == 0 else 38, 86, 2):
            t.tick(frame, common=0 if (lap, frame) == (11, 76) else R, dt=2)
            if (lap, frame) == (11, 78):
                break
            t.state(42)
            assert t.snapshot() == 43
            assert len(t.constructed) == lap + int(frame >= 54)
        assert not t.spent and t.get(t.hit + 56, "h") == (20,)
    t.state(144)
    assert t.constructed == [(a, "hit_3_0")] * 12
    t.tick(86)
    assert t.get(t.hit + 56, "h") == (160,) and t.snapshot() & 1024
    t.idle()
    t.put(a + 5088, "f", 1000.)
    t.tick(common=PRESS_R, angle=1)
    t.tick(100, angle=1, common=R, ended=True)
    t.state(4)
    t.tick(2, angle=1, common=R, dt=2)
    assert t.spent
    t.put(a + 5088, "f", 0.)
    t.tick(4, angle=1, common=R, dt=2)
    t.state(16)
    t.put(a + 5088, "f", 1000.)
    print("PASS 12 spins, zero stamina start, roll and hold, R-release latch, ordinary exhaustion")


def spin(t):
    for n, power, ko, slot in [(0, 10, 10, 43), (1, 70, 50, 143), (2, 160, 127, 144)]:
        t.idle()
        t.tick(common=PRESS_R)
        t.state(42)
        for i in range(n + 1):
            for frame in (48, 54, 54, 56, 60, 66, 72, 78):
                t.tick(frame, common=R if i < n else 0, dt=8)
        t.state(slot)
        assert len(t.constructed) == n + 1
        for frame in (20, 20, 76, 86, 86):
            t.tick(frame)
        assert len(t.constructed) == n + 4
        assert t.get(t.hit + 56, "h")[0] == power
        assert t.get(t.hit + 86, "B")[0] == ko
        assert bool(t.snapshot() & 1024) == (slot == 144)
        assert t.snapshot() >> 16 == 0
    print("PASS three spin strengths, repeated markers and exact SDT 259 contact")


def settlement(t):
    g = t.g
    enemy, status, _, part, collision, credit = damage_target(g, VT)
    zone = g.run(0xBAB60, enemy, 0)
    g.cpu.mem_write(zone, bytes([45, 60, 35, 0, 0, 0, 0, 0, 100]))
    seen = []
    g.cpu.hook_add(UC_HOOK_CODE, lambda c, *_: seen.append(c.reg_read(arm.UC_ARM_REG_R3)),
                   begin=0x9DB54, end=0x9DB54)
    pt = g.alloc(16)
    g.run(0x170968, collision, t.hit, enemy, pt, pt, pt, part, 0)
    assert seen == [127] and credit[-1][-1] == 160 and g.half(status + 1234) == 127
    assert t.snapshot() & 1024
    t.put(t.hit + 52, "H", 0)
    assert not t.snapshot() & 1024
    print("PASS GU 170968 -> 176AD0 -> 9DB54, SDT259 power 160, STA1 KO 127, serial invalidation")


def profile():
    data = (ROOT / 'target/assets/hammer.fhma').read_bytes()
    assert data[:4] == b'FHMA' and struct.unpack_from('<HHI', data, 4) == (2, 57, 271)
    used = set()
    valid = set(range(57)) - {5, 9}
    edges = {i: set() for i in valid}
    # Native inputs, damage response, post-evade, spin and sprint.
    reachable = {0, 1, 3, 4, 8, 10, 12, *range(36, 44), 47, 48, 49, 50}
    special = {60: {6, 7, 15, 16, 17, 20, 25, 46}, 61: {27, 28},
               62: {31}, 63: set(range(51, 56))}
    for id in range(57):
        n, steps, b, branches, _, _ = struct.unpack_from('<6I', data, 16 + id * 24)
        assert (n > 0) == (id in valid)
        for i in range(n):
            op, clip = struct.unpack_from('<HH', data, steps + 12 * i)
            if op < 3:
                assert op == 0 or (op == 2 and clip == 62)
                continue
            used.add(clip)
        for i in range(b):
            dest = struct.unpack_from('<H', data, branches + i * 40 + 22)[0]
            assert dest in valid or 57 <= dest <= 63
            edges[id].update({dest} if dest < 57 else special.get(dest, set()))
    while True:
        expanded = reachable.union(*(edges[i] for i in reachable))
        if expanded == reachable:
            break
        reachable = expanded
    assert reachable == valid, valid - reachable
    for clip in sorted(used | {1001, 1002, 1003, 1004, 1012, 1013, 1030, 1031, 1032}):
        bank, slot = divmod(clip - 1000, 100)
        raw = (NX / f'player/mot/frontier_hm/{bank}.lmt').read_bytes()
        assert 0 < struct.unpack_from("<I", raw, 8 + 4 * slot)[0] < len(raw), clip
    print(f'PASS {len(valid)} PC states, {len(used)} table clips, release branches, native and sprint LMT')

def arm_states(t):
    for id in sorted(set(range(57)) - {5, 9} | {64, 65, 108, 131, 143, 144}):
        t.idle()
        t.action(16, id | 32768)
        t.tick()
        t.state(id)
    print('PASS all 61 registered private ARM state entries')


def peer(t):
    # 1FED90 -> 1FF308 -> 282DA8. Use the real action packet and roster.
    t.idle()
    a, p, g = t.actor, t.peer, t.g
    roster = g.get(0x1885B58)
    packet = g.alloc(200)
    g.put(0x188CA48, g.alloc(128))
    for pc in (0x2AC690, 0x27C8F8, 0xE6890, 0x2827B4, 0x227B3C, 0x280548, 0x281B4C, 0xE174C):
        t.replace(pc, lambda *_: 0)
    for offset in (164, 884, 348, 508, 2056, 612, 1828, 1356, 1992):
        t.replace(g.get(VT + offset), lambda *_: 0)
    t.replace(g.get(VT + 136), lambda *_: 1)
    t.replace(0x13EFDC4, lambda p, n, *_: g.cpu.mem_write(p, bytes(n)))
    g.put(roster + 32, p)
    g.put(p + 5068, 0)
    t.put(p + 4177, "B", 1)
    t.put(a + 4177, "B", 1)
    g.put(a + 9536, 1)
    clips = []

    def motion(actor, _, req, __):
        t.put(actor + 1204, "H", req & 65535)
        clips.append(req & 65535)
        return 1

    def transition(actor, *_):
        entry = g.get(g.get(g.get(actor + 9384) + 20))
        group, slot = t.get(g.get(entry + 8) + 100, "HH")
        t.put(actor + 9478, "H2xH", group, slot)
        t.put(actor + 5, "B", 0)
        return 1

    t.replace(0x53A06C, motion)
    t.replace(0x2E9D54, transition)
    for slot in (1, 1, 108, 131, 42, 144):
        action = (16, 0x8000 + slot)
        t.action(*action)
        g.run(0x1FED90, packet, a, 0)
        assert t.get(packet + 54, "HH") == action
        g.run(0x1FF308, packet, p)
        assert t.get(p + 9478, "H2xH") == action
        g.run(0x282DA8, p)
    assert clips == [1402, 1010, 1424, 1440, 1441], clips
    for frame in (20, 76, 86, 86):
        t.put(p + 1280, "f", float(frame))
        g.run(0x282DA8, p)
    assert t.constructed == [(p, "hit_3_0")] * 4 + [(p, "hit_4_0")], t.constructed
    assert g.half(p + 12320 + 56) == 160
    assert not t.spent and not t.snapshot()
    print("PASS two GU actors, native send/receive, duplicate, sigil variants, max spin and remote contacts")


def preloads():
    import verify_style
    import verify_weapon_styles
    import verify_manual
    from azure_sdk import selected_styles

    verify_weapon_styles.PROVIDER = verify_style.PROVIDER
    verify_weapon_styles.character_save = selected_styles
    verify_weapon_styles.check_case_coverage(REPO)
    main = (REPO / "mhgu/main.elf").read_bytes()
    case, = [row for row in verify_weapon_styles.CASES if row[0] == "hammer"]
    verify_weapon_styles.replay_style(REPO, main, *case)
    verify_manual.replay(REPO, main, [case])


if __name__ == "__main__":
    profile()
    t = Controller(Path(sys.argv[1]))
    arm_states(t)
    actions(t)
    charge(t)
    spin_endurance(t)
    spin(t)
    settlement(t)
    peer(Controller(Path(sys.argv[1])))
    preloads()
