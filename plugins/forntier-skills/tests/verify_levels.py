"""Native menu and rank transitions. All saves are owned by the ARM replay."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent))
from verify_skills import start
import menu, lion, lion_stats, garou, thunder, kaiki, kenshin, shuren, batsunou, immunity, gouhou, charge_power
from unicorn import arm_const as arm
from lion import write


def select(g, name, value, slot=0):
    with menu.window(g, slot) as (press, _, panel, text):
        menu.open_list(g, press, panel, text)
        group = menu.select_label(g, press, panel, text, name)
        press(menu.A)
        assert text[3,1] == ("技能等级" if name in menu.MAX else "技能开关")
        press(menu.A)
        old=dict(g.files)
        for _ in range(5):
            if text[3,2]==value:
                break
            press(menu.RIGHT)
        assert text[3,2]==value and g.files == old, (name, value, text[3,2])
        press(menu.A)
        press(menu.B)
        # The overview may promote the displayed rank. Reopen the actual
        # editor to ensure the base setting survived the display change.
        assert (text[group,2] == "关") == (value == "关")
        press(menu.A)
        assert text[3,2] == value
        press(menu.B)
        assert menu.leave(press)==2


def new_settings(sdk):
    from verify_overview import record, PATH
    # A legacy character with Kaiki, Moushin and old tier/boost choices.
    bits = (1 << 7) | (1 << 14) | (1 << 34) | (1 << 472) | (1 << 474) | (1 << 499)
    g = start(sdk, {PATH.format(0): record(0, bits)})
    write(g, g.eq + 1236, "B", 3)
    select(g, "红焰的威光", "红焰的威光+1")
    menu.preference(g, "红焰的威光", "喝强化", "关", "喝强化")
    menu.preference(g, "喝", "喝强化", "喝强化")
    bits ^= 1 << 499
    bits |= (1 << 35) | (1 << 462)
    for name, bit, boost, slot in (("雌伏", 36, 476, 16), ("幕无", 37, 477, 17)):
        select(g, name, "开")
        menu.preference(g, name, name + "强化", name + "强化", "关")
        menu.preference(g, name, "显示队友特效", "跟随默认", "关")
        bits |= (1 << bit) | (1 << boost) | (2 << (1013 - (slot - 2)*2))
    key = PATH.format(0)
    assert g.files[key] == record(0, bits), hex(int.from_bytes(g.files[key][8:-4], "little") ^ bits)
    cold = g.reboot(g.files)
    write(cold, cold.eq + 1236, "B", 3)
    for slot in (0, 1, 2):
        for name in ("雌伏", "幕无"):
            menu.preference(cold, name, "技能开关", "关" if slot else "开", slot=slot)
            menu.preference(cold, name, name + "强化", name + "强化" if slot else "关", slot=slot)
        menu.preference(cold, "红焰的威光", "技能等级", "关" if slot else "红焰的威光+1", slot=slot)
    select(cold, "红焰的威光", "红焰的威光+2")
    assert cold.files[key] == record(0, bits ^ (1 << 462))
    menu.preference(cold, "喝", "喝强化", "喝强化", "关")
    menu.preference(cold, "红焰的威光", "喝强化", "关")
    print("E472/E473, E514, E520, Z023/024/025, peer slots and legacy FSK1 bits passed")


def ranged_settings(sdk):
    from verify_overview import record, PATH
    # Old rank/boost choices, including the neighbouring Vampire, Hiden and
    # peer fields. Compare whole records with independent FSK1 checksums.
    legacy = ((1 << 18) | (1 << 34) | (1 << 38) | (1 << 402) | (3 << 404)
              | (3 << 406) | (1 << 472) | (1 << 474) | (1 << 981))
    files = {PATH.format(i): record(i, legacy) for i in range(3)}
    g = start(sdk, dict(files))
    ammo, boost = "弹丸节约术", "弹丸节约术强化"
    labels = ("关", "节约名人", "节约达人")
    boosts = ("关", boost + "+1", boost + "+2")
    write(g, g.eq + 1236, "B", 6)
    menu.preference(g, ammo, "技能等级", "关")
    menu.preference(g, "空隙", "技能开关", "关")
    menu.preference(g, ammo, boost, boosts[1])
    assert g.files == files

    def check(slot, bits):
        key = PATH.format(slot)
        files[key] = record(slot, legacy | bits)
        assert g.files == files, (slot, hex(int.from_bytes(g.files[key][8:-4], "little") ^ (legacy | bits)))

    # Select the two new peer settings independently. They occupy slots 19/20.
    menu.preference(g, ammo, "显示队友特效", "跟随默认", "关")
    check(0, 2 << 979)
    menu.preference(g, "空隙", "显示队友特效", "跟随默认", "开")
    peer = (2 << 979) | (1 << 977)
    check(0, peer)
    select(g, "空隙", "开")
    check(0, peer | (1 << 40))

    for slot, rank in enumerate(labels):
        bits = 0 if slot == 0 else (1 << 39) | ((2 - slot) << 398)
        if slot == 0:
            bits |= peer | (1 << 40)
        select(g, ammo, rank, slot)
        check(slot, bits)
        old = boosts[1]
        for z in (1, 2, 0):
            if old != boosts[z]:
                menu.preference(g, ammo, boost, old, boosts[z], slot=slot)
                old = boosts[z]
            check(slot, bits | ((z ^ 1) << 400))
            with menu.window(g, slot) as (press, _, panel, text):
                menu.open_list(g, press, panel, text)
                group = menu.select_label(g, press, panel, text, ammo)
                tier = min(3, slot + z) if slot else 0
                assert text[group, 2] == ("关", "节约名人", "节约达人", "节约达人 ↑")[tier]
                if tier:
                    rates = ((), (15, 20), (30, 60), (47, 90))[tier]
                    assert all(f"{n}%" in text["help"] for n in rates), text["help"]
                press(menu.A)
                assert text[3, 2] == rank and text[5, 2] == boosts[z]
                press(menu.DOWN)
                press(menu.DOWN)
                assert "47%" in text["help"] and "90%" in text["help"]
                press(menu.B)
                assert menu.leave(press) == 2
        if slot:
            menu.preference(g, ammo, boost, boosts[0], boosts[slot], slot=slot)
            check(slot, bits | ((slot ^ 1) << 400))

    # A failed write leaves both the stored offset and editor value intact.
    with menu.window(g, 1) as (press, _, panel, text):
        menu.open_list(g, press, panel, text)
        menu.select_label(g, press, panel, text, ammo)
        press(menu.A)
        press(menu.A)
        press(menu.RIGHT)
        g.fs_failures["write"] = 0x302
        press(menu.A)
        assert "未保存" in text["help"] and g.files == files
        press(menu.B)
        assert text[3, 2] == labels[1]
        press(menu.B)
        assert menu.leave(press) == 2

    g = g.reboot(dict(files))
    write(g, g.eq + 1236, "B", 10)
    for slot in range(3):
        menu.preference(g, ammo, "技能等级", labels[slot], slot=slot)
        menu.preference(g, ammo, boost, boosts[slot], slot=slot)
        menu.preference(g, "空隙", "技能开关", "关" if slot else "开", slot=slot)
    select(g, "空隙", "关")
    check(0, peer | (1 << 400))
    select(g, ammo, labels[2], 1)
    check(1, 1 << 39)
    select(g, ammo, labels[1], 1)
    check(1, (1 << 39) | (1 << 398))
    select(g, ammo, "关", 1)
    check(1, 0)

    # Reserved offsets 2 and 3 cannot enable a hidden rank. Raw Z016 value
    # 2 decodes outside the three choices and is read as disabled.
    for i in (0, 1):
        bad = legacy | (1 << 39) | ((2 + i) << 398) | (2 << 400)
        files[PATH.format(i)] = record(i, bad)
    g = g.reboot(dict(files))
    write(g, g.eq + 1236, "B", 4)
    for i in (0, 1):
        menu.preference(g, ammo, "技能等级", "关", slot=i)
        menu.preference(g, ammo, boost, "关", slot=i)
    assert g.files == files
    print("E453/E454/E523, Z016, bits 39/40 and 398..401, peer slots 19/20 and FSK1 isolation passed")


def combined(sdk):
    import encho, makunashi, shifuku, moushin
    g = shifuku.setup(sdk)
    a = g.actor
    write(g, g.eq + 1236, "B", 11)
    write(g, a + 9478, "H2xH", 16, 82)
    makunashi.contacts(g)
    select(g, "雌伏", "开")
    select(g, "幕无", "开")
    encho.choose(g, 2)
    write(g, a + 5078, "h", 40)
    lion.tick(g)
    moushin.gp(g)
    # The first timed GP adds three layers. E180 multiplies them, then
    # boosted E458 adds a flat 100. E520 only modifies affinity and crit.
    g.strike(12)
    lion.tick(g)
    for rank, attack, fire in ((2, 595, 44), (1, 430, 40), (0, 330, 37)):
        encho.choose(g, rank)
        panel = lion_stats._refresh(g)
        assert panel == (attack, 25, fire, 22), (rank, panel)
        makunashi.check(g, 1)
    select(g, "雌伏", "关")
    assert lion_stats._refresh(g) == (240, 25, 37, 22)
    select(g, "幕无", "关")
    assert lion_stats._refresh(g) == (240, -10, 37, 22)
    print("E514 Valor DB + E520 + E472/E473: order, tier switch and independent removal passed")


def verify(sdk):
    ranged_settings(sdk)
    new_settings(sdk)
    combined(sdk)
    g=start(sdk)
    select(g, "反射", "反射+1")
    menu.preference(g, "反射", "反射强化", "反射强化+1", "反射强化+3")
    select(g, "反射", "反射+2", 1)
    menu.preference(g, "反射", "反射强化", "反射强化+1", "关", slot=1)
    menu.preference(g, "豪放", "风压强化", "风压强化+1", "风压强化+4")
    cold = g.reboot(g.files)
    for slot, rank, boost in ((0,"反射+1","反射强化+3"),(1,"反射+2","关"),(2,"关","反射强化+1")):
        menu.preference(cold,"反射","技能等级",rank,slot=slot)
        menu.preference(cold,"反射","反射强化",boost,slot=slot)
    menu.preference(cold, "豪放", "风压强化", "风压强化+4")
    menu.preference(cold, "豪放", "耐震强化", "耐震强化+1")
    print("Three slots, rank overrides, Z008+4 and Z020 reload passed")

    g=start(sdk)
    a=batsunou.prepare(g)
    select(g,"拔纳术","拔纳术+1")
    g.run(0x2A2560,a,0)
    assert batsunou.sample(g,a)==(3,60),batsunou.sample(g,a)
    g.run(0x2A2560,a,1)
    assert g.run(0x2A69DC,a)==1
    assert batsunou.sample(g,a)==(2,120)
    select(g,"拔纳术","拔纳术+2")
    assert g.run(0x2A69DC,a)==2
    print("E496/E497 stance, E177, HP and stamina passed")

    g=garou.setup(start(sdk))
    garou.capacity(g,150,150)
    select(g,"饿狼","饿狼+1")
    assert lion_stats._panel(g,g.eq)[1]==40
    g.put(g.eq+396,g.skills)
    assert g.run(0x2A69DC,g.actor)==1
    g.put(g.eq+396,0)
    garou.roll(g,100,1.25)
    select(g,"饿狼","饿狼+2")
    garou.roll(g,100,1.35)
    print("E251/E252 affinity, evasion and crit passed")

    g=start(sdk)
    kenshin.setup(g)
    for level, expected in [(1,(1,1,0,0)),(2,(1,1,0,1)),(3,(1,1,1,1)),(1,(1,1,0,0))]:
        select(g,"剑神",f"剑神+{level}")
        assert kenshin.abilities(g)==expected, kenshin.abilities(g)
        if level==1:
            assert kenshin.wear(g,-4)==-2
            assert kenshin.wear(g,-1)==-1
            assert kenshin.wear(g,-4,1)==-4
            for native in (85, 268, 286, 303, 278, 296):
                word = g.skills + 988 + (native // 32) * 4
                g.put(word, 1 << (native % 32))
                assert kenshin.wear(g,-4)==-2, native
                g.put(word, 0)
    print("E492/E493/E525 components and wear passed")

    g=start(sdk)
    shuren.setup(g)
    select(g,"手练","手练+1")
    g.cpu.reg_write(arm.UC_ARM_REG_S0,0x42200000)
    g.run(0x11681DC,g.actor)
    assert g.cpu.reg_read(arm.UC_ARM_REG_S0)==0x42100000
    assert not g.run(0x2864C4,g.actor,152)
    print("E527 native GS 40 -> 36, no E528 passed")

    g=start(sdk)
    immunity.setup(g)
    select(g,"状态异常耐性","状态异常减半")
    for src,dst in immunity.CASES[:5]:
        immunity.hit(g,src)
        assert g.half(g.actor+dst)==0
    for label in ("耐毒强化","耐麻痹强化","耐睡眠强化"):
        menu.preference(g,"状态异常耐性",label,label+"+1","关")
    for src,dst in immunity.CASES[:5]:
        immunity.hit(g,src)
        assert g.half(g.actor+dst)==5,(src,g.half(g.actor+dst))
    select(g,"状态异常耐性","状态异常无效")
    for src,dst in immunity.CASES[:5]:
        immunity.hit(g,src)
        assert g.half(g.actor+dst)==0
    immunity.hit(g,12850)
    assert g.get(g.actor+10464)
    print("E369/370 independent Z010..012, poison, paralysis, sleep passed")

    g=start(sdk)
    gouhou.setup(g)
    select(g,"豪放","豪放+1")
    for label in ("耳栓强化","风压强化","耐震强化"):
        menu.preference(g,"豪放",label,label+"+1","关")
    assert g.run(0x2F1918,g.actor,40,0,0)==1
    assert g.run(0x2F1918,g.actor,43,0,0)==0
    assert not gouhou.hit(g,5) and gouhou.hit(g,6)
    assert not gouhou.hit(g,18) and gouhou.hit(g,19)
    select(g,"豪放","豪放+2")
    assert g.run(0x2F1918,g.actor,43,0,0)==1
    assert not gouhou.hit(g,6) and gouhou.hit(g,7)
    menu.preference(g,"豪放","风压强化","关","风压强化+1")
    assert not gouhou.hit(g,7)
    print("E399/400 tiers and Z008 passed")

    g=start(sdk)
    lion.prepare(g)
    kaiki.prepare(g)
    select(g,"怪奇","开")
    g.forced_status=True
    assert lion_stats._refresh(g)==(246,-10,37,10),lion_stats._refresh(g)
    menu.preference(g,"怪奇","剧物强化","剧物强化","关")
    assert lion_stats._refresh(g)==kaiki.ACTIVE
    print("Z014 0.42 and 0.38 passed")

    for label,frames in (("关",1800),("缠雷强化+2",3600)):
        g=garou.setup(start(sdk))
        thunder.watch(g)
        menu.preference(g,"缠雷","缠雷强化","缠雷强化+1",label)
        thunder.dodge(g,5)
        lion.tick(g)
        assert thunder.state(g)==(250000,frames)
    print("Z005 60/120 seconds passed")

    g=start(sdk)
    lion.prepare(g)
    select(g,"蓄力威力提升","蓄力威力提升+1")
    c=g.actor+12320
    calls=[]
    g.stub(g.skill_resume,lambda _,h,*args:calls.append((g.half(h+56),g.half(h+80))) or 42)
    for weapon,row,power,add,elem in [(0,2,65,7,44),(2,9,76,9,38),(16,-35,338,25,38)]:
        write(g,g.eq+1236,"B",weapon)
        g.cpu.mem_write(c,bytes(184))
        g.put(c+12,g.actor)
        g.put(c+48,0x20)
        write(g,c+52,"H2xHB",16,power,1)
        g.put(c+72,16)
        write(g,c+80,"H",37)
        write(g,c+109,"B",1)
        charge_power.capture(g,c,row, -row if row<0 else None)
        g.run(g.skill_contact,g.collision,c,g.enemy,0,0,0,0,0)
        assert calls.pop()==(power+add,elem)
    print("E455 native and imported motion and element passed")


if __name__=="__main__":
    verify(Path(sys.argv[1]))
