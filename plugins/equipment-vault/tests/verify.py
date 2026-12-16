"""ARM/Unicorn integration with stock GU 1.4, actual NROs, in-memory saves."""
import sys
import struct
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent/'great-sword-extreme/tests'))
sys.path.insert(0, str(ROOT.parent/'adam-sdk-runtime/tests'))
from verify_style import boot, MANAGER, select_character, save_character
import adam

SITES = {0x146408,0x146424,0x1474fc,0x146ba0,0x147f94,0x148044,0x147e10,
         0x147ed8,0x7182f4,0x146cc0,0x147258,
         0x1480bc,0x146568,0x3e6448,0x143a1c,0x1424f4,0x1436c0}
PARENTS = {0x146cb8,0x147250,0x1480b4,0x146560,0x143a14,0x1424ec,0x3e6434}
NRO = ROOT/'equipment_vault.nro'
FILE = 'savedata:/equipment-vault-0.bin'

def setup(reverse=False,items=False,broken=False):
    g = boot((ROOT.parents[1]/'mhgu/main.elf').read_bytes(),None,order=())
    g.defer_creates=True
    g.cpu.hook_del(g.traps.pop(0x3e6434))
    # Execute GU dispatch (including its real jump table), mock only the mode handlers.
    for mode in [0,1,2,3,4,5,6,8,10,11]:
        addr = (0x3e6458+g.get(0x3e6458+mode*4)) & 0xffffffff
        if addr not in g.traps:g.stub(addr,g.save_update)
    g.grid_hooks=g.grid_hooks|SITES|PARENTS|{0x3e643c}
    g.inline_hooks=g.inline_hooks|g.grid_hooks
    g.put(0x188c76c,MANAGER)
    g.save = g.alloc(320000)
    g.put(0x1856fe8,g.save)
    g.put(0x1885b58,g.alloc(9000))
    g.stock = g.save+254028
    for i in range(40):
        g.cpu.mem_write(g.stock+i*136+42,b'\xff'*14)
    def load(path,base):
        ex=g.load(path,base,{"mhgu_sdk_runtime_wait_for_host":lambda *_:0})
        for name in ('forge_onLoad','forge_onInit'):g.run(ex[name],MANAGER)
        return ex
    if broken:g.put(0x146408,0)
    if reverse: ex=load(NRO,0x9400000)
    load(Path(sys.argv[1]),0x9000000)
    adam.load(g)
    if items:load(ROOT.parent/'extra-items/extra_items.nro',0x9600000)
    if not reverse:ex=load(NRO,0x9400000)
    g.tick=ex['forge_onUpdate']
    if broken:
        assert not SITES.intersection(g.hooks)
        return g
    assert SITES <= g.hooks.keys(),(SITES-g.hooks.keys(),g.logs)
    assert all(abs(x-y)>=8 for x in SITES for y in set(g.hooks)-SITES)
    return g

def load_char(g,slot=0):
    select_character(g,slot)
    g.run(g.tick)
    assert not g.io_mount and not g.opened

def test():
    mod = 'Adam-2-装备箱与装备组合'
    rel = f'{mod}/romfs/nativeNX/plugins/equipment-vault.nro'
    with ZipFile(ROOT/'dist'/(mod+'.zip')) as z:
        assert z.namelist()==['mods/'+rel,'使用说明.md']
        assert z.read('mods/'+rel)==(ROOT/'dist'/rel).read_bytes()==NRO.read_bytes()
    g=setup()
    load_char(g)
    def ptr(i):return g.run(0x146408,g.save,i)
    assert ptr(39)==g.stock+39*136
    assert ptr(40) and ptr(40)!=g.stock+40*136,(g.logs,g.files)
    assert ptr(65528)==0
    name=g.alloc(50)
    g.cpu.mem_write(name,b'New Loadout\0')
    g.run(0x148044,g.save,0,40,name)
    assert g.run(0x147f94,g.save,0,40)==1
    assert g.run(0x146ba0,g.save,0,40)==0
    g.cpu.mem_write(ptr(40)+42,struct.pack('<H',5))
    pre=bytes(g.cpu.mem_read(g.stock,5440))
    assert g.run(0x146ba0,g.save,0,40)==1
    assert g.run(0x147e10,g.save,0)==1
    g.run(0x1480b4,g.save,0,40,48)
    assert g.run(0x146ba0,g.save,0,48)==1 and g.half(ptr(40)+42)==65535
    assert bytes(g.cpu.mem_read(g.stock,5440))==pre
    save_character(g)
    assert FILE in g.files,(g.files.keys(),g.logs)
    first=g.files[FILE]
    g.run(0x147250,g.save,48)
    assert g.half(ptr(48)+42)==65535
    save_character(g,success=False)
    assert g.files[FILE]==first
    load_char(g,1)
    assert g.half(ptr(48)+42)==65535
    load_char(g,0)
    assert g.half(ptr(48)+42)==5 and bytes(g.cpu.mem_read(ptr(48),11))==b'New Loadout'
    g.put(g.save+32+5*44,0x10007)
    load_char(g)
    assert ptr(40)==0
    save_character(g)
    assert g.files[FILE]==first
    g.put(g.save+32+5*44,0)
    manager=g.get(0x1885b58)
    g.put(manager+1424,123)
    load_char(g)
    assert ptr(40)==0
    g.put(manager+1424,0)
    load_char(g)
    assert g.half(ptr(48)+42)==5
    g.run(0x147250,g.save,48)
    g.fs_failures["write"]=0x402
    save_character(g,mode=8)
    assert g.files[FILE]==first and any('equipment-vault' in str(x) and 'save slot' in str(x) for x in g.logs),g.logs
    save_character(g,mode=3)
    assert g.files[FILE]!=first and g.files[FILE[:-3]+'bak']==first
    load_char(g)
    assert g.half(ptr(48)+42)==65535
    g.files[FILE]=b'bad'
    load_char(g)
    assert ptr(40)==0
    save_character(g)
    assert g.files[FILE]==b'bad'
    print('PASS lookup, rename, swap, delete, load, slots, failed save and corrupt data')
    for other in [setup(reverse=True),setup(items=True),setup(reverse=True,items=True)]:
        load_char(other)
        record=other.run(0x146408,other.save,49)
        assert record
        other.cpu.mem_write(record+42,struct.pack('<H',4))
        save_character(other,mode=10)
        load_char(other)
        assert other.half(other.run(0x146408,other.save,49)+42)==4
    setup(broken=True)
    print('PASS reverse order, item-vault co-load, signature fallback and ZIP')

def native():
    from verify_style import hunters
    g=setup()
    actor,eq,_=hunters(g)
    load_char(g)
    def stub(addr,fn):
        if addr in g.traps:g.cpu.hook_del(g.traps.pop(addr))
        g.stub(addr,fn)
    def val(addr,v=0):stub(addr,lambda *_:v)
    g.put(0x1897f78,g.alloc(4000))
    val(0x525878,0)
    val(0x276278,actor)
    val(0x2772c4,actor)
    val(0x275a30,eq)
    val(0x277454,eq)
    worn=[2,7,9,11,13,15,17]
    stub(0xe100c,lambda _,k,*a:worn[k])
    for x in [0xdb568,0x26f3e0,0x26f194,0xe79c8,0xe7a6c,0x65cb3c,0x718a0c,0x65e5bc,
              0x4eeb78,0x65e794,0x65e874,0x65ea84,0x718934,0x54f260,0x65cbe8,0x65cc0c]:
        val(x)
    stub(0x13efe3c,lambda d,p,n,*_:g.cpu.mem_write(d,bytes(g.cpu.mem_read(p,n)).split(b'\0')[0].ljust(n,b'\0')) or d)
    stub(0x13effa4,lambda x,y,*_:int(g.string(x)!=g.string(y)))
    msg=g.alloc(44)
    g.cpu.mem_write(msg,b'---\0')
    val(0x55bc4c,msg)
    val(0x65f8c4,0x100)
    val(0x65f914,0x200)
    val(0x54fd94,1)
    val(g.originals[0x72d3d8])
    ui,pad=g.alloc(6000),g.alloc(28000)
    g.put(0x188c670,pad)
    g.put(ui+92,2)
    g.put(ui+140,1)
    g.put(ui+736,3)
    g.cpu.mem_write(ui+740,struct.pack('<4B4H',0,0,1,8,4,5,40,1))
    import unicorn,collections
    hist=collections.deque(maxlen=25)
    g.cpu.hook_add(unicorn.UC_HOOK_BLOCK,lambda c,p,*_:hist.append(hex(p)))
    def press(k):
        g.put(pad+27644,k)
        try:return g.run(0x7182f4,ui)
        except Exception:print(hist);raise
    press(0x200)
    assert g.half(ui+746)==5 and g.half(ui+744)==0
    g.cpu.mem_write(g.stock+136*39+42,b'\x01\0')
    before=bytes(g.cpu.mem_read(g.stock,5440+68))
    g.cpu.mem_write(ui+744,b'\x04\0')
    press(0x200)
    assert g.half(ui+744)==5 and g.half(ui+746)==6 and g.half(ui+748)==48
    press(0x2000)
    assert g.get(ui+144)==1
    press(0x2000)
    rec=g.run(0x146408,g.save,40)
    assert struct.unpack('<7H',g.cpu.mem_read(rec+42,14))==tuple(worn)
    assert bytes(g.cpu.mem_read(g.stock,5440+68))==before
    assert g.run(0x146cb8,g.save,47)==1
    press(0x200)
    assert g.half(ui+744)==6 and g.half(ui+746)==7
    press(0x100)
    assert g.half(ui+744)==5
    assert g.run(0x146cb8,g.save,65527)==1
    press(0)
    assert g.half(ui+746)==8191 and g.half(ui+748)==65528
    for x in [0x19aa88,0x19aab0,0x19aac4,0x1453b0,0xdb66c,0x26f958,0xe79b4,
              0xe7a20,0x26e50c,0x26e600,0x27697c,0xdaea4]:
        val(x)
    stub(0x26e354,lambda p,*_:p)
    applied=[]
    stub(0x26eaa8,lambda _,slot,*a:applied.append(slot))
    assert g.run(0x146424,g.save,40)==1
    g.run(0x146560,g.save,40)
    assert applied==worn,(applied,worn)
    assert bytes(g.cpu.mem_read(g.stock,5440+68))==before
    # Exercise close and check that the same item-set cursor is safe to reuse.
    menu=g.alloc(320)
    val(0x65cb3c,menu)
    for pc in (0x65cba0,0x65cbc4,0x65e580):val(pc)
    g.put(ui+140,2)
    g.put(ui+144,1)
    g.put(ui+844,39)
    press(0x2000)
    assert g.get(ui+144)==1 and bytes(g.cpu.mem_read(g.stock,5440+68))==before
    g.put(ui+140,1)
    g.put(ui+144,0)
    press(0x4000)
    assert g.get(ui+92)==1 and g.half(ui+746)==5 and g.half(ui+748)==40
    # Stock swap actually moves two 44-byte records. Use the native inverse
    # permutation for sort; replace only allocation, copying and actor refresh.
    val(0x277454)
    stub(0xdaba4,lambda p,*_:p)
    val(0xdad24)
    def copy(dst,src,*_):
        g.cpu.mem_write(dst+4,bytes(g.cpu.mem_read(src+4,36)))
        return dst
    stub(0xdadf0,copy)
    for i in worn:g.put(g.save+32+44*i,7|(i<<16))
    assert g.run(0x143a14,g.save,0,7,42)==1
    assert g.half(rec+44)==42 and g.half(g.save+34+44*42)==7
    assert g.run(0x143a14,g.save,0,7,55)==0
    assert g.half(rec+44)==42
    heap,vt,alloc,release,query,block=[g.alloc(n) for n in [48,100,4,4,4,560]]
    g.put(0x18a6364,heap)
    g.put(heap,vt)
    g.put(g.save,vt)
    g.put(vt+32,alloc)
    g.put(vt+52,release)
    g.put(vt+20,query)
    val(alloc,block)
    val(release)
    val(query,heap)
    val(0x149ae0)
    val(0xdac14)
    stub(0x13eff08,lambda p,c,n,*_:g.cpu.mem_write(p,bytes([c&255])*n) or p)
    for dst in range(2000):
        src=42 if dst==15 else 15 if dst==42 else dst
        g.put(g.save+220032+8*dst,src)
        copy(g.save+132028+44*dst,g.save+28+44*src)
    try:g.run(0x1424ec,g.save,0,count=12000000)
    except Exception:print(hist);raise
    assert g.half(rec+44)==15 and g.half(rec+52)==42
    assert g.half(g.save+34+44*15)==7
    g.run(0x1436c0,g.save,0,15)
    assert g.run(0x146ba0,g.save,0,40)==0
    # Both SDK and GU must continue to use their own physical paths below 40.
    assert g.run(0x146cb8,g.save,1)==1
    assert g.half(g.stock+136+42)==2
    g.run(0x1480b4,g.save,0,1,3)
    assert g.half(g.stock+136*3+42)==2
    g.run(0x147250,g.save,3)
    assert g.half(g.stock+136*3+42)==65535
    assert g.run(0x146408,g.save,3)==g.stock+136*3
    import json
    from verify_menu import register_weapon
    from verify_style import SAVE, character_save
    _,grant,_,_=register_weapon(g)
    data=json.loads(character_save({}))
    data['data']['inventory']={'instances':{str(i):{'equipment':4097,'upgrade':0} for i in (1,2)},
                               'equipped':1,'sets':{},'decorations':{}}
    g.files[SAVE]=json.dumps(data).encode()
    load_char(g)
    assert g.run(0x146cb8,g.save,41)==1
    save_character(g)
    assert struct.unpack_from('<I',g.files[FILE],48)[0]==1
    data['data']['inventory']['equipped']=2
    g.files[SAVE]=json.dumps(data).encode()
    load_char(g)
    assert g.run(0x146424,g.save,41)==0
    old=applied.copy()
    g.run(0x146560,g.save,41)
    assert applied==old
    for i in range(3,129):assert g.run(grant,4097)==i
    assert not g.run(grant,4097)
    print('PASS same definition / different instance blocked, SDK cap unchanged')
    print('PASS retail SDK register, swap and delete')
    print('PASS exit, cross-boundary protection, native move/sort, sale reference invalidation')
    print('PASS GU 5 -> 6 -> 7 pages, wrap, registration, apply and last slot, retail bytes intact')

if __name__=='__main__':
    native()
    test()
