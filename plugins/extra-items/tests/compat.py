"""Check installed peer hook addresses with a private in-memory Forge fixture."""
from pathlib import Path
from unittest.mock import patch
import struct, sys
from unicorn import UC_HOOK_INTR, arm_const as arm
sys.path.insert(0,str(Path(__file__).resolve().parent))
from verify import MANAGER, SITES, setup, load

mods=Path(sys.argv[2])
g=setup(paired=True)
# Unsupported process-memory queries return an error in this fixture.
g.cpu.hook_add(UC_HOOK_INTR,lambda c,*_:c.reg_write(arm.UC_ARM_REG_R0,1))
def memcpy(p,q,n,*_):
    g.cpu.mem_write(p,bytes(g.cpu.mem_read(q,n)))
    return p
for i,name in enumerate(('gu_camp_box','gu_reward_box','mhgu_restock')):
    path,=mods.rglob(name+'.nro')
    b=bytearray(path.read_bytes())
    if name=='gu_reward_box':
        # This C plugin has PLT only. Provide an empty REL descriptor for
        # gu_replay without modifying any guest code or files on disk.
        m=struct.unpack_from('<I',b,4)[0]
        d=m+struct.unpack_from('<I',b,m+4)[0]
        tags=set()
        while tag:=struct.unpack_from('<I',b,d)[0]:
            tags.add(tag)
            d+=8
        if 17 not in tags:
            assert b[d:d+24]==bytes(24)
            struct.pack_into('<4I',b,d,17,0,18,0)
    before=dict(g.hooks)
    with patch.object(Path,'read_bytes',return_value=bytes(b)):
        ex=g.load(path,0x9600000+i*0x200000,{'memcpy':memcpy})
    for f in ('forge_onLoad','forge_onInit','forge_onUpdate'):
        if f in ex:g.run(ex[f],MANAGER)
    added={x for x in g.hooks if before.get(x)!=g.hooks[x]}
    assert added and all(abs(x-y)>=8 for x in added for y in SITES),name
    print(name,len(added),'observed hooks, no overlapping ARM words')
load(g,struct.pack('<HH',12,90))
assert g.run(0x1990dc,g.box,12,200,0)==1
assert g.run(0x199048,g.box,12)==290
print('PASS item addition with peers loaded (not live camp, reward or restock actions)')
