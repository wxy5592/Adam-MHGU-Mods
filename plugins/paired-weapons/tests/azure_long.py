"""W07 Azure long sword, including the retail tip sweep and the diagonal sheath."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from azure_great import Combat, options, source


def long_sword(args):
    rows = source(args, 7, (0, 32, 33))
    for native in (True, False):
        c = Combat(7, native, args.live)
        power = c.issue(1) if native else c.issue(0, 56)
        assert power == (26 if native else 40)
        c.check([rows[0, i] for i in range(3)], extra=int(native))
        if args.live:
            c.settle(2, (0, 0, 100), 0)
            c.settle(2, (0, 0, 470), power * 75 // 100)
        else:
            c.settle(0, (0, 0, 260), power)
        if native:
            assert c.issue(79) == 15
            base = c.expand(0)
            assert base[0] == (2, 52, -41, 20, 43, -87, 60, 135)
            assert base[3][:2] == (1, 52)
            c.check([base[:3], rows[33, 1], rows[33, 2]], extra=1)
            for level in ((1, 2, 3) if args.live else (0,)):
                c.issue(1)
                # GU 16DE70 kind 5 caches the previous tip only after the first swing sample.
                c.g.put(c.a + 12724, 1)
                c.g.put(c.a + 12720, 0)
                tip = c.expand(level)[3]
                z = (260, 360, 390)[min(2, level)]
                r = 80 if level >= 2 else 52
                assert tip[:5] == (1, r, 0, 0, z), tip
                c.pose(1, True)
                c.g.put(c.a + 12720, 0)
                sweep = c.expand(level)[3]
                assert sweep == (2, r, z, 0, 0, 0, 0, z), sweep
                assert c.expand(level)[3] == sweep
                c.pose(1)
        else:
            for slot, frame, selector in ((83, 12, 32), (76, 14, 33)):
                assert c.issue(slot, frame) == 5
                c.check([rows[selector, i] for i in range(3)])
                joint = 1 if selector == 32 else 2
                c.pose(joint, True)
                def rotate(row):
                    kind, r, x, y, z, u, v, w = row
                    return kind, r, z, y, -x, w, v, -u
                c.check([[rotate(row) for row in rows[selector, i]] for i in range(3)])
                c.pose(joint)
        print("w07", "native" if native else "Extreme", "blade, diagonal HTS, intersections and damage passed")


if __name__ == "__main__":
    long_sword(options())
