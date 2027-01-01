"""Vita w05 drawn-item input and rank gates. No inventory is mutated.

Enter 817D3974 after its drawn/control/environment checks. Run the real T138
rank lookup, command wrappers, 817C45EC and 817C570C. Substitute the active E,
device command sampling, unrelated state services and item/action dispatch.
"""
import argparse
import os
from pathlib import Path
import sys

from unicorn import arm_const as arm

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "forntier-skills/tests"))
from verify_reflect_impact import ENV, OWNER, Vita


def replay(elf):
    v = Vita(elf.read_bytes())
    v.put(0x82C3B320, "I", ENV)
    v.put(0x82C3B324, "I", ENV + 0x4000)
    v.put(0x823D43DC, "I", 0x823D43E0)
    v.put(OWNER + 18, "B", 1)
    assert v.get(0x82C36EE4 + 5 * 2, "4H")[0] == 341
    v.replace(0x8114690C, lambda actor, e, *_: int(actor == OWNER and e == effect))
    v.replace(0x816BC05C)
    v.replace(0x8182B03C, lambda *_: int(local))
    v.replace(0x8175A05C, lambda *_: ENV + 0x200)
    v.replace(0x81818BF8, lambda *_: ENV + 0x600)
    for address in (0x818447D2, 0x8175B534, 0x820A6BB0, 0x816BE932, 0x820F900A,
                    0x8182B4AA, 0x81014498):
        v.replace(address)
    v.replace(0x811DFBCE, lambda *_: int(busy))
    v.replace(0x8172C206, lambda *_: int(stick > 0))
    v.replace(0x8172C1A8, lambda *_: stick)
    v.replace(0x8170A2EE, lambda *_: int(repeat))
    v.replace(0x8172B6A6, lambda key, mask, mode, age: int(mask == 7 and (key, mode, age) in keys))
    v.replace(0x817D3866, lambda *_: calls.append("ordinary"))
    v.replace(0x817C555E, lambda *_: calls.append("sheathe"))
    v.replace(0x817C4EE4, lambda actor, mode, *_: calls.append(("prepare", actor, mode)))
    v.replace(0x817C8432, lambda actor, mode, *_: calls.append(("item", actor, mode)))
    v.replace(0x8166F130, lambda mode, *_: calls.append(("scope", mode)))

    def drawn(weapon=5, action=0, group=0):
        calls.clear()
        v.put(OWNER + 3, "B", weapon)
        v.put(OWNER + 20, "BB", action, group)
        v.put(OWNER + 2089, "BB", 5, 1)
        v.put(OWNER + 2970, "B", 0x40)
        v.vm.reg_write(arm.UC_ARM_REG_R5, OWNER)
        v.run(0x817D3F54, end=0x817D3F86)
        ok = calls == (success if weapon == 5 else success[:2])
        assert v.get(OWNER + 2970, "B") == ((0x41 if ok else 0x40),)
        assert v.get(OWNER + 2089, "BB") == ((0, 0) if ok and weapon == 5 else (5, 1))
        return list(calls)

    calls = []
    success = [("prepare", OWNER, 2), ("item", OWNER, 0), ("scope", 0)]
    keys = {(30, 3, 0)}
    local, busy, repeat, stick = True, False, False, 0
    for effect, rank in [(0, 0), (344, 1), (343, 2), (342, 3), (341, 4)]:
        assert drawn() == (success if rank == 4 else ["ordinary"])
        assert v.run(0x8182C996, OWNER, 5) == rank
        assert v.run(0x81229912, OWNER) == int(rank == 4)
        for clip in (6, 7, 8, 9, 10, 399, 400, 599, 600, 1401):
            v.put(OWNER + 812, "H", clip)
            assert v.run(0x811DA896, OWNER) == int(rank == 4 and (7 <= clip <= 9 or 400 <= clip < 600))
    assert drawn(1) == ["ordinary"]
    assert drawn(4) == success[:2]
    assert drawn(5) == success
    for key in [(29, 1, 0), (30, 2, 0), (30, 3, 5)]:
        keys = {key}
        assert drawn() == []
    repeat = True
    assert drawn() == success
    repeat = False
    for key in [(29, 2, 0), (18, 2, 0)]:
        keys = {(30, 3, 0), key}
        assert drawn() == ["sheathe"]
    keys = {(30, 3, 0)}
    stick = 10
    assert drawn() == ["sheathe"]
    stick = 9
    assert drawn() == success
    stick = 0
    for offset in [2862, 2868, 2926, 3015]:
        v.put(OWNER + offset, "B", 1)
        assert drawn() == []
        v.put(OWNER + offset, "B", 0)
    for action in (200, 241):
        assert drawn(action=action) == []
        assert drawn(action=action, group=1) == success
    busy = True
    assert drawn() == []
    busy, local = False, False
    assert drawn() == []
    local = True
    v.put(OWNER + 18, "B", 0)
    assert v.run(0x817C570C, OWNER) == 0
    keys = {(29, 1, 0)}
    assert v.run(0x817C570C, OWNER) == 1
    print("Vita w05: E341, command 30/3, sheath priority, status gates and scope exit passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("elf", nargs="?", type=Path,
                        default=os.environ.get("MHFZ_ELF", ROOT.parents[1] / "mhfz/eboot.bin.elf"))
    replay(parser.parse_args().elf)
