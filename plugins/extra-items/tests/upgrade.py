"""Replay an existing slot 0 IV01 file and system snapshot in memory only."""
import struct
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify import SAVE, setup, load, raw, stream, save, totals

def check(path):
    b = (path / 'item-vault-0.bin').read_bytes()
    magic, slot, size, count = struct.unpack_from('<4sIII', b)
    assert (magic, slot) == (b'IV01', 0)
    end = 16 + size * 4
    cells = b[16:end]
    baseline = b[end:end+9200]
    offset = end + 9200
    sections = {}
    for _ in range(count):
        tag, length = struct.unpack_from('<4sI', b, offset)
        offset += 8
        sections[tag] = b[offset:offset+length]
        offset += length
    assert offset == len(b)-4
    packed = int.from_bytes((path / 'system').read_bytes()[0x18cf14:0x18cf14+5463], 'little')
    native = b''.join(struct.pack('<HH', (packed >> (19*i)) & 4095, (packed >> (19*i+12)) & 127)
                      for i in range(2300))
    assert native == baseline, 'use system and IV01 from the same save'
    g = setup({SAVE: b})
    if b'NAME' in sections:
        hunter = g.alloc(41000)
        g.put(0x1885b58, hunter)
        g.cpu.mem_write(hunter+1424, sections[b'NAME'])
    load(g, native)
    assert raw(g) == cells[:9200].ljust(9200, b'\0'), g.logs
    assert g.files[SAVE] == b
    stream(g)
    save(g)
    assert g.files[SAVE][16:end] == cells
    assert g.files[SAVE.replace('.bin','.bak')] == b
    print('PASS existing IV01 slot 0, unchanged positions:', size, 'cells,',sum(totals(cells).values()),'items')

if __name__ == '__main__':
    check(Path(sys.argv[2]))
