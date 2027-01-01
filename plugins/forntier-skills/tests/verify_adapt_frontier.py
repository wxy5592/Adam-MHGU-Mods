"""Verify Adaptation on the original Vita instructions and PC weapon rows."""
from pathlib import Path
import hashlib
import struct
import sys

sys.path.insert(0, str(Path(__file__).parent))
from verify_lion_frontier import machine, load_dat, STOP, DATA, HUNTER, ELF, arm, UC_HOOK_CODE

F = Path(sys.argv[1]).read_bytes()
d=load_dat(Path(sys.argv[2]))
assert hashlib.sha256(F).hexdigest() == ELF
vm=machine(F)
vm.mem_map(0x100000, 0x10000)
vm.mem_map(DATA, (len(d)+4095)&~4095)
vm.mem_write(DATA, d)

def put(a, *vs, fmt=None):
    vm.mem_write(a, struct.pack('<'+(fmt or 'I'*len(vs)), *vs))

def read(a, fmt='I'):
    return struct.unpack('<'+fmt, vm.mem_read(a, struct.calcsize('<'+fmt)))

def reg(s, v=None):
    r=getattr(arm, 'UC_ARM_REG_'+s)
    if v is None:return vm.reg_read(r)
    vm.reg_write(r, v)

def call(a, *args, end=STOP):
    for i, v in enumerate(args):reg('R'+str(i), v)
    reg('SP', STOP-32)
    reg('LR', STOP|1)
    vm.emu_start(a|1, end, count=5000)
    assert reg('PC')==end, hex(reg('PC'))
    return reg('R0')

def stub(pc, fn):
    def impl(*_):
        reg('R0', fn(*[reg('R'+str(i)) for i in range(4)]) or 0)
        reg('PC', reg('LR'))
    vm.hook_add(UC_HOOK_CODE, impl, begin=pc, end=pc)


# Vita has one fewer pointer before the PC level and condition tables.
put(0x82BB48C0, DATA)
for dst, src in ((236, 236), (2436, 2440), (2724, 2728), (2732, 2736), (0x7a4, 0x7a4), (0x65c, 0x65c), (1428, 1428)):
    put(DATA+dst, DATA+struct.unpack_from('<I', d, src)[0])
idx=0x103000
put(0x82D9700C, idx)
put(idx+4*184, 61)
for e in [462, 463]:put(idx+900+4*e, 61)
stub(0x818134e6, lambda *_:1)
stub(0x818173be, lambda *_:wp)
wp=0

def resolve(e, z):
    put(STOP-32, 0x101000, 0x101004, 0x101008, HUNTER)
    put(0x101000, 0, 0, 0, 0)
    ret=call(0x8122afa0, z, e, 0x10100c, 7)
    n, x, s, t=read(0x101000, '4I')
    cond=idx+7856
    put(cond+2*z, z-3, fmt='H')
    put(cond+106+2*z, 1, fmt='H')
    q=call(0x8102b578, cond, z, x, 21)
    return ret, n, x, s, t, q

# Supply only skill presence, eligibility, visibility and the final FX sink.
stub(0x8114690c, lambda h, e, *_:int(e==eff))
stub(0x8122a608, lambda h, k, *_:int(k==21 and q))
stub(0x81818714, lambda *_:0)
fx=[]
stub(0x81f497fc, lambda *a:fx.append(a[:3]))

def hp(v):
    call(0x8183f006, 0, 0, HUNTER, v)
    assert call(0x8183ef72, 0, 0, HUNTER)==v

def fl(n, v=None):
    if v is None:return struct.unpack('<f', struct.pack('<I', reg('S'+str(n))))[0]
    reg('S'+str(n), struct.unpack('<I', struct.pack('<f', v))[0])

def cfg(w, e, boost):
    global wp, eff, q
    wp=w
    put(HUNTER+3, w, fmt='B')
    eff=e
    q=0
    if boost and e:
        _, _, _, _, up, q=resolve(e, 39+boost)
        eff=up or e
    call(0x816f267a, HUNTER)
    return round(fl(0)*100)


fp, obj, mon = 0x106000, 0x107000, 0x108000
put(mon+16, 1, fmt='B')
# Enter after ordinary hitzone bonuses, exit before distance and sharpness.

def hit(row, cut=1, imp=0, ranged=False, exclude=0):
    for r, v in [(11, fp), (9, HUNTER), (10, obj), (7, 0), (6, row[2])]:reg('R'+str(r), v)
    for n, v in [(19, imp), (20, cut), (23, cut), (24, imp), (18, 1), (26, 1)]:fl(n, v)
    put(fp+0x5e, *row, fmt='3h')
    put(fp+0x174, 1, exclude)
    if ranged:call(0x816fd96c, end=0x816fda40)
    else:call(0x816fccfa, end=0x816fcec6)
    val=reg('R6') if ranged else round(100*fl(26), 4)
    mask=read(HUNTER+3675, 'B')[0]
    fx.clear()
    call(0x816ef814, 0, HUNTER, mon, 0x102000)
    assert not read(HUNTER+3675, 'B')[0]
    return val, mask, fx.copy()

def row(table, index, fmt):
    base = struct.unpack_from('<I', d, table)[0]
    return struct.unpack_from('<'+fmt, d, base+index*struct.calcsize('<'+fmt))


assert row(236, 61, '17H')[7:] == (10, 462, 20, 463) + (30, 463)*3
assert not any({462, 463}.intersection(row(1428, i, '7I')[:3]) for i in range(382))
for z in (40, 41):
    assert row(2728, z, '5H') == (18, z-39, 184, z-39, 0)
    assert row(2736, z-3, '3H') == (z, 21, 1)
    for e in (462, 463):
        assert resolve(e, z)[2] == e-462+z-40
for w in range(14):
    actual = [cfg(w, e, z) for e in (462, 463) for z in range(3)]
    assert actual == ([64, 72, 81, 72, 81, 81] if w in (1, 5, 10) else [72, 81, 90, 81, 90, 90])
hp(100)
cfg(0, 0, 2)
assert hit((30, 60, 45)) == (30, 0, [])
cfg(0, 462, 0)
hp(99)
assert hit((30, 60, 45)) == (30, 0, [])
hp(100)
flash = [(3010, 2, 0x102000)]
assert hit((30, 60, 45)) == (43.2, 3, flash)
assert hit((30, 60, 60)) == (43.2, 7, flash)
assert hit((36, 50, 30)) == (36, 1, [])
assert hit((30, 60, 45), exclude=1) == (30, 0, [])
put(obj+4, 98, 16, fmt='HH')
assert hit((30, 60, 45)) == (30, 0, [])
put(obj+4, 0, 0, fmt='HH')
assert hit((36, 50, 50)) == (36, 5, flash)
cfg(2, 462, 0)
assert hit((50, 36, 30), 0, 1) == (36, 3, flash)
assert hit((50, 36, 50), 0, 1) == (36, 7, flash)
assert hit((30, 36, 50), 0, 1) == (36, 6, flash)
cfg(3, 462, 0)
put(HUNTER+3150, 72, fmt='B')
assert call(0x81847206, HUNTER) == 100
assert hit((30, 60, 35), 1, 1) == (43.2, 3, flash)
cfg(4, 462, 0)
assert hit((30, 60, 35), 1.25, 0) == (54, 3, flash)
cfg(1, 462, 0)
assert hit((42, 30, 26), ranged=True) == (26, 5, flash)
assert hit((50, 10, 32), ranged=True) == (32, 4, [])
assert hit((50, 50, 32), ranged=True) == (32, 4, [])
assert hit((50, 50, 26), ranged=True) == (32, 7, flash)
print("T184 PC rows, 14 weapons x 6 ranks, Q021, HP, ties, truncation, masks and 3010:2 passed")
