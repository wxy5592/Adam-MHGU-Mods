"""Run w02 motion sounds and the standing spin loop on the supplied Vita ELF."""
from hashlib import sha256
import sys
from pathlib import Path
from struct import pack, unpack_from
from unicorn import arm_const as arm
REPO=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(REPO/'plugins/forntier-skills/tests'))
from verify_reflect_impact import ENV, OWNER, Vita

def authored_sound(v, clips):
    # Enter the real 8174B8BE dispatcher, excluding the later PC table pass.
    # Preserve weighted voice alternatives from 818DCF20 (out of eight).
    def equipment(actor, frame, cue, *_):
        assert actor == OWNER
        if cue == 251:
            rows.extend((frame, 2, note, weight) for note, weight in choices)
        else:
            rows.append((frame, 2, cue, 8))

    def contact(bank, cue):
        t = unpack_from("<f", pack("<I", v.vm.reg_read(arm.UC_ARM_REG_S0)))[0]
        assert t.is_integer()
        rows.append((int(t), bank, cue, 8))

    def weighted(a, wa, b, wb):
        choices[:] = [(a, wa), (b, wb)]
        return 251

    for addr in (0x81818BF8, 0x8182B166, 0x818216A2, 0x8114690C, 0x8174B2E6,
                 0x8174B6F4, 0x8174AF9E):
        v.replace(addr)
    v.replace(0x8183B4F2, lambda *_: 1)
    v.replace(0x8174B298, equipment)
    v.replace(0x8174AE7A, lambda a, cue, *_: contact(4, cue))
    v.replace(0x8174AEC6, lambda a, cue, *_: contact(3, cue))
    v.replace(0x8174AF1A, lambda a, t, cue, *_: rows.append((t, 1, cue, 8)))
    v.replace(0x818DCF20, weighted)
    expected = {}
    for line in (REPO / "tools/mhfz2mhgu/src/sound/hm_native.txt").read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        cid, *events = line.split()
        expected[int(cid)] = [tuple(map(int, e.split("/"))) for e in events]
    v.put(OWNER + 1297, "B", 1)
    for clip in sorted(clips):
        rows, choices = [], []
        v.put(OWNER + 812, "H", clip)
        v.put(OWNER + 1302, "H", clip)
        v.run(0x8174B8BE, OWNER, OWNER + 1296)
        assert sorted(rows) == expected.get(clip, []), (clip, rows)
    print(f"Vita 8174B8BE: {len(expected)} native cue tracks and weighted choices")



def spin_proof(elf):
    v = Vita(elf)
    for p in (0x82C35D10, 0x82C3B320):
        v.put(p, "I", ENV)
    v.put(OWNER + 3, "B", 2)
    v.put(OWNER + 18, "B", 1)
    v.put(OWNER + 20, "BB", 42, 1)
    v.put(OWNER + 820, "B", 1)
    v.put(OWNER + 812, "H", 1440)
    v.put(OWNER + 480, "f", 2.)
    # Relocate the original w02 state 42 step, branches and events copied
    # verbatim into FHMA. Seed the step cursor after starting clip 1440.
    data = (REPO / "plugins/hammer-extreme/target/assets/hammer.fhma").read_bytes()
    v.put(0x82BB48C0, "I", ENV)
    v.put(ENV + 0x614, "I", 0x117000)
    v.put(0x117000 + 8 * 2, "II", 57, 0x118000)
    digest = sha256()
    for i, size in enumerate((12, 40, 12)):
        offset = 24 * 42 + 8 * i
        n, pos = unpack_from("<2I", data, 16 + offset)
        addr = 0x119000 + 0x100 * i
        v.put(0x118000 + offset, "II", n, addr)
        assert n == (1, 2, 3)[i]
        rows = data[pos:pos + n * size]
        digest.update(rows)
        v.vm.mem_write(addr, rows)
    # PC mhfdat.bin, state 42 at E49E70, arrays E4ADF0, E4ADA0 and E4AD60.
    assert digest.hexdigest() == "d9f820b60d2206ad8e257480875675e38a1a8f20eae28b8d70af165971b39392"
    assert v.get(0x119000, "HH") == (5, 1440)
    assert [v.get(0x119200 + 12 * i + 8, "H")[0] for i in range(3)] == [1, 2, 5]
    v.put(OWNER + 0xF96, "H", 1)
    hits, transitions, costs, normal = [], [], [], []

    def motion(end, loop, restart, _):
        v.put(end, "f", 85.)
        v.put(loop, "I", 1)
        v.put(restart, "f", 38.)
        return 1

    v.replace(0x8181694A, motion)
    v.replace(0x8183E754, lambda *_: 30)
    v.replace(0x8184373A, lambda *_: 25)
    # Simulate local input and presentation. Keep real 81815D60/81815F30
    # step and branch logic, 81816422 events, and 811E12CE command tests.
    v.replace(0x8182E032, lambda *_: 3)
    v.replace(0x81818BF8, lambda *_: 0x115000)
    for pc in (0x8182B488, 0x81F8BF88, 0x8172C1A8, 0x8182B4FE, 0x8172B7E8, 0x8172C2D4, 0x817C5C40,
               0x818DD7B8, 0x818DD2DC, 0x817BC634, 0x81FD41C0, 0x81FD38F4,
               0x81677C8E, 0x8184349C, 0x81812C06):
        v.replace(pc)
    for pc in (0x8182B54E, 0x8182B03C, 0x817C45EC):
        v.replace(pc, lambda *_: 1)
    v.replace(0x8172B7D8, lambda key, mode, *_: int(key == 124 and held))
    v.replace(0x81DBC114, lambda a, row, *_: hits.append((lap, frame, row)))
    v.replace(0x8182D1EE, lambda a, group, state, blend: transitions.append((lap, frame, group, state, blend)))
    v.replace(0x811E1698, lambda a, *_: normal.append(a))
    for pc in (0x81843C36, 0x8184390A, 0x818439EC):
        v.replace(pc, lambda a, cost, *_, pc=pc: costs.append((pc, cost)))
    lap = frame = 0
    held = True
    v.put(OWNER + 2044, "h", 0)
    v.run(0x811E4BC8, OWNER)
    assert transitions == [(0, 0, 1, 42, 12)] and not costs
    transitions.clear()
    v.put(OWNER + 3406, "B", 9)
    v.put(OWNER + 476, "f", 40.)
    v.run(0x811E4CC4, OWNER)
    assert transitions == [(0, 0, 1, 42, 12)] and not costs
    transitions.clear()
    v.put(OWNER + 2044, "h", 1)
    for lap in range(12):
        if lap == 1:
            v.put(OWNER + 2044, "h", 0)
        assert v.run(0x81818AAC, OWNER) == int(lap == 0)
        for frame in range(0 if lap == 0 else 38, 86, 2):
            held = (lap, frame) != (11, 76)
            v.put(OWNER + 476, "f", frame)
            v.run(0x811E41CC, OWNER)
            if transitions:
                break
        assert hits[-1:] == [(lap, 54, 213)] and len(hits) == lap + 1
        assert v.get(OWNER + 2856, "b") == (min(lap, 2),)
        assert v.get(OWNER + 0xF9A, "H") == (3,)  # all three events consumed
        assert not costs and v.get(OWNER + 2044, "h") == (int(lap == 0),)
    assert transitions == [(11, 78, 1, 43, 12)] and not normal
    # Positive control. Normal charge calls the continuous debit and
    # auto-releases at zero stamina even while the key is still held.
    v.run(0x811E39E4, OWNER, 0)
    assert costs == [(0x81843C36, 0xFFFFFFFF)] and normal == [OWNER]
    print("PASS Vita w02 811E41CC, 12 spins through exhaustion, release at 78, normal charge debit")


if __name__ == "__main__":
    elf = Path(sys.argv[1]).read_bytes()
    spin_proof(elf)
    v = Vita(elf)
    for p in (0x82C35D10,0x82C3B320):
        v.put(p, "I", ENV)
    v.put(OWNER + 3, "B", 2)
    v.put(OWNER + 18, "B", 1)
    v.put(OWNER + 820, "B", 1)
    authored_sound(v,[*range(1001,1033),1212,1213,*range(1401,1451)])
