"""Run T182 Thumb code on the user-provided ELF and PC tables."""
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_lion_frontier import load_dat
from verify_reflect_impact import Vita, OWNER, TARGET, HIT, ENV, FX, arm


def verify(elf, dat):
    p = load_dat(dat)

    def pointer(offset):
        return struct.unpack_from("<I", p, offset)[0]

    params = pointer(pointer(0xB88) + 4)
    weapons = pointer(0x65C)
    conditions = pointer(0xAB0)
    assert struct.unpack_from("<17h", p, pointer(0xEC) + 34 * 59) == (
        182, -25, 459, -15, 459, -10, 459, 10, 458, 20, 458, 30, 458, 30, 458, 30, 458)
    assert struct.unpack_from("<5H", p, pointer(0xAA8) + 50 * 10) == (24, 1, 182, 1, 0)
    assert struct.unpack_from("<3H", p, conditions + 44 * 6) == (50, 26, 1)
    assert struct.unpack_from("<4H", p, params) == (100, 200, 3, 30)
    rows = [struct.unpack_from("<7I", p, pointer(0x594) + 28 * i) for i in range(382)]
    assert [(i, e) for i, (e, k, c, *_) in enumerate(rows)
            if k == 1 and c in (458, 459)] == [(188, 472), (198, 473)]
    assert not any(e in (458, 459) and k == 1 for e, k, *_ in rows)

    v = Vita(elf.read_bytes())
    put, get, run, stub = v.put, v.get, v.run, v.replace
    third = 0x120000

    def reg(k, value):
        v.vm.reg_write(arm.UC_ARM_REG_R0 + k, value)

    for i, a in enumerate((OWNER, TARGET, third)):
        put(a, "B", 1)
        put(a + 12, "H", i)
        put(a + 2040, "H", 7)

    # Provide the data pointers and the player's selected enhancement.
    put(0x82bb48c0, 'I', ENV)
    put(ENV + 2948, 'I', FX)
    put(FX + 4, 'I', FX + 128)
    v.vm.mem_write(FX + 128, p[params:params + 8])
    put(ENV + 1628, 'I', FX + 512)
    v.vm.mem_write(FX + 512, p[weapons:weapons + 228 * 14])
    put(ENV + 2436, 'I', FX + 200)
    put(FX + 224, 'H', 47)
    put(ENV + 2732, 'I', FX + 4000)
    v.vm.mem_write(FX + 4000, p[conditions:conditions + 47 * 6])
    put(0x82d9700c, 'I', 0x115000)
    put(0x115000 + 7856 + 100, 'H', 44)
    put(0x115000 + 7856 + 206, 'H', 1)
    put(0x119000 + 1848, 'H', 50)
    put(0x119000 + 1896, 'H', 1)
    stub(0x81818552, lambda *_: 0x119000)
    stub(0x8181797e)
    flags = set()
    stub(0x8182e6d2, lambda a, f, k, _: flags.add((a, f)) if k else flags.discard((a, f)))
    stub(0x8182b5c6, lambda a, f, *_: int((a, f) in flags))
    stub(0x8114690c, lambda a, e, *_: int(e in skills))
    stub(0x81818bf8)
    stub(0x816adc58)

    red, blue = 0x80800000, 0x80400000
    for boost in (0, 1):
        put(0x119000 + 1862, "h", boost)
        for e, flag, off, addr in [(458, red, 3606, 0x8181DBA0), (459, blue, 3604, 0x8181DAE2)]:
            skills = {e}
            flags.clear()
            assert run(0x8122A608, OWNER, 26) == boost
            put(TARGET + off, "H", 0)
            assert run(addr, OWNER, TARGET, HIT) == 1 and get(TARGET + off, "H") == (3600,)
            put(TARGET + off, "H", 71)
            assert run(addr, OWNER, TARGET, HIT) == 0 and get(TARGET + off, "H") == (71,)
            assert ((TARGET, flag) in flags) == bool(boost)
            if boost:
                for dist in (3000., 2999.):
                    put(third + 172, "f", dist)
                    put(third + off, "H", 0)
                    run(0x8114A7F4, OWNER, TARGET, third, 2 if e == 458 else 1)
                    assert get(third + off, "H")[0] == (3600 if dist < 3000 else 0)

    skills = {458}
    flags = {(OWNER, blue)}
    put(HIT + 172, "I", OWNER)
    for w in range(14):
        put(OWNER + 3, "B", w)
        chance, value = struct.unpack_from("<HH", p, weapons + 228 * w + 192)
        for r in range(100):
            put(OWNER + 1096, "H", r)
            run(0x816F2298, HIT)
            bits = v.vm.reg_read(arm.UC_ARM_REG_S0)
            assert struct.unpack("<f", struct.pack("<I", bits))[0] == (value if r < chance else 0)

    # Exercise the actual bit test and damage write with both red flags.
    skills = {459}
    cues = []
    stub(0x818FE0BE, lambda *_: r)
    stub(0x81F8BF88)
    stub(0x8168CA9C)
    stub(0x818DCFA2, lambda a, cue, *_: cues.append((a, cue)))
    for flag in (red, 0x800000):
        flags = {(OWNER, flag)}
        for r in range(8):
            cues.clear()
            reg(8, OWNER)
            reg(5, 23)
            put(OWNER + 2132, "h", 23)
            run(0x81743A94, end=0x817437EA)
            assert get(OWNER + 2132, "h")[0] == (0 if r == 0 else 23)
            assert cues == ([(OWNER, 114)] if r == 0 else [])

    flags = {(OWNER, blue)}
    stub(0x8183F006)
    stub(0x818543D8)
    stub(0x816BBAAA, lambda *_: 1)
    reg(8, OWNER)
    reg(4, 0)
    reg(9, 0)
    put(OWNER + 2100, "h", 80)
    put(OWNER + 3522, "h", 0)
    for tick in range(92):
        run(0x8181FAD0, end=0x8181F442)
        assert get(OWNER + 2100, "h")[0] == (81 if tick < 91 else 82)

    draws = []
    stub(0x81E703E0, lambda a, b, g, j: draws.append((tick, g, b, j)))
    for skills, flags, expected in [
        ({458}, set(), [(0, 8)]),
        ({459}, set(), [(30, 6)]),
        (set(), {(OWNER, blue), (OWNER, red)}, [(0, 9), (0, 8), (30, 7), (30, 6)]),
    ]:
        draws.clear()
        for tick in range(60):
            reg(8, OWNER)
            put(0x83A8F6E4, "H", tick)
            run(0x8181E900, end=0x8181E9FA)
        assert draws == [(i, g, 3010, 10) for i, g in expected]
    print("PC T182/L050/Q026, Vita grants, relay, 14 KO rows, both 1/8 rolls, HP, FX and cue 114 passed")


if __name__ == "__main__":
    verify(Path(sys.argv[1]), Path(sys.argv[2]))
