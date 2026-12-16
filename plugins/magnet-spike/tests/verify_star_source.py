"""Vita w13 dodge eligibility, particle schedule and natural gauge restoration."""
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT.parent / "great-sword-extreme/tests"), str(ROOT.parents[1] / "tools")]
from verify_assets import Machine, MEM
from mhfz_dat import load_dat


def verify(elf, dat):
    m = Machine(elf, True)
    code = lambda group: {i for i in range(165) if m.call(0x81227520, group, i)}
    assert not code(0)
    assert code(1) == {11, 12, 38, 39, 51, 53, 58, 61, 62, 66, 67, 68, 71, 72,
                       106, 107, 108, 116, 117, 135, 136, 138, 146, 158}
    data = load_dat(dat)
    ptr = lambda at: struct.unpack_from("<I", data, at)[0]
    params = ptr(ptr(0xb90) + 20)
    raw = data[params:params + 166]
    assert struct.unpack_from("<5H", raw, 96) == (300, 103, 30, 110, 120)
    blob = (ROOT / "target/assets/magnet_spike.fmsa").read_bytes()
    base = blob.rindex(b"MSPR") + 4
    assert raw == blob[base:base + len(raw)]
    a, ext = 0x83A28E70, MEM + 0x4000
    m.c.mem_write(a, bytes([1, 0, 0, 13]))
    m.put(0x82BB48C0, MEM + 0x1000)
    m.put(MEM + 0x1000 + 2956, MEM + 0x2400)
    m.put(MEM + 0x2400 + 20, MEM + 0x3000)
    m.c.mem_write(MEM + 0x3000, raw)
    for addr in [0x8121D226, 0x8121D206]:
        m.trap(addr, lambda actor, *_: ext if actor == a else 0)
    m.trap(0x8182C996, lambda *_: 4)
    m.trap(0x8182B54E, lambda actor, *_: int(actor == a))
    m.trap(0x8121D3EA, lambda *_: 0)
    m.trap(0x8182B03C, lambda *_: local)
    m.trap(0x8181786A, lambda *_: start)
    m.trap(0x818179AE, lambda *_: 0)
    m.trap(0x8114690C, lambda actor, effect, *_: int(effect == 502 and clever))
    timer = lambda: struct.unpack("<h", m.c.mem_read(ext + 134, 2))[0]
    m.trap(0x81F49DA6, lambda _, bank, cue, joint: cues.append((timer(), bank, cue, joint)))
    for local, clever in ((1, False), (1, True), (0, False)):
        start, cues = 1, []
        m.call(0x812275F0, a)
        assert timer() == 900
        assert cues == ([(900, 4038, 40, 10)] + ([] if clever else [(900, 4038, 41, 10)]) if local else [])
        cues.clear()
        start = 0
        m.c.mem_write(ext + 122, struct.pack("<hh", 8000, 29) + bytes([255]) * 6)
        m.call(0x8122880E)
        assert struct.unpack("<h", m.c.mem_read(ext + 122, 2))[0] == 8300
        for _ in range(901):
            m.call(0x812275F0, a)
        step = 15 if local else 30
        assert cues == [(t, 4038, 42, 14) for t in range(900 - step, -1, -step)]
        assert timer() == 0
    print(f"Vita w13, PC {params:X}: 23/165 states, 900 ticks, E502, local 60 / peer 30 pulses and +300 passed")


if __name__ == "__main__":
    verify(Path(sys.argv[1]), Path(sys.argv[2]))
