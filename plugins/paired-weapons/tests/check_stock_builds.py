"""Check controller files against the exact build and instruction pairs of the Hook package."""
import argparse
from pathlib import Path
import re
import struct

SRC = Path(__file__).resolve().parents[1] / "src/stock"
STYLES = ("great", "dual", "long", "axe", "sns", "gunlance", "magnet", "tonfa")


def profiles():
    source = (SRC / "locate.rs").read_text(encoding="utf8")
    rows = re.findall(r"// (\w+)\s+layout: \[([^\]]+)\],\s+id: \[([^\]]+)\]", source)
    if len(rows) != len(STYLES):
        raise ValueError("Check IMAGES in locate.rs")
    for style, (name, layout, ident) in zip(STYLES, rows):
        code = (SRC / (style + ".rs")).read_text(encoding="utf8")
        sites = re.findall(r"Site::new\(\s*(0x\w+),\s*\[(0x\w+),\s*(0x\w+)\]", code)
        if not sites or len(sites) != code.count("Site::new("):
            raise ValueError(f"Check SITES in {style}.rs")
        yield (name, tuple(int(x, 16) for x in layout.split(",")),
               struct.pack("<5I", *(int(x, 16) for x in ident.split(","))),
               [(int(p, 16), struct.pack("<II", int(a, 16), int(b, 16))) for p, a, b in sites])


def check(folder):
    passed = 0
    for name, layout, ident, sites in profiles():
        file = folder / (name + ".nro")
        if not file.is_file():
            print(name, "missing")
            continue
        data = file.read_bytes()
        if len(data) < 96:
            print(name, "truncated header")
            continue
        h = struct.unpack_from("<24I", data)
        module, text, ro, rw, bss = layout
        valid = (data[16:20] == b"NRO0" and h[1] == module and
                 data[module:module+4] == b"MOD0" and h[6] == text + ro + rw <= len(data)
                 and h[8:15] == (0, text, text, ro, text + ro, rw, bss))
        known = data[64:96] == ident.ljust(32, b"\0")
        matches = sum(data[p:p+8] == pair for p, pair in sites)
        print(f"{name}: {data[64:84].hex()} id={known} layout={valid} sites={matches}/{len(sites)}")
        passed += known and valid and matches == len(sites)
    print(f"{passed}/{len(STYLES)} supported controller files")
    return passed == len(STYLES)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plugins", type=Path)
    raise SystemExit(int(not check(parser.parse_args().plugins)))
