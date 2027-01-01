"""T211: execute original Vita w12 routines with local PC parameters and GU controller."""
from pathlib import Path
import struct
import sys
sys.path.insert(0,str(Path(__file__).parent))
from verify_weapon_day import (ROOT, REPO, BUILD, AXE, AXE_BASE, Machine, MEM, MANAGER,
                               api_for, boot, character_save, hunters, load_registered_style,
                               select_character, setup_controller, symbol)


def source(path):
    m = Machine(path, True)
    actor, data, bank, directory, params, emitter = (MEM + 0x10000 * n for n in range(1, 7))
    m.put(0x82BB48C0, bank)
    m.put(bank + 2692, directory)
    m.put(directory + 24, params)
    m.c.mem_write(params, (ROOT / "target/assets/switch_axe.fsaa").read_bytes()[-150:])
    m.c.mem_write(actor + 3394, b"\x03")
    m.c.mem_write(actor + 3, b"\x0c")
    m.trap(0x81818BF8, lambda *_: data)
    m.trap(0x8182B54E, lambda *_: 1)
    m.trap(0x8182C996, lambda *_: rank)
    m.trap(0x8114690C, lambda _, effect, *__: int(effect == skill))
    def read(p):
        return int.from_bytes(m.c.mem_read(p,4),'little')
    rank, skill = 4, 0
    for routine, slot in ((0x81211680,448),(0x81211704,516)):
        for rank in (3,4):
            for cost in (3,4,11,18,20):
                m.put(data+slot,50)
                m.call(routine,actor,cost)
                assert read(data+slot)==50-(cost if rank==3 else cost*8//10)
    for skill, expected in [(0,(2,1)), (302,(2,1)), (304,(1,0))]:
        for offset in (448,516):
            m.put(data+offset,20)
        m.call(0x81211DC2,actor)
        assert tuple(read(data+x)-20 for x in (448,516))==expected
    cues=[]
    m.trap(0x8181818A,lambda a,j,b,s:cues.append((j,b,s)))
    m.trap(0x8102BA24,lambda *_:0)
    m.call(0x81211D82,actor)
    assert read(data+480)&65535==1500
    assert cues==[(10,4014,14)]
    m.put(emitter+8,actor)
    for step in range(27):
        assert m.call(0x8102AC0C,emitter)==1
        assert cues[1:]==[(18,4014,15)]*(step//13+1)
    for raw, expected in ((60,62),(115,120),(120,125),(239,250),(240,251)):
        n=m.call(0x81211C9E,actor,raw)
        assert n==expected, (raw,n)
    m.put(data+480,0)
    assert not m.call(0x8102AC0C,emitter)
    assert m.call(0x81211C9E,actor,239)==239
    print('Vita both gauges, axe credit, refresh, attachment nodes and 13-tick pulse passed')


def controller(sdk):
    g = boot((REPO / "mhgu/main.elf").read_bytes(), character_save({8: 13}), order=())
    g.put(0x188C76C, MANAGER)
    exports = g.load(sdk, 0x9000000, {"mhgu_sdk_runtime_wait_for_host": lambda *_: 0})
    for name in ("forge_onLoad", "forge_onInit", "forge_onUpdate"):
        if name in exports:
            g.run(exports[name], MANAGER)
    select_character(g, 0)
    desc = load_registered_style(g, AXE, base=AXE_BASE)
    a, equipment, remote = hunters(g)
    g.cpu.mem_write(equipment + 1236, b"\x08")
    g.put(a, 0x174D838)
    action = setup_controller(g, a)
    g.put(a + 240, g.alloc(128))
    g.put(a + 5068, 1)
    inputs = g.alloc(40)
    tick = g.style_update(desc)
    def probe(s):
        return AXE_BASE + symbol(ROOT / BUILD / "libswitch_axe_extreme.so", b"6battle"+s)
    hud, hit = map(probe, (b"3HUD", b"3hit"))
    if b"6battle8CONTACTS" in (ROOT / BUILD / "libswitch_axe_extreme.so").read_bytes():
        # bb7437a release ELF, local HunterStates slot. Only seed the
        # blade contact flag. Run the actual hit and gauge callbacks.
        contacts = probe(b"8CONTACTS")
        assert g.get(contacts + 4) in (0, a)
        kind = contacts + 24
    else:
        kind = probe(b"10BLADE_KIND")
    # HIT1 on_contact receives a HitContext rather than a raw actor.
    ctx = a
    if b"mhgu::HunterHitV1" in AXE.read_bytes():
        ctx = g.alloc(16)
        g.put(ctx, a)
        g.put(ctx + 4, a + 12320)
    g.stub(0x2B6E5C, lambda *_: action(1, 0))
    g.stub(0x2A69DC, lambda *_: 0)
    g.cpu.hook_del(g.traps.pop(0x283238))
    g.cpu.mem_write(a+1284,struct.pack("<f",180.))
    g.cpu.hook_del(g.traps.pop(0x2864C4))
    g.stub(0x2864C4, lambda _, candidate, *__: int(skill == candidate))
    def frame(n):
        g.cpu.mem_write(a+1280,struct.pack("<f",n))
        g.run(tick,a,inputs)
    def enter(slot):
        g.exit_controller(tick, 0)
        g.put(a+13100,50)
        action(16, 0x8000 + slot)
        frame(0)
    dti,name,api,query=(g.alloc(n) for n in (40,24,12,4))
    g.cpu.mem_write(name,b"adam::HidenV1\0")
    g.cpu.mem_write(dti+32,b"HID1")
    g.put(dti+36,api)
    g.put(api+8,query)
    g.stub(query,lambda weapon,*_:rank if weapon==8 else 0)
    g.run(0x7AEDCC,dti,name,0,0,0,0,0)
    skill=0
    for rank in [3,4,5,0]:
        active=rank>=4
        enter(95)
        frame(78)
        frame(80)
        assert g.half(hud)==(122 if active else 114),g.half(hud)
        enter(45)
        g.cpu.mem_write(a+5088,struct.pack('<ff',400.,1500.))
        frame(28)
        stamina=struct.unpack('<f',g.cpu.mem_read(a+5088,4))[0]
        assert stamina==(350 if active else 300),stamina
        for skill,normal,bonus in [(0,6,2),(152,7,2),(153,4,1)]:
            enter(0)
            g.put(kind,1)
            g.run(hit,ctx)
            frame(2)
            assert g.get(a+13100)==50+normal+active*bonus,(rank,skill,g.get(a+13100))
            expected=150+normal+(active and skill!=153)
            assert g.half(hud)==expected,(rank,skill,g.half(hud),expected)
            g.put(kind,2)
            g.run(hit,ctx)
            frame(4)
            assert g.half(hud)==expected
        skill=0
    # 11A75F8 spends Demon Riot's real 3x debit, then rounds once.
    for address, value in ((0x27bcd0,1),(0x282850,3),(0x53aa84,1),(0x282870,0)):
        if address in g.traps:
            g.cpu.hook_del(g.traps.pop(address))
        g.stub(address,lambda *_,value=value:value)
    for rank in (3,4):
        enter(0)
        g.put(a+13120,1)
        g.run(g.hooks[0x11a75f8],a)
        assert g.half(hud)==(143 if rank==4 else 141),g.half(hud)
        g.put(a+13120,0)
    print('GU Extreme ranks 0/3/4/5, double cost, stamina, independently rounded Focus/Slow and non-axe hit passed')


if __name__ == '__main__':
    source(Path(sys.argv[1]))
    controller(Path(sys.argv[2]))
