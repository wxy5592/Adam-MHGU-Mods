"""Vita hammer length tables and GU w02 retail contact expansion."""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from azure_lance import arguments, near, pose, scene, shape_source
from verify_assets import Machine, MEM, arm

def ground_position(vita):
    # 81DBE87E routes SDT 11 through this branch. Place a translated attacker
    # at (7,20,-10) and confirm the world offset follows the hunter, not wrist.
    m = Machine(vita, True)
    fp, actor, hit = MEM + 0x10000, MEM + 0x20000, MEM + 0x30000
    for a, z in ((0, 1), (1, 0)):
        m.c.mem_write(actor + 96, struct.pack("<16f", z, 0, -a, 0, 0, 1, 0, 0, a, 0, z, 0, 0, 0, 0, 1))
        m.c.mem_write(hit + 56, struct.pack("<3f", 7, 20, -10))
        for reg, value in ((arm.UC_ARM_REG_SP, MEM + 0x3ff000), (arm.UC_ARM_REG_R11, fp),
                           (arm.UC_ARM_REG_R10, actor), (arm.UC_ARM_REG_R4, hit), (arm.UC_ARM_REG_R8, 0)):
            m.c.reg_write(reg, value)
        m.c.emu_start(0x81DBF139, 0x81DBF194, count=500)
        assert m.c.reg_read(arm.UC_ARM_REG_PC) == 0x81DBF194
        assert struct.unpack("<H", m.c.mem_read(hit + 150, 2)) == (4,)
        assert struct.unpack("<3f", m.c.mem_read(hit + 56, 12)) == (7 + 200*a, 20, -10 + 200*z)


def verify_hammer(args):
    ground_position(args.vita)
    source = shape_source(args)
    for code, start, end, slam in ((0, 90, 160, 0), (3, 90, 220, 190), (4, 240, 290, 260)):
        assert source(3, code) == (14, 1, 0, 0, 50, 0, 0, start, 0, 0, end)
        assert source(4, code) == (14 if code else 127, 0, 0, 0, 200, 0, 0, slam, 0, 0, 0)
        assert source(26, code)[:2] == (14 if code else 127, 1)
        assert source(37, code)[:2] == (0 if code else 127, 1)

    s = scene(args, 2)
    assert s.hts[8] == 16 and s.hdp[8] == 112
    # Native group -> radius, local Y, start Z, end Z.
    swung = {0: (50, 0, 90, 160), 2: (100, 0, 90, 160), 3: (60, 15, 100, 150),
             4: (50, 0, 90, 160), 11: (75, 0, 90, 120), 15: (70, 0, 60, 150)}
    for group, (radius, y, start, end) in swung.items():
        at, = struct.unpack_from("<I", s.hts, 20 + 8 * group)
        near(struct.unpack_from("<HHII9f", s.hts, at),
             (8, 8, 1, 0, radius, 0, y, start, 0, 0, y, end, 0))
        if group == 4:
            near(struct.unpack_from("<HHII9f", s.hts, at + 48),
                 (8, 8, 5, 0, radius, 0, 0, 0, 0, end, 0, 0, 0))

    # Compare every unmapped world row against its own unmodified retail expansion.
    control = {row: s.expand(row) for row in range(1, 112)}
    for level in ((0, 1, 2, 3, 0) if args.live else (0,)):
        s.tier(level)
        for rotated in (True, False):
            world = pose(s, rotated)
            for row in range(1, 112):
                group = s.hdp[16 + 56 * row + 32]
                hits = s.expand(row)
                if group in swung:
                    radius, y, start, end = swung[group]
                    if level:
                        start, end = (90, 220) if level == 1 else (240, 290)
                    near(hits[0], (2, radius, *world(0, y, start), *world(0, y, end)))
                    if group == 4:
                        near(hits[1], (1, radius, *world(0, 0, end)))
                elif group in (1, 5):
                    x, y, z = world(0, 0, 190 if level == 1 else 260) if level else (0, 0, 200)
                    if group == 1:
                        near(hits[0], (1, 200, x, y, z))
                    else:
                        near(hits[0], (2, 200, x, y, z, x, y + 30, z))
                else:
                    item = control[row][0]
                    near(hits[0], item[:5] if item[0] == 1 else item)
        start, end = ((90, 160), (90, 220), (240, 290))[min(2, level)]
        near(s.expand(2, 1.25)[0], (2, 62.5, 0, 0, start, 0, 0, end))
        s.foreign(2, (2, 50, 0, 0, 90, 0, 0, 160))
        s.probe(2, (0, 0, end + 53), 0, level != 0)
        s.probe(2, (0, 0, end + 51), 31 if level else 42, level != 0)
        if level >= 2:
            s.probe(2, (0, 0, start - 53), 0, True)
            s.probe(2, (0, 0, start - 51), 31, True)
    print("Azure hammer: 111 HDP rows, two volumes, world/wrist, scale, exclusions and HP passed",
          "07 active" if args.live else "retail")


if __name__ == "__main__":
    verify_hammer(arguments())
