"""Look up MHF-Z hunter skill IDs or verify the local IDA cross-references."""
import argparse
from collections import defaultdict
from pathlib import Path
import re

DOC = Path(__file__).resolve().parents[1] / "docs/mhfz-skills.md"
# Keep names and family hints editable in the document. Only the last column
# of E and Q rows is derived from decompiled.c. Do not renumber blank slots.
COUNTS = {"T": 225, "E": 535, "Z": 27, "L": 53, "Q": 29}
CALLS = {b"8114690C": "E", b"8122A608": "Q"}
MARKER = re.compile(rb"func-address: 0x([0-9a-fA-F]+)|sub_(8114690C|8122A608)\(")
ARG = re.compile(rb"[^,;\n]*, a2: (0x[0-9a-fA-F]+|[0-9]+)u?\)")
ROW = re.compile(r"^\| ([TEZLQ])(\d{3}) \| (?=0x)")


def collect(export):
    data = export.read_bytes()
    refs = defaultdict(set)
    owner = None
    for item in MARKER.finditer(data):
        if item[1]:
            owner = item[1].decode().upper()
            continue
        match = ARG.match(data, item.end())
        if match and owner:
            refs[CALLS[item[2]], int(match[1], 0)].add(owner)
    if refs["E", 518] != {"81745C1E", "817CF8E6"}:
        raise ValueError("Expected MHF-Z Vita IDA export with named a2 arguments")
    return refs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", nargs="?", help="text, E518, T157, Z020, L044, Q020 or 0x206")
    parser.add_argument("--check", type=Path, metavar="DECOMPILED_C")
    parser.add_argument("--write", action="store_true", help="refresh the caller column with --check")
    args = parser.parse_args()
    if args.write and not args.check:
        parser.error("--write needs --check")
    refs = collect(args.check) if args.check else None
    lines = DOC.read_text(encoding="utf8").splitlines()
    keys = set()
    changed = []
    found = 0
    query = (args.query or "").strip().upper().replace("慕无", "幕无")
    if re.fullmatch(r"0X[\dA-F]+|\d+", query):
        query = f"E{int(query, 16 if query.startswith('0X') else 10):03d}"
    for i, line in enumerate(lines):
        row = ROW.match(line)
        if not row:
            continue
        key = kind, index = row[1], int(row[2])
        if key in keys or index >= COUNTS[kind]:
            raise ValueError(f"Duplicate or invalid row {key}")
        keys.add(key)
        if refs is not None and kind in CALLS.values():
            addresses = " ".join(sorted(refs.get(key, ()))) or "—"
            new = line.rsplit(" | ", 1)[0] + " | " + addresses + " |"
            if line != new:
                changed.append(key)
                lines[i] = new
        if query and query in line.upper():
            print(lines[i])
            found += 1
    missing = {(k, n) for k, count in COUNTS.items() for n in range(count)} - keys
    if missing or (refs is not None and set(refs) - keys):
        raise ValueError(f"Check missing IDs: {missing or set(refs) - keys}")
    if changed:
        if not args.write:
            raise ValueError(f"Stale caller lists: {changed}")
        DOC.write_text("\n".join(lines) + "\n", encoding="utf8", newline="\n")
    if query and not found:
        raise SystemExit("No matching entry")
    if not query or refs is not None:
        print(f"Checked {len(keys)} slots" + (
            f", {sum(k == 'E' for k, _ in refs)} effects with literal callers, "
            f"{sum(map(len, refs.values()))} distinct ID/caller pairs" if refs is not None else ""
        ))


if __name__ == "__main__":
    main()
