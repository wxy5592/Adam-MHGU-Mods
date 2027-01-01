"""E520, Q027. Execute the original Vita hit, rank, timeout, FX and VFP branches."""
import math
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_reflect_impact import Vita, OWNER, TARGET, HIT, ENV, FX, POINT, arm
from verify_lion_frontier import DATA, load_dat

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "paired-weapons/tests"))
from azure_pc import EFFECT, jkr, member, sha256, short, word

STATE = 0x83AED500
# Vita weapon order, 30 Hz ticks followed by the two original and three boosted counts.
ROWS = (
    (450, 7, 21, 5, 16, 26), (390, 28, 76, 21, 57, 93),
    (450, 8, 28, 6, 21, 36), (360, 13, 36, 10, 27, 44),
    (300, 20, 46, 15, 35, 54), (330, 36, 98, 27, 74, 120),
    (330, 16, 38, 12, 29, 45), (360, 14, 38, 11, 29, 47),
    (420, 11, 32, 8, 24, 40), (360, 13, 36, 10, 27, 44),
    (360, 16, 48, 12, 36, 60), (330, 15, 36, 11, 27, 43),
    (360, 13, 36, 10, 27, 44), (360, 11, 30, 8, 23, 38),
)


def media(path):
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == EFFECT
    banks = jkr(member(raw, 18))
    directory = member(banks, 0)
    assert struct.unpack_from("<HH", directory, 4 + 3*4) == (1, 3003)
    bank = member(banks, 4)
    assert sha256(bank).hexdigest().startswith("142d0ad19175a527")
    offset, tables = 28, []
    for n, stride in zip(struct.unpack_from("<6H", bank, 2), (112, 24, 16, 16, 56, 140)):
        tables.append([bank[offset+i*stride:offset+(i+1)*stride] for i in range(n)])
        offset += stride * n
    emitters, _, colors, _, defs, _ = tables
    for selector in (17, 18, 20):
        match = [e for e in emitters if short(e, 80) == selector and short(e, 76) != 65535]
        assert all(word(e, 84) in (2, 6) and short(e, 88) == 1 for e in match)
        layers = [d for e in match for d in defs if short(d, 4) == short(e, 76)]
        assert [short(d, 8) for d in layers] == (
            [243, 346, 81, 362] if selector == 17 else [243, 243, 346, 346, 37, 81, 362, 362])
        assert [short(e, 78) for e in match] == (
            [10, 0, 0, 10] if selector == 17 else [20, 24, 0, 20, 10, 0, 0, 20])
        first = [tuple(k[8:12]) for k in colors if k[6] == short(layers[0], 32)]
        assert first[1] == ((255, 30, 30, 255) if selector == 20 else (255, 255, 200, 128))
    print("PC 3003:17/18/20 source meshes, delays, colour and 4/8/8 emitters passed")


def counter(elf, number):
    # Use fresh native object storage for each counter. Only pool allocation,
    # coordinates, locks and unrelated effects are supplied by the fixture.
    v = Vita(elf)
    p = v.put
    p(0x82C3B320, "2I", ENV, ENV + 0x3000)
    p(ENV + 20, "H", 7)
    p(OWNER, "B", 1)
    p(OWNER + 2040, "H", 7)
    p(OWNER + 3, "B", 3)
    p(0x83176C20, "2I", 1, HIT + 0x400)
    p(HIT + 0x400, "I", HIT)
    p(HIT + 400, "IB", 0xFFFF0000, 7)
    for pc in (0x820EA610, 0x820EA624, 0x81EE3542, 0x8134EC6C, 0x81F49976, 0x818DCBC2, 0x8114690C):
        v.replace(pc)
    v.replace(0x81EE3532, lambda *_: HIT + 0x500)
    v.replace(0x823D2010, lambda dst, src, n, _: v.vm.mem_write(dst, bytes(v.vm.mem_read(src, n))) or dst)
    v.replace(0x8168CA9C, lambda _, node, dst, unused: p(dst, "3f", 10., 80., 20.))
    v.run(0x81DDB6A2, OWNER, POINT, number)
    v.run(0x81DDC826, HIT)
    assert v.get(HIT + 4, "2H") == (9, number)
    assert v.get(HIT + 348) == (0,)
    return bytes(v.vm.mem_read(HIT, 450))


def verify(path, dat):
    elf, data = path.read_bytes(), load_dat(dat)
    v = Vita(elf)
    vm, put, get, run = v.vm, v.put, v.get, v.run
    vm.mem_map(DATA, (len(data) + 4095) & ~4095)
    vm.mem_write(DATA, data)
    put(0x82BB48C0, "I", DATA)
    put(0x82C3B320, "I", ENV)
    put(OWNER, "B", 1)
    put(TARGET + 16, "B", 1)

    def u(k):
        return word(data, k)

    def row(k, fmt):
        return struct.unpack_from("<" + fmt, data, k)

    assert row(u(0xec) + 102*34, "17h") == (218, -25, 0, -15, 0, -10, 0, *([10, 520]*5))
    assert row(u(0xaa8) + 51*10, "5H") == (25, 1, 218, 1, 0)
    assert row(u(0xab0) + 45*6, "3H") == (51, 27, 1)
    assert all(520 not in row(u(0x594) + i*28, "7I") for i in range(short(data, u(0x988)+2)))
    assert row(u(0x648)+108, "4H") == (35, 50, 10, 15)
    directory = u(0xb94)
    table = u(directory+8)
    assert (directory, table, u(table+4)) == (0xc79a80, 0xc79aa4, 0xc79b80)
    assert row(u(table+8), "3h") == (0, 0, 60)
    assert all(math.isclose(a, b, abs_tol=1e-6) for a, b in zip(row(u(table+12), "3f"), (.1, .15, .2)))
    for key in (1608, 1628, directory+8, table+4, table+8, table+12):
        put(DATA+key, "I", DATA+u(key))
    put(DATA+0xb90, "I", DATA+directory)
    for i in (79, 80, 85):
        assert get(0x8258C406 + 8*i, "4h") == (-1,)*4

    # Supply the equipment bitmap and eligibility. Preserve 81818BF8, the
    # per-weapon counter, +1812 flags, 8166D92E and descriptor construction.
    enabled, boosted, wolf, resolve = True, False, False, False
    innate = [row(u(0x594) + i * 28, "7I") for i in range(335, 353)]
    params = {r[2]: r[3:5] for r in innate if r[:2] == (501, 5)}
    assert params[32] == (25, 0)
    v.replace(0x8114690C, lambda _, e, *_rest: int((enabled and e == 520) or (resolve and e == 501)))
    v.replace(0x8122A608, lambda _, q, *_rest: int(boosted and q == 27))
    v.replace(0x81838E38, lambda _, e, *_rest: int(wolf and e == 252))
    v.replace(0x816C7DBA, lambda _, k, *_rest: int(resolve and k in params))
    v.replace(0x816C81CE, lambda _, k, *_rest: params[k][0])
    v.replace(0x816C801C, lambda i, _, k, *_rest: params[k][i])
    v.replace(0x8182B03C)
    played = []

    def submit(x, *_):
        bank, selector, _, actor, _, node = get(x+64, "4IHH")
        assert (bank, actor, node, get(x+104)[0]) == (3003, OWNER, 14, 0x81812a37)
        played.append(selector)

    v.replace(0x81FD38F4, submit)

    def hit(kind=None, number=0, exclude=0, source=OWNER):
        if kind is not None:
            put(HIT+4, "HH", kind, number)
            put(HIT+348, "I", exclude)
        put(FX+316, "I", TARGET)
        for i, value in ((5,TARGET), (9,source), (10,HIT), (11,FX)):
            vm.reg_write(arm.UC_ARM_REG_R0+i, value)
        run(0x816F9EFC if source != OWNER else 0x816F9F6C, end=0x816F9FDA)

    def flags():
        put(STATE+1812, "I", 0)
        vm.reg_write(arm.UC_ARM_REG_R6, OWNER)
        run(0x8182F39E, end=0x8182F418)

    def verify_stage(i):
        flags()
        assert get(STATE+1812) == ((0, 0x80000, 0x100000, 0x2000000)[i],)
        rate = run(0x81812698,OWNER) + run(0x8181275c,OWNER)
        assert rate == (0,35,50,60)[i]
        run(0x8166D92E,OWNER)
        mult, = struct.unpack("<f", struct.pack("<I", vm.reg_read(arm.UC_ARM_REG_S0)))
        assert math.isclose(mult, (1.25,1.35,1.40,1.45)[i], abs_tol=1e-6)
        assert run(0x8166D9A2,OWNER) == int(i > 0)

    for boosted in (False, True):
        for w, expected in enumerate(ROWS):
            entry = row(u(1628)+w*228+218,"3H") + row(u(table+4)+w*6,"3h")
            assert entry == expected
            hold, cuts = entry[0], entry[3:] if boosted else entry[1:3]
            put(OWNER+3,"B",w)
            run(0x818122F0,OWNER)
            for i in range(1,cuts[-1]+3):
                hit(0)
                if i in cuts or i+1 in cuts or i >= cuts[-1]:
                    assert get(STATE+1400,"2H") == (min(i,cuts[-1]), hold)
                    verify_stage(sum(c <= i for c in cuts))
            while cuts:
                n, count = len(cuts), cuts[-1]
                put(STATE+1402,"HB",1,0)
                flags()
                run(0x81812400,OWNER)
                assert get(STATE+1400,"2H") == (count,0)
                assert played[-1] == (0,17,18,20)[n]
                run(0x81812400,OWNER)
                cuts = cuts[:-1] if boosted else ()
                assert get(STATE+1400,"2H") == ((cuts[-1],hold) if cuts else (0,0))
                verify_stage(len(cuts))
    print("PC/Vita E520, Q027, 14 weapons, threshold edges, cap, timeout and criticals passed")

    put(OWNER+3,"B",0)
    for count, selector, period in ((5,17,16),(16,18,21),(26,20,16)):
        put(STATE+1400,"HHB",count,400,0)
        flags()
        for i in range(68):
            put(OWNER+18,"B",i % 2)
            played.clear()
            run(0x81812400,OWNER)
            assert played == ([selector] if i % period == 0 else [])
        assert get(STATE+1400,"2H") == (count,332)
    # At stage three, let the original routine add E252 and E501's type-5
    # parameter 32. Keep 816C8392 and its actual int-to-float conversion.
    for wolf, resolve, expected in ((True, False, 1.55), (False, True, 1.70), (True, True, 1.80)):
        run(0x8166D92E, OWNER)
        actual, = struct.unpack("<f", struct.pack("<I", vm.reg_read(arm.UC_ARM_REG_S0)))
        assert math.isclose(actual, expected, abs_tol=1e-6), (actual, expected)
    wolf = resolve = False
    print("Vita E520 + E252 + E501 third-stage critical multiplier 1.80x passed")
    run(0x818122F0,OWNER)
    enabled = False
    hit(0)
    assert get(STATE+1400,"2H") == (0,0)
    enabled = True
    for kind, n in ((1,0),(9,100),(10,17),(121,1),(121,2)):
        hit(kind,n)
    hit(0,exclude=0x4000)
    hit(0,source=0)
    for excluded in (86,87,88,118,133,29,168):
        put(TARGET+3,"B",excluded)
        hit(0)
    assert get(STATE+1400,"2H") == (0,0)
    put(TARGET+3,"B",1)
    for i, kind in enumerate((0,6,24,38,86,100,106,107,108,120,121), 1):
        hit(kind)
        assert get(STATE+1400,"H") == (i,)
    for n,power in ((101,24),(102,36),(103,48),(104,68),(127,30)):
        vm.mem_write(HIT,counter(elf,n))
        assert get(HIT+108,"H") == (power,)
        run(0x818122F0,OWNER)
        hit()
        assert get(STATE+1400,"H") == (1,)
    run(0x818122F0,OWNER)
    put(HIT+108,"H",39)
    hit(0)
    vm.reg_write(arm.UC_ARM_REG_S0,0x3e4ccccd)
    run(0x81dbc40e,HIT)
    assert get(HIT+108,"H") == (7,)
    hit()
    assert get(STATE+1400,"H") == (2,)
    print("Vita zero-power/shot/shell, exclusions, sword follow-up, 9:101–104/127, FX and HUD passed")
    media(dat.with_name("effect.bin"))


if __name__ == "__main__":
    verify(Path(sys.argv[1]), Path(sys.argv[2]))
