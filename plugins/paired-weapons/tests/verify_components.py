"""All 16 independent feature sets, two NRO orders, and GU menu dispatch."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from verify_menu import (SITES, BASE, ROOT, skills, adam, components, MANAGER,
                         api_for, boot, A, B, SAVE, LOBBY, QUEST)
from verify_skills import symbols
from verify_style import select_character

LIFE={0x29b8d4,0x27a864,0x16c0c8}
FACTORS={0x178038,0x1748b0,0x57f558}
DEBIT={0x2ad290}
DUAL=LIFE|FACTORS|DEBIT|{0x178864,0x5b91e8,0x307f20,0x71808c}
TONFA=LIFE|DEBIT
DAY={0x6343c0,0x16c0c8}
SIGILS=SITES-(DUAL|TONFA|DAY|components.LEGACY)|LIFE|FACTORS
PLUGIN=ROOT/"paired_weapons.nro"
API=b"frontier::WeaponFlavorV1"
SETTER=dict(symbols(ROOT/"target/armv7a-none-eabi/release/libpaired_weapons.so",BASE))["flavor_set"]
def setup(sdk,mask,reverse,files=None,*,physical=False,reject=False,block_light=False):
    g=boot(skills.ELF,None,order=())
    g.put(SAVE,MANAGER)
    g.inline_hooks |= SITES | {0x2AD288}
    g.grid_hooks |= g.inline_hooks | {0x16C0C0,0x17885C}
    if physical:
        from physical_fixture import ENTRIES
        g.inline_hooks |= ENTRIES
        g.grid_hooks |= ENTRIES
    if files:g.files.update(files)
    def init(path,base):
        ex=g.load(path,base,{"mhgu_sdk_runtime_wait_for_host":lambda *_:0})
        for name in ("forge_onLoad","forge_onInit","forge_onUpdate"):
            if name in ex:g.run(ex[name],MANAGER)
    init(sdk,0x9000000)
    before=set(g.hooks)
    if block_light:
        assert mask==4
        g.put(0x16C0C8,0)
    if reject:
        # A foreign edit causes HXE1 to decline registration. Never reach
        # around that decision by installing the legacy bridge.
        assert components.physical_sites(g) == components.HXE1
        g.put(0x16DC78, 0)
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
    if block_light:
        expected.remove(0x16C0C8)
        assert any("LBG collision scope unavailable" in msg for _,msg in g.logs),g.logs
    if mask & 6 and not reject:
        expected |= components.physical_sites(g) - before
    assert set(g.hooks)-before==expected,(mask,set(g.hooks)-before,expected)
    assert sum("HXE1 subscription rejected" in msg for _, msg in g.logs)==int(reject), g.logs
    select_character(g,0)
    return g

def verify(sdk,mask,reverse):
    g=setup(sdk,mask,reverse)
    if not mask:
        assert g.get(LOBBY[0]+104)==0x790414
        return
    query=g.get(api_for(g,API,b"WFL1"))
    for id,flag,on in [(0,1,1),(1,2,1),(755,1,1),(756,2,1),(2,4,0),(3,8,0),(11,8,1),(753,8,1),
                       (757,4,0),(758,8,0),(759,4,0),(760,8,0)]:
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
        n=17 if mask&8 else 10 if mask&4 else (mask&3).bit_count()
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
    from physical_fixture import tonfa
    for mask in (2, 4, 6, 15):
        for reverse in (False, True):
            fight = tonfa(sdk, mask=mask, reverse=reverse)
            expected = 65 if mask & 2 else None
            damage = fight.invert(7, 0, fight.actor, expected)
            assert damage == (68 if mask & 2 else 22), (mask, reverse, damage)
    print("Short Tonfa, day alone, both and all features: physical inputs and damage passed")
    for reverse in (False,True):
        g=setup(sdk,4,reverse,block_light=True)
        query=g.get(api_for(g,API,b"WFL1"))
        assert not g.run(SETTER,757,1) and not g.run(query,757)
        assert g.run(SETTER,2,1) and g.run(query,2)
    print("LBG day collision conflict: other day settings preserved")
    if components.physical_sites(setup(sdk,0,False)) == components.HXE1:
        for reverse in (False,True):
            g=setup(sdk,6,reverse,reject=True)
            query=g.get(api_for(g,API,b"WFL1"))
            assert g.run(query,756) and g.run(SETTER,756,0) and not g.run(query,756)
        print("HXE1 rejection: no legacy bridge, independent sharpness setting passed")
