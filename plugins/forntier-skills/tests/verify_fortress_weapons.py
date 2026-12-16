"""Exercise packaged controller callbacks with the actual WFL1 and FGB1 providers."""
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).parent))
from verify_fortress import replay, setup, select, write, zetsurin, arm


def verify_controllers(sdk, reverse):
    pair = replay.ROOT.parent / "paired-weapons"
    g = replay.start(sdk, paired=pair / "paired_weapons.nro", reverse=reverse)
    a = setup(g)
    setter = dict(replay.symbols(pair / "target/armv7a-none-eabi/release/libpaired_weapons.so",
                                 0x9400000))["flavor_set"]

    def load(name, base, suffix):
        slug = name.replace("-", "_")
        path = pair / "dist/Adam-1-边境武器配套/romfs/nativeNX/plugins" / (slug + ".nro")
        exports = g.load(path, base)
        g.run(exports["forge_onLoad"], replay.MANAGER)
        elf = pair.parent / name / ("target/armv7a-none-eabi/release/lib" + slug + ".so")
        symbols = dict(replay.symbols(elf, base))
        def lookup(tag):
            return next(pc for key, pc in symbols.items() if key.endswith(tag))
        if isinstance(suffix, tuple):
            return tuple(map(lookup, suffix))
        return lookup(suffix)

    axe = load("switch-axe-extreme", 0x9800000, "16absorption_sigil")
    fire, shield = load("gunlance-extreme", 0x9A00000, ("19set_wyvern_cooldown", "12strong_guard"))
    sword = load("long-sword-extreme", 0x9B00000, "13boosted_guard")

    for boost in (False, True, False):
        select(g, "要塞", "要塞+2" if boost else "要塞+1")
        write(g, g.eq + 1236, "B", 8)
        write(g, a + 9478, "H2xH", 16, 0x8000 + 89)
        for sigil in (False, True):
            assert g.run(setter, 31, int(sigil))
            ptr = g.run(axe, a)
            angle = g.half(ptr) if ptr else 0
            assert angle == [0, 18204, 20025][boost + sigil], (boost, sigil, angle)
        write(g, g.eq + 1236, "B", 7)
        write(g, a + 9478, "H2xH", 16, 0x8000 + 78)
        ptr = g.run(sword, a)
        assert (g.half(ptr) if ptr else 0) == 18204 * boost
        g.put(a + 9488, 0)
        assert not g.run(sword, a)
        g.put(a + 9488, 16)
        write(g, g.eq + 1236, "B", 9)
        write(g, a + 9478, "H2xH", 16, 0x8000 + 109)
        write(g, a + 5, "B", 1)
        write(g, a + 1268, "f", 0.)
        for frame, expected in ((19., 0), (20., 21845 if boost else 20025), (40., 32768)):
            write(g, a + 1276, "f", frame)
            ptr = g.run(shield, a)
            assert (g.half(ptr) if ptr else 0) == expected, (boost, frame, expected)
        write(g, a + 5088, "f", 150.)
        assert not g.run(shield, a)
        write(g, a + 5088, "f", 900.)
        for expert in (False, True):
            for weak in (False, True):
                zetsurin.skill(g, 175, expert)
                zetsurin.skill(g, 176, weak)
                bits = struct.unpack("<I", struct.pack("<f", 2400.))[0]
                g.cpu.reg_write(arm.UC_ARM_REG_S0, bits)
                g.run(fire, a, bits)
                timer = struct.unpack("<f", g.cpu.mem_read(a + 13096, 4))[0]
                assert timer == (1920 if boost or weak else 2400) >> expert, (timer, boost, weak, expert)
    print("WFL1 and FGB1: axe sigil 97, LS window, GL cooldown, reverse =", reverse)


if __name__ == "__main__":
    for reverse in (False, True):
        verify_controllers(Path(sys.argv[1]), reverse)
