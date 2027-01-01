"""Run the packaged F1537 item with SDK ITM1, GU 1.4 and isolated in-memory saves."""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify import ROOT, SAVE, setup, gt, find_service, load, stream, save
from unicorn import arm_const as arm
from zipfile import ZipFile
ID=21537
g=setup()
def alloc(n):
    p=g.alloc(n)
    g.cpu.mem_write(p,bytes(n))
    return p
def stub(p,fn):
    if p in g.traps:g.cpu.hook_del(g.traps.pop(p))
    g.stub(p,fn)
def put8(p,v):g.cpu.mem_write(p,bytes([v]))
def half(p,v):g.cpu.mem_write(p,struct.pack('<H',v))
def byte(p):return g.cpu.mem_read(p,1)[0]
def reg(i,v):g.cpu.reg_write(arm.UC_ARM_REG_R0+i,v)
scene=alloc(512)
g.put(0x188ca48,scene)
put8(scene+165,8)
r=alloc(128)
data=alloc(8+2991*56)
g.put(data,56)
g.put(data+4,2991)
g.put(r+100,2991)
g.put(r+108,data+8)
g.put(g.item+28,r)
empty=alloc(128)
gmd=alloc(64)
g.put(0x18583ac,gmd)
g.put(g.item+56,gmd)
g.cpu.hook_del(g.traps.pop(0x194228))
stub(0x152960,lambda _,k,*a:r if k==56790 else (empty if k==56791 else gmd))
stub(0x1937c4,lambda *_:0)
stub(0x1938c4,lambda *_:0)
path="nativeNX/table/item/extra-items/f1537.json"
with ZipFile(ROOT/'dist/Adam-2-扩展道具.zip') as z:
    manifest=z.read("mods/Adam-2-扩展道具/romfs/"+path)
    assert manifest==(ROOT/"src/items/battle_return/item.json").read_bytes()
    assert z.read("mods/Adam-2-扩展道具/romfs/nativeNX/plugins/extra-items.nro")== (ROOT/"extra_items.nro").read_bytes()
g.files['app:/'+path]=manifest
gt(g,g.hooks[0x19355c],g.item)
api=find_service(g,b"mhgu::ItemRegistry",b"ITM1")
assert g.run(g.get(api+8),ID)==1,g.logs[-4:]
row=g.run(0x194228,g.item,ID)
assert g.get(row+8)==ID and bytes(g.cpu.mem_read(row+12,3))==bytes([0,4,3])
assert g.get(row+28)==50 and g.get(row+32)==500
assert bytes(g.cpu.mem_read(row+24,2))==bytes([27,3])
print('PASS SDK scan, retail row extension, icon, carry and prices')
shop=alloc(13200)
def listing(n):
    reg(4,shop)
    reg(6,shop+60)
    reg(7,n)
    g.run(0x72f100,until=0x72f108)
    return g.cpu.reg_read(arm.UC_ARM_REG_R1)
half(shop+174,77)
assert listing(1)==2 and g.half(shop+174)==77 and g.half(shop+176)==ID
assert listing(2)==2 and listing(256)==256
stub(0x561460,lambda *_:0)
assert g.run(0x72fa18,shop,ID,0,0)==500
load(g,bytes(9200))
wallet=g.get(0x1897f78)
g.put(wallet+36,1500)
half(shop+166,ID)
half(shop+1662,2)
put8(shop+132,1)
g.run(0x72f888,shop)
assert g.get(wallet+36)==500 and g.run(0x199048,g.box,ID)==2
assert stream(g)==bytes(9200)
save(g)
assert SAVE in g.files
print("PASS shop listing, duplicate and capacity, 2 x 500z purchase, exclusion from retail box")

mgr,stage,quest=alloc(41000),alloc(2048),alloc(1000)
g.put(0x1885b58,mgr)
g.put(0x18977a0,stage)
g.put(0x188ad90,quest)
g.put(0x1851fe0,0)
vt=alloc(2000)
actors=[alloc(16384) for _ in range(3)]
player,peer,peer2=actors
def vf(off,f):
    pc=alloc(16)
    g.put(vt+off,pc)
    stub(pc,f)
def change(a,item,delta,_):
    assert a==player and item==ID and delta==0xffffffff
    charges[0]-=1
charges=[3]
vf(20,lambda *_:0x1886bb8)
g.put(vt+1468,0x2f9238)
vf(784,lambda *_:0)
for func in (0x2a702c,0x283060,0x2a98ac,0x2a80e8):
    stub(func,lambda *_:0)
vf(864,change)
for i,a in enumerate(actors):
    g.put(a,vt)
    g.put(a+5068,int(i==0))
    half(a+5078,100)
    put8(a+4180,i+1)
    half(a+9504,ID)
    g.put(stage+904+(i+1)*4,alloc(256))
g.put(mgr+28,player)
put8(scene+73,1)
def reset():
    put8(scene+74,255)
    g.put(stage+420,1)
    charges[0]=3
reset()
stub(0x28813c,lambda *_:charges[0])
stub(0x3a5ed0,lambda *_:0)
args=alloc(64)
def select(item=ID):
    ok=g.run(0x2f80f8,player,args,args+2,args+4,args+8,item,args+12,args+16)
    return ok,g.half(args),g.half(args+2)
def finish(a=player):
    reg(4,a)
    reg(5,2)
    g.run(0x2d4008,until=0x2d404c)
    return charges[0],byte(scene+74),g.get(stage+420)

# Replay the actual GU startup field writes. Skip the map name formatter
# and resource lookup between the load of scene+74 and the copy to +201.
loader=alloc(256)
def spawn(area):
    reset()
    reg(5,area)
    reg(6,0x188ca48)
    g.run(0x6c03a0,until=0x6c03ac)
    reg(4,loader)
    g.run(0x6bdb08,scene,until=0x6bdb10)
    g.run(0x6bdb38,until=0x6bdb48)
    g.run(0x6bdfd0,loader,until=0x6be060)
    assert byte(scene+73)==byte(scene+74)==area
    put8(player+4180,area)

def end_transition():
    g.run(0x6a066c,until=0x6a0684)
    g.run(0x6a06fc,until=0x6a0710)
    assert byte(scene+74)==255 and g.get(stage+420)==1

spawn(0)
assert select()==(0,255,255) and finish()==(3,0,1)
g.put(mgr+32,peer)
for start in (0,1,3):
    spawn(start)
    result=select()
    assert result==(1,1,17),("first area",start,byte(scene+74),result)
    assert finish()==(2,2,3)
    assert finish()==(2,2,3)
    end_transition()
    assert select()==(1,1,17)

spawn(1)
for pending,flags in ((2,1),(1,3),(1,5),(1,9),(255,3),(1,0)):
    put8(scene+74,pending)
    g.put(stage+420,flags)
    assert select()==(0,255,255)
    assert finish()==(3,pending,flags)
spawn(1)
put8(player+4180,3)
assert select()==(0,255,255) and finish()==(3,1,1)
put8(player+4180,1)
g.put(mgr+32,0)
reset()
print("PASS quest-start camp/field, transition guards and post-transition use")
assert select()==(0,255,255)
assert finish()==(3,255,1)
g.put(mgr+32,peer)
put8(player+4180,0)
put8(scene+73,0)
assert select()==(1,1,17)
put8(player+4180,1)
put8(scene+73,1)
assert select()==(1,1,17),select()
assert finish(peer)==(3,255,1)
assert finish()==(2,2,3)
assert finish()==(2,2,3)
print("PASS no peers, remote actor, action 17, cross-area and duplicate prevention")
def entrance(area,source):
    obj=g.get(stage+904+area*4)
    link=alloc(64)
    g.put(obj+204,1)
    g.put(obj+216,alloc(8))
    g.put(g.get(obj+216),link)
    put8(link+32,7)
    put8(link+33,source)
    half(link+34,123)
    g.cpu.mem_write(link+16,struct.pack("<3f",45,6,78))
    return link
link1=entrance(1,3)
link2=entrance(2,1)
moved=[]
stub(0x227b3c,lambda *_:0)
vf(880,lambda actor,pt,yaw,area:moved.append((actor,struct.unpack('<3f',g.cpu.mem_read(pt,12)),yaw,area)))
vf(308,lambda *_:0)
spawn(1)
put8(peer+4180,1)
assert select()==(1,1,17)
assert finish()==(2,1,1)
assert moved.pop()==(player,(45.,6.,78.),123,1)
assert select()==(1,1,17)
reset()
put8(peer+4180,1)
assert select()==(1,1,17)
assert finish()==(2,255,1)
assert moved==[(player,(45.,6.,78.),123,1)],moved
assert g.get(player+11072)==g.get(player+5292)==0x41000000
print("PASS same area: authored entrance, native placement, one item removed")
reset()
put8(peer+4180,2)
assert select()==(1,1,17)
g.put(mgr+32,0)
assert finish()==(3,255,1)
g.put(mgr+32,peer)
for bad in (13,255,4):
    put8(peer+4180,bad)
    assert select()==(0,255,255)
    assert finish()==(3,255,1)
put8(peer+4180,2)
half(peer+5078,0)
assert finish()==(3,255,1)
half(peer+5078,100)
g.put(link2+16,0x7fc00000)
assert finish()==(3,255,1)
g.put(link2+16,0x42340000)
g.put(mgr+36,peer2)
put8(peer2+4180,1)
assert finish()==(2,2,3) and byte(scene+81)==7
reset()
put8(peer2+4180,3)
monsters=alloc(80)
g.put(0x1851fe0,monsters)
boss=alloc(48000)
status=alloc(1000)
g.put(monsters+28,boss)
g.put(boss+5160,status)
put8(boss+46585,1)
put8(boss+30290,1)
put8(boss+4180,3)
put8(status+416,1)
g.put(status+880,300)
stub(0x7e11c,lambda *_:0)
assert finish()==(2,3,3)
g.put(0x1851fe0,0)
reset()
stub(0x27c8f8,lambda *_:1)
assert finish()==(2,3,3)
reset()
half(player+9504,77)
assert select(77)==(1,1,17)
assert finish()==(3,255,7)
print('PASS disconnect, dead peer, bad area/entry, priority, tie and native Farcaster')
# Run the entire action handler from its first active frame, including
# the original smoke descriptor and normal animation completion branch.
spawn(1)
half(player+9504,ID)
g.put(mgr+36,0)
fx=[]
stub(0x49ae60,lambda *_:alloc(64))
stub(0x48c4f0,lambda _,p,*a:fx.append((g.get(p+4),g.get(p+8),g.get(p+12))))
stub(0x280c1c,lambda *_:1)
stub(0x950bcc,lambda *_:0)
stub(0x2b6e94,lambda *_:0)
g.put(player+4,17 | (1<<8))
g.run(0x2d36cc,player,2)
assert fx==[(20,11,player)] and charges[0]==3 and byte(scene+74)==1,fx
stub(0x280c1c,lambda *_:0)
stub(0x950bcc,lambda *_:1)
g.run(0x2d36cc,player,2)
assert (charges[0],byte(scene+74),byte(scene+81),g.get(stage+420))==(2,2,7,3)
print("PASS GU 2D36CC smoke 20/11 and deferred debit at action completion")

# GU accepts the request without changing its destination to camp. Skip
# the actual map load, reproducing the two scene bytes written in state 6.
controller=alloc(512)
stub(0x2f722c,lambda *_:0)
stub(0x279228,lambda *_:0)
g.run(0x69f9fc,controller,until=0x69faa8)
assert byte(controller+4)==1 and byte(scene+74)==2
put8(scene+75,1)
put8(scene+73,2)
stub(0x2779d8,lambda *_:0)
g.run(0x6a0bcc)
assert moved[-1]==(player,(45.,6.,78.),123,2),moved
put8(scene+73,1)
print("PASS GU quest transition accepted, destination kept and entry resolved")

# Real GU pouch lookup and removal. The actor's inventory callback
# forwards to the pouch, leaving the rest of the animation unchanged.
reset()
pouch=alloc(4096)
g.put(0x18584b8,pouch)
half(pouch+26,ID)
half(pouch+28,1)
g.cpu.hook_del(g.traps.pop(0x28813c))
thunk=alloc(16)
g.cpu.mem_write(thunk,struct.pack("<4I",0xe59f0000,0xe59ff000,pouch,0x19b7fc))
g.put(vt+864,thunk)
assert select()==(1,1,17)
g.run(0x2d36cc,player,2)
assert g.run(0x28813c,player,ID)==0 and byte(scene+74)==2
print('PASS native last-item pouch debit')
reset()
assert select()==(0,255,255)
assert g.run(0x199048,g.box,ID)==2
g.cpu.mem_write(g.box+26,bytes(9200))
load(g,bytes(9200))
assert g.run(0x199048,g.box,ID)==2
print('PASS SDK JSON reload')

# Verify retail Farcaster still pays on the original frame and forces camp.
half(player+9504,77)
half(pouch+26,77)
half(pouch+28,1)
# A minimal original row in the fixture's otherwise empty retail table.
native=g.get(r+108)+56*77
g.put(native+8,77)
put8(native+14,1)
put8(native+21,1)
stub(0x280c1c,lambda *_:1)
stub(0x950bcc,lambda *_:0)
g.run(0x2d36cc,player,2)
assert g.run(0x28813c,player,77)==0 and fx[-1]==(20,11,player)
stub(0x280c1c,lambda *_:0)
stub(0x950bcc,lambda *_:1)
g.run(0x2d36cc,player,2)
assert g.get(stage+420)==7
print("PASS retail Farcaster debit, smoke and force-camp flags")
