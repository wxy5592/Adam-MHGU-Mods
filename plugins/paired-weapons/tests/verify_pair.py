"""GU 1.4 and a standalone plugin against a supplied SDK. No user saves."""
from pathlib import Path
import sys
import struct
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "great-sword-extreme/tests"))
sys.path.append(str(ROOT / "tests"))
from verify_style import boot, hunters, MANAGER, api_for
from unicorn import arm_const as arm
import physical_fixture

elf = (ROOT.parents[1] / "mhgu/main.elf").read_bytes()
from gu_replay import STACK
from verify_style import select_character,SAVE,character_save
import json
sites={0x5b91e8,0x1781e4,0x71808c,0x2ad290,0x16c0c8,0x178864,0x178038,0x1748b0,0x29b8d4,0x27a864,0x57f558,0x307f20,0x2b76d4,0x281f00,0x2e0874,0x38aaf8,0x177508,0x6343c0,0x47b5a0,0x119aa68,0x2b8f98,0x3015f0,0x169704,0x200510,0x1ffffc,0x470e70,0x178684,0x4a30dc,0x4a3164}
plugin=ROOT/"paired_weapons.nro"
PAIR_BASE=0x9400000  # Leave room for the enhanced SDK and its BSS.
sdk=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT.parent/"mhgu-sdk-runtime/dist/mhgu-sdk/romfs/nativeNX/plugins/mhgu-sdk.nro"
def registry_api(g):
    # Resolve from the live GU type table, not SDK filenames or offsets.
    try:
        return api_for(g,b"mhgu::WeaponRegistryV9",b"WPN9")
    except AssertionError:
        return api_for(g,b"mhgu::WeaponRegistryV8",b"WPN8")

scatter_sites = {0x470e70,0x178684,0x4a30dc,0x4a3164}
azure_sites = {0x169704, 0x200510, 0x1ffffc}

def start(provider,config=None,reverse=False,conflict=False,files=None,physical=False):
    g=boot(elf,None,order=())
    import components
    components.prepare(g)
    g.put(0x188c76c, MANAGER)
    g.files.update(files or {})
    # The expanded item box also wraps the GU cursor used by equipment.
    g.inline_hooks=g.inline_hooks|sites|{0x5530b8}
    g.grid_hooks=g.grid_hooks|sites|{0x5530b8,0x2ad288,0x16c0c0,0x17885c}
    if physical:
        g.inline_hooks |= physical_fixture.ENTRIES
        g.grid_hooks |= physical_fixture.ENTRIES
    if config:g.files[SAVE]=config
    if conflict:g.put(conflict,0)
    order=[(plugin,PAIR_BASE)]
    if provider:order.insert(0,(provider,0x9000000))
    for path,base in order[::-1] if reverse else order:
        before=set(g.hooks)
        ex=g.load(path,base,{"mhgu_sdk_runtime_wait_for_host":lambda *_:0})
        for fn in ("forge_onLoad","forge_onInit"):
            g.run(ex[fn],MANAGER)
        if path==plugin: g.paired_update=ex["forge_onUpdate"]
        if "forge_onUpdate" in ex:
            g.run(ex["forge_onUpdate"],MANAGER)
        added=set(g.hooks)-before
        if path==plugin:
            # The reach, send and receive hooks are one compatibility unit.
            skipped = {conflict}
            if conflict == 0x2b76d4:
                skipped.add(0x119aa68)
            if conflict in scatter_sites:
                skipped |= scatter_sites
            if conflict in azure_sites or conflict == 0x281f00:
                skipped |= azure_sites
            expected = (sites - components.LEGACY - skipped) | (components.physical_sites(g) - before)
            assert added == expected, (added ^ expected, g.logs)
        else:
            assert not any(abs(i-j)<8 for i in added for j in sites - components.LEGACY)
            registry_api(g)
    assert set(g.hooks) & (components.LEGACY | components.HXE1) == components.physical_sites(g)
    if provider:select_character(g,0)
    return g

# Read the local names in the matching ELF. They are not public NRO imports.
def symbols(path=ROOT/"target/armv7a-none-eabi/release/libpaired_weapons.so"):
    so=path.read_bytes()
    offset=struct.unpack_from("<I",so,32)[0]
    stride,n=struct.unpack_from("<HH",so,46)
    sections=[struct.unpack_from("<10I",so,offset+i*stride) for i in range(n)]
    for _,typ,_,_,pos,length,link,_,_,size in sections:
        if typ!=2:continue
        strings=sections[link][4]
        for i in range(pos,pos+length,size):
            name,value=struct.unpack_from("<II",so,i)
            yield so[strings+name:so.index(0,strings+name)].decode(),value
syms=dict(symbols())
def setting(index, value):
    assert g.run(PAIR_BASE+syms["flavor_set"], index, int(value)) == 1, g.logs
    assert option(index) == value

def option(index):
    return g.run(g.get(api_for(g,b"frontier::WeaponFlavorV1",b"WFL1")),index)
names="menu reset start wear changed contact factors native_model leave affinity".split()
def cb(i,*args):
    return g.run(PAIR_BASE+syms["paired_"+names[i]],*args)
g=start(sdk)
assert [option(i) for i in (0,1,2,3,4,1024,0xffffffff)] == [1,1,0,0,0,0,0]
actor,eq,remote=hunters(g)
rolls = iter([1,0,1,0])
g.stub(0x27c8f8,lambda *_: next(rolls))
for kind in (0,10,12,17,0x10010):
    assert cb(3,actor,kind,-1,0)==0
for kind in (11,0x10011):
    assert cb(3,actor,kind,1,0)==0
    assert cb(3,actor,kind,-1,0)==1
    assert cb(3,actor,kind,-1,0)==0
print("Hook separation, registration and sharpness policy passed")

# Feed item snapshots through the actual plugin callback. Vary instance ids
# independently of catalogue ids, as two copies may have the same model.
def item(kind,slot,instance,catalogue,raw=120,attribute=1,value=30):
    return struct.pack("<4IiiI7H2x4I",kind,slot,instance,catalogue,raw,10,7,
        40,80,120,240,300,400,450,attribute,0,value,0)
rows=[item(0x10011,0,101,4353),item(11,1,0,3),item(0x10011,2,101,4353),item(0x10011,3,102,4354)]
lookup=g.alloc(4)
def read_row(i,out,*_):
    g.cpu.mem_write(out,rows[i])
    return 1
g.stub(lookup,read_row)
first=g.alloc(64)
def press(key,slot=0):
    g.cpu.mem_write(first,rows[0])
    return cb(0,42,first,key,slot,lookup)
assert all(press(k)==0 for k in (0,0x40,0x2000))
rows=[item(11,0,0,3),item(0x10011,1,101,4353)]
assert [press(k) for k in (0,0x40,0x2000)]==[1,1,3]
assert press(0x2000,0)==4 and press(0x2000,1)==4 and press(0x4000)==2
print("Tonfa bypass, DB duplicate slot and cross-type rejection passed")

# Native DB item pair. Check the same fields the GU constructor reads.
rows=[item(11,0,0,3),item(11,1,0,5,240,4,40)]
assert [press(k) for k in (0,0x40,0x2000)]==[1,1,3] and press(0x2000,1)==0
save=g.calloc(1,0x40000)  # Includes GU's cell flags at +399fc.
g.put(0x1856fe8,save)
g.put(0x1856b18,g.alloc(256))
category=next(i for i in range(7,22) if g.run(0xdaea4,i)==11)
for i,code in enumerate((3,5)):
    g.put(save+32+44*i,category|(code<<16))
g.put(eq+1236,11)
g.put(actor+10100,300)
g.put(actor+10104,300)
g.put(actor+5104,4)
g.stub(0xe100c,lambda *_:0)
g.stub(0x26fe08,lambda _,skill,*args:int(skill==83))
weapon,level,vt=[g.alloc(256) for _ in range(3)]
for ptr in (weapon,level):
    g.put(ptr,vt)
def virtual(vt,off,fn):
    addr=g.alloc(4)
    g.put(vt+off,addr)
    g.stub(addr,fn)
g.stub(0x13f03c,lambda _,row,*args: weapon if row in (eq+24,save+28) else level)
virtual(vt,48,lambda obj,*_: 7 if obj==weapon else 23)
virtual(vt,216,lambda *_:level)
observed=[]
virtual(vt,132,lambda _,points,*args: observed.append(points) or 5)
assert cb(7,11,0,7)==7 and cb(7,11,1,7)==23
pair_api=api_for(g,b"paired::SaveV1",b"DB01")
stored=g.alloc(28)
g.cpu.mem_write(stored,struct.pack("<7I",1,0,1,3,5,0,0))
g.cpu.mem_write(g.get(0x1885b58)+1424,b"ADAM_TEST\0")
setting(0,False)
assert cb(7,11,1,7)==7 and press(0)==0
assert not g.run(g.get(pair_api),g.alloc(28))
assert not g.run(g.get(pair_api+4),stored)
rolls=iter([1,0])
assert [cb(3,actor,11,-1,0) for _ in range(2)]==[1,0]
setting(0,True)
assert not g.run(g.get(pair_api+4),stored)
detached=dict(g.files)
assert cb(7,11,1,7)==7
assert [press(k) for k in (0,0x40,0x2000)]==[1,1,3] and press(0x2000,1)==0
assert cb(7,11,1,7)==23
repaired=dict(g.files)
assert repaired["savedata:/adam-dual-wield-0.bin"][:4]==b"ACF1"
print("07: toggle clears offhand, re-enable requires selection, native sharpness roll retained")
# Replay the common bind point, substituting only resource IO and
# the final GU renderer. The original input array must stay untouched.
manager,table,mesh,part,args=[g.alloc(n) for n in (64,64,128,5200,40)]
saved_manager=g.get(0x2126a64)
g.put(0x2126a64,manager)
g.put(manager,table)
paths=[]
virtual(table,48,lambda _,kind,path,mode:paths.append(g.string(path)) or mesh)
g.put(mesh+80,1)
g.put(part+48,actor)
g.put(part+4988,7)
g.put(args+16,123)
g.cpu.mem_write(0x307f28,struct.pack("<II",0xe5910010,0xe8bd81f0))
for key,index,side in [(0x10,0,"l"),(0x40,1,"r")]:
    assert [press(k) for k in (0,key,0x2000)]==[1,1,3] and press(0x2000,1)==0
    assert paths[-1]==rf"weapon\w11\sou023\sou_{side}023", paths
    for slot in range(2):
        g.put(args,slot)
        assert g.run(0x307f18,part,args)==(mesh if slot==index else 123)
        assert g.get(args+16)==123
    g.put(part+48,remote)
    assert g.run(0x307f18,part,args)==123
    g.put(part+48,actor)
assert paths[0]==r"arc\weapon\w11\023"
g.put(0x2126a64,saved_manager)
owner,panel=g.alloc(700),g.alloc(300)
cursor=owner+396
g.put(panel+76,cursor)
g.put(panel+84,9)
g.put(panel+36,g.alloc(688))
g.put(panel,0x176e344)
child=g.alloc(300)
created,drawn,dashes=[],[],[]
def create_detail(manager,dti,args,flags):
    assert dti==0x189a610 and g.get(args+8)==g.get(panel+36) and flags&2
    created.append(dti)
    g.put(child,0x176e344)
    g.put(child+36,g.alloc(688))
    return child
g.stub(0x13efdc4,lambda *_:0) # zeroed panel arguments
g.stub(0x65c1e0,create_detail)
g.stub(0x57f9bc,lambda ui,row,cmp,*_:drawn.append((ui,row,cmp)))
g.stub(0x56dc28,lambda ui,*_:g.put(ui+24,1))
g.stub(0x56dfac,lambda ui,*_:g.put(ui+24,0))
for addr in (0x57e6f0,0x57e698,0x560e5c,0x56e530,0x56e6fc):
    g.stub(addr,lambda *_:0)
def dash(ui,group,part,atlas):
    if group==2:
        assert ui==child and atlas==7 and g.get(g.cpu.reg_read(arm.UC_ARM_REG_SP))==0
        dashes.append(part)
g.stub(0x56e6a8,dash)
# Use the actual GU 57F468 tail and original page-count path behind SDK.
g.put(eq+28,category|(3<<16))
g.stub(0x57e94c,lambda *_:0)
g.stub(0xdb070,lambda *_:0)
g.stub(0xdaf18,lambda *_:1)
g.stub(0x54533c,lambda *_:0)
g.stub(g.originals[0x553b5c],lambda *_:0)
main_values=[]
def native_page(*_):
    sp=g.cpu.reg_read(arm.UC_ARM_REG_SP)
    g.put(panel+248,g.get(sp+4))
    view=g.get(panel+184)
    if view and g.get(panel+248)==1:
        main_values.append(struct.unpack("<2h",g.cpu.mem_read(view+838,4)))
    return 55
g.stub(0x57f5ac,native_page)
descriptions,hands=[],[]
# Execute GU's description renderer, intercepting only its widgets and data.
description=g.alloc(32)
g.cpu.mem_write(description,b"off-hand description\0")
g.stub(0x58565c,lambda ui,row,*_:descriptions.append((ui,row)))
g.stub(0x13c208,lambda tables,kind,code,*_:level if code==5 else 0)
virtual(vt,192,lambda *_:description)
virtual(vt,28,lambda *_:0)
virtual(vt,24,lambda *_:category)
for addr in (0x56e704,0x560e90,0x55bc4c):
    g.stub(addr,lambda *_:0)
def caption(ui,group,part,text):
    if group==2 or (group,part)==(6,1):
        hands.append((ui,group,part,g.string(text)))
g.stub(0x56e808,caption)
g.stub(0x56ea08,caption)
offsets={}
def move_elements(layout,group,part,xy):
    assert (group,part)==(2,41)
    offsets[layout]=struct.unpack("<ff",g.cpu.mem_read(xy,8))
g.stub(0x545d60,move_elements)
g.cpu.hook_del(g.traps.pop(0x56e530))
shown=[]
g.stub(0x56e530,lambda ui,group,part,on:shown.append((ui,on)) if (group,part)==(2,39) else None)
for page in (0,0,1,0):
    count=g.run(0x57edac,eq+24,0,0x8000)
    assert count==2,count
    g.cpu.mem_write(cursor+13,bytes([page,count]))
    assert g.run(0x57f468,panel,eq+24,0,0,0,0x8000,0,0)==55
    assert g.cpu.mem_read(cursor+13,2)==bytes([page,2])
    assert g.get(panel+248)==(5 if page else 1)
    assert g.get(child+24)==1 and g.get(child+248)==g.get(panel+248)
assert descriptions==[(child,save+72)]
assert hands.pop(4)==(child,6,1,"off-hand description"),hands
assert hands==[(panel,2,40,"左手"),(child,2,40,"右手")]*3,hands
assert shown==[(panel,1),(child,1)]*3
assert offsets=={g.get(ui+36):(-48.,0.) for ui in (panel,child)}
assert len(created)==1 and g.get(child+180)==222
assert drawn==[(child,save+72,0)]*3,drawn
assert dashes==[22,23,24]*3
for key in (0x10,0x40):
    assert [press(k) for k in (0,key,0x2000)]==[1,1,3] and press(0x2000,1)==0
    assert g.run(0x57f468,panel,eq+24,0,0,0,0x8000,0,0)==55
    assert hands[-2:]==[(panel,2,40,"右手" if key==0x10 else "左手"),(child,2,40,"左手" if key==0x10 else "右手")]
g.cpu.hook_del(g.traps.pop(0x56e808))
g.put(eq+72,category|(3<<16))
assert g.run(0x57f468,panel,eq+68,0,0,0,0x8000,0,0)==55
assert not g.get(child+24) and offsets[g.get(panel+36)]==(0.,0.)
assert g.run(0x57edac,eq+24,0,0x8048)==2
g.cpu.hook_del(g.traps.pop(0x56e6fc))
print("DB mesh slots, left/right labels, locked slots and GU page two description passed")
cb(2,actor,11)
hit=actor+12320
hts,group,parts,bone=[g.alloc(128) for _ in range(4)]
g.put(hit+12,actor)
g.put(hit+132,hts)
g.put(hts,vt)
virtual(vt,68,lambda *_:group)
g.put(group+4,1)
g.put(group+8,parts)
g.put(parts,bone)
g.put(bone,8)
def calc(stats,*_):
    data=struct.unpack("<7h",g.cpu.mem_read(stats+332,14))
    g.cpu.mem_write(stats+826,struct.pack("<6h",*data[:2],*data[3:]))
g.stub(0xe23c8,calc)
g.stub(0xe2db4,lambda *_:0)
g.stub(0xe3ff8,lambda *_:0)
g.cpu.mem_write(eq+800,struct.pack("<4h",120,0,30,0))
g.put(eq+834,1)
def fields():
    return (*struct.unpack("<4h",g.cpu.mem_read(eq+800,8)),g.half(eq+834),g.get(actor+5104))
stock=fields()
channel_reads=[]
def read_channel(_,flags,value,channel):
    channel_reads.append(channel)
    g.put(flags,[128,16][channel])
    g.cpu.mem_write(value,struct.pack("<H",[40,30][channel]))
g.stub(0x2acfb8,read_channel)
g.put(actor+10100,298)
cb(4,actor,11,300,298,0xfffffffe)
cb(5,actor,11,hit,1)
assert fields()==(240,10,40,0,4,5),fields()
assert observed==[373],observed
cb(5,actor,11,hit,0)
assert fields()==stock
g.put(bone,12)
cb(5,actor,11,hit,1)
assert fields()==stock
cb(5,actor,11,hit,0)
g.put(actor+10100,300)
cb(4,actor,11,298,300,2)
g.put(bone,9)
g.put(hit+52,1)
cb(5,actor,11,hit,1)
assert observed[-1]==375
assert fields()==(180,10,40,30,4,5),fields()
assert channel_reads==[0,0,1]
cb(5,actor,11,hit,0)
cb(5,actor,11,hit,1)
assert channel_reads==[0,0,1]
assert g.get(hit+72)==144 and g.half(hit+80)==40
target,part,point,zone,phy,ele=[g.alloc(i) for i in (32000,16,16,20,4,4)]
g.stub(0xbab60,lambda *_:zone)
g.cpu.mem_write(zone+3,bytes([10,0,0,0,30]))
g.cpu.mem_write(phy,struct.pack("<f",0.5))
g.cpu.mem_write(ele,struct.pack("<f",1.0))
cb(6,actor,hit,target,part,point,phy,ele)
def flt(ptr):
    return struct.unpack("<f",g.cpu.mem_read(ptr,4))[0]
assert abs(flt(ele)*40*40-(40*30+30*10*flt(0x1624b68+16)/flt(0x1624b68+20))/2)<0.01,flt(ele)
rolls=iter([70])
scratch=g.alloc(184)
g.put(scratch+144,10)
weight=struct.unpack("<f",struct.pack("<I",cb(9,actor,hit,scratch)))[0]
assert 0<weight<1 and g.half(scratch+144)==0 and g.half(scratch+146)==70
print("Dual hit: independent affinity and per-element hitzone/sharpness weighting passed")
cb(5,actor,11,hit,0)
# Poison and paralysis have different strengths and must be queued once each.
g.put(target,vt)
g.put(target+29728,1)
events=[]
def status(_,zone,channel,raw):
    events.append((channel,g.get(g.cpu.reg_read(arm.UC_ARM_REG_SP))))
virtual(vt,1036,status)
g.cpu.hook_del(g.traps.pop(0x2acfb8))
def roll_status(_,flags,value,channel):
    g.put(flags,[2,4][channel])
    g.cpu.mem_write(value,struct.pack("<H",[34,22][channel]))
g.stub(0x2acfb8,roll_status)
g.cpu.mem_write(hit+148,struct.pack("<f",1.0))
g.put(hit+52,2)
cb(5,actor,11,hit,1)
cb(6,actor,hit,target,part,point,phy,ele)
assert g.get(hit+72)==2 and g.half(hit+80)==23 and events==[(13,15)],events
print("Different simultaneous ailments retained independent magnitudes")
cb(5,actor,11,hit,0)
assert fields()==stock
print("Hand-specific offense, two elements, Handicraft, wear, restoration and temporary fields passed")

# Use the real 2AD288 routine via the SDK hook. A single-point loss with
# Razor Sharp consumes only on a failed trait roll AND failed GU roll.
g.stub(0x27bcd0,lambda *_:1)
g.stub(0x27b918,lambda *_:0)
g.stub(0x2864c4,lambda _,skill,*args:int(skill==85))
g.stub(g.get(g.get(actor)+508),lambda *_:4)
g.stub(g.originals[0x29cdfc],lambda *_:4)
for sequence,loss in [([1],0),([0,1],0),([0,0],1)]:
    rolls=iter(sequence)
    before=g.get(actor+10100)
    g.run(g.hooks[0x2ad288],actor,0xffffffff,0)
    assert before-g.get(actor+10100)==loss
    assert next(rolls,None) is None
print("GU Razor Sharp plus weapon trait passed")
# Start after the normal trait tests with a full native gauge. Probe the
# real secondary points handed to GU's level method, not the HUD percentage.
def probe_other():
    g.put(bone,off_joint)
    g.put(hit+52,4)
    cb(5,actor,11,hit,1)
    value=observed[-1]
    cb(5,actor,11,hit,0)
    return value

def sharp_hit(joint,sequence,refund=False):
    global rolls
    rolls=iter(sequence)
    g.put(bone,joint)
    g.put(hit+52,5)
    cb(5,actor,11,hit,1)
    before=g.get(actor+10100)
    g.run(g.hooks[0x2ad288],actor,0xffffffff,0)
    if refund:
        assert g.get(actor+10100)==before-1
        # Simulate a second hit refund by a direct write inside 170968.
        g.put(actor+10100,before)
    cb(5,actor,11,hit,0)
    assert next(rolls,None) is None
    return g.get(actor+10100),probe_other()

for key,off_joint in ((0x10,12),(0x40,8)):
    assert [press(k) for k in (0,key,0x2000)]==[1,1,3] and press(0x2000,1)==0
    for joint in (12,8):
        g.put(actor+10100,300)
        cb(2,actor,11)
        assert sharp_hit(joint,[0,0])==(299,374)
        assert sharp_hit(joint,[1])==(299,374)
        assert sharp_hit(joint,[0,1])==(299,374)
        result=sharp_hit(joint,[0,0],refund=True)
        print("Single hit and both saving rolls passed; after refund",off_joint,joint,result)
        assert result==(299,374),(joint,result)
        # A direct update between collisions must count exactly once.
        g.put(actor+10100,300)
        assert sharp_hit(joint,[0,0])==(299,374)
        g.put(actor+10100,296)
        assert sharp_hit(joint,[1])==(296,371)
        assert probe_other()==371
        # Direct refund between GU debit calls, no contact to reconcile it.
        g.put(actor+10100,297)
        rolls=iter([0,0])
        g.run(g.hooks[0x2ad288],actor,0xffffffff,0)
        assert (g.get(actor+10100),probe_other())==(296,371)
        print("Direct sharpness change and refund passed, joint",joint)
# When the secondary is already empty, a refunded cost must not give
# it free points. A real restoration still replenishes it normally.
g.put(actor+10104,450)
g.put(actor+10100,450)
cb(2,actor,11)
g.put(actor+10100,75)
cb(4,actor,11,450,75,(-375)&0xffffffff)
assert probe_other()==0
assert sharp_hit(8,[0,0],refund=True)==(75,0)
g.put(actor+10100,85)
cb(4,actor,11,75,85,10)
assert probe_other()==10
print("Empty secondary, external refund and restoration passed")
g.put(actor+10104,300)
g.put(actor+10100,300)
cb(2,actor,11)
# Synthetic dual-attribute DBs, native GU channel selection (11BAD38),
# attribute lookup (27C708/E173C) and status pattern (2ACFB8/302208).
# Only skill recalculation, weapon data and the monster response are fixtures.
g.cpu.hook_del(g.traps.pop(0x2acfb8))
old_actor_vt=g.get(actor)
test_vt=g.alloc(1300)
g.cpu.mem_write(test_vt,bytes(g.cpu.mem_read(old_actor_vt,1300)))
virtual(test_vt,1220,lambda *_:0)
g.put(actor,test_vt)
g.stub(0x283060,lambda *_:0)
g.cpu.hook_del(g.traps.pop(0xe2db4))
virtual(test_vt,520,lambda *_:0)
virtual(test_vt,536,lambda *_:0)
g.cpu.mem_write(zone+3,bytes([10,0,0,30,0]))
second_bone=g.alloc(8)
g.put(parts+4,second_bone)
g.put(second_bone,8)
serial=10
table=bytes(g.cpu.mem_read(0x1629cd0,30))
assert table.count(1)==10
def equip(key,main,other):
    global rows
    rows=[item(11,0,0,3)[:-16]+struct.pack("<4I",*main),
          item(11,1,0,5,240)[:-16]+struct.pack("<4I",*other)]
    g.cpu.mem_write(eq+800,struct.pack("<4h",120,0,*main[2:]))
    g.cpu.mem_write(eq+834,struct.pack("<2h",*main[:2]))
    assert [press(k) for k in (0,key,0x2000)]==[1,1,3] and press(0x2000,1)==0
    cb(2,actor,11)

status_api=g.get(api_for(g,b"paired::StatusV1",b"PST1"))
status_out=g.alloc(8)
def strike(joint,seed,extras=(),repeat=False):
    global serial,rolls
    serial+=1
    before=(g.get(eq+834),g.get(eq+804),fields())
    g.put(actor+9506,(seed//10)|((seed%10)<<16))
    g.put(hit+52,serial)
    g.put(group+4,2 if joint==3 else 1)
    g.put(bone,12 if joint==3 else joint)
    g.run(0x2acfb8,actor,hit+72,hit+80,0,0,0,0)
    g.run(0x11bad38,actor,hit,0,2)
    rolls=iter((i*65536+32768)//30 for i in extras)
    for probe in range(1+int(repeat)):
        events.clear()
        cb(5,actor,11,hit,1)
        g.cpu.mem_write(ele,struct.pack("<f",1.0))
        g.cpu.mem_write(phy,struct.pack("<f",0.5))
        cb(6,actor,hit,target,part,point,phy,ele)
        flags,n=g.get(hit+72),g.half(hit+80)
        statuses=dict(events)
        for bit,channel in [(1,11),(2,12),(4,13),(0x20000,15)]:
            if flags&bit:
                assert channel not in statuses
                statuses[channel]=n
        if g.run(status_api,actor,hit,status_out):
            assert struct.unpack("<3H",g.cpu.mem_read(status_out,6))==tuple(statuses.get(i,0) for i in (11,12,13))
        else:
            # A single primary attribute on its own hand bypasses the paired projection.
            assert joint in (8,12) and len(statuses)<=1 and not events
        raw_zone=(10 if flags&16 else 0)+(30 if flags&64 else 0)
        current=(statuses,flags&0x2f0,flt(ele)*n*raw_zone)
        if probe:
            assert current==result
        result=current
        cb(5,actor,11,hit,0)
        assert g.run(status_api,actor,hit,status_out)==0
        assert before==(g.get(eq+834),g.get(eq+804),fields())
    assert next(rolls,None) is None
    return result

# The two status positions cover all four outcomes, independently of hand.
ratio=flt(0x1624b68+16)/flt(0x1624b68+20)
yes,no=table.index(1),table.index(0)
for key,main_joint,other_joint in [(0x40,12,8),(0x10,8,12)]:
    for four in (True,False):
        if four:
            equip(key,(6,1,34,30),(3,7,40,22))
        else:
            equip(key,(3,7,40,22),(6,0,40,0))
        counts=[0]*4
        for seed in range(30):
            ok=table[seed]
            main=strike(main_joint,seed)
            other=strike(other_joint,seed)
            if four:
                assert main[:2]==({12:34} if ok else {},16) and abs(main[2]-300)<0.01,main
                assert other[:2]==({13:22} if ok else {},64) and abs(other[2]-1200)<0.01,other
            else:
                assert main[:2]==({13:22} if ok else {},64) and abs(main[2]-1200)<0.01,main
                assert other==({12:40} if ok else {},0,0),other
            for second in (yes,no):
                # Both layouts encounter poison first, then paralysis.
                expected={}
                if ok:expected[12]=23 if four else 28
                if table[second]:expected[13]=15
                for joint in (3,0):
                    statuses,bits,damage=strike(joint,seed,[second],repeat=seed==0)
                    assert statuses==expected,(key,joint,seed,second,statuses,expected)
                    assert bits==(80 if four else 64)
                    assert abs(damage-((1200+300*ratio)/2 if four else 600*ratio))<0.01,damage
                    counts[int(12 in statuses)+2*int(13 in statuses)]+=1
        assert counts==[40,20,40,20],counts
        print("Poison/fire + thunder/paralysis" if four else "Thunder/para + poison",key,"single, joint, unknown and independent rolls passed")
# Joint hits apply 70% even when only one poison roll succeeds.
equip(0x40,(6,0,34,0),(6,0,40,0))
for joint in (3,0):
    for first_gate,second_gate,total in [(no,no,0),(yes,no,28),(no,yes,23),(yes,yes,51)]:
        assert strike(joint,first_gate,[second_gate],True)[0]==({12:total} if total else {})
# Rounding each weapon separately would incorrectly give 46.
equip(0x40,(6,0,34,0),(6,0,34,0))
assert strike(3,yes,[yes])[0]=={12:47}
assert strike(12,yes)[0]==strike(8,yes)[0]=={12:34}
print("Joint poison 70%: 0, 28, 23, 51 and single rounding passed")
# Matching types in both slots combine independently.
equip(0x40,(6,7,34,22),(6,7,40,18))
assert strike(3,yes,[yes,yes,yes],True)[0]=={12:51,13:28}
assert strike(3,no,[yes,yes,no])[0]=={12:23,13:12}
assert strike(12,yes,[no])[0]=={12:34}
assert strike(12,no,[yes])[0]=={13:22}
# Four different ailments and four elemental lanes, including equal types.
equip(0x40,(6,7,34,22),(8,9,40,18))
assert strike(3,yes,[yes,yes,yes],True)[0]=={11:28,12:23,13:15,15:12}
equip(0x40,(1,3,30,40),(3,1,16,24))
assert abs(strike(12,no)[2]-1500)<0.01
assert abs(strike(8,no)[2]-720)<0.01
assert abs(strike(3,no)[2]-(1500*ratio+720)/2)<0.01
print("Four lanes: distinct ailments and repeated elements passed")
equip(0x40,(3,7,40,22),(6,0,40,0))

# Real melee page and 586574; isolate the attribute widgets from other UI.
g.cpu.hook_del(g.traps.pop(0x57f9bc))
g.cpu.hook_del(g.traps.pop(0xe3ff8))
details=[]
detail_stubs=[0x585910,0x5859f4,0x550570,0x585e98,0x586398,0x586ae0,0x56e808,0x56e6fc]
for addr in detail_stubs:
    g.stub(addr,lambda *_:0)
g.stub(0x56fde0,lambda ui,group,part,n:details.append((ui,group,part,n)))
for addr,values in [(0xdb984,[6,0]),(0xdba5c,[40,0])]:
    g.stub(g.originals[addr],lambda row,i,*_,values=values:values[i])
virtual(vt,184,lambda *_:0)
g.put(eq+838,18|(18<<16))
g.put(eq+336,120)
g.put(eq+342,3|(7<<16))
g.put(eq+346,18|(18<<16))
snapshot=bytes(g.cpu.mem_read(eq,1376))
assert g.run(0x57f468,panel,eq+24,0,eq,0,0x18000,0,0)==55
assert details==[(child,2,6,40)],details
assert not g.get(child+184) and bytes(g.cpu.mem_read(eq,1376))==snapshot
# Real Status Attack +2 applies to poison 40 on the private copy.
skills=g.alloc(1100)
g.put(skills+988+4*(78//32),1<<(78%32))
g.put(eq+396,skills)
g.put(eq+838,31|(22<<16))
snapshot=bytes(g.cpu.mem_read(eq,1376))
details.clear()
assert g.run(0x57f468,panel,eq+24,0,eq,0,0x18000,0,0)==55
assert details==[(child,2,6,49)],details
assert not g.get(child+184) and bytes(g.cpu.mem_read(eq,1376))==snapshot
for key in (0x10,0x40):
    for kinds,base,live,expected in [
        ((6,0),(40,0),(17,0),(49,0)),
        ((3,6),(30,40),(36,17),(36,49)),
        ((6,7),(40,40),(17,17),(49,49)),
    ]:
        equip(key,(*kinds,*base),(6,0,40,0))
        g.cpu.mem_write(eq+342,struct.pack("<4h",*kinds,*base))
        g.cpu.mem_write(eq+838,struct.pack("<2h",*live))
        snapshot=bytes(g.cpu.mem_read(eq,1376))
        details.clear()
        assert g.run(0x57f468,panel,eq+24,0,eq,0,0x18000,0,0)==55
        assert main_values[-1]==expected,(kinds,main_values[-1])
        assert details==[(child,2,6,49)] and g.get(panel+184)==eq
        assert bytes(g.cpu.mem_read(eq,1376))==snapshot and not g.get(child+184)
print("Both main hands: GU status detail, native bonus, mixed lanes and live stats preserved")
g.put(eq+396,0)
for addr in detail_stubs+[0x56fde0,g.originals[0xdb984],g.originals[0xdba5c]]:
    g.cpu.hook_del(g.traps.pop(addr))
print("Off-hand poison detail independent of primary attributes passed")
g.put(actor,old_actor_vt)
g.cpu.hook_del(g.traps.pop(0x283060))
g.cpu.mem_write(eq+800,struct.pack("<4h",120,0,30,0))
g.put(eq+834,1)
cb(8,actor)

# 718084 pre-commit interception and cancellation with a native box.
box,pad,player=g.alloc(1800),g.alloc(28000),g.alloc(3000)
g.put(0x188c670,pad)
g.put(0x1897f78,player)
g.stub(0x525878,lambda *_:0)
# Use the GU startup thread supplied by gu_replay.
g.put(box+88,2)
g.cpu.mem_write(box+394,bytes([10,10]))
g.put(box+136,3)
g.put(box+824,99)  # stale highlight must not replace the cursor
for fn,v in ((0xdb7e0,120),(0xdb88c,10),(0xdb900,7),(0xdb984,1),(0xdba5c,20)):
    g.stub(g.originals[fn],lambda *_,v=v:v)
def stub_commit(g):
    global window,labels,tints,icons,grid_panel
    # Empty cells close panels 3/4 via 65CC0C. No real GUI windows here.
    g.put(box+52,g.calloc(5,4))
    window,labels,tints,icons=g.alloc(200),[],[],[]
    grid_panel=g.alloc(160)
    g.put(grid_panel+88,box+372)
    def show(mode,text,*_):
        assert mode==0
        labels.append(g.string(text))
        g.put(window+24,1)
        return 1
    g.stub(0x65efd0,lambda *_:window)
    g.stub(0x65f190,show)
    g.stub(0x56e808,lambda _,group,part,text:labels.append(g.string(text)))
    g.stub(0x64c600,lambda *_:g.put(window+24,0))
    g.stub(0x65e580,lambda *_:0)
    def move(cur,buttons,*_):
        assert cur==box+372
        if buttons&0x20:g.cpu.mem_write(cur+20,bytes([g.cpu.mem_read(cur+20,1)[0]+1]))
        if buttons&0x100:g.cpu.mem_write(cur+24,bytes([1,0]))
    g.stub(g.originals.get(0x5530b8,0x5530b8),move)
    g.stub(0x56e6fc,lambda panel,group,cell,color:tints.append((group,cell,color)))
    g.stub(g.originals[0x56ea38],lambda panel,group,cell,row:icons.append(cell))
    # Replace only the renderer body, keeping the SDK and both GU prologues.
    g.cpu.mem_write(0x5b91f0,struct.pack("<II",0xe28dd044,0xe8bd8ff0))

    # Let GU run the original case 3 all the way to its equip call.
    g.stub(g.originals[0x144b68],lambda *_:0)
    g.stub(g.originals[0x143894],lambda save,_,slot,*args:save+28+44*slot)
    g.stub(0x54f260,lambda *_:0)
    g.stub(g.originals[0x144768],lambda _,i,*args:commits.append(i) or 1)
    g.stub(g.originals[0x72aa48],lambda *_:0)
    g.stub(0x227ba8,lambda *_:0)
    g.stub(g.originals[0x72ab38],lambda *_:0)
commits=[]
stub_commit(g)
# The unified SDK maps occupied cells when 718084 first enters this box.
other=next(i for i in range(7,22) if g.run(0xdaea4,i)==0)
g.put(save+32+44*2,other|(3<<16))
g.put(save+32+44*3,1|(3<<16))
g.put(save+32+44*101,category|(5<<16))
g.put(save+32+44*123,category|(3<<16))
def frame(key):
    g.put(pad+27644,key)
    return g.run(0x718084,box)
for key in (0,0x40,0x2000,0x4000):
    assert frame(key)==1
assert g.get(box+136)==0 and not commits
g.put(box+136,3)
assert g.get(window+24)==0
for key in (0,0x10,0x2000):
    assert frame(key)==1 and not commits
assert "先选的手为主手" in labels[-1] and "【右手】" in labels[-1]
assert g.get(window+24)==0 and g.get(box+136)==0
assert frame(0x2000)==1 and not commits
g.run(0x5b91e0,grid_panel)
assert [cell for group,cell,v in tints if group==12 and v==0xff303030]==[2,4,5],tints
assert icons==[3],icons
assert frame(0x20)==1 and g.get(box+824)==1
assert frame(0x20)==1 and g.get(box+824)==2
assert frame(0x2000)==1 and not commits
assert frame(0x100)==1 and g.get(box+824)==102
g.cpu.mem_write(box+392,bytes([1]))
assert frame(0x2000)==1 and g.get(box+824)==0 and g.half(box+396)==0
tints.clear()
g.run(0x5b91e0,grid_panel)
assert not tints
print("Native dialog, first-hand ownership, dim/disabled cells, paging and cleanup passed")
assert commits==[0]
assert g.get(box+136)==4
# A weapon on page two, row three and column four. The old highlight
# points at an empty cell. Double-hand confirmation must equip slot 123.
g.cpu.mem_write(box+392,bytes([3,2,10,10,1,0]))
g.put(box+136,3)
assert frame(0)==1 and g.get(box+136)==3 and commits==[0]
assert frame(0x2000)==1 and g.get(box+136)==4 and commits==[0,123]
g.put(save+32+44*123,other|(3<<16))
g.put(box+136,3)
assert frame(0)==1 and g.get(box+136)==4 and commits==[0,123,123]
print("GU case 3: cancel, single commit, page two cursor and non-DB pass-through passed")

if 0x146408 in g.hooks:
    from unicorn import UC_HOOK_CODE
    from gu_replay import REGS

    # A fresh controller binds its own draw panel. Keep the SDK's real
    # logical inventory active during both 718084 input and 5B91E0 drawing.
    box=g.calloc(1,1800)
    g.put(box+52,g.calloc(5,4))
    g.put(box+88,2)
    g.cpu.mem_write(box+394,bytes([10,10]))
    g.put(grid_panel+88,box+372)
    g.cpu.hook_del(g.traps.pop(0x65cb3c))
    g.stub(0x65cb3c,lambda owner,i,*_:grid_panel if owner==box and i==2 else 0)

    def in_grid(target,*args,first=save):
        # Replace one controller input with a GU call inside the SDK scope.
        def action(cpu,*_):
            for reg,value in zip(REGS,(first,*args)):
                cpu.reg_write(reg,value)
            cpu.reg_write(arm.UC_ARM_REG_PC,target)
        pc=g.trampolines[0x718084]
        handle=g.cpu.hook_add(UC_HOOK_CODE,action,begin=pc,end=pc)
        try:
            return g.run(0x718084,box)
        finally:
            g.cpu.hook_del(handle)

    def select_first(slot,key):
        commits.clear()
        labels.clear()
        g.cpu.mem_write(box+392,bytes([slot,0]))
        g.put(box+136,3)
        assert frame(0)==1 and labels and g.get(window+24)==1 and not commits, (slot,commits)
        assert frame(key)==1 and frame(0x2000)==1 and not commits
        assert g.get(box+136)==0 and g.get(box+824)==slot and not g.get(window+24)
        assert frame(0x2000)==1 and not commits  # Reject the same weapon.

    def assert_pair(hand,main,offhand):
        # The fixture records the native equip callback instead of writing an actor.
        assert commits==[main] and g.get(box+136)==4
        g.cpu.mem_write(g.get(0x1885b58)+132,struct.pack("<H",main))
        # Snapshot both in the projected controller and outside it.
        ids=(3,5)
        expected=(hand,main,offhand,ids[main],ids[offhand],0,0)
        assert in_grid(g.get(pair_api),first=stored)==1
        assert struct.unpack("<7I",g.cpu.mem_read(stored,28))==expected
        assert g.run(g.get(pair_api),stored)==1
        assert struct.unpack("<7I",g.cpu.mem_read(stored,28))==expected

    for physical,display in ((0,4),(1,5)):
        assert in_grid(0x143a14,0,physical,display)==1
        assert in_grid(0x14394c,0,0,display)==save+28+44*physical
    select_first(4,0x40)
    assert frame(0x20)==1 and g.get(box+824)==5
    assert frame(0x4000)==1 and not commits
    assert g.get(box+824)==4 and g.half(box+392)==4 and g.get(box+136)==0
    select_first(4,0x40)
    tints.clear()
    icons.clear()
    # Keep the grid's normal enabled filter. Only the main hand and the
    # two non-DB cells are dimmed. The enabled offhand needs no redraw.
    assert in_grid(0x14394c,0,0,4)==save+28
    assert in_grid(0x14394c,0,0,5)==save+72
    g.run(0x5b91e0,grid_panel)
    for layer in (12,13):
        assert [cell for group,cell,v in tints if group==layer and v==0xff303030]==[4,5,6],tints
    assert not icons,icons
    assert frame(0x20)==1 and frame(0x2000)==1 and g.get(box+824)==4
    assert_pair(1,0,1)
    # Display 0 is the offhand even though physical 0 is the main hand.
    assert in_grid(0x143a14,0,5,0)==1
    select_first(4,0x40)
    g.cpu.mem_write(box+392,bytes([0,0]))
    assert frame(0x2000)==1 and g.get(box+824)==4
    assert_pair(1,0,1)
    # Reverse the pairing: display 1 now holds physical 0.
    assert in_grid(0x143a14,0,4,1)==1
    select_first(0,0x10)
    g.cpu.mem_write(box+392,bytes([1,0]))
    assert frame(0x2000)==1 and g.get(box+824)==0
    assert_pair(2,1,0)
    print("SDK grid moves: mapped hands, cancellation, duplicate rejection, shading and DB01 passed")

cb(2,actor,0x10011)
cb(5,actor,0x10011,hit,1)
assert fields()==stock
cb(5,actor,0x10011,hit,0)
cb(8,actor)
# Reproduce the supplied tonfa_inversion ARM hook test with the registered
# type, actual GU entry and HTS group, without searching loaded NROs.
from verify_menu import register_weapon
data=json.loads(character_save({}))
data["data"]["inventory"]={"instances":{"1":{"equipment":4353,"upgrade":0}},"equipped":1,"sets":{}}
g=start(sdk,json.dumps(data).encode(),physical=True)
actor,eq,remote=hunters(g)
from unittest.mock import patch
# The shared registration fixture requests V8. Adapt only that fixture,
# leaving the actual plugin and runtime service lookups untouched.
with patch("verify_menu.api_for", lambda game, name, magic: registry_api(game)
           if name == b"mhgu::WeaponRegistryV8" else api_for(game, name, magic)):
    register_weapon(g,ident=17,style=17)
assert g.run(g.get(registry_api(g)+4)) == 0x10011
fight=physical_fixture.target(g,actor,remote)
invert,boxes,monster,state=fight.invert,fight.boxes,fight.monster,fight.state
# A mismatched descriptor must not dispatch through the service pointer.
for version in (b"9", b"8"):
    name=g.alloc(32)
    g.cpu.mem_write(name,b"mhgu::WeaponRegistryV"+version+b"\0")
    dt=g.run(0x7AEF68,g.run(0x7CBDB4,name,0xFFFFFFFF)&0x7FFFFFFF)
    if not dt: continue
    tag=g.get(dt+32)
    assert tag==int.from_bytes(b"WPN"+version,"little")
    g.put(dt+32,0)
    invert(7,0,actor,None)
    g.put(dt+32,tag)
    print("Rejected invalid tag and restored WPN"+version.decode())
    break
else:
    raise AssertionError("no registry")
invert(7,0,actor,65)
setting(1,False)
invert(7,0,actor,None)
rolls=iter([1,0])
g.stub(0x27c8f8,lambda *_: next(rolls))
assert [cb(3,actor,0x10011,-1,0) for _ in range(2)]==[1,0]
setting(1,True)
assert invert(7,0,actor,65)==68
assert invert(0,0,actor,20,hand=1)==21
assert invert(7,2,actor,None)==22
invert(7,0,remote,None)
g.put(boxes+12,9)
invert(7,0,actor,45)
invert(0,0,actor,None)
# SDK quest hunters receive their own cEquip copy (retail GS carrier).
g.put(actor+5060,eq)
g.put(eq+1236,0)
invert(7,0,actor,45)
g.put(eq+1236,11)
invert(7,0,actor,None)
# A projected Tonfa goes directly to the original equip operation.
# The projected record is only 44 bytes long.
box,pad,save=g.alloc(1800),g.alloc(28000),g.calloc(1,0x40000)
g.put(0x188c670,pad)
g.put(0x1856fe8,save)
g.put(box+88,2)
g.cpu.mem_write(box+394,bytes([10,10]))
g.put(box+136,3)
commits=[]
stub_commit(g)
unified = 0x146408 in g.hooks
if unified:
    # Start on a native dual blade. The registered Tonfa occupies logical
    # slot 0 and the SDK handles 144768 without calling GU's native body.
    equipped=g.get(registry_api(g)+4)
    g.put(save+32+44,category|(5<<16))
    assert g.run(0x144768,save,1,0)==1 and commits==[1]
    assert g.run(equipped)==11
    commits.clear()
else:
    # The older SDK keeps a separate box. Supply its projected records.
    record=g.alloc(88)
    for addr in (record,record+44):
        g.put(addr+4,0xffff0007)
        g.put(addr+28,4353)
        g.cpu.mem_write(addr+36,b"FZBX")
    g.stub(g.originals[0x14394c],lambda _,kind,page,slot:record+slot*44 if slot<2 and not page else 0)
assert frame(0)==1 and g.get(box+136)==4 and not labels and not g.get(window+24)
if unified:
    assert not commits and g.run(equipped)==0x10011
else:
    assert commits==[0]
print("Projected Tonfa passes through GU without paired dialog")
print("Integrated ARM inversion: short 20->65 and 65->20, disabled zones, long, peer and DB bypass passed")

if "--magnet" in sys.argv:
    # The actual Adam controller supplies MCU1; seed only the resource identity.
    magnet=ROOT.parent/"magnet-spike"
    base=0xa600000
    ex=g.load(magnet/"magnet_spike.nro",base)
    for event in ("forge_onLoad","forge_onInit"):
        g.run(ex[event],MANAGER)
    elf_path=magnet/"target/armv7a-none-eabi/release/libmagnet_spike.so"
    shapes,=[base+addr for name,addr in symbols(elf_path) if "CUT_SHAPES" in name]
    slash=g.alloc(16)
    g.put(shapes,slash)
    assert api_for(g,b"frontier::MagnetCutV1",b"MCU1")
    breaks=g.get(g.get(monster+30188)+104)
    for day,kind,stage,mode,shape,cut in (
        (True,1,0,2,slash,23),(False,1,0,2,slash,21),(True,2,0,2,slash,21),
        (True,1,1,2,slash,21),(True,1,0,1,slash,21),(True,1,0,2,0,21),
    ):
        setting(10,day)
        g.cpu.mem_write(breaks,struct.pack("<HHBB",1000,1,kind,0))
        g.cpu.mem_write(state+957,bytes([stage]))
        damage=invert(7,0,actor,None,shape=shape,kind=mode,cut=cut)
        assert damage==(24 if cut==23 else 22),damage
    print("MCU1 weapon day: 21->23 cut, DTT, stage, shape, mode and unchanged shared row passed")

start(sdk,reverse=True)
g=start(None)
actor,eq,remote=hunters(g)
g.put(eq+1236,11)
rolls=iter([1])
g.stub(0x27c8f8,lambda *_:next(rolls))
assert g.run(0x2ad288,actor,0xffffffff,0)==0 and next(rolls,None) is None
# Verify the ARM bridges against the original GU prologues. Stop at the
# first instruction after each trampoline, then use a fixture epilogue
# to check stack restoration and the return to the caller.
for origin,epilogue in [

    (0x16c0c0,[0xe24bd01c,0xe8bd8ff0]),
    (0x17885c,[0xecbd8b02,0xe8bd81f0]),
    (0x178030,[0xe28dd020,0xecbd8b08,0xe28dd004,0xe8bd8ff0]),
    (0x1748a8,[0xe28dd018,0xecbd8b04,0xe28dd004,0xe8bd8ff0]),
    (0x307f18,[0xe8bd81f0]),
]:
    code=[0xe3a00037]+epilogue
    g.cpu.mem_write(origin+16,struct.pack("<%dI"%len(code),*code))
    args=[remote,g.alloc(184),0,0,0,remote,0,0]
    if origin==0x307f18:args[0]=g.alloc(184)
    assert g.run(origin,*args)==55,hex(origin)
    assert g.cpu.reg_read(arm.UC_ARM_REG_SP)==STACK
for site in (0x29b8d4,0x27a864):
    g.cpu.reg_write(arm.UC_ARM_REG_R4,actor)
    g.run(site,until=site+8)
    assert g.cpu.reg_read(arm.UC_ARM_REG_SP)==STACK
print("All interior hook prologues and stack restoration passed")
for conflict in (0x57f558,0x2b76d4,0x281f00,0x2e0874,0x38aaf8,0x177508,0x6343c0,0x47b5a0,0x119aa68,0x2b8f98,0x3015f0,*sorted(azure_sites|scatter_sites)):
    start(None,conflict=conflict)
print("SDK last, standalone initialization and incompatible instruction fallback passed")

# DB01 is updated only on game save. An unsaved toggle must not revive
# the old pair on a cold boot, including an old choice with reversed hands.
for files, allow in [(None, True), (detached, False), (repaired, True)]:
    g=start(sdk,files=files)
    svc=api_for(g,b"paired::SaveV1",b"DB01")
    save=g.alloc(90000)
    g.put(0x1856fe8,save)
    g.put(0x1885b58,g.alloc(41000))
    g.put(0x1856b18,0)
    for i,code in enumerate((3,5)):
        g.put(save+32+44*i,category|(code<<16))
    for addr in (0xdb7e0,0xdb88c,0xdb900,0xdb984,0xdba5c):
        g.stub(g.originals[addr],lambda *_:1)
    g.stub(g.originals[0x14394c],lambda p,_,page,i:p+28+(page*100+i)*44)
    buf=g.alloc(28)
    for name in (b"OTHER",b"ADAM_TEST"):
        g.cpu.mem_write(g.get(0x1885b58)+1424,name+b"\0")
        g.run(g.paired_update,MANAGER)
        active=files is repaired and name==b"ADAM_TEST"
        assert bool(g.run(g.get(svc),buf))==active
        if active: assert struct.unpack("<7I",g.cpu.mem_read(buf,28))==(1,0,1,3,5,0,0)
    for hand in (2,1):
        g.cpu.mem_write(buf,struct.pack("<7I",hand,0,1,3,5,0,0))
        expected=allow and (files is None or hand==1)
        assert g.run(g.get(svc+4),buf)==expected
        assert g.run(g.get(svc),buf)==expected
print("ACF1 standalone save, wrong hunter, disabled, reload and old DB01 cold boot: legacy, detached, hand mismatch and new explicit selection passed")
