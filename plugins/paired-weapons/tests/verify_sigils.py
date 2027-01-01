"""Standard SDK, actual 07/05 hooks, synthetic HDP rows and GU PEL queue."""
from pathlib import Path
from types import SimpleNamespace
import struct
import sys
from unicorn import UC_HOOK_CODE
sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_menu import ROOT, BASE, PLUGIN, start, window, browse, A, B, DOWN, LEFT, RIGHT, QUEST
from verify_style import hunters, select_character, api_for
from verify_skills import symbols
import reflect_fx


def check(args, combo=False, reverse=False):
    g = start(args, combo=combo, reverse=reverse)
    select_character(g, 0)
    actor, eq, peer = hunters(g)
    g.put(actor, 0x174D838)
    g.put(peer, 0x174D838)
    g.put(g.get(0x1885B58) + 32, peer)
    so = ROOT / "target/armv7a-none-eabi/release/libpaired_weapons.so"
    setter = dict(symbols(so, BASE))["flavor_set"]
    query = g.get(api_for(g, b"frontier::WeaponFlavorV1", b"WFL1"))
    def toggle(i, v):
        assert g.run(setter, i, v) and g.run(query, i) == v, i

    assert g.run(query, 0x8000000b) == g.run(query, 11) == 1
    for bit in (14, 29, 69, 767, 768, 1023, 0xffffffff):
        assert not g.run(setter, bit, 1) and not g.run(query, bit)
    # Change different weapons across all pages. Return to the same cursor.
    with window(g, 0, QUEST) as (press, _, panel, text):
        browse(g, press, panel, text, g.labels[-1])
        def cursor():
            return g.half(panel + 92) * 8 + g.cpu.mem_read(panel + 89, 1)[0]

        def expect(title, labels):
            assert text[13, 3] == title, (title, text)
            assert g.run(g.get(g.get(panel) + 96), panel) == len(labels), (title, labels)
            page = g.half(panel + 92)
            rows = (3, 4, 5, 6, 9, 10, 11, 12)
            shown = [text[r, 1] for r in rows if text.get(("visible", r), 1)]
            assert shown == labels[8*page:8*page+8], (title, page, shown, labels)

        def numeric_row(group, maximum, first):
            assert text[group, 2] == "关", (group, text)
            press(A)
            press(LEFT)
            assert text[group, 2] == maximum
            press(B)
            assert text[group, 2] == "关"
            press(A)
            press(RIGHT)
            assert text[group, 2] == first
            press(A)
            assert text[group, 2] == first
            press(A)
            press(LEFT)
            press(A)
            assert text[group, 2] == "关"

        common = "拔刀移动术 解体屋 气绝值 气球的朋友 弩炮节约 诱饵 寻宝 音爆范围扩大 报酬能手".split()
        weapons = [
            ("大剑", 0, "上捞斩 横扫斩 苍辉大剑"),
            ("太刀", 7, "贯刺 上捞斩 后退斩 瞬斩 拔刀攻击 苍辉刀"),
            ("片手剑", 1, "真空回旋斩 滑入斩 盾击 无限连斩 苍辉剑 无属性片手强化"),
            ("双刀", 11, "刃打术 扫斩 苍辉双剑"),
            ("大锤", 2, "上挥 挥击 蓄力移动术 苍辉锤"),
            ("狩猎笛", 12, "演奏攻击 柄击 第一音色 第二音色 第三音色"),
            ("长枪", 3, "盾击 突进终结 拔刀突刺 苍辉枪 钻头突进"),
            ("铳枪", 9, "踏步上捞斩 踏步横扫 拔刀攻击 炮击变化 炮击强化"),
            ("斩斧 F", 8, "蓄力移动术 爆发气绝 防御"),
            ("盾斧", 14, ""),
            ("操虫棍", 13, ""),
            ("轻弩", 6, "通常弹1 通常弹2 贯通弹1 散弹1 彻甲榴弹1 火炎弹 水冷弹 电击弹 冰结弹 散弹打击化 扩散弹大爆炸 J槽延长"),
            ("重弩", 4, "散弹打击化 扩散弹大爆炸"),
            ("弓", 10, "曲射 无属性弓强化"),
            ("磁斩锤", 16, ""),
            ("穿龙棍", 17, "EX槽 连段计时"),
            ("爆速斧", 18, ""),
        ]
        # Read the smithy selector's equipment categories directly from GU 1.4.
        retail = [category - 7 for category in g.cpu.mem_read(0x1650022, 14)]
        assert [kind for _, kind, _ in weapons] == retail + [16, 17, 18]
        day_kinds = {0, 1, 2, 6, 7, 8, 9, 11, 16, 17}
        specials = {11: "【专属强化】双刀双持", 17: "【专属强化】短棍肉质反转"}
        for index, (name, kind, specific) in enumerate(weapons):
            assert cursor() == index
            press(A)
            main = ["武器日"] if kind in day_kinds else []
            if kind in specials:
                main.append(specials[kind])
                main.append("【专属强化】"+name+"省斩")
            if kind in (0, 1, 3, 7, 8, 9, 11, 14, 16, 17, 18):
                main.append("【专属强化】刹那之守护")
                assert g.run(query, 736 + kind)
            else:
                assert not g.run(query, 736 + kind)
            entry = len(main)
            main.append("通用纹章")
            if specific:
                main.append("专用纹章")
            if combo and kind not in (13, 14, 18):
                main.append("秘传")
            expect(name, main)
            for _ in range(entry):
                press(DOWN)
            press(A)
            expect("通用纹章", common)
            assert cursor() == 0 and "拔刀行走距离" in text["help"]
            assert not g.run(query, 64 + kind)
            press(A)
            press(RIGHT)
            press(A)
            assert g.run(query, 64 + kind), (name, text)
            if name == "双刀" and not combo:
                for _ in range(6):
                    press(DOWN)
                numeric_row(11, "100%", "10%")
            press(RIGHT)
            press()
            expect("通用纹章", common)
            assert cursor() == 8
            if name == "双刀" and not combo:
                numeric_row(3, "+45%", "+1%")
            press(B)
            expect(name, main)
            assert cursor() == entry
            if specific:
                press(DOWN)
                press(A)
                expect("专用纹章", specific.split())
                assert cursor() == 0
                if kind == 1:
                    for _ in range(4):
                        press(DOWN)
                    for level in (1, 2, 3, 0):
                        press(A)
                        press(RIGHT)
                        press(A)
                        assert text[3, 2] == "开" and g.run(query, 11)
                        assert [i for i in (1, 2, 3) if g.run(query, 511+i)] == ([level] if level else [])
                if name == "轻弩":
                    press(DOWN)
                    press(DOWN)
                    for key, active in ((A, 263), (A, 272), (B, 272), (A, 281), (A, None)):
                        press(A)
                        press(RIGHT)
                        press(key)
                        assert all(g.run(query, bit) == (active == bit) for bit in (263, 272, 281))
                    press(RIGHT)
                    press()
                    assert g.half(panel + 92) == 1
                    expect("专用纹章", specific.split())
                    for _ in range(11 - cursor()):
                        press(DOWN)
                    assert cursor() == 11 and "完美射击" in text["help"]
                    for key, state in ((B, 0), (A, 1), (A, 0)):
                        press(A)
                        press(RIGHT)
                        press(key)
                        assert g.run(query, 758) == state
                press(B)
                expect(name, main)
                assert cursor() == entry + 1
            press(B)
            assert cursor() == index and text[13, 3] == g.labels[-1]
            press(DOWN)
            if (index + 1) % 8 == 0:
                press(RIGHT)
    for first in range(512,530,3):
        assert not any(g.run(query,first+i) for i in range(3))
        for level in range(3):
            toggle(first+level,1)
            assert [g.run(query,first+i) for i in range(3)] == [int(i==level) for i in range(3)]
    assert not g.run(setter,575,1)
    # 33 and 38 use binary fields per weapon. Adjacent groups, holes and
    # the last registered ID must survive a fresh process independently.
    weapons=(0,1,2,3,4,6,7,8,9,10,11,12,13,14,16,17,18)
    extras=[340,*range(530,537),*(544+w for w in weapons),757,758,759,760]
    options=[(base+width*w,width,maximum) for w in weapons for base,width,maximum in ((115,6,45),(576,8,91))]
    for bit in extras:
        assert not g.run(query,bit)
        toggle(bit,1)
    for first,width,maximum in options:
        assert not any(g.run(query,first+i) for i in range(width))
        for i in range(width):
            toggle(first+i,(maximum>>i)&1)
    for w in (5,15):
        for bit in (544+w,115+w*6,576+w*8):
            assert not g.run(setter,bit,1)
    cold = start(args, dict(g.files))
    lookup = cold.get(api_for(cold, b"frontier::WeaponFlavorV1", b"WFL1"))
    for first,width,maximum in options:
        assert sum(cold.run(lookup,first+i)<<i for i in range(width))==maximum
        for i in range(width):
            toggle(first+i,0)
    for bit in extras:
        assert cold.run(lookup,bit)
        toggle(bit,0)
    for kind in weapons:
        assert cold.run(lookup, 64 + kind)
    for first in range(512,530,3):
        assert [cold.run(lookup,first+i) for i in range(3)] == [0,0,1]
        toggle(first+2,0)
    print("07: three menu pages, nested variant exclusivity, cancel and reload passed")

    def write(addr, fmt, *values):
        g.cpu.mem_write(addr, struct.pack("<"+fmt, *values))
    # Actual GU 2B7240 -> 2B72D4 -> 2B76CC and HDP lookup. No combat stub.
    for pc in (0x887648, 0x887660, 0x13EFDC4):
        if pc not in g.traps:
            g.stub(pc, lambda *_: 0)
    g.put(actor+240,g.alloc(128))
    g.put(actor+1188,1)
    g.put(actor+12700,g.alloc(256))
    obj,vt,data = g.alloc(112),g.alloc(72),g.alloc(16+61*56)
    g.put(obj,vt)
    g.put(vt+64,0x270D8C)
    g.put(vt+68,0x270D98)
    g.put(obj+100,data)
    g.put(obj+104,data+16)
    g.put(data+8,61)
    g.put(actor+12696,obj)
    write(actor+9478,"4H",16,1,3,0)
    write(eq+1236,"B",0)
    h = actor+12320
    g.run(0x1687A8,h)
    for i,bit,power,out in ((5,27,44,57),(6,28,32,41)):
        row = data+16+i*56
        write(row,"10H",34,10,power,0,1,30,2,0,2,0)
        write(row+40,"ff",1.,1.)
        for on in (0,1,0):
            toggle(bit,on)
            g.run(0x2B7240,actor,0,i,0)
            assert g.half(h+56)==(out if on else power) and g.half(row+4)==power, (g.half(h+56),g.get(h+12))
    print("07: GU great sword HDP construction and unchanged source table passed")
    if combo:
        print("05 + 07: GU 2B76CC and 2B76D4 stack passed",reverse)
        return
    # Retain the entry prologues and both Forge trampolines. Replace only
    # the native work after the two copied instructions with a fixed delta.
    write(0x281f08, "II", 0xecbd8b04, 0xe8bd88f0)
    write(0x2b76dc, "III", 0xe3a00011, 0xe28dd01c, 0xe8bd8ff0)
    g.cpu.ctl_remove_cache(0x2b76cc,0x2b76ec)
    def travel(cpu, pc, size, data):
        write(actor+64, "3f", 10., 20., -5.)
    g.cpu.hook_add(UC_HOOK_CODE, travel, begin=0x281f08, end=0x281f08)
    write(actor+28,"f",2.)
    write(actor+4180,"B",7)
    write(peer+4180,"B",7)
    def frame():
        write(actor+64,"3f",0.,0.,0.)
        g.run(0x281ef8,actor)
        return struct.unpack("<3f",g.cpu.mem_read(actor+64,12))
    write(eq+1236,"B",1)
    for group, slot, drawn, expect in [(2,30,1,12),(2,0,1,12),(2,30,0,10),(2,1,1,10),(16,3,1,10)]:
        write(actor+9478,"H2xH",group,slot)
        write(actor+10057,"B",drawn)
        assert frame()==(expect,20.,-expect/2), (group,slot,frame())
    toggle(65,0)
    write(actor+9478,"H2xH",2,30)
    assert frame()==(10.,20.,-5.)
    reg = api_for(g,b"mhgu::WeaponRegistryV9",b"WPN9")
    original = g.get(reg+4)
    lookup_weapon = g.alloc(4)
    g.put(reg+4,lookup_weapon)
    g.stub(lookup_weapon,lambda *_: 0x10000+expanded)
    write(eq+1236,"B",0)
    for expanded in (16,17,18):
        toggle(64+expanded,0)
        assert frame()==(10.,20.,-5.)
        toggle(64+expanded,1)
        assert frame()==(12.,20.,-6.)
    g.put(reg+4,original)
    write(eq+1236,"B",1)

    observed = []
    # With r2 == 1 the ARM stub re-enters the full GU/SDK/07 chain once.
    attack_seen = []
    write(0x16c0d0,"6I",0xe3520001,0x03a02002,0x0bfffff8,
          0xe3a00037,0xe24bd01c,0xe8bd8ff0)
    def collision(cpu, pc, size, data):
        observed.append(cpu.mem_read(actor+12320+86,1)[0])
        attack_seen.append(g.half(eq+800))
    g.cpu.hook_add(UC_HOOK_CODE,collision,begin=0x16c0d0,end=0x16c0d0)
    hit = actor+12320
    g.put(hit+12,actor)
    for on,raw,scaled in ((0,30,30),(1,30,33),(1,0,0),(1,126,127),(1,255,255),(0,20,20)):
        toggle(385,on)
        write(hit+86,"B",raw)
        for _ in range(2):
            assert g.run(0x16c0c0,0,hit,0)==55
            assert observed[-1]==scaled and g.cpu.mem_read(hit+86,1)[0]==raw
    print("07: stun 6, repeated contact, signed bounds and restoration passed")

    g.put(hit+48,0x20)
    write(eq+800,"h",100)
    for enabled, expect in ((1,75),(0,100)):
        toggle(512,enabled)
        attack_seen.clear()
        assert g.run(0x16c0c0,0,hit,1)==55
        assert attack_seen == [expect,expect] and g.half(eq+800)==100,attack_seen
    g.put(hit+48,0)
    print("07 Azure: nested GU/SDK contact pays once and restores the snapshot")
    import sigil_carve, sigil_loadout, sigil_ballista, azure_network
    snapshots = azure_network.check(g,actor,eq,frame,toggle,write)
    azure_network.check_viewer(args, snapshots)
    if hasattr(args, "skills"):
        azure_network.check_viewer(args, snapshots, combo=True)
    write(actor+9478,"H2xH",0x800,2)
    write(actor+5,"B",1)
    for on,initial,result in ((0,1,1),(1,1,513),(0,513,1),(1,513,513),(0,513,513)):
        toggle(481,on)
        g.put(actor+9488,initial)
        frame()
        assert g.get(actor+9488)==result
        assert g.run(0x282f58,actor,0,512,0)==int(result>1)
    g.put(actor+9488,0)
    toggle(481,1)
    frame()
    write(actor+9482,"H",1)
    frame()
    assert g.get(actor+9488)==0
    toggle(481,0)
    print("07: clap horn flag on/off, existing horn and gesture exit passed")
    import sigil_reward
    sigil_reward.check(g,actor,eq,frame,toggle,write)
    sigil_carve.check(g,actor,eq,frame,toggle,write)
    sigil_ballista.check(g,actor,eq,frame,toggle,write)
    sigil_loadout.check(g,actor,eq,frame,toggle,write)
    write(eq+1236,"B",2)
    write(actor+9478,"H2xH",16,7)
    write(actor+5,"B",2)
    for i,x in ((39,13.5),(40,14.5),(41,15.5)):
        toggle(i,1)
        assert abs(frame()[0]-x)<0.001
        assert sum(g.run(query,j) for j in range(39,42))==1
    write(actor+5,"B",1)
    assert frame()[0]==10.
    obj, rows = g.alloc(112), g.alloc(128*56)
    g.put(obj+104, rows)
    g.put(actor+12696,obj)
    g.put(peer+12696,obj)
    def attack(who, weapon, row, power, ko, copy=False, flags=0):
        hit = who + 12320
        write(eq+1236,"B",weapon)
        g.put(hit+12,who)
        write(hit+56,"H",power)
        write(hit+86,"B",ko)
        src = rows + row*56
        assert g.run(0x2b76cc,who,hit,g.alloc(56) if copy else src,flags)==17
        return g.half(hit+56), g.cpu.mem_read(hit+86,1)[0]
    write(actor+9478,"H2xH",16,3)
    for weapon,row,bit,power,ko,out in [
        (0,5,27,44,0,(57,0)),(0,6,28,32,0,(41,0)),
        *((11,n,15,14,0,(21,0)) for n in (7,10,11,12,25,26,114,115,116,117)),
        *((7,n,17,14,0,(21,0)) for n in (5,6,21,65)),
        *((9,n,21,14,0,(21,0)) for n in (5,6,7)),
        (3,14,33,14,27,(21,32)),(3,30,33,20,27,(30,32)),
        (3,8,34,50,0,(75,0)),(3,19,34,67,0,(100,0)),
        (12,3,38,10,0,(17,0)),(2,5,36,20,15,(30,18)),
        *((12,n,37,20,10,(30,12)) for n in (8,11,12,13,14,15,16,18,44,54,55,56,57)),
        (1,9,25,8,10,(12,12)),(1,10,25,16,15,(24,18)),
    ]:
        toggle(bit,0)
        assert attack(actor,weapon,row,power,ko)==(power,ko)
        toggle(bit,1)
        assert attack(actor,weapon,row,power,ko)==out
        assert attack(actor,weapon,row,power,ko,True)==(power,ko)
        assert attack(peer,weapon,row,power,ko)==(power,ko)
        assert attack(actor,weapon,0,power,ko)==(power,ko)
    toggle(20,1)
    toggle(23,1)
    assert attack(actor,9,7,20,0,flags=16)==(30,0)
    toggle(21,0)
    assert attack(actor,9,7,20,0)==(20,0)
    assert attack(actor,9,7,20,0,flags=16)==(30,0)
    for row in (1,8,9):
        assert attack(actor,7,row,20,0)==(20,0)
        assert attack(actor,7,row,20,0,flags=16)==(30,0)
    toggle(35,1)
    for row in (1,2,4):
        assert attack(actor,3,row,27,0)==(27,0)
        assert attack(actor,3,row,27,0,flags=16)==(40,0)
    write(actor+9482,"H",0x8003)
    assert attack(actor,1,9,8,10)==(8,10)
    frame()
    reflect_fx.NX = (PLUGIN.parents[4] / "Adam-2-武器纹章/romfs/nativeNX")
    pel = reflect_fx.load_pel(g, "frontier_sigil", 2)
    g.put(pel+80,1)
    azure = reflect_fx.load_pel(g,"frontier_azure",70)
    g.put(azure+80,1)
    units = []
    def load(_, kind, path, flags):
        if g.string(path) == r"effect\frontier_azure\particles":
            return azure
        assert g.string(path) == r"effect\frontier_sigil\particles"
        return pel
    scene, manager = reflect_fx.scene_queue(g, units, load)
    g.put(0x188A0D4, manager)
    g.put(0x2126F48, g.alloc(16))
    g.put(0x2126554,g.alloc(16))
    write(actor+9482,"H",3)
    write(actor+64,"3f",2.,6.,5.)
    attack(actor,1,9,8,10)
    frame()
    assert not units
    attack(actor,1,10,16,15)
    frame()
    assert len(units)==2, units
    for unit in units:
        assert struct.unpack("<3f",g.cpu.mem_read(unit+304,12))==(2.,6.,5.)
    frame()
    assert len(units)==2
    write(actor+1204,"H",1)
    attack(actor,1,9,8,10)
    write(actor+4180,"B",8)
    frame()
    frame()
    assert len(units)==2
    print("07: native attacks, copies, local isolation, motion delta and delayed 3013:12 layers passed")
    units.clear()
    model, parent, vt, getter = (g.alloc(n) for n in (1400,128,320,4))
    g.put(actor+9120,model)
    g.put(model,vt)
    g.put(model+1172,1)
    g.put(model+1176,1)
    g.put(vt+304,getter)
    g.stub(getter,lambda *_: parent)
    stopped=[]
    g.stub(0x32a400,lambda u,n,*_: stopped.append(u))
    write(actor+4180,"B",7)
    write(actor+10057,"B",1)
    write(actor+5078,"h",100)
    write(eq+1236,"B",1)
    toggle(512,1)
    frame()
    assert [g.get(u+68) for u in units]==list(range(10,15)),units
    assert all(g.get(u+320)==parent and g.half(u+194)==0 for u in units)
    for _ in range(168):
        frame()
    assert len(units)==5 and not stopped
    toggle(513,1)
    frame()
    assert stopped==units[:5] and [g.get(u+68) for u in units[5:]]==list(range(15,20))
    toggle(514,1)
    frame()
    assert len(units)==10
    for at,off,on in ((10057,0,1),(4180,8,7)):
        write(actor+at,"B",off)
        frame()
        assert stopped==units
        write(actor+at,"B",on)
        frame()
        assert len(stopped)==len(units)-5
    write(eq+1236,"B",7)
    frame()
    assert stopped==units
    write(eq+1236,"B",1)
    frame()
    replacement = g.alloc(1500)
    g.cpu.mem_write(replacement,bytes(g.cpu.mem_read(eq,1500)))
    for current in (replacement,eq):
        before = len(units)
        g.put(actor+5060,current)
        frame()
        assert stopped == units[:before] and len(units)==before+5
    toggle(514,0)
    frame()
    assert stopped==units
    other_model, other_parent, other_vt, other_getter = (g.alloc(n) for n in (1400,128,320,4))
    g.put(actor+9124,other_model)
    g.put(other_model,other_vt)
    g.put(other_model+1172,1)
    g.put(other_model+1176,1)
    g.put(other_vt+304,other_getter)
    g.stub(other_getter,lambda *_:other_parent)
    for idx,weapon in enumerate((1,3,0,7,11,2)):
        write(eq+1236,"B",weapon)
        first=512+3*idx
        for level in (1,2,3):
            toggle(first+level-1,1)
            before=len(units)
            frame()
            if level==3:
                assert len(units)==before
                continue
            hands=2 if weapon==11 else 1
            route=2+2*idx+level-1
            assert len(units)==before+5*hands,(weapon,level,len(units),before)
            assert [g.get(u+68) for u in units[before:]]==list(range(route*5,route*5+5))*hands
            assert [g.get(u+320) for u in units[before:]]==[parent]*5+[other_parent]*(5*(hands-1))
        toggle(first+2,0)
        frame()
        assert sorted(stopped)==sorted(units)
    # A native pool retirement must rebind only the missing layer. The
    # reclaimed handle must not be stopped again when the hunter sheathes.
    write(eq+1236,"B",1)
    toggle(512,1)
    frame()
    first_five = units[-5:]
    count = len(units)
    g.stub(g.originals[0x32A104], lambda *_: 0)
    g.run(g.hooks[0x32A104], first_five[2])
    frame()
    assert len(units) == count+1 and g.get(units[-1]+68) == 12
    assert len(stopped) == count-5
    toggle(512,0)
    frame()
    assert stopped[-5:] == first_five[:2] + units[-1:] + first_five[3:]
    print("07 Azure: PUR1 single-layer recovery and no stale stop passed")
    print("07 Azure: all six PEL pairs, dual anchors, switches, saturation and removal passed")
    print("07: Azure Sword 3013:2/3, joint, 168-frame persistent binding, sheathe, area, equip, disable passed")


if __name__ == "__main__":
    args=SimpleNamespace(sdk=Path(sys.argv[1]),plugin=PLUGIN)
    if len(sys.argv)>2:
        args.skills=Path(sys.argv[2])
    check(args)
    if hasattr(args, "skills"):
        for reverse in (False,True):
            check(args,True,reverse)
