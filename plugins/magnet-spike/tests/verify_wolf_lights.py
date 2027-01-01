"""ARM replay for the optional local split-wolf fixture, GU 1.4 and Adam.

Run from the repository with the original split/tests/eef.py fixture, the
game's merged ARC and a matching build.json (nro/elf SHA-256), then 4194 or
4176. No mods or save files are written. The engine draw call is not run.
"""
import math
import sys
from pathlib import Path

_, fixture, merged, manifest, weapon = sys.argv
fixture = Path(fixture).resolve()
sys.argv = [str(fixture), weapon]
# Reuse only the existing GU boot, motion bank, material tracks and mock heap.
# The original assertions about the old 1.9x rate start after this boundary.
setup = fixture.read_text("utf8").split("\ndrawn[0]=1\nboosts(0,0)", 1)
assert len(setup) == 2
source = setup[0]
for prefix, value in (
    ("BUILD =", "Path.cwd()"),
    ("info=json.loads(", "json.loads(Path(manifest).read_bytes())"),
    ("arc=DIR.", "Path(merged)"),
):
    line, = [line for line in source.splitlines() if line.startswith(prefix)]
    source = source.replace(line, line.split("=")[0] + "=" + value)
__file__ = str(fixture)
exec(compile(source, __file__, "exec"))

# Replace the minimal material command stubs with both constant buffers
# and the command list in the actual merged weapon. Use GU's part pass.
g.cpu.mem_write(part + 360, b"\1")
g.put(part + 5052, part)
buffers = []
for i, mat in enumerate((mats + extra)[1:], 1):
    row = rows + 60*i
    off, size = u32(mrl, row+52), u32(mrl, row+8)
    block = aligned(size)
    g.cpu.mem_write(block, mrl[off:off+size])
    for q in (1, 5):
        slot = block + q*12
        assert g.get(slot) & 15 == 1
        assert g.get(slot+4) < size
        g.put(slot+4, block + g.get(slot+4))
    assert g.get(block+20) == 0x6c801214
    g.put(mat+52, block)
    g.put(mat+148, 2)
    index = g.alloc(8)
    g.put(index, 5)
    g.put(index+4, 1)
    g.put(mat+132, index)
    buffers.append(g.get(block+16))
    assert g.run(0xB0DA88, mat, 0x6c801214) == buffers[-1]
scene = g.alloc(512)
g.put(0x2126764, scene)
write_float(scene+56, 60.)
now = 10000
drawn[0] = 1
boosts(0, 0)


def render(ms, delta, mask=7):
    dt(delta)
    write_float(scene+104, delta)
    g.put(scene+32, ms & 0xffffffff)
    assert update() & 7 == mask, (ms, delta, g.get(part+272) & 7, g.logs[-5:])
    frame = clock()
    assert rate() == 1. and 0 <= frame <= 64
    samples = [f32(m+84) for m in mats[2:]+extra]
    g.run(0x88F45C, part)
    u = f32(buffers[0]+44)
    assert abs(u + frame/64) < 1e-6, (frame, u)
    values = [f32(b+12) for b in buffers[1:]]
    for i, alpha in enumerate(values):
        expected = desired(curves[i][1], samples[i]) if i < 17 else samples[i]/1024.
        assert 0 <= alpha <= 1 and abs(alpha-expected) < 1e-5, (i, alpha, expected)
    return -64*u, values[:17], values[17:]


def difference(x, y):
    return abs((x-y+32) % 64-32)


def steady(charged, hz, seconds):
    global now
    boosts(charged, 0)
    now += 200
    first = render(now, 12.)[0]
    assert layer() & 255 == 69
    assert abs(phase_sample() - 30*charged) < 1e-4
    seconds_per_peak = 1.05 if charged else 1.1
    totals = []
    trace = []
    paths = []
    peaks = []
    for n in range(1, round(hz*seconds)+1):
        ms = round(1000*n/hz)
        # The native clock may reset or jump. The visible sample must not.
        if n % 11 == 0:
            write_float(flow+84, 0.)
        result = render(now+ms, 60./hz)
        u, trunk, branches = result
        assert difference(u, first+32*ms/(1000*seconds_per_peak)) < .002, (hz, n, u, first)
        if n % 23 == 0:
            assert render(now+ms, 60./hz) == result
        if not charged:
            assert max(branches) == 0 and .30 < max(trunk) < .50, max(trunk)
            ring = trunk[:16]
            assert abs(trunk[16]-ring[0]) < 1.e-5
            # Three distinct local maxima, with dark gaps between the tails.
            maxima = [k for k, v in enumerate(ring) if ring[k-1] < v >= ring[(k+1)%16]]
            assert len(maxima) == 3 and min(ring[k] for k in maxima) > .11, ring
            assert sum(a > .02 for a in ring) <= 10
            totals.append(sum(ring))
            if not paths:
                paths = [[k] for k in maxima]
            else:
                # Follow each crest, not just whichever happens to be brightest.
                for path in paths:
                    match, = [k for k in maxima if (k-path[-1])%16 <= 1]
                    path.append(match)
                assert sorted(p[-1] for p in paths) == maxima
        else:
            assert max(branches) > .89 and max(trunk) > .60, (max(branches), max(trunk))
            assert branches[:12] == branches[12:24] == branches[24:]
        peaks.append((trunk.index(max(trunk)) % (8 if charged else 16), branches.index(max(branches)) % 12))
        trace.append([u, trunk, branches])
    now += ms
    if seconds >= seconds_per_peak:
        if charged:
            assert len({a for a, _ in peaks}) == 8
        else:
            assert all(len(set(path)) == 16 for path in paths)
            assert max(totals) / min(totals) < 1.13
            assert all(20 <= sum(a!=b for a,b in zip(path,path[1:])) <= 22 for path in paths)
            print("PASS three separate moving peaks, summed ring alpha", min(totals), max(totals))
        if hz == 90:
            Path(manifest).with_name(f"{item}-{'boost' if charged else 'normal'}.json").write_text(json.dumps(trace))
        if charged:
            assert len({b for _, b in peaks}) == 12
    print("PASS", item, hz, "Hz", "boost" if charged else "normal", n, "passes", flush=True)


render(now, 0.)
clip = layer()
# Restore the 09 branch clock. One complete 32-frame cycle puts the
# phase at zero, then compare every quarter-frame in all three zones.
reference = json.loads((DIR.parents[1]/'linger/runtime/cb.json').read_bytes())
assert len(reference) == 128
boosts(1, 0)
for k, row in enumerate(reference):
    now += 2 if k else 200
    values = render(now, (.25 if k else 32.) / 1.9)[2]
    assert len(values) == 36 and len(row) == 12
    error = max(abs(x-y) for x,y in zip(values, row*3))
    assert error < .00001, (k,error,values[:12],row)
print("PASS all 4608 original branch samples")
for hz in (90, 30, 60, 120, 144):
    for active in (0, 1):
        steady(active, hz, 2.9 if hz == 90 else .5)

# Pause, resume, and gaps must not consume extra cycles.
u = render(now, 0.)[0]
assert render(now+80, 0.)[0] == u
assert render(now+1080, 1.)[0] == u
assert render(now+1080, 1.)[0] == u
now += 1080
# Change to a form without boost and reverse halfway through retraction.
boosts(1, 0, 1)
render(now+80, 4.8)
assert abs(phase_sample()-15.) < .001
boosts(0, 1, 1)
render(now+170, 5.4)
assert abs(phase_sample()-30.) < .001
drawn[0] = 0
render(now+250, 4.8, 5)
assert abs(phase_sample()-15.) < .001
_, trunk, veins = render(now+330, 4.8, 1)
assert max(trunk+veins) == 0 and abs(phase_sample()) < .001
now += 330
drawn[0] = 1
boosts(0, 0)
# Exercise low-word wrap, then a host with no millisecond clock.
write_float(actor+28, 2./3.)
start = render(now+350, 0.)[0]
end = render(now+490, 0.)[0]
assert difference(end, start+64*.14/2.2) < .0001 and phase_sample() == 0
write_float(actor+28, 0.)
assert render(now+590, 0.)[0] == end
print("PASS stationary blade, active hunter, then pause")
first = render(0xfffffff0, 1.)[0]
assert difference(render(0x10, 1.)[0], first+64*.032/2.2) < .0001
u = render(0, 1.)[0]
assert difference(render(0, 1.)[0], u+64./132) < .0001
print("PASS pauses, duplicated samples, form reversal, sheathing, timer wrap and fallback")

# Never overwrite a foreign speed, key set or aliased material.
dt(1.)
for pos, bad in ((flow+32, 0x3f400000), (uvlist+72, 0), (flow+84, 0x7fc00000),
                 (extended+54*4, flow), (part+252, 54)):
    saved = g.get(pos)
    g.put(pos, bad)
    snapshot = bytes(g.cpu.mem_read(flow, 160))
    update()
    assert bytes(g.cpu.mem_read(flow, 160)) == snapshot
    g.put(pos, saved)
assert bytes(g.cpu.mem_read(uvlist,len(uv_copy))) == uv_copy
assert all(bytes(g.cpu.mem_read(a,len(blob))) == blob for a,blob in controllers)
assert tuple(bytes(g.cpu.mem_read(a,len(blob))) for a,(blob,_) in zip(headers,curves)) == untouched
print("PASS foreign rate, malformed tracks, aliased table, and 54 original controllers")

def equip(code):
    g.files[style.SAVE] = style.character_save({}, equipment=code, upgrade=2)
    style.select_character(g, 0)


for code in (other, item, 4198, item):
    previous = clock()
    equip(code)
    dt(0.)
    update()
    assert rate() == 1 and layer() == 0xffff and clock() == previous
    g.cpu.mem_write(model+8, model_path(code)+b'\0')
    if code == 4198:
        g.put(part+252, 6)
        assert update() & 7 == 3 and layer() == 0xffff
        g.put(part+252, 55)
    else:
        assert update() & 7 == 7 and layer() == clip
for addr, bad, good in ((actor+5064, 3, 0), (dti+16, 0, 0x1886BB8), (manager+28, g.alloc(14000), actor)):
    g.put(addr,bad)
    dt(1.)
    previous = clock()
    assert update() & 7 == 1 and layer() == 0xffff and clock() == previous
    g.put(addr,good)
    assert update() & 7 == 7 and layer() == clip
print("PASS swaps, M06, preview, non-quest and peer filters")
