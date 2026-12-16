"""Replay GU 1.4 ARM and installed SDK against in-memory saves only."""
import struct, sys
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent/'great-sword-extreme/tests'))
sys.path.insert(0,str(ROOT.parent/'adam-sdk-runtime/tests'))
sys.path.insert(0,str(ROOT.parent/'paired-weapons/tests'))
import adam
from verify_style import boot,select_character,save_character,MANAGER
from gu_replay import PLAYER
from verify_item_registry import find_service,pack_item_reg,alloc_cstr
ELF=(ROOT.parents[1]/'mhgu/main.elf').read_bytes()
SDK=Path(sys.argv[1])
SITES={0x3e643c,0x3e7608,0x199aec,0x199d6c,0x1990dc,0x19945c,0x199390,0x199048,0x1995b4,0x199934,0x1999b4,0x199830,0x19974c,0x1996d4,0x199e98,0x5b9d88,0x5530b8,0x5b8014,0x5b87fc}
SITES |= {0x72f100, 0x2f815c, 0x2d38a0, 0x2d4008, 0x2f9240, 0x2fafe4, 0x2d6700, 0x2d67a8}
SAVE='savedata:/item-vault-0.bin'
OLD='savedata:/itembox_999.bin'
def cells(raw):
    return list(struct.iter_unpack('<HH',raw))
def totals(raw):
    out=Counter()
    for i,n in cells(raw):
        if i:out[i]+=n
    return out
def gt(g,pc,*args,**kw):
    return g.run(pc,*args,count=65000000,**kw)
def setup(files=None,paired=False,plugin=ROOT/'extra_items.nro'):
    g=boot(ELF,None,order=())
    g.defer_creates=True
    g.files.update(files or {})
    g.cpu.hook_del(g.traps.pop(0x3e6434))
    g.stub(0x3e6444,g.save_update)
    g.grid_hooks=g.grid_hooks|SITES|{0x3e6434,0x199ae4,0x19a55c,0x1943d4}
    g.inline_hooks=g.inline_hooks|g.grid_hooks
    def load(path,addr):
        ex=g.load(path,addr,{"mhgu_sdk_runtime_wait_for_host":lambda *_:0})
        for name in ('forge_onLoad','forge_onInit'):g.run(ex[name],MANAGER)
        return ex
    load(SDK,0x9000000)
    if plugin is None:
        return g
    adam.load(g)
    if paired:
        import components
        components.load(g)
        load(ROOT.parent/'paired-weapons/paired_weapons.nro',0x9200000)
    before=set(g.hooks)
    assert not any(abs(x-y)<8 for x in before for y in SITES)
    ex=load(plugin,0x9400000)
    added=set(g.hooks)-before
    if added != SITES:
        # ITM1 installs its own hooks lazily on the first item. Measure
        # those on a separate SDK-only instance before comparing the union.
        provider=setup(plugin=None)
        initial=set(provider.hooks)
        custom(provider)
        sdk_items=set(provider.hooks)-initial
        assert not any(abs(x-y)<8 for x in sdk_items for y in SITES)
        assert added==SITES|(sdk_items-before),(added^SITES,g.logs)
    g.tick=ex['forge_onUpdate']
    g.box=g.alloc(30000)
    g.put(0x1858438,g.box)
    g.put(0x188c76c,MANAGER)
    g.put(PLAYER+2392,0x600000)
    g.stub(0x525878,lambda *_:3)
    g.item=g.alloc(10000)
    g.put(0x18583a8,g.item)
    g.rows=g.alloc(56*3000)
    g.stub(0x194228,lambda _,i,*a:g.rows+56*(i%3000))
    g.stub(0x4eeb78,lambda *_:0)
    g.stub(0x65f8c4,lambda *_:0x100)
    g.stub(0x65f914,lambda *_:0x200)
    return g
def load(g,raw,slot=0):
    g.cpu.mem_write(g.box+26,raw.ljust(9200,b'\0'))
    select_character(g,slot)
    gt(g,g.tick)
def raw(g):
    return bytes(g.cpu.mem_read(g.box+26,9200))
def stream(g):
    if not hasattr(g,'bits'):
        g.bits=[]
        g.stub(0x3df300,lambda _,val,bits,*a:g.bits.append((val,bits)))
        g.stub(0x3df378,lambda *_:0)
    g.bits.clear()
    before=raw(g)
    gt(g,0x3e75f8,0,g.alloc(64),until=0x3e7610)
    assert raw(g)==before and len(g.bits)==4600,(g.logs,len(g.bits))
    assert all(n<2991 and a==12 and qty<=99 and b==7 for (n,a),(qty,b) in zip(g.bits[::2],g.bits[1::2])),g.bits[:10]
    return struct.pack('<4600H',*(v for v,k in g.bits))
def save(g,ok=True,mode=2):
    original=g.run
    g.run=lambda pc,*args: original(pc,*args,count=65000000)
    try:save_character(g,success=ok,mode=mode)
    finally:g.run=original
def grid(g):
    panel,cur=g.alloc(180),g.alloc(64)
    g.panel=panel
    g.put(panel+92,g.alloc(164))
    g.put(panel+96,g.alloc(128))
    g.run(0x553030,cur)
    g.run(0x553a74,cur,2300,10,10,0,0)
    g.put(cur+16,3)
    g.run(0x5b9d88,panel,cur,0,1,0)
    return cur
def pair(g):
    svc=find_service(g,b'paired::SaveV1',b'DB01')
    h=g.alloc(41000)
    g.put(0x1885b58,h)
    save=g.alloc(90000)
    g.put(0x1856fe8,save)
    g.put(h+132,1)
    cat=next(i for i in range(7,22) if g.run(0xdaea4,i)==11)
    for i in [1,2]:g.put(save+32+44*i,cat|((i+2)<<16))
    for address in [0xdb7e0,0xdb88c,0xdb900,0xdb984,0xdba5c]:
        g.stub(address,lambda *_:1)
    g.stub(0x14394c,lambda p,_,page,i:p+28+(page*100+i)*44)
    buf=g.alloc(28)
    g.cpu.mem_write(buf,struct.pack('<7I',2,1,2,3,4,0,0))
    assert g.run(g.get(svc+4),buf)==1
    return svc,buf,save
def quantity_layout(g,panel,group,count,mark,anchor,old_x,y,width):
    # Simulate i_box.gui nodes, but execute GU's real position getter/setter.
    layout,groups,node,parts=[g.alloc(size) for size in (700,64,256,64)]
    g.put(panel+36,layout)
    g.put(layout+664,16)
    g.put(layout+248,groups)
    g.put(groups+4*group,node)
    g.put(node+216,parts)
    def part(i,x):
        addr=g.alloc(300)
        g.put(parts+4*i,addr)
        g.cpu.mem_write(addr+128,struct.pack('<ff',x,y))
        return addr
    num=part(count,anchor)
    symbol=part(mark,old_x)
    def check_mark(n):
        x,top=struct.unpack('<ff',g.cpu.mem_read(symbol+128,8))
        right=struct.unpack('<f',g.cpu.mem_read(num+128,4))[0]
        assert top==y and right==anchor and g.get(symbol+84)&0x20000
        assert right-len(str(n))*11-(x+width)==2,(group,n,right,x,top)
    return check_mark

def check():
    g=setup(paired=True)
    src=struct.pack('<HH',9,90)+bytes(199*4)+struct.pack('<HH',11,8)
    load(g,src)
    assert SAVE in g.files,g.logs
    assert g.half(grid(g)+26)==3
    api=find_service(g,b'item_vault::SectionsV1',b'IVS1')
    ext=g.alloc(12)
    g.cpu.mem_write(ext,b"future data!")
    assert g.run(g.get(api))==0
    assert g.run(g.get(api+8),123,ext,12)
    assert not g.run(g.get(api+8),int.from_bytes(b'DB01','little'),ext,12)
    initial=g.files[SAVE]
    assert g.run(0x1990dc,g.box,9,9910,0)==0
    assert cells(raw(g))[:2]==[(9,9999),(9,1)]
    assert g.run(0x199048,g.box,9)==10000
    assert g.run(0x199390,g.box,9)==9999
    g.run(0x199ae4,g.box)
    assert cells(g.cpu.mem_read(g.box+9226,12))==[(9,9999),(9,1),(11,8)]
    assert g.half(grid(g)+26)==3
    g.run(0x199d6c,g.box)
    assert g.half(grid(g)+26)==1
    assert totals(raw(g))=={9:10000,11:8}
    # Native detail call, verify the final values and color after GU's own clamp.
    panel=g.alloc(160)
    g.put(panel+84,2)
    labels,colors={},{}
    normal,red=0xffe6e6e6,0xff0000ff
    # Native 560E90 reads the GU palette initialized by sUI.
    g.put(0x18993e4,normal)
    g.put(0x18993f0,red)
    def number(p,group,part,n):
        labels[(group,part)]=n
    for address in [0x56e528,0x56e808,0x56e704,0x56e6a8,0x560d3c,0x18e4ec,0x56e530,0x545a40,0x545ac0,0xb84114]:
        g.stub(address,lambda *_:0)
    g.stub(0x56fde0,number)
    g.stub(0x56e6fc,lambda p,group,part,c:colors.__setitem__((group,part),c))
    g.put(g.rows+8,9)
    detail_mark=quantity_layout(g,panel,11,11,15,268,222,34,24)
    def detail(n,total,tint):
        labels.clear()
        colors.clear()
        g.run(0x5b87fc,panel,g.rows,0)
        assert (labels[(11,11)],labels[(11,12)])==(n,total),labels
        assert colors[(11,12)]==tint,colors
        detail_mark(n)
    detail(9999,9999,red)
    # Withdraw uses the regular grid (mode 1), not the mode 2 detail block.
    cur=grid(g)
    grid_mark=quantity_layout(g,g.panel,6,2,4,277,226,8,16)
    g.stub(0x56fc58,lambda *_:0)
    def withdraw(x,expected,tint):
        g.cpu.mem_write(cur+20,bytes([x,0]))
        g.put(g.rows+56*9+8,9)
        labels.clear()
        colors.clear()
        gt(g,0x5b8014,g.panel,0)
        assert (labels.get((6,2)),labels.get((6,3)))==expected,labels
        assert colors[(6,3)]==tint,colors
        grid_mark(expected[0])
    withdraw(0,(9999,9999),red)
    withdraw(1,(1,9999),red)
    assert g.run(0x199048,g.box,9)==10000
    assert g.run(0x19974c,g.box,9)==999
    assert g.run(0x1995b4,g.box,9,1)
    g.run(0x199d6c,g.box)
    withdraw(0,(9999,9999),normal)
    detail(9999,9999,normal)
    assert g.run(0x1995b4,g.box,9,8910)
    g.run(0x199d6c,g.box)
    withdraw(0,(1089,1089),normal)
    detail(1089,1089,normal)
    assert g.run(0x1990dc,g.box,9,8911,0)==0
    before=raw(g)
    for n in (5859,9,10,99,100,999,1000,5859,5859,1):
        g.cpu.mem_write(g.box+26,struct.pack('<HH',9,n).ljust(len(before),b'\0'))
        withdraw(0,(n,n),normal)
        detail(n,n,normal)
    g.cpu.mem_write(g.box+26,before)
    print('PASS GU Tex_x position, 1-4 digits, 5859, repeated draws and unchanged anchors')
    print('PASS GU grid and detail: 10000 -> red 9999, remainder 1, normal 9999 and 1089, shop cap')
    svc,buf,equip=pair(g)
    stream(g)
    save(g,False)
    assert g.files[SAVE]==initial,g.logs
    gu=stream(g)
    save(g,True,8)
    assert g.files[SAVE]!=initial and b'DB01' in g.files[SAVE],g.logs
    assert totals(gu)=={9:10000,11:8}
    load(g,bytes(9200),1)
    assert not g.run(g.get(svc),buf)
    load(g,gu)
    g.cpu.mem_write(ext,bytes(12))
    assert g.run(g.get(api+4),123,ext,12)==12
    assert bytes(g.cpu.mem_read(ext,12))==b'future data!'
    assert g.run(g.get(svc),buf) and struct.unpack('<7I',g.cpu.mem_read(buf,28))==(2,1,2,3,4,0,0)
    g.put(equip+32+88,0)
    load(g,gu)
    assert not g.run(g.get(svc),buf)
    print('PASS native grid, sort preview/cancel, split, GU failure/success, slots and paired DB restoration')


def custom(g):
    svc=find_service(g,b'mhgu::ItemRegistry',b'ITM1')
    s=alloc_cstr(g,'Vault')
    assert g.run(g.get(svc),pack_item_reg(g,item_id=5000,names=s,descriptions=s))==0
    assert g.run(g.get(svc+8),5000)==1
def large():
    g=setup()
    custom(g)
    seed=struct.pack('<4600H',*(v for i in range(1,2301) for v in (i,99)))
    load(g,seed)
    assert g.run(0x1990dc,g.box,5000,9999,0)==0
    assert g.run(0x199048,g.box,5000)==9999
    cur=grid(g)
    g.cpu.mem_write(cur+24,struct.pack('<H',22))
    g.run(0x5530b8,cur,0x200)
    page=g.half(cur+24)
    assert page<23 and g.half(g.box+26+400*page)==5000,(page,g.logs)
    g.run(0x199e00,g.box,page*100,4)
    assert g.half(g.box+26+16)==5000
    g.run(0x199e00,g.box,page*100,4)
    g.run(0x19956c,g.box,page*100,4)
    g.run(0x5530b8,cur,0x200)
    assert g.half(cur+24)==0
    assert g.run(0x199048,g.box,5000)==9995
    gu=stream(g)
    save(g,mode=11)
    assert gu==seed and b'DB01' not in g.files[SAVE]
    before=g.files[SAVE]
    g=setup({SAVE:before})
    load(g,gu)
    assert g.run(0x199048,g.box,5000)==0
    gu=stream(g)
    save(g)
    g=setup({SAVE:g.files[SAVE]})
    custom(g)
    load(g,gu)
    assert g.run(0x199048,g.box,5000)==9995,g.logs
    print('PASS registered item 5000, page 24, withdrawal, missing mod, reactivation and GU-only stream')
def migration(path):
    if path:
        old=(path/'itembox_999.bin').read_bytes()
        system=(path/'system').read_bytes()
        packed=int.from_bytes(system[0x18cf14:0x18cf14+5463],'little')
        gu=struct.pack('<4600H',*(v for i in range(2300) for v in ((packed>>(19*i))&4095,(packed>>(19*i+12))&127)))
    else:
        ids=list(range(1,1879))+[0]*422
        qty=[9999]*100+[128,256]+[1]*1776+[0]*422
        old=struct.pack('<4s4I4600H',b'IBX2',3,2300,0,123,*ids,*qty)+bytes(18408)
        gu=b''.join(struct.pack('<HH',i,n%128) for i,n in zip(ids,qty))
    source=next(r for r in struct.iter_unpack('<I4600H',old[16:]) if r[0])
    orig=b''.join(struct.pack('<HH',x,y) for x,y in zip(source[1:2301],source[2301:]))
    g=setup({OLD:old})
    load(g,gu)
    assert raw(g)==orig and g.files[OLD]==old,g.logs
    assert g.half(grid(g)+26)==(max(i for i,x in enumerate(cells(orig)) if x[0])//100+1)
    gt(g,0x199ae4,g.box)
    gt(g,0x199d6c,g.box)
    assert totals(raw(g))==totals(orig)
    pages=g.half(grid(g)+26)
    clean=stream(g)
    save(g,mode=3)
    assert set(totals(clean))==set(totals(orig))
    assert len([1 for i,n in cells(clean) if i])==2200
    assert g.files[OLD]==old
    g=setup({SAVE:g.files[SAVE],OLD:old})
    item,num=cells(clean)[0]
    changed=struct.pack('<HH',item,num-1) if num>1 else bytes(4)
    changed+=clean[4:-4]+struct.pack('<HH',item,9)
    load(g,changed)
    want=totals(orig)
    want[item]+=8
    assert totals(raw(g))==want,(g.logs,totals(raw(g))-want)
    stream(g)
    save(g,mode=6)
    g=setup({SAVE:g.files[SAVE],OLD:old})
    offset=16+4*struct.unpack_from('<I',g.files[SAVE],8)[0]
    load(g,g.files[SAVE][offset:offset+9200])
    assert totals(raw(g))==want
    print('PASS IBX2',len(totals(orig)), 'IDs',sum(totals(orig).values()),'items',pages,'sorted pages; uninstall delta applied exactly once')
    g=setup({OLD:old})
    load(g,changed)
    assert SAVE in g.files and raw(g)==changed and g.files[OLD]==old,g.logs
    assert b'IBX2' not in g.files[SAVE]
    print('PASS mismatched IBX2 kept, GU inventory imported')

def fallback():
    packed=struct.pack('<HH',9,7).ljust(9200,b'\0')
    live=struct.pack('<HH',9,8).ljust(9200,b'\0')
    row=struct.pack('<I',123)+struct.pack('<H',9).ljust(4600,b'\0')+struct.pack('<H',135).ljust(4600,b'\0')
    header=struct.pack('<4sIII',b'IBX2',3,2300,0)
    old=header+row+bytes(18408)
    duplicate=header+row+struct.pack('<I',456)+row[4:]+bytes(9204)
    for b in (duplicate,old[:5],old+b'!',b'XXXX'+old[4:]):
        g=setup({OLD:b})
        load(g,packed)
        assert raw(g)==packed and g.files[OLD]==b and SAVE in g.files,g.logs
        assert b'IBX2' not in g.files[SAVE] and not any('[vault] error=' in msg for _,msg in g.logs)
    g=setup({OLD:old})
    load(g,live)
    assert g.run(0x199048,g.box,9)==8 and SAVE in g.files,g.logs
    assert g.run(0x1990dc,g.box,9,200,0)==1
    native=stream(g)
    save(g)
    assert totals(native)=={9:208} and g.files[OLD]==old
    g=setup(dict(g.files))
    load(g,native)
    assert g.run(0x199048,g.box,9)==208
    load(g,packed,1)
    assert g.run(0x199048,g.box,9)==135 and g.files[OLD]==old,g.logs
    load(g,packed,2)
    assert g.run(0x199048,g.box,9)==7 and g.files[OLD]==old,g.logs
    print('PASS ambiguous, short, oversized and invalid IBX2, save/reload, cross-slot claim isolation')
def failures():
    g=setup()
    h=g.alloc(41000)
    g.put(0x1885b58,h)
    g.cpu.mem_write(h+1424,b'A')
    src=struct.pack('<HH',10,19)
    load(g,src)
    initial=g.files[SAVE]
    g.cpu.mem_write(h+1424,b'B')
    load(g,src)
    api=find_service(g,b'item_vault::SectionsV1',b'IVS1')
    assert g.run(g.get(api))==0xffffffff and g.files[SAVE]==initial
    g.cpu.mem_write(h+1424,b'A')
    load(g,src)
    g.run(0x1990dc,g.box,10,9999,0)
    g.fs_failures["write"]=0x402
    stream(g)
    assert g.files[SAVE]==initial
    gu=stream(g)
    save(g,mode=10)
    assert g.files[SAVE]!=initial
    g.files[SAVE]=g.files[SAVE][:-4]
    load(g,gu)
    assert g.run(g.get(api))==0xffffffff
    g=setup()
    load(g,src)
    g.run(0x1990dc,g.box,10,200,0)
    gu=stream(g)
    # Simulate a process exit between a successful GU write and final rename.
    g=setup(dict(g.files))
    load(g,gu)
    assert g.run(0x199048,g.box,10)==219 and "savedata:/item-vault-0.pending" not in g.files
    print('PASS name mismatch, short file, failed staging, retry and interrupted promotion')
if __name__=='__main__':
    fallback()
    check()
    failures()
    large()
    migration(Path(sys.argv[2]) if len(sys.argv)>2 else None)
