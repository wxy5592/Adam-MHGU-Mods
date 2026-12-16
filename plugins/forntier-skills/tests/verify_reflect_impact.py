"""Replay the Vita E518 hit effect selector, update and draw calls without a GPU."""
from hashlib import sha256
import math
from pathlib import Path
import struct
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, arm_const as arm

ELF = "a9983efc46ef75bdc0d66e57913da7374d32224f5112ef64580849e4e0cd3be9"
OWNER, HIT, TARGET, POINT, ENV = 0x101000, 0x103000, 0x104000, 0x106000, 0x107000
STOP = 0x10F000
FX, BANK, RENDER, MODELS = 0x110000, 0x112000, 0x113000, 0x115000

POSITION = (20., 80., 15.)
SPECIAL = [(2, 7), (2, 6)]
COMMON = [
    [(16, 0), (16, 2)],
    [(2, 0), (16, 6)],
    [(16, 0), (16, 2)],
    [(16, 0), (16, 5), (2, 4)],
]


class Vita:
    def __init__(self, elf):
        assert sha256(elf).hexdigest() == ELF
        vm = self.vm = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        vm.mem_map(0x100000, 0x30000)
        vm.mem_map(0x81000000, 0x4000000)
        start, = struct.unpack_from("<I", elf, 28)
        stride, count = struct.unpack_from("<HH", elf, 42)
        for i in range(count):
            kind, offset, base, _, size, *_ = struct.unpack_from("<8I", elf, start + i * stride)
            if kind == 1:
                vm.mem_write(base, elf[offset:offset + size])
        vm.reg_write(arm.UC_ARM_REG_C1_C0_2, 0xF00000)
        vm.reg_write(arm.UC_ARM_REG_FPEXC, 0x40000000)

    def put(self, addr, fmt, *data):
        self.vm.mem_write(addr, struct.pack("<" + fmt, *data))

    def get(self, addr, fmt="I"):
        return struct.unpack("<" + fmt, self.vm.mem_read(addr, struct.calcsize("<" + fmt)))

    def replace(self, addr, action=lambda *_: 0):
        def call(cpu, *_):
            args = [cpu.reg_read(arm.UC_ARM_REG_R0 + i) for i in range(4)]
            cpu.reg_write(arm.UC_ARM_REG_R0, action(*args) or 0)
            cpu.reg_write(arm.UC_ARM_REG_PC, cpu.reg_read(arm.UC_ARM_REG_LR))
        self.vm.hook_add(UC_HOOK_CODE, call, begin=addr, end=addr)

    def run(self, entry, *args, end=STOP):
        vm = self.vm
        vm.reg_write(arm.UC_ARM_REG_SP, STOP - 16)
        vm.reg_write(arm.UC_ARM_REG_LR, STOP | 1)
        for i, arg in enumerate(args):
            vm.reg_write(arm.UC_ARM_REG_R0 + i, arg)
        vm.emu_start(entry | 1, end, count=100000)
        assert vm.reg_read(arm.UC_ARM_REG_PC) == end, hex(entry)
        return vm.reg_read(arm.UC_ARM_REG_R0)

def launch(elf):
    """Start after the confirmed guard, as in verify_frontier.py."""
    v = Vita(elf)
    put, get, run, replace = v.put, v.get, v.run, v.replace
    put(0x82C3B320, "2I", ENV, ENV + 0x3000)
    put(ENV + 20, "H", 7)
    for actor in (OWNER, TARGET):
        put(actor, "B", 1)
        put(actor + 2040, "H", 7)
    put(OWNER + 3, "B", 3)
    put(TARGET + 3, "B", 5)
    put(TARGET + 16, "B", 1)
    put(TARGET + 3194, "B", 1)

    # Seed the real free lists. 81DBAD70 must clear a stale effect override.
    put(0x83176C20, "2I", 1, HIT + 0x400)
    put(HIT + 0x400, "I", HIT)
    put(HIT + 400, "IB", 0xFFFF0000, 7)
    put(0x82C8585C, "II", 16, FX + 0xE00)
    put(FX + 0xE00, "16I", *(FX + 256 * i for i in range(16)))
    for pc in (0x820EA610, 0x820EA624, 0x81EE3542):
        replace(pc)  # locks and auxiliary storage
    replace(0x81EE3532, lambda *_: HIT + 0x500)
    replace(0x823D2010, lambda dst, src, n, _: v.vm.mem_write(dst, bytes(v.vm.mem_read(src, n))) or dst)
    replace(0x8168CA9C, lambda _, node, dst, unused: put(dst, "3f", 10., 80., 20.))
    replace(0x8114690C, lambda owner, skill, *_: int(skill == 518))
    replace(0x8134EC6C)
    launch_fx = []
    replace(0x81F49976, lambda bank, selector, pos, _: launch_fx.append((bank, selector, get(pos, "3f"))))
    replace(0x818DCBC2)  # audio
    run(0x817CF8E6, OWNER)
    assert launch_fx == [(3010, 32, (10., 80., 20.))]
    assert get(HIT + 4, "HH") == (9, 104) and get(HIT + 56, "3f") == (10., 80., 280.)
    assert get(HIT + 40) == (0x81DDC827,)
    run(0x81DDC826, HIT)
    assert get(0x827152E0)[0] + 40 * 105 == 0x82714F20
    assert get(0x82714F20 + 28, "B") == get(HIT + 132, "B") == (0x2C,)
    assert get(HIT + 108, "H10xH") == (68, 53)
    assert get(HIT + 172) == (OWNER,) and get(HIT + 242, "HB") == (7, 0)
    assert get(HIT + 400, "IB") == (0, 0)
    return v


def impact(v, accepted=True):
    # Resume 816FE058 at the result of 816F9DFA. Supply the hit point and
    # the accepted/rejected result. Retain both 816F1198 and 816EFCC4.
    sp = STOP - 16
    v.put(sp + 0xF0, "I", OWNER)
    v.put(sp + 12, "3f", *POSITION)
    for reg, addr in ((arm.UC_ARM_REG_R8, HIT), (arm.UC_ARM_REG_R7, TARGET), (arm.UC_ARM_REG_R9, POINT)):
        v.vm.reg_write(reg, addr)
    v.run(0x816FEBCE, int(accepted), end=0x816FEBF4)
    count = 16 - v.get(0x82C8585C)[0]
    return [v.get(FX + i * 256 + 2, "BB") for i in range(count)]


def verify_selection(elf):
    v = launch(elf)
    assert impact(v, False) == []
    v.put(HIT + 242, "H", 8)
    assert impact(v) == []
    for ordinary in (False, True):
        for kind, extra in enumerate(COMMON):
            v = launch(elf)
            if ordinary:
                v.put(HIT + 132, "B", 1)
            v.put(HIT + 244, "B", kind)
            expected = ([] if ordinary else SPECIAL) + extra
            assert impact(v) == expected, (ordinary, kind)
    print("Vita 104: raw row 105 adds 2:7 and 2:6 once to each shared hit group, with no draw on miss")


def check_matrix(actual, expected):
    assert len(actual) == len(expected) == 16
    assert all(abs(x - y) < 0.0001 for x, y in zip(actual, expected)), (actual, expected)


def verify_draw(elf, alternate, seed, angle, variant):
    v = launch(elf)
    assert impact(v) == SPECIAL + COMMON[0]
    put, get, run, replace = v.put, v.get, v.run, v.replace
    # 816DBE76 selects members 0/1 or 10/11 of effect.bin. Test the alternate
    # model lookup only at draw time. The scene flag does not establish a PC
    # quality setting or whether combat is reachable in this second scene.
    put(ENV + 9215, "B", alternate)
    run(0x816DBEE8, end=0x816DBF1C)
    assert get(0x82BB383E, "HH") == ((10, 11) if alternate else (0, 1))
    put(0x83AB6098, "I", BANK)
    put(BANK, "B", 1)
    put(BANK + 48, "I", MODELS)
    assert run(0x81F826DC, 76) == (8 if alternate else 76)
    # Rebuild the facing basis as in 8190EC10. Use a translated camera to
    # expose any accidental camera translation in the effect origin.
    c, s = (0., 1.) if variant else (1., 0.)
    put(RENDER + 0x800, "16f", c, 0, s, 0, 0, 1, 0, 0, -s, 0, c, 0, -30, -60, 100, 1)
    run(0x8100C0E2, 0x83AC11E0, RENDER + 0x800)

    # Substitute scene queues and record the actual Vita model, transform,
    # tint and blend requests. Models/textures are not rasterized in Unicorn.
    queue, states, blends, drawn = [], {}, [], []
    numbers = iter((seed, angle, variant))
    replace(0x818FE0BE, lambda *_: next(numbers))
    replace(0x81919CAE, lambda *_: 1)
    replace(0x81919C76, lambda *_: RENDER)
    replace(0x81919E3C, lambda scene, obj, layer, _: queue.append((obj, layer)))
    replace(0x818FE2EA, lambda src, dst, *_: blends.append((src, dst)))
    replace(0x81904F00, lambda _, ptr, *args: drawn.append(ptr))
    for pc in (0x8172CB68, 0x810076DE, 0x8172CBEA, 0x818FE3BC):
        replace(pc)

    def state(key, value, *_):
        states[key] = get(value, "16f") if key in (25, 26) else value

    replace(0x8100A2D8, state)
    for fx, subtype, frames, layer in ((FX, 7, 12, 0x100), (FX + 256, 6, 4, 0x200)):
        update, = get(fx + 36)
        assert update == 0x81F86289 and get(fx + 40, "3f") == POSITION
        assert get(fx + 56) == (TARGET,)
        run(update, fx)
        assert get(fx + 4, "B") == (1,) and not queue
        callback, = get(RENDER + 20)
        assert callback == 0x81F867C1
        for frame in range(1, frames + 1):
            states.clear()
            blends.clear()
            drawn.clear()
            run(update, fx)
            assert queue == [(RENDER, layer)]
            queue.clear()
            age, = get(fx + 8, "H")
            assert age == frame * 2
            run(callback, RENDER)
            assert states[103] == 0xFFFFFFFF
            x, y, z = POSITION
            if subtype == 7:
                assert drawn == [MODELS + 140 * (8 if alternate else 76)]
                assert states[96] == 128 and not blends
                u, w = 0., age / 192.
                scale = 0.8 + (seed & 1023) * 0.0004
                a = angle * math.tau / 65536
                xx, zz = scale * math.cos(a), scale * math.sin(a)
                basis = (xx, 0, -zz, 0, 0, scale, 0, 0, zz, 0, xx, 0)
            else:
                assert drawn == [MODELS + 140 * (32 + variant)]
                assert states[96] == 0 and blends == [(4, 1)]
                u, w = 0.25, 0.
                scale = (0.5, 1., 0.6, 0.2)[frame - 1]
                basis = (c * scale, 0, -s * scale, 0, 0, scale, 0, 0, s, 0, c, 0)
                x, z = x + s * 50, z + c * 50
            check_matrix(states[25], (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, u, w, 0, 1))
            check_matrix(states[26], (*basis, x, y, z, 1))
        run(update, fx)
        assert get(fx + 4, "B") == (2,) and not queue


def main(path):
    elf = path.read_bytes()
    verify_selection(elf)
    for alternate in (0, 1):
        for seed, angle, variant in ((0, 0, 0), (512, 16384, 1), (2047, 49152, 2)):
            verify_draw(elf, alternate, seed, angle, variant)
    print("Vita 2:7 and 2:6: 12/4 draws, UVs, world/camera bases, offsets, tint and model remapping passed")


if __name__ == "__main__":
    repo = Path(__file__).resolve().parents[3]
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else repo / "mhfz/eboot.bin.elf")
