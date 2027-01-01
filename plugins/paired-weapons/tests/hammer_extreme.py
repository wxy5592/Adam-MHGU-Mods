"""w02 source and real NRO replay. Replace calendar, scene, geometry and
rendering. GU constructs HTS/HDP and settles KO at 170968 -> 176AD0 -> 9DB54.
All registrations complete before the first Forge update.
"""
from pathlib import Path
import math
import struct
import sys

from unicorn import UC_HOOK_CODE, arm_const as arm

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "hammer-extreme/tests"))
from hammer_fixture import Controller, VT, X, R, PRESS_R, s
from damage_target import damage_target
from verify_components import BASE, PLUGIN, ROOT, SETTER, SITES, components, adam, MANAGER
from verify_menu import SAVE
from verify_skills import symbols
from light_day_frontier import Vita, OWNER, ENV
import verify_skills as skills


def source(elf):
    v = Vita(elf.read_bytes())
    v.put(0x82C3B320, "I", ENV)
    v.put(0x82C35D10, "I", ENV + 0x4000)
    v.put(ENV + 9208, "B", 7)
    v.put(ENV + 9215, "B", 1)
    v.put(OWNER + 12, "H", 7)
    v.put(OWNER + 3, "B", 2)
    v.replace(0x816BC05C)
    v.replace(0x81869DAA, lambda *_: 4 if day else 0)
    v.replace(0x81869D1A)
    v.replace(0x816D6A40, lambda who, key, *_: int((who, key) == (OWNER, 6) and sigil))
    v.replace(0x8134EC6C)
    v.replace(0x8182B5C6)
    for day, sigil, expected in ((0, 0, 130.), (0, 1, 143.), (1, 0, 195.), (1, 1, 214.5)):
        assert v.run(0x8186A038, OWNER, 4) == day
        assert not v.run(0x8186A038, OWNER, 14)
        v.vm.reg_write(arm.UC_ARM_REG_R9, OWNER)
        v.vm.reg_write(arm.UC_ARM_REG_R11, ENV)
        v.vm.reg_write(arm.UC_ARM_REG_S17, 0x43020000)  # 130.0
        v.run(0x816FA716, end=0x816FA7B6)
        assert v.vm.reg_read(arm.UC_ARM_REG_S17) == int.from_bytes(struct.pack("<f", expected), "little")
    print("PASS Vita w02 day 4 x1.5, sigil 6 x1.1 and combined 214.5")


def controller(sdk, reverse, combat, pair, registration, occupied=False):
    updates = []

    def load(g):
        g.grid_hooks |= SITES | skills.SITES | components.HXE1 | {0x16C0C0, 0x2AD288, 0x17885C}
        g.inline_hooks |= SITES | skills.SITES | components.HXE1 | {0x2AD288}
        g.put(SAVE, MANAGER)
        if occupied:
            # An unrelated owner has claimed the scope already.
            claim = skills.hit_services(g)[0x176AD0]
            thunk = g.alloc(8)
            original = g.run(claim, thunk)
            assert original
            g.cpu.mem_write(thunk, struct.pack("<2I", 0xE51FF004, original))
        adam.load(g)
        if pair:
            components.load(g, ("weapon-day", "weapon-sigils"), reverse)
        if registration:
            skills.load_registration(g)
        clients = []
        if pair:
            clients.append((PLUGIN, BASE))
        if combat:
            clients.append((skills.PLUGIN, skills.BASE))
        for path, address in reversed(clients) if reverse else clients:
            ex = g.load(path, address, {"mhgu_sdk_runtime_wait_for_host": lambda *_: 0})
            for fn in ("forge_onLoad", "forge_onInit"):
                if fn in ex:
                    g.run(ex[fn], MANAGER)
            if "forge_onUpdate" in ex:
                updates.append(ex["forge_onUpdate"])

    t = Controller(sdk, before=load if reverse else None, after=None if reverse else load)
    g = t.g
    for callback in updates:
        g.run(callback, MANAGER)
    s.select_character(g, 0)
    return t


def dormant():
    g = s.boot(skills.ELF, None, ("registry",))
    g.put(SAVE, MANAGER)
    adam.load(g)
    claim = skills.hit_services(g)[0x176AD0]
    attempts = []
    g.cpu.hook_add(UC_HOOK_CODE, lambda *_: attempts.append(True), begin=claim, end=claim)
    before = set(g.hooks)
    ex = g.load(skills.PLUGIN, skills.BASE, {"mhgu_sdk_runtime_wait_for_host": lambda *_: 0})
    for fn in ("forge_onLoad", "forge_onInit", "forge_onUpdate"):
        g.run(ex[fn], MANAGER)
    assert not attempts and set(g.hooks) == before
    print("PASS combat without hammer and registration stays dormant")


def settle(t, pair):
    g = t.g
    enemy, status, _, part, collision, credit = damage_target(g, VT)
    zone = g.run(0xBAB60, enemy, 0)
    g.cpu.mem_write(zone, bytes([45, 60, 35, 0, 0, 0, 0, 0, 100]))
    pt = g.alloc(16)
    if pair:
        # The real 16C0C8 wrapper sees the real owner/serial. Replace geometry
        # checks with a direct call to GU 170968, keeping all eight arguments.
        so = ROOT / "target/armv7a-none-eabi/release/libpaired_weapons.so"
        bridge = dict(symbols(so, BASE))["next_collide"]
        caller = g.alloc(64)
        g.cpu.mem_write(bridge, struct.pack("<2I", 0xE51FF004, caller))
        g.cpu.mem_write(caller, struct.pack(
            "<14I", 0xE92D4010, 0xE59F3020, 0xE59F4020, 0xE3A0C000, 0xE92D1010,
            0xE1A04003, 0xE92D0018, 0xE59FC010, 0xE12FFF3C, 0xE28DD010, 0xE8BD8010,
            pt, part, 0x170968,
        ))

    def check(expected):
        before = t.get(t.hit + 86, "B")
        t.put(status + 1234, "H", 0)
        if pair:
            g.run(0x16C0C0, collision, t.hit, enemy)
        else:
            g.run(0x170968, collision, t.hit, enemy, pt, pt, pt, part, 0)
        assert g.half(status + 1234) == expected, (expected, g.half(status + 1234), credit[-1:])
        assert t.get(t.hit + 86, "B") == before
    return check


def moving_charge(t):
    # The fixture uses GU 539EFC. No animation root motion is integrated here.
    # Only the optional additive distance should reach the hunter.
    g, actor = t.g, t.actor
    for key, common, bonus in ((0, 0, 0), (39, 0, .15), (40, 0, .25),
                               (41, 0, .35), (41, 1, .55)):
        if key:
            assert g.run(SETTER, key, 1)
        assert g.run(SETTER, 66, common)
        for slot in (4, 49):
            t.idle()
            if slot == 4:
                t.tick(angle=1, common=PRESS_R)
                t.tick(100, angle=1, common=R, ended=True)
            else:
                for angle in (0, 1, 0, 1):
                    t.tick(angle=angle)
                t.state(64)
                t.tick(30, angle=1, common=PRESS_R)
            t.state(slot)
            assert t.snapshot() & 512
            for dt in (0, 1, 2):
                t.put(actor + 64, "3f", 0., 0., 0.)
                t.tick(2, angle=1, common=R, dt=dt)
                distance = math.hypot(*t.get(actor + 64, "3f"))
                assert abs(distance - 14.62 * dt * .5 * bonus) < .001, (slot, dt, distance)
    for key in (41, 66):
        assert g.run(SETTER, key, 0)


def replay(sdk, reverse, combat, pair, registration):
    t = controller(sdk, reverse, combat, pair, registration)
    g, h = t.g, t.hit
    check = settle(t, pair)
    if pair:
        moving_charge(t)
        for key in (36, 760):
            assert g.run(SETTER, key, 1)
        t.idle(drawn=False)
        t.tick(pressed=X, angle=1)
        t.state(108)
        t.tick(60, ended=True)
        t.tick(56)
        assert (g.half(h + 56), t.get(h + 86, "B")) == (48, (24,))
        for level in range(4):
            if level:
                assert g.run(SETTER, 526 + level, 1)
            t.idle()
            t.action(16, 0x8000 + 131)
            t.tick()
            t.tick(54)
            assert t.constructed == [(t.actor, f"hit_3_{min(2,level)}")]
            assert (g.half(h + 56), t.get(h + 86, "B")) == (130, (60,))
        for key in (36, 760, 529):
            assert g.run(SETTER, key, 0)
    for day, sigil, expected in ((0, 0, 130), (0, 1, 143), (1, 0, 195), (1, 1, 214)):
        if pair:
            assert g.run(SETTER, 759, day)
            assert g.run(SETTER, 386, sigil)
        elif day or sigil:
            continue
        t.idle()
        t.action(16, 0x8090)
        t.tick()
        t.tick(86)
        assert t.snapshot() & 1024 and t.get(h + 86, "B") == (127,)
        check(expected if combat else 127)
        assert t.snapshot() & 1024
        if not day and not sigil:
            t.put(h + 52, "H", 0)
            assert not t.snapshot() & 1024
            check(127)
        if pair:
            t.idle()
            t.tick(pressed=X)
            assert t.get(h + 86, "B") == (25,)
            check(25 * (11 if sigil else 10) * (3 if day else 2) // 20)
    print("PASS w02 KO, serial and scope", reverse, combat, pair, registration)


if __name__ == "__main__":
    sdk, elf = map(Path, sys.argv[1:])
    source(elf)
    for reverse in (False, True):
        for combat, pair, registration in [(False, True, False), (True, False, False),
                                            (True, True, False), (True, True, True)]:
            replay(sdk, reverse, combat, pair, registration)
        t = controller(sdk, reverse, True, False, False, occupied=True)
        assert any("Hammer HXR1 unavailable" in line for _, line in t.g.logs)
        t.action(16, 0x8090)
        t.tick()
        t.tick(86)
        settle(t, False)(127)
    dormant()
