"""Replay GU 1.4 ARM and installed SDK against in-memory saves only."""
import struct, sys
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
sys.path.insert(0,str(ROOT.parent/'great-sword-extreme/tests'))
sys.path.insert(0,str(ROOT.parent/'adam-sdk-runtime/tests'))
sys.path.insert(0,str(ROOT.parent/'paired-weapons/tests'))
import adam
from verify_style import boot,save_character,MANAGER
from gu_replay import PLAYER
from verify_item_registry import find_service,pack_item_reg,alloc_cstr
ELF=(ROOT.parents[1]/'mhgu/main.elf').read_bytes()
SDK=Path(sys.argv[1])
SITES = {0x72F100, 0x2F815C, 0x2D38A0, 0x2D4008, 0x2F9240, 0x2FAFE4, 0x2D6714, 0x2D67B0}
SAVE = "savedata:/mhgu-sdk-0.json"
UPDATE = 0x3E6434
LOAD = 0x19A4EC
BOX_HOOKS = {
    0x19A55C, LOAD, 0x1990DC, 0x19945C, 0x1995B4, 0x199048, 0x199390,
    0x199934, 0x1999B4, 0x1996D4, 0x199A58, 0x198F44, 0x198F90, 0x198FE8,
    0x19974C, 0x199830, 0x199AE4, 0x199D6C, 0x199E98, 0x5530B8, 0x5B9D88,
    0x5B8014, 0x5B87FC, 0x1943D4,
}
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
    g.grid_hooks = g.grid_hooks | SITES | BOX_HOOKS
    g.inline_hooks = g.inline_hooks | g.grid_hooks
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
        load(ROOT.parent/'paired-weapons/paired_weapons.nro',0x9300000)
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
    assert "forge_onUpdate" not in ex
    g.expanded = 0x1990dc in before
    g.put(0x18584B8, g.alloc(1024))
    g.put(PLAYER + 13844, 7)
    g.put(MANAGER + 40, g.alloc(32))
    g.box=g.alloc(30000)
    g.put(0x1858438,g.box)
    g.put(0x188c76c,MANAGER)
    g.put(PLAYER+2392,0x600000)
    g.stub(0x525878,lambda *_:3)
    g.item=g.alloc(10000)
    g.put(0x18583a8,g.item)
    table = g.alloc(128)
    block = g.alloc(8 + 56 * 2991)
    g.put(g.item + 28, table)
    g.put(table + 100, 2991)
    g.put(table + 108, block + 8)
    g.put(block, 56)
    g.put(block + 4, 2991)
    g.rows = block + 8
    g.stub(0x194228, lambda _, i, *a: g.rows + 56 * (i % 2991))
    g.stub(0x3DF1B8, lambda _, limit, *a: 12 if limit == 2991 else 7)
    g.stub(0x3DF22C, lambda *_: next(g.incoming))
    g.stub(0x3DF2A8, lambda *_: 0)
    g.stub(0x4eeb78,lambda *_:0)
    g.stub(0x65f8c4,lambda *_:0x100)
    g.stub(0x65f914,lambda *_:0x200)
    return g
def load(g,raw,slot=0):
    # GU reads the box during character selection, before SDK sidecar restore.
    g.incoming = iter(struct.unpack("<4600H", raw.ljust(9200, bytes(1))))
    g.cpu.mem_write(g.get(MANAGER + 40) + 7, bytes([slot]))
    g.put(MANAGER + 56, 1)
    g.put(MANAGER + 60, 14)
    g.put(MANAGER + 64, slot)
    g.cpu.hook_del(g.traps.pop(UPDATE))
    words = (
        0xE92D4010, 0xE1A04000, 0xE59F0014, 0xE3A01000,
        0xEB000000 | (((LOAD - (UPDATE + 24)) // 4) & 0xFFFFFF),
        0xE3A00011, 0xE584003C, 0xE8BD8010, 0, g.box,
    )
    g.cpu.mem_write(UPDATE, struct.pack("<10I", *words))
    g.cpu.ctl_remove_cache(UPDATE, UPDATE + 40)
    gt(g, g.hooks[UPDATE], MANAGER)
    g.stub(UPDATE, g.save_update)
    assert next(g.incoming, None) is None
def raw(g):
    return bytes(g.cpu.mem_read(g.box+26,9200))
def stream(g):
    if not hasattr(g,'bits'):
        g.bits=[]
        g.stub(0x3df300,lambda _,val,bits,*a:g.bits.append((val,bits)))
        g.stub(0x3df378,lambda *_:0)
    g.bits.clear()
    before=raw(g)
    gt(g,0x19a55c,g.box,g.alloc(64))
    assert raw(g)==before and len(g.bits)==4600,(g.logs,len(g.bits))
    assert all(n<2991 and a==12 and qty<=99 and b==7 for (n,a),(qty,b) in zip(g.bits[::2],g.bits[1::2])),g.bits[:10]
    return struct.pack('<4600H',*(v for v,k in g.bits))
def save(g,ok=True,mode=2):
    original=g.run
    g.run=lambda pc,*args: original(pc,*args,count=65000000)
    try:save_character(g,success=ok,mode=mode)
    finally:g.run=original
def custom(g):
    svc=find_service(g,b'mhgu::ItemRegistry',b'ITM1')
    s=alloc_cstr(g,'Test')
    assert g.run(g.get(svc),pack_item_reg(g,item_id=5000,names=s,descriptions=s))==0
    assert g.run(g.get(svc+8),5000)==1

def check():
    import json
    from release_items import scan, fixture
    legacy = {"savedata:/item-vault-0.bin": b"IV01", "savedata:/equipment-vault-0.bin": b"EV01"}
    g = setup(legacy, paired=True)
    alloc, stub, byte, half, listing, shop = fixture(g)
    assert listing(0) == 0
    scan(g)
    assert listing(0) == 4
    seed = struct.pack("<HH", 9, 90).ljust(9200, bytes(1))
    load(g, seed)
    qty = 10000 if g.expanded else 9
    g.run(0x1990DC, g.box, 21548, qty, 0)
    assert g.run(0x199048, g.box, 21548) == qty
    native = stream(g)
    assert native == seed
    save(g, False)
    assert SAVE not in g.files
    stream(g)
    save(g)
    data = json.loads(g.files[SAVE])["data"]
    assert sum(r["count"] for r in data["custom_items"] if r["item_id"] == 21548) + sum(
        n for _, item, n in data.get("item_box_extra", []) if item == 21548) == qty
    load(g, bytes(9200), 1)
    assert g.run(0x199048, g.box, 21548) == 0
    load(g, native)
    assert g.run(0x199048, g.box, 21548) == qty
    assert {p: v for p, v in g.files.items() if "vault-" in p} == legacy
    print("PASS 8 item hooks, 4 manifests, SDK inventory, failed save, slot change, no Adam vault I/O, expanded =", g.expanded)

if __name__ == "__main__":
    check()
