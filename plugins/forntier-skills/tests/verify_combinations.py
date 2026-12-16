"""Compare decoded PC combination rows with the Vita direct-child enumerator."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frontier_resistance import setup


def main(elf, dat):
    vm, data, put, run, _ = setup(elf, dat)
    table, = struct.unpack_from("<I", data, 0x594)
    counts, = struct.unpack_from("<I", data, 0x988)
    size, = struct.unpack_from("<H", data, counts + 2)
    assert (table, counts, size) == (0xC7A760, 0xC79980, 382)
    groups = defaultdict(list)
    children = defaultdict(list)
    kinds = Counter()
    for i in range(size):
        parent, kind, child, *rest = struct.unpack_from("<7I", data, table + 28 * i)
        groups[parent].append(i)
        kinds[kind] += 1
        if kind == 1:
            assert not any(rest)
            children[parent].append(child)
    assert kinds == {1: 284, 5: 89, 6: 9}

    # Supply the per-E first-row and count arrays, including mixed row types.
    # The real Thumb routine selects type 1 and writes the resulting E IDs.
    scratch, output = 0x101000, 0x105000
    for parent, expected in children.items():
        rows = groups[parent]
        assert rows[-1] - rows[0] + 1 == len(rows)
        put(scratch + parent * 4, rows[0])
        put(scratch + parent * 4 + 2140, len(rows))
        n = run(0x8102B1AE, scratch, parent, output, 16)
        assert n == len(expected)
        actual = struct.unpack(f"<{n}H", vm.mem_read(output, n * 2))
        assert actual == tuple(expected), (parent, actual, expected)

    parents = Counter(child for ids in children.values() for child in set(ids))
    assert (len(children), len(parents), max(map(len, children.values()))) == (106, 114, 12)
    assert sum(count > 1 for count in parents.values()) == 48
    assert children.keys().isdisjoint(parents)
    print("PC/Vita: 382 rows, 106 parents, 114 children, 48 shared, no nested type-1 edges")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("elf", type=Path)
    parser.add_argument("dat", type=Path)
    args = parser.parse_args()
    main(args.elf, args.dat)
