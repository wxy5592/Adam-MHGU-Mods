"""FZ 48/142..150. Actual Vita chain including handoff and final round."""
from pathlib import Path
import struct
import sys

from unicorn import arm_const as arm
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "forntier-skills/tests"))
from verify_gap_frontier import Vita, OWNER, DATA, TABLE, CONST, STATE, load_dat

ROWS = (0, 1, 3, 6, 9, 15, 16, 17, 18)
COUNT = (5, 5, 3, 3, 2, 5, 3, 3, 3)
SCALE = (.5, .45, .375, .375, .45, .35, .35, .35, .35)


def verify(path, dat):
    d = load_dat(dat)
    v = Vita(path.read_bytes())
    put, get, run, replace = v.put, v.get, v.run, v.replace
    put(0x82BB48C0, "I", DATA)
    for offset, to, size in ((0x10, TABLE, 0x300), (0xA0, CONST, 128), (0x794, STATE, 9*68)):
        p, = struct.unpack_from("<I", d, offset)
        put(DATA + offset, "I", to)
        v.vm.mem_write(to, d[p:p+size])
    assert get(TABLE + 708, "H") == (9,)
    # Replace equipment, scene, motion/FX and incoming input. Run 811D9A74,
    # 811D9D8C, 8182A196, 811DCCA0 and 811DE082 in the original Thumb code.
    for addr in (0x8182DFB6, 0x810188F4, 0x8183E574, 0x81818BF8, 0x818198AC,
                 0x817C6464, 0x81936A7E, 0x81677E1A, 0x811DAF42, 0x8114690C,
                 0x811DCB30, 0x811D9CCC, 0x8183909A, 0x817C3E88, 0x81FD38F4,
                 0x818DD2DC, 0x8175BAEC, 0x8182C8CC, 0x811DA3FC, 0x817C434C,
                 0x81816506, 0x817C78FE, 0x81E6FD80, 0x81E703E0, 0x81902A2C):
        replace(addr)
    replace(0x8182E032, lambda *_: 3)
    for addr in (0x8182B54E, 0x817330BA, 0x817332B0, 0x816C7DBA, 0x816C818C):
        replace(addr, lambda *_: 1)
    replace(0x816D699A, lambda actor, k, p, _: int(actor == OWNER and k == category and p == i+1))
    replace(0x811DA314, lambda *_: 0 if press else 13)
    replace(0x811DC8EA, lambda _, n, *_args: bursts.append((n, v.vm.reg_read(arm.UC_ARM_REG_S0))))
    replace(0x811DAB98, lambda *_: costs.append(len(bursts)))
    replace(0x8182D1D8, lambda a, b, c, d: transitions.append(c))

    for i, ammo in enumerate(ROWS):
        put(OWNER + 3, "B", 5)
        put(OWNER + 1025, "B", 7)
        put(OWNER + 1734, "B", ammo)
        category = 47
        assert run(0x811D9D8C, OWNER) and not run(0x8182A196, OWNER)
        category = 48
        assert run(0x811D9A74, OWNER) == 1 << ammo
        assert run(0x811D9D8C, OWNER) and run(0x8182A196, OWNER)
        assert get(CONST + 4*ammo + 2, "B") == (COUNT[i]-1,)
        assert get(STATE + 68*i, "I") == (ammo,)
        for chain in range(16):
            power = .3 if i == 2 and chain >= 4 else SCALE[i]
            assert get(STATE + 68*i + 4 + 4*chain, "f") == (struct.unpack("<f", struct.pack("<f", 2*power))[0],)
        for groups, window in ((1, 2), (6, 2), (6, 1)):
            bursts, costs, transitions = [], [], []
            put(OWNER + 28, "B", 99)
            put(OWNER + 5, "3B", 0, 0, 0)
            put(OWNER + 3312, "B", 0)
            put(OWNER + 3613, "B", 0)
            for tick in range(100):
                phase, _, left = get(OWNER + 5, "3B")
                press = (phase == 3 and 0 < left <= window and get(OWNER + 3312, "B")[0] < groups
                         and not get(OWNER + 792, "H")[0])
                put(OWNER + 468, "I", int(phase != 0))
                run(0x811DCCA0, OWNER, 0, 1, 0)
                if not transitions:
                    continue
                action = transitions.pop()
                if action == 10:
                    put(OWNER + 5, "B", 1)
                    run(0x811DE082, OWNER, 0)
                    break
                assert action in (3, 4)
                put(OWNER + 20, "B", action)
                put(OWNER + 5, "B", 0)
            else:
                raise AssertionError(("no finisher", ammo))
            count = sum(COUNT[i] + k for k in range(groups))
            assert len(bursts) == count and len(costs) == groups
            assert costs == [1 + sum(COUNT[i] + j for j in range(k)) for k in range(groups)]
            for n, (shot, bits) in enumerate(bursts):
                # The Vita strength counter advances with the accepted input.
                expected = .3 if i == 2 and n >= 18 - window else SCALE[i]
                assert shot == ammo and struct.pack("<I", bits) == struct.pack("<f", expected), (ammo, n, bits)
            assert get(OWNER + 3613, "B") == (0,)
    print("Vita 48: nine flags, single/six groups, skill exclusion, S0 launch scale and one debit each passed")


if __name__ == "__main__":
    verify(*map(Path, sys.argv[1:]))
