"""Replay T180's Vita promotion, spending and ammunition HUD with the PC tables."""
from hashlib import sha256
from pathlib import Path
import struct
import sys

from unicorn import arm_const as arm
sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_lion_frontier import DATA, HUNTER, load_dat
from verify_reflect_impact import STOP, Vita

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "paired-weapons/tests"))
from azure_pc import EFFECT, jkr, member, short, word

HUD, INDEX, OUT, SP = 0x102000, 0x103000, 0x101000, STOP - 16
COUNTER = HUNTER + 3601


def verify(path, dat):
    v = Vita(path.read_bytes())
    run, put, get = v.run, v.put, v.get
    data = load_dat(dat)
    v.vm.mem_map(DATA, (len(data) + 4095) & ~4095)
    v.vm.mem_write(DATA, data)

    def table(offset, row, fmt):
        fmt = "<" + fmt
        return struct.unpack_from(fmt, data, word(data, offset) + struct.calcsize(fmt) * row)

    assert table(236, 57, "17h")[7:] == (10, 453, 20, 454) + (30, 454) * 3
    assert table(236, 57, "17h")[0] == 180
    assert all({453, 454}.isdisjoint(table(1428, i, "7I")[:3]) for i in range(382))
    assert struct.unpack_from("<2Bx6H", data, word(data, 0x648) + 83) == (
        8, 11, 15, 20, 30, 60, 47, 90)
    put(0x82BB48C0, "I", DATA)
    for dst, src in ((236, 236), (2436, 2440), (2724, 2728), (2732, 2736),
                     (1608, 1608), (2696, 2700)):
        put(DATA + dst, "I", DATA + word(data, src))
    put(0x82D9700C, "I", INDEX)
    put(INDEX + 4 * 180, "I", 57)
    put(INDEX + 900 + 4 * 453, "2I", 57, 57)
    put(0x82C35D10, "I", HUD - 448)
    for z in (36, 37):
        assert table(2728, z, "5H") == (16, z - 35, 180, z - 35, 0)
        assert table(2736, z - 3, "3H") == (z, 19, 1)
        put(INDEX + 7856 + 2 * z, "H", z - 3)
        put(INDEX + 7856 + 106 + 2 * z, "H", 1)

    weapon = effect = q = roll = extra = 0
    charges, points, flashes, draws = [], [], [], []
    # Supply equipment eligibility, random inputs, scene identity and the sinks.
    # Keep the original special-consumption flag, magazine and animation timers.
    v.replace(0x818134E6, lambda *_: 1)
    v.replace(0x818173BE, lambda *_: weapon)
    v.replace(0x8114690C, lambda _, e, *_args: int(e == effect or extra and e == 505))
    v.replace(0x8122A608, lambda _, k, *_args: int(k == 19 and q))
    v.replace(0x820EA232, lambda *_: roll)
    v.replace(0x8182B03C, lambda *_: 1)
    v.replace(0x8183B4F2, lambda *_: 1)
    v.replace(0x81790D0E, lambda g, s, *_: {27: 32, 29: 32, 30: 84}[s])
    v.replace(0x8168CA9C, lambda _, bone, *_args: points.append(bone))
    v.replace(0x81F497FC, lambda b, s, *_: flashes.append((b, s)))
    v.replace(0x81841CCA, lambda _, item, delta, *args: charges.append(
        (item, (delta + 32768) % 65536 - 32768)))
    for pc in (0x81901066, 0x816C7DBA, 0x817904A2, 0x8100C6CA):
        v.replace(pc)
    v.replace(0x81790C26, lambda *args: draws.append(args[:2]))

    for weapon in (1, 5, 10):
        put(HUNTER + 3, "B", weapon)
        for base in (453, 454):
            for boost in (0, 1, 2):
                effect, q = base, 0
                if boost:
                    z = 35 + boost
                    put(SP, "4I", OUT, OUT + 4, OUT + 8, HUNTER)
                    put(OUT, "4I", 0, 0, 0, 0)
                    run(0x8122AFA0, z, base, OUT + 12, 7)
                    raised, overflow, old, new = get(OUT, "4I")
                    effect = new if raised else base
                    assert (old, effect, overflow) == (base, 454, base + boost - 454)
                    q = run(0x8102B578, INDEX + 7856, z, overflow, 19)
                    assert q == int(overflow > 0)
                normal, after = [(15, 20), (30, 60), (47, 90)][min(2, base - 453 + boost)]
                for counter, chance in ((0, normal), (7, normal), (8, 100), (9, after), (10, after)):
                    for roll in range(100):
                        put(COUNTER, "B", counter)
                        saved = run(0x81209016, HUNTER, 0, 1)
                        assert saved == int(roll < chance)
                        reset = counter == 10 or (counter < 8 and saved)
                        assert get(COUNTER, "B") == (0 if reset else counter + 1,)
                        assert get(HUD + 32, "H") == (32 if saved else 0,)

    effect, q = 453, 0

    def shot(w, rng, amount, cost, *, packed=False, rapid=0, forced=False, item=137, saved=False):
        nonlocal weapon, roll
        weapon, roll = w, rng
        charges.clear()
        flashes.clear()
        points.clear()
        put(HUNTER + 3, "B", w)
        put(HUNTER + 7, "B", 0)
        put(HUNTER + 28, "BB", amount, amount)
        put(HUNTER + 1734, "B", 1)
        put(HUNTER + 2243, "B", 4 if rapid == 2 else 0)
        put(HUNTER + 2577, "B", 0)
        put(HUNTER + 2584, "HH", item, 15)
        put(HUNTER + 2870, "H", 0)
        put(HUNTER + 2916, "H", 15)
        put(HUNTER + 3574, "B", int(packed))
        put(COUNTER, "B", 0)
        put(HUD + 11, "B", int(packed))
        put(HUD + 32, "H", 0)
        if w == 10:
            run(0x812092CE if forced else 0x8120A1CC, HUNTER, -1)
        else:
            put(SP, "i", -1)
            run(0x811DAB98, HUNTER, 0, 0, int(rapid != 0))
            assert get(HUNTER + 28, "B") == (amount - cost,)
        assert charges == ([(item, -cost)] if cost or w != 10 else [])
        assert points == [2] * saved and flashes == [(3010, 5)] * saved
        assert get(HUD + 32, "H") == ((84 if packed else 32) if saved else 0,)

    shot(1, 0, 5, 0, saved=True)
    shot(1, 99, 5, 1)
    shot(5, 0, 5, 0, rapid=1, saved=True)
    shot(5, 0, 5, 1, rapid=2)
    assert get(COUNTER, "B") == (0,)
    shot(1, 0, 5, 0, packed=True, saved=True)
    shot(1, 99, 10, 9, packed=True, saved=True)
    assert get(COUNTER, "B") == (10,)
    shot(10, 0, 5, 0, saved=True)
    shot(10, 99, 5, 1)
    shot(10, 0, 5, 1, forced=True)
    extra = 1
    shot(10, 0, 5, 1, saved=True)
    shot(10, 99, 5, 2)
    shot(10, 0, 5, 0, item=1579, saved=True)
    extra = effect = 0
    shot(1, 0, 5, 1)
    shot(10, 0, 5, 1)

    for bow, count, seq in ((1, 10, 28), (1, 12, 27), (0, 10, 29), (0, 12, 29)):
        put(HUD + 32, "H", 32)
        put(SP, "3I", bow, 0, 1)
        for t in range(32, -1, -2):
            draws.clear()
            run(0x8177F0B0, 110, 38, count, 0xffffffff)
            assert draws == ([(4, seq)] if t else [])
            assert get(HUD + 32, "H") == (max(t - 2, 0),)
    # The magazine display is a separate caller. Enter after normal bullet drawing.
    for packed, end, seq in ((0, 32, 29), (1, 84, 30)):
        put(HUD + 32, "HB", end, packed)
        put(HUNTER + 28, "B", 5)
        for t in range(end, -1, -2):
            draws.clear()
            for reg, arg in ((arm.UC_ARM_REG_R8, HUNTER), (arm.UC_ARM_REG_R10, 0),
                             (arm.UC_ARM_REG_R11, HUD)):
                v.vm.reg_write(reg, arg)
            run(0x8177EF48, end=0x8177F020)
            assert draws == ([(4, seq)] * (5 if packed else 1) if t else [])
            assert get(HUD + 32, "H") == (max(t - 2, 0),)
    print("T180 Vita: 9000 rolls, promotion, spending, forced loss, E505, 3010:5, HUD 4:27-30 passed")


def media(path):
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == EFFECT
    bundle = jkr(member(raw, 18))
    assert struct.unpack_from("<HH", member(bundle, 0), 4 + 6 * 4) == (1, 3010)
    bank = member(bundle, 7)
    assert sha256(bank).hexdigest().startswith("680b5da2ce580f87")
    offset, tables = 28, []
    for n, size in zip(struct.unpack_from("<6H", bank, 2), (112, 24, 16, 16, 56, 140)):
        tables.append([bank[offset+i*size:offset+(i+1)*size] for i in range(n)])
        offset += n * size
    emitters, _, colors, _, defs, _ = tables
    hits = [e for e in emitters if short(e, 80) == 5]
    assert [short(e, 78) for e in hits] == [0, 0, 6, 12, 14, 20]
    layers = [d for e in hits for d in defs if short(d, 4) == short(e, 76)]
    assert [(short(d, 8), short(d, 12)) for d in layers] == [(243, 60)] * 2 + [(37, 30), (84, 16)] * 4
    assert [(word(c, 0), tuple(c[8:12])) for c in colors if c[6] == 14] == [
        (0, (64, 128, 255, 64)), (16, (0, 32, 255, 0))]
    print("T180 PC effect.bin 3010:5 source delays, meshes, lifetimes and flash colors passed")


def hud_source(path):
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == "da8b99d9439ed3248b37d7f5a0daba36d68398348babafeada3279454af84012"
    assert struct.unpack_from(">2I", member(raw, 4), 16) == (256, 512)
    layout = member(raw, 20)
    sprites = layout[word(layout, 16):]
    motion = layout[word(layout, 24):]
    for sprite, rect in ((61, (67, 58, 21, 26)), (62, (89, 58, 27, 26)), (63, (42, 26, 17, 25))):
        quad = short(sprites, word(sprites, 8) + 2 * sprite) + 4
        assert struct.unpack_from("<HHI4H", sprites, quad) == (0x400, 0, 0xff20ff40, *rect)
    for seq, sprite in ((27, 61), (28, 62), (29, 63), (30, 63)):
        root = word(motion, 16) + 20 * short(motion, word(motion, 8) + 2 * seq)
        last = 84 if seq == 30 else 32
        assert short(motion, root + 12) == last and short(motion, root + 44) == sprite
        start = word(motion, 12) + 36 * short(motion, root + 48)
        pts = [(word(motion, start + 36 * j), motion[start + 36 * j + 7])
               for j in range(short(motion, root + 50))]
        assert pts[:2] == [(0, 0), (4, 255)]
        assert pts[1 if seq != 30 else 2:] == list(zip(
            range(last - 28, last + 1, 4), [255, 32, 255, 32, 255, 32, 255, 0]))
    print("T180 PC mhf.bin sprites 61-63, tint, rectangles and sequence keys passed")


if __name__ == "__main__":
    verify(Path(sys.argv[1]), Path(sys.argv[2]))
    effect = Path(sys.argv[3]) if len(sys.argv) > 3 else Path(sys.argv[2]).with_name("effect.bin")
    media(effect)
    hud_source(effect.with_name("mhf.bin"))
