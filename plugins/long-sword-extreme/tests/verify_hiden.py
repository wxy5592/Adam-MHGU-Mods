"""Vita w07 Spirit checks and signed costs for T132."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "great-sword-extreme/tests"))
from verify_assets import Machine, MEM


def verify(elf):
    m = Machine(elf, thumb=True)
    actor, table = MEM + 0x4000, MEM + 0x10000
    m.c.mem_write(actor + 3, b"\x07")
    m.put(0x82BB48C0, table)
    m.put(table + 1628, table + 4096)
    m.trap(0x8182C996, lambda owner, weapon, *_: level if weapon == 7 else 0)
    m.trap(0x8182B166, lambda *_: 0)
    m.trap(0x8182DCB8, lambda *_: 0)
    for level in range(5):
        for base in (15, 20, 25, 50, 75, 100):
            cost = base // 2 if level == 4 else base
            m.put(actor + 2578, cost - 1)
            assert not m.call(0x8184743A, actor, base)
            m.put(actor + 2578, cost)
            assert m.call(0x8184743A, actor, base)
            if base <= 25:
                m.put(actor + 2578, 60)
                m.call(0x818472DE, actor, -base)
                assert int.from_bytes(m.c.mem_read(actor + 2578, 2), "little") == 60 - cost
                m.call(0x818472DE, actor, base)
                assert int.from_bytes(m.c.mem_read(actor + 2578, 2), "little") == 60 - cost + base
    print("Vita w07: 8184743A gates, 818472DE debits and unchanged gains passed")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
