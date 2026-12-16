"""All 16 independent feature sets, two NRO orders, and GU menu dispatch."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from verify_menu import (SITES, PLUGIN, BASE, ROOT, skills, adam, components, MANAGER,
                         api_for, boot, A, B, SAVE, LOBBY, QUEST)
from verify_skills import symbols
from verify_style import select_character

LIFE={0x29b8d4,0x27a864,0x16c0c8}
FACTORS={0x178038,0x1748b0,0x57f558}
DEBIT={0x2ad290}
DUAL=LIFE|FACTORS|DEBIT|{0x178864,0x5b91e8,0x307f20,0x71808c}
TONFA=LIFE|DEBIT|{0x1781e4}
DAY={0x1781e4,0x6343c0}
SIGILS=SITES-(DUAL|TONFA|DAY)|LIFE|FACTORS
API=b"frontier::WeaponFlavorV1"
SETTER=dict(symbols(ROOT/"target/armv7a-none-eabi/release/libpaired_weapons.so",BASE))["flavor_set"]
def setup(sdk,mask,reverse,files=None):
    g=boot(skills.ELF,None,order=())
    g.put(SAVE,MANAGER)
    g.inline_hooks |= SITES | {0x2AD288}
    g.grid_hooks |= g.inline_hooks | {0x16C0C0,0x17885C}
    if files:g.files.update(files)
    def init(path,base):
        ex=g.load(path,base,{"mhgu_sdk_runtime_wait_for_host":lambda *_:0})
        for name in ("forge_onLoad","forge_onInit","forge_onUpdate"):
            if name in ex:g.run(ex[name],MANAGER)
    init(sdk,0x9000000)
    before=set(g.hooks)
    names=[name for i,name in enumerate(components.NAMES) if mask & 1<<i]
    if reverse:
        init(PLUGIN,BASE)
        components.load(g,names,True)
        adam.load(g)
    else:
        adam.load(g)
        components.load(g,names)
        init(PLUGIN,BASE)
    expected=set().union(*(s for i,s in enumerate((DUAL,TONFA,DAY,SIGILS)) if mask&1<<i))
    assert set(g.hooks)-before==expected,(mask,set(g.hooks)-before,expected)
    select_character(g,0)
    return g

def verify(sdk,mask,reverse):
    g=setup(sdk,mask,reverse)
    if not mask:
        assert g.get(LOBBY[0]+104)==0x790414
        return
    query=g.get(api_for(g,API,b"WFL1"))
    for id,flag,on in [(0,1,1),(1,2,1),(755,1,1),(756,2,1),(2,4,0),(3,8,0),(11,8,1),(753,8,1)]:
        active=bool(flag&mask)
        assert bool(g.run(query,id))==(active and on),(mask,id)
        assert bool(g.run(SETTER,id,not on))==active
        assert bool(g.run(query,id))==(active and not on)
        if active:assert g.run(SETTER,id,on)
    with adam.window(g,0,QUEST if reverse else LOBBY) as (press,owner,panel,text):
        assert press(A)==1
        press()
        assert text[3,1]=="武器风味强化",text
        press(A)
        count=g.run(g.get(g.get(panel)+96),panel)
        n=17 if mask&8 else 8 if mask&4 else (mask&3).bit_count()
        assert count==n,(mask,count,n)
        press(A)
        if not mask&12:
            name="双刀" if mask&1 else "穿龙棍"
            assert text[13,3]==name and text[4,1].endswith(name+"省斩")
            assert g.run(g.get(g.get(panel)+96),panel)==2
        press(B)
        press(B)
        assert text[13,3]=="Adam模组设置"
        assert press(B)==2

if __name__=="__main__":
    sdk=Path(sys.argv[1])
    for mask in range(16):
        for reverse in (False,True):verify(sdk,mask,reverse)
        print("weapon feature set",mask,"passed",flush=True)
