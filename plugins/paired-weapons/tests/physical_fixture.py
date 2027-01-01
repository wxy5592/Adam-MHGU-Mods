"""Run GU 170968 through a registered short Tonfa, optionally with real skill consumers."""
import importlib.util
import json
from pathlib import Path
import struct
from types import SimpleNamespace

from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE, arm_const as arm

ENTRIES = {0x170968, 0x9D6F8, 0x178030, 0x17885C}


def tonfa(sdk, prepare=None, *, mask=15, reverse=False):
    """Initialize all requested Adam components, then call prepare(g, actor) once."""
    from verify_components import setup, ROOT, api_for
    from verify_style import SAVE, character_save, hunters
    data = json.loads(character_save({}))
    data["data"]["inventory"] = {"instances": {"1": {"equipment": 4353, "upgrade": 0}},
                                  "equipped": 1, "sets": {}}
    g = setup(Path(sdk), mask, reverse, {SAVE: json.dumps(data).encode()}, physical=True)
    actor, eq, remote = hunters(g)
    # The weapon fixture and the Adam menu tests have the same module basename.
    script = ROOT.parent / "great-sword-extreme/tests/verify_menu.py"
    spec = importlib.util.spec_from_file_location("gu_weapon_fixture", script)
    weapon = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(weapon)
    weapon.register_weapon(g, ident=17, style=17)
    registry = api_for(g, b"mhgu::WeaponRegistryV9", b"WPN9")
    assert g.run(g.get(registry + 4)) == 0x10011
    fight = target(g, actor, remote)
    if prepare:
        prepare(g, actor)
    return fight


def target(g, actor, remote):
    from gu_replay import STACK
    g.put(actor+5060,g.get(0x1885b58)+124)
    from damage_target import damage_target
    for owner in (actor,remote):
        g.put(owner+4,1)
        g.cpu.mem_write(owner+5078,struct.pack("<2H",100,100))
        g.put(owner+5068,1)
        g.put(owner+5104,3)
        g.put(g.get(owner+5060)+800,100)
        g.put(owner+11120,0xA5000064)
    g.stub(0x65fa04,lambda *_:0x800)
    g.stub(0x13efdc4,lambda dest,n,*_:g.cpu.mem_write(dest,bytes(n)))
    for addr in (0x887648,0x887660,0x27b918,0x2ad288,0x27c90c,0x2864d4,0x2864e0,
                 0xbad1c,0x1720d4,0x3a8d68,0x2864c4):
        g.stub(addr,lambda *_:0)
    monster,state,table,part,scene,_=damage_target(g,g.get(actor),native_affinity=True)
    for addr in (0x178030,0x710f0,0x710b0,0xbab60):
        g.cpu.hook_del(g.traps.pop(addr))
    g.put(monster+46576,57)
    g.put(table+1036,0x9d8b4)
    channels=g.alloc(3)
    g.cpu.mem_write(channels,bytes([0,1,255]))
    g.put(g.get(monster+30188)+108,channels)
    boxes,values,point=[g.alloc(n) for n in (440,128,16)]
    disabled=g.alloc(4)
    g.stub(disabled,lambda _,switch,*args:int(switch==9))
    g.put(table+880,disabled)
    g.stub(0x710b0,lambda *_:boxes)
    g.stub(0x7e11c,lambda *_:0)
    for i,v in enumerate([65,25,40,30,45,44,25,20]):
        g.cpu.mem_write(boxes+44*i+6,bytes([i]))
        g.cpu.mem_write(scene+28+32*i,b"\x01")
        g.put(state+1048+4*i,values+10*i)
        g.cpu.mem_write(values+10*i,bytes([21,v,10,0,0,0,0,0,100]))
    g.put(boxes+44*8,65535)
    inputs,writes=[],[]
    def observe(cpu,*_):
        weights=[struct.unpack("<f",struct.pack("<I",cpu.reg_read(reg)))[0]
                 for reg in (arm.UC_ARM_REG_S16,arm.UC_ARM_REG_S18)]
        inputs.append((cpu.reg_read(arm.UC_ARM_REG_R0),cpu.reg_read(arm.UC_ARM_REG_R1),*weights))
    g.cpu.hook_add(UC_HOOK_CODE,observe,begin=0x16dc88,end=0x16dc88)
    g.cpu.hook_add(UC_HOOK_MEM_WRITE,lambda cpu,op,address,*_:writes.append(address),
                   begin=values,end=values+79)
    def invert(group,form,owner,expected,*,hand=0,shape=0,kind=2,cut=21):
        # Enter the real damage dispatcher; a standalone 178030 prediction
        # never creates an HXE1 session. Read back both registers and weights.
        hit=owner+12320+184*hand
        g.run(0x1687a8,hit)
        g.put(hit+12,owner)
        g.put(hit+48,0x2020428)
        g.put(hit+52,10)
        g.put(hit+56,0x10064)
        g.put(hit+64,kind)
        g.put(hit+132,shape)
        g.put(hit+136,form)
        g.cpu.mem_write(hit+109,b"\x01")
        g.run(0x9d67c,monster)
        inputs.clear()
        g.run(0x170968,scene,hit,monster,point,point,point,boxes+44*group,0)
        original=g.cpu.mem_read(values+10*group+1,1)[0]
        want=(cut,original,100,0) if expected is None else (cut,expected,0,100)
        assert inputs==[want],(group,form,hex(owner),inputs,want)
        assert g.get(owner+11120)==0xA5000064 and not writes
        assert g.cpu.reg_read(arm.UC_ARM_REG_SP)==STACK
        return g.half(state+1160)

    return SimpleNamespace(g=g, actor=actor, remote=remote, monster=monster,
                           state=state, boxes=boxes, values=values, scene=scene,
                           inputs=inputs, invert=invert)
