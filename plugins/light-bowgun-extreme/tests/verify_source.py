"""Replay 811DB9A8, 811DB10E projectile power and 811DBAA6/817DB7AE evades.
The skill, sigil and rank queries and final launch are intercepted.
Run with the supplied MHF-Z Vita ELF and the matching PC dat file.
"""
import sys, struct
from pathlib import Path
from math import isclose
from unicorn import arm_const as arm
sys.path.insert(0,str(Path(__file__).resolve().parents[2] / 'forntier-skills/tests'))
from verify_gap_frontier import Vita, OWNER, ENV, GAUGE, DATA, tables, load_dat

db = load_dat(Path(sys.argv[2]))
def machine():
    m = Vita(Path(sys.argv[1]).read_bytes())
    tables(m, db)
    m.put(0x82C35D10, 'I', ENV)
    m.put(OWNER+3, 'B', 5)
    return m

v = machine()
v.replace(0x8114690C, lambda who,s,*_: int(who==OWNER and s==523 and gap))
v.replace(0x8182C996, lambda who,w,*_: rank if who==OWNER and w==5 else 0)
v.replace(0x816D699A, lambda who,k,p,*_: int((who,k,p)==(OWNER,71,1) and sig))
v.replace(0x8182E6D2, lambda a,b,c,_: seen.append((b,c)))
count = 0
for rank in range(5):
    for gap,state in [(False,0),(True,0),(True,1)]:
        v.put(GAUGE,'H',state)
        for sig in (0,1):
            for t in range(-1,39):
                seen = []
                v.put(ENV+464,'h',t)
                val = v.run(0x811DB9A8,OWNER)
                expect = rank==4 and (14<=t<=21 if state else 16<=t<=19)
                assert seen[-1]==(0x1000000,val) and val==expect, (rank,gap,state,sig,t,val)
                count += 1
print('perfect',count)

v = machine()
pos, = struct.unpack_from('<I',db,0x660)
v.put(DATA+0x660,'I',0x11B000)
v.vm.mem_write(0x11B000,db[pos:pos+512])
for f in (0x81936A7E,0x81677E1A,0x811DAF42,0x81145C44,0x817C4362,0x81818BF8,0x81FD38F4,0x818DD2DC):
    v.replace(f)
def record(*_):
    raw = v.vm.reg_read(arm.UC_ARM_REG_S0)
    shots.append(struct.unpack('<f',struct.pack('<I',raw))[0])
v.replace(0x81DC4D42,record)
v.put(OWNER+3596,'B',1)
v.put(0x823D43DC,'I',0x823D43E0)
for flags,pair in [(0,(1,1)),(4,(1.3,1.4)),(36,(2.6,2.8)),(68,(0.78,0.84))]:
    for perfect,expected in enumerate(pair):
        shots = []
        v.put(OWNER+1564,'I',perfect<<24)
        v.run(0x811DB10E,OWNER,10,flags)
        assert len(shots)==1 and isclose(shots[0],expected,abs_tol=1e-6), shots
        print(hex(flags),perfect,round(shots[0],2))

# Retain the real extreme style lookup, common dispatch, phase gates and
# direction tests. Supply the stick, button, skills, stamina scaler, FX,
# animation and transition sinks. Group 0 is distinct from w05's group 1.
v = machine()
v.put(0x823D43DC, "I", 0x823D43E0)
v.put(OWNER + 18, "B", 1)
v.put(OWNER + 3394, "B", 3)
for fn in (0x817C5C40, 0x8182B4FE, 0x8175BAEC, 0x81017F86, 0x8186A038, 0x8101450C,
           0x81838E38, 0x8182DFB6, 0x818DD7B8, 0x817D2EB8, 0x8182B4AA, 0x811E07CE,
           0x811DA314, 0x81818BF8, 0x8182C996):
    v.replace(fn)
v.replace(0x8182B03C, lambda *_: 1)
v.replace(0x8172C2D4, lambda _, p, *_args: v.put(p, 'H', angle or 0) or int(angle is not None))
v.replace(0x8182D1D8, lambda _, group, slot, flags: seen.append((group, slot, flags)))
v.replace(0x8114690C, lambda _, s, *_args: int(s == skill))
v.replace(0x81843580, lambda _, cost, *_args: cost)
v.replace(0x8184390A, lambda _, delta, *_args: charges.append(delta))
v.replace(0x8183E574, lambda _, clip, *_args: clips.append(clip))
v.replace(0x8182B54E, lambda *_: 1)
skill = 0
for angle in (None, 0, 0x1FFF, 0x2000, 0x4000, 0x6000, 0x6001, 0x8000,
              0x9FFF, 0xA000, 0xC000, 0xE000, 0xE001):
    seen = []
    v.put(OWNER + 3406, "B", 0)
    v.run(0x811DBAA6, OWNER, 75)
    yaw = angle or 0
    state = 154 if 0x2000 <= yaw <= 0x6000 else 153 if 0xA000 <= yaw <= 0xE000 else 0
    assert seen == ([(0, state, 4)] if state else [])
    if not state:
        assert v.get(OWNER + 3406, "B") == (255,)

for state, side, second in ((153, 0, 0), (154, 1, 0), (165, 0, 1), (166, 1, 1)):
    # 817E5C7C TBH branches to a wrapper with r6=actor.
    start = 0x817E5C80 + 2 * v.get(0x817E5C80 + 2 * state, "H")[0]
    v.vm.reg_write(arm.UC_ARM_REG_R6, OWNER)
    for skill, ticks in ((0, 7), (177, 10), (178, 12)):
        v.put(OWNER + 5, "B", 0)
        charges, clips = [], []
        v.run(start, end=0x817E5E80)
        assert (charges, clips) == ([(-75) & 0xFFFFFFFF], [1437 + side])
        assert v.get(OWNER + 1262, "H") == (ticks,)
    for angle, branch in ((0x4000, 166), (0xC000, 165), (0x8000, 0), (None, 0)):
        for frame in (21, 22, 29, 30, 43, 44):
            seen = []
            v.put(OWNER + 5, "BBB", 1, 0, 0)
            v.put(OWNER + 468, "I", 1)
            v.put(OWNER + 476, "f", float(frame))
            v.run(start, end=0x817E5E80)
            queued = branch and not second and 22 <= frame < 44
            assert v.get(OWNER + 7, "B") == ((branch - 164 if queued else 0),)
            assert seen == ([(0, branch, 5)] if queued and frame >= 30 else [])
print("PASS Vita request 75, side steps 153/154 -> 165/166, timing, stamina and evade ticks")
