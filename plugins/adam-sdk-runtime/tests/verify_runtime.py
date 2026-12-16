"""Run GU 1.4 ELF, Adam NRO and optional clients in a new ARM machine per case."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import adam

PLUGINS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PLUGINS / "great-sword-extreme/tests"))
from verify_style import MANAGER, api_for, boot

ELF = (PLUGINS.parent / "mhgu/main.elf").read_bytes()
HOOK = 0xE3FF8
MENUS = (adam.LOBBY, adam.QUEST)
VT = (72, 148, 104, 120, 132)
OTHER = (100, 136, 140, 156, 176)

def game():
    g = boot(ELF, None, order=())
    g.put(adam.SAVE, MANAGER)
    return g

def nro(g, path, base):
    ex = g.load(path, base, {"mhgu_sdk_runtime_wait_for_host": lambda *_: 0})
    for fn in ("forge_onLoad", "forge_onInit", "forge_onUpdate"):
        if fn in ex:
            g.run(ex[fn], MANAGER)

def string(g, name):
    buf = name.encode() + bytes(1)
    p = g.alloc(len(buf))
    g.cpu.mem_write(p,buf)
    return p

def api(g):
    return api_for(g,b"adam::RuntimeV1",b"ADR1")

def table(g, offsets):
    return [g.get(vt+i) for vt,_ in MENUS for i in offsets]

def register(g,name="Test",order=5):
    label=string(g,name)
    return g.run(g.get(api(g)),order,label,label,0x66FE60)

def dormant():
    g=game()
    pristine=table(g, VT+OTHER)
    original_other=table(g,OTHER)
    adam.load(g)
    assert table(g, VT+OTHER)==pristine and not g.hooks
    first=api(g)
    nro(g,adam.PLUGIN,0x9D00000)
    assert api(g)==first
    assert table(g, VT+OTHER)==pristine and not g.hooks
    assert register(g)==1
    assert all(adam.BASE <= x < adam.BASE+adam.PLUGIN.stat().st_size for x in table(g, VT))
    assert not register(g)
    assert table(g,OTHER)==original_other
    assert not g.hooks
    for i in range(11,0,-1):
        assert register(g,f"Test {i}",i+5)
    for menu in MENUS:
        with adam.window(g,0,menu) as (press,owner,panel,text):
            assert press(adam.A)==1
            press()
            assert text[3,1]=="Test" and text[4,1]=="Test 1"
            press(adam.RIGHT)
            assert text[3,1]=="Test 8"
            press(adam.LEFT)
            assert text[3,1]=="Test"
            assert press(adam.B)==2
            assert press(adam.A)==1
            press()
            # Forced close invokes vtable+120 in window()'s finally block.
    print("Empty runtime, duplicate provider/row, sorted pages, direct main entry and forced exit passed")

def configs():
    g=game()
    adam.load(g)
    entry=api(g)
    load,store=g.get(entry+20),g.get(entry+24)
    key=string(g,"example")
    data=g.alloc(128)
    assert g.run(load,key,7,0,data)==0
    assert bytes(g.cpu.mem_read(data,128))==bytes(128)
    for i in range(3):
        g.put(data,i+42)
        assert g.run(store,key,7,i,data)==0
    for i in range(3):
        assert g.run(load,key,7,i,data)==0 and g.get(data)==i+42
    assert g.run(store,key,7,3,data)!=0
    assert g.run(store,string(g,"../"),3,1,data)!=0
    name="savedata:/adam-example-1.bin"
    g.files[name]=g.files[name][:20]
    assert g.run(load,key,7,1,data)!=0
    assert g.run(store,key,7,1,data)!=0 and len(g.files[name])==20
    assert not g.opened and not g.io_mount
    print("Three checked config slots, path validation and corrupt-file protection passed")

def expansion(which,fail=None):
    g=game()
    adam.load(g)
    assert register(g)
    vt,options=which
    owner=g.alloc(2160)
    size,per_page=(16,8) if which==adam.LOBBY else (13,7)
    g.put(owner,vt)
    allocated={}
    freed=[]
    def allocate(_,length,align,*args):
        assert align==16
        if len(allocated)==fail:
            return 0
        p=g.alloc(length+32)+16
        allocated[p]=length
        for addr in [p-16,p+length]:
            g.cpu.mem_write(addr,b"guard"*3)
        return p
    def release(_,addr,*args):
        assert addr in allocated and addr not in freed
        freed.append(addr)
    for off,stride in ((168,8),(192,12)):
        ptr=allocate(0,size*stride,16)
        g.put(owner+off,ptr)
        g.put(owner+off+4,size)
        if stride==12:
            for i in range(size):
                g.run(0x54F9C0,ptr+i*12)
    if fail=="capacity":
        g.put(owner+196,size-1)
    elif fail=="vtable":
        g.put(g.get(owner+192),0)
    heap,av=g.alloc(4),g.alloc(56)
    g.put(heap,av)
    g.stub(0x7AA47C,lambda *_:heap)
    for off,fn in ((28,allocate),(52,release)):
        f=g.alloc(4)
        g.stub(f,fn)
        g.put(av+off,f)
    g.run(0x54ED74, owner+216)
    g.stub((0x78F784 if which==adam.LOBBY else 0x677D0C),lambda *_:0)
    g.run(0x67006C, owner, per_page,1,size,3)
    before=bytes(g.cpu.mem_read(owner+168,80))
    g.run(g.get(vt+72),owner)
    if fail is not None:
        assert before==bytes(g.cpu.mem_read(owner+168,80))
        assert freed==list(allocated)[2:]
    else:
        assert freed==list(allocated)[:2]
        assert g.half(owner+236)==size+1
        g.run(0x67006C, owner, per_page,1,size,3)
        g.run(g.get(vt+72),owner)
        assert len(allocated)==4 and freed==list(allocated)[:2]
        rows=g.get(owner+168)
        assert g.string(g.get(rows+8*size+4))=="Adam模组设置"
        native_rows(g,owner,vt,options,size,per_page)
    for p,length in allocated.items():
        for addr in [p-16,p+length]:
            assert bytes(g.cpu.mem_read(addr,15))==b"guard"*3

def native_rows(g,owner,vt,options,size,per_page):
    names={}
    def label(_,kind,n,*args):
        if (kind,n) not in names:
            names[kind,n]=string(g,f"message {kind}-{n}")
        return names[kind,n]
    g.put(0x188AE38,g.alloc(4096))
    g.put(0x18977A0,g.alloc(512))
    for addr in [0x55BC4C,0x55BC7C]:
        g.stub(addr,label)
    for addr in (0x677840,0x25D484,0x3B9868,0x227BA8,0x2591F0,0x3AE744,0x561220,
                 0x3A9D20,0x3AE24C,0x2772C4,0x54533C,0x56E530,0x56E6FC,0x4EEB78):
        if addr not in g.traps:
            g.stub(addr,lambda *_:0)
    rows=g.get(owner+168)
    for _ in range(2):
        g.run(g.get(vt+148),owner)
        assert g.get(rows+8*options+4)==names[9,23]
        assert g.string(g.get(rows+8*size+4))=="Adam模组设置"
        assert g.run(g.get(vt+176),owner,options)==0
        assert g.run(g.get(vt+144),owner,size)==1
    groups=g.alloc(48)
    win,vtable=g.alloc(160),g.alloc(128)
    g.put(win,vtable)
    g.put(vtable+108,0x62C4D4)
    g.put(win+76,owner+216)
    g.put(win+84,owner+168)
    seen=[]
    g.stub(0x56E808,lambda win,i,c,msg:seen.append(g.string(msg)))
    for _ in range(size//per_page):
        assert g.run(0x54EE98,owner+216,adam.RIGHT)
    assert g.half(owner+232)==size//per_page
    g.run(0x62C62C,win,groups,groups,0,owner+168)
    assert seen[-1]=="Adam模组设置" and len(seen)==size%per_page+1,seen

def stats():
    for reverse in [False, True]:
        g=game()
        attempted=[]
        original=g.hook

        def record(ret,pc,target,saved):
            attempted.append(pc)
            return original(ret,pc,target,saved)

        g.hook=record
        adam.load(g)
        entry=api(g)
        skill,limit=g.alloc(4),g.alloc(4)
        callbacks=[(entry+8,skill),(entry+12,limit)]
        for ep,fn in callbacks[::-1] if reverse else callbacks:
            assert g.run(g.get(ep),fn)==1
            assert g.run(g.get(ep),fn)==0
        assert attempted==[HOOK]
        seen=[]
        calc=g.alloc(1500)
        actor=g.alloc(100)

        def first(c,a,trampoline,*_):
            assert (c,a,trampoline)==(calc,actor,g.trampolines[HOOK])
            g.put(calc+826,400)
            seen.append("skill")
            return 57

        def last(c,a,*_):
            assert (c,a)==(calc,actor) and g.half(c+826)==400
            g.put(c+826,300)
            seen.append("limit")

        g.stub(skill,first)
        g.stub(limit,last)
        assert g.run(HOOK,calc,actor)==57
        assert seen==["skill","limit"] and g.half(calc+826)==300
    g=game()
    adam.load(g)
    g.put(HOOK,0)
    assert g.run(g.get(api(g)+8),0x66FE60)==0 and HOOK not in g.hooks
    print("E3FF8 single install, duplicate registration, signature mismatch and skill/limit order passed")


def clients(sdk,balance):
    for reverse in [False,True]:
        g=game()
        nro(g,sdk,0x9000000)
        prev=table(g, VT+OTHER)
        if reverse:
            nro(g,balance,0x9800000)
            assert HOOK not in g.hooks and table(g, VT+OTHER)==prev
            adam.load(g)
        else:
            adam.load(g)
            nro(g,balance,0x9800000)
        assert HOOK in g.hooks
        for menu in MENUS:
            with adam.window(g,0,menu) as (press,owner,panel,text):
                assert press(adam.A)==1
                press()
                assert text[3,1]=="游戏平衡调整",text
                press(adam.A)
                assert text[13,3]=="游戏平衡调整"
                assert text[3,2]=="关"
                press(adam.A)
                press(adam.RIGHT)
                assert (text[3,2],text[4,2])==("固定值","400")
                press(adam.RIGHT)
                assert text[4,2]=="0%"
                press(adam.B)
                assert text[3,2]=="关"
                press(adam.B)
                assert text[13,3]=="Adam模组设置"
                assert press(adam.B)==2
    print("Standard SDK + balance before/after Adam passed")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--sdk",type=Path)
    p.add_argument("--balance",type=Path)
    args=p.parse_args()
    dormant()
    configs()
    stats()
    for menu in MENUS:
        for fail in (2,3,"capacity","vtable",None):
            expansion(menu,fail)
    print("Top rows, native pager and renderer, capacity checks, allocation rollback and repeat init passed")
    if args.balance:
        assert args.sdk
        clients(args.sdk,args.balance)
