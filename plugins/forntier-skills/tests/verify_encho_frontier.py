"""PC T189 tables plus the actual Vita Thumb grants and damage branches."""
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_lion_frontier import load_dat
from verify_reflect_impact import Vita, OWNER, TARGET, HIT, ENV, STOP, arm

CHILDREN = {
    472: (179, 458, 72, 298, 136, 193, 241, 270, 255, 105),
    473: (180, 458, 72, 299, 296, 194, 242, 271, 256, 106),
}


def verify(elf, dat):
    data = load_dat(dat)
    v = Vita(elf.read_bytes())
    put, get, run, stub = v.put, v.get, v.run, v.replace
    world, service, save, frame = 0x120000, 0x115000, 0x119000, 0x125000

    def table(offset):
        return struct.unpack_from("<I", data, offset)[0]

    assert struct.unpack_from("<17h", data, table(0xEC) + 34*67) == (
        189, -25, 0, -15, 0, -10, 0, 10, 472, 15, 473, 20, 473, 30, 473, 30, 473)
    put(0x82C3B320, "I", world)
    put(0x82BB48C0, "I", ENV)
    put(0x82D9700C, "I", service)
    for off, addr, size in ((0x594, 0x110000, 382*28), (0xEC, 0x113000, 225*34),
                            (0xAB0, 0x117000, 47*6), (2436, 0x117800, 48)):
        put(ENV + off, "I", addr)
        v.vm.mem_write(addr, data[table(off):table(off)+size])
    put(ENV + 2732, "I", 0x117000)
    put(0x117800 + 24, "H", 47)
    # Build the normal game service's T and E indexes from the PC records.
    for i in range(225):
        system, *row = struct.unpack_from("<17h", data, table(0xEC) + 34*i)
        if 0 <= system < 225:
            put(0x82D97028 + 2*system, "H", i)
        for effect in row[1::2]:
            if 0 < effect <= 534:
                put(service + 900 + 4*effect, "I", i)
                put(0x82D971EC + 4*effect, "H", system)
    for effect, first in ((472, 187), (473, 197)):
        put(service + 3040 + 4*effect, "I", first)
        put(service + 3040 + 2140 + 4*effect, "I", 10)
        for j, child in enumerate(CHILDREN[effect]):
            row = struct.unpack_from("<7I", data, table(0x594) + 28*(first+j))
            assert row == (effect, 1, child, 0, 0, 0, 0)
            put(service + 3040 + 4280 + child, "B", 1)
        assert run(0x8102B1AE, service+3040, effect, frame, 12) == 10
        assert get(frame, "10H") == CHILDREN[effect]
    put(service + 7856 + 100, "H", 44)
    put(service + 7856 + 206, "H", 1)
    put(save + 1848, "H", 50)
    put(save + 1896, "H", 1)
    put(OWNER, "B", 1)
    put(TARGET, "B", 1)
    stub(0x81818552, lambda *_: save)
    # 816FB4C8 selects 8102B6D2 for the blast flag. Supply the species
    # row and its output buffer. Use the actual PC parameter 158.
    put(ENV+1836, "I", 0x122000)
    put(ENV+16, "I", 0x126000)
    put(0x126000+658, "H", 170)
    v.vm.mem_write(0x122000, data[table(1836):table(1836)+170*32])
    stub(0x8169E5BC, lambda *_: 0x128000)
    stub(0x81847122)
    stub(0x81849A84, lambda *_: 1)
    stub(0x8194BF24, lambda *_: 0x129000)
    stub(0x8168CA2C)
    put(TARGET+2195, "B", 0x20)
    put(0x128000+56, "H", 124)
    # External quest gates, additional sources, player class and HP application.
    for addr in (0x8181797E, 0x81818BF8, 0x8182B166, 0x8182B4AA, 0x81F0782C,
                 0x8181786A, 0x81838830, 0x81902A2C, 0x8182E22C, 0x8127A074,
                 0x8127A0EE, 0x81868698, 0x8122A71E, 0x8129062A, 0x8179CD8C,
                 0x8114652A, 0x817C65F8, 0x8182B5C6, 0x81709028, 0x8182C996,
                 0x8192D06A, 0x81845638, 0x81840A0A):
        stub(addr)
    flags, hits = set(), []
    stub(0x8182E6D2, lambda a, f, k, _: flags.add(f) if k else flags.discard(f))
    stub(0x8183F288, lambda a, n, *_: hits.append((tick, n)))
    assert [run(0x81145D94, 189, n) for n in (9, 10, 14, 15, 20, 30)] == [0, 472, 472, 473, 473, 473]

    for gear in ((), (472,), (473,), (459,), (472, 459), (459, 473), (458, 473)):
        put(OWNER + 3020, "28H", *gear, *([0]*(28-len(gear))))
        red = any(e in gear for e in (458, 472, 473))
        blue = 459 in gear
        for boost in (0, 1):
            flags.clear()
            put(save + 1862, "H", boost)
            put(TARGET + 3604, "I", 0)
            assert run(0x8114690C, OWNER, 458) == red
            assert run(0x8114690C, OWNER, 459) == blue
            assert run(0x8122A608, OWNER, 26) == boost
            assert run(0x8181DBA0, OWNER, TARGET) == red
            assert run(0x8181DAE2, OWNER, TARGET, HIT) == blue
            assert get(TARGET + 3604, "2H") == (3600*blue, 3600*red)
            assert (0x80800000 in flags, 0x80400000 in flags) == (red and boost, blue and boost)
        if any(parent in gear for parent in CHILDREN):
            # The indirect red excludes another direct red, not blue.
            for color in (458, 459):
                put(STOP-16, "3I", len(gear), 0, 0)
                assert run(0x8179B874, OWNER, 182, color, OWNER+3020) == (color == 459)
    for area, slot in ((59, 2), (60, 1), (62, 1), (63, 1), (371, 4)):
        put(OWNER + 2040, "H", area)
        put(OWNER + 2008, "B", slot)
        assert run(0x8170926A, OWNER) == 2
    for rank, effect in enumerate((0, 472, 473)):
        put(OWNER + 3020, "28H", effect, *([0]*27))
        for child in set(CHILDREN[472] + CHILDREN[473]):
            assert run(0x8114690C, OWNER, child) == (child in CHILDREN.get(effect, ()))
        # 81DC28F8 passes the E072 query result into the bomb constructor.
        put(HIT+10, "B", run(0x8114690C, OWNER, 72))
        for item in (2, 20, 22, 38, 39):
            put(HIT+6, "H", item)
            for raw in (101, 180):
                put(HIT+108, "H", raw)
                v.vm.reg_write(arm.UC_ARM_REG_R4, HIT)
                run(0x81DDC020, end=0x81DDC06E)
                expected = min(255, raw*3//2) if rank and item != 39 else raw
                assert get(HIT+108, "H") == (expected,)
        put(OWNER + 0xC10, "f", 0.)
        run(0x818337C2, OWNER, end=0x818337F2)
        assert get(OWNER + 0xC10, "f") == ((0., 20., 30.)[rank],)
        put(HIT+124, "II", 0x01000000, 8)
        put(HIT+172, "I", OWNER)
        for buildup in (99, 100):
            put(TARGET+3400, "2h", 100, buildup)
            put(0x129000+84, "H", 0)
            run(0x8102B6D2, TARGET, HIT, 3)
            assert get(0x129000+84, "h") == ((148 if rank else 124) if buildup == 100 else 0,)
        for kind, intervals in ((2, (8, 12, 24)), (5, (4, 6, 12)), (9, (4, 6, 8))):
            hits.clear()
            for tick in range(1, 49):
                put(world + 32, "H", tick)
                v.vm.reg_write(arm.UC_ARM_REG_R7, kind)
                v.vm.reg_write(arm.UC_ARM_REG_R9, OWNER)
                v.vm.reg_write(arm.UC_ARM_REG_R10, 1)
                run(0x817D21DA, end=0x817D1958)
            assert hits == [(i, 1) for i in range(1, 49) if i % intervals[rank] == 0]
        for crystal in (1887, 1892, 8058, 8063, 10712, 10714, 1888, 1889):
            assert run(0x81829E52, OWNER, crystal) == (rank != 0 and crystal not in (1888, 1889))
        for n in (0, 5, 30, 160, 200):
            put(HIT + 108, "H", n)
            put(HIT + 128, "I", n)
            put(HIT + 172, "I", OWNER)
            v.vm.reg_write(arm.UC_ARM_REG_R4, HIT)
            run(0x81DDC570, end=0x81DDC5DE)
            clamp = lambda x: max(1, min(x, 255)) if rank else n
            assert get(HIT + 108, "H") == (clamp(n*3//2),)
            assert get(HIT + 128) == (clamp(n*(15+rank)//10),)
        if rank:
            for start, end, scale in ((0x81E48764, 0x81E487B6, 11), (0x81E48FB6, 0x81E48834, 12)):
                v.vm.reg_write(arm.UC_ARM_REG_R6, OWNER)
                v.vm.reg_write(arm.UC_ARM_REG_R11, frame)
                put(frame + 40, "2Q", 100, 100)
                run(start, OWNER, 299, end=end)
                assert get(frame + 40, "2Q") == (100*(scale+rank), 1000)
    print("T189 Vita and PC tiers, 20 grants, Z024, dual gifts, resistance, terrain, crystals, shells, blast and crag passed")


if __name__ == "__main__":
    verify(Path(sys.argv[1]), Path(sys.argv[2]))
