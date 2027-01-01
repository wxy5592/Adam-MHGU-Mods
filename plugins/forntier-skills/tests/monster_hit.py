"""Replay the SDK's lazy MonsterHunterHit registration before and after E529."""
import argparse
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_skills as replay
import hit
import lion
from gu_replay import STACK
from unicorn import UC_HOOK_CODE, arm_const as arm
from verify_style import api_for

MONSTER, BODY = 0x178B00, 0x16BEA0
KIND = 0x1001


def start(sdk, monster_first):
    assert replay.PLUGIN.read_bytes() == (replay.BUILD / "frontier_skills.nro").read_bytes()
    g = replay.boot(replay.ELF, None, order=())
    g.inline_hooks = g.inline_hooks | replay.SITES | {0x170968, 0x9D6F8}
    g.grid_hooks = g.grid_hooks | replay.SITES | {0x170968, 0x9D6F8}
    g.symbols = dict(replay.symbols())
    replay.adam.load(g)
    replay.load_registration(g)
    g.put(0x188C76C, replay.MANAGER)
    g.events = []
    original = g.hook

    def branch(target):
        return struct.pack("<II", 0xE51FF004, target)

    def install(ret, addr, detour, saved):
        if addr not in (MONSTER, BODY):
            return original(ret, addr, detour, saved)
        # Ordinary replay hooks only redirect the PC. Write the real ARM
        # detour in guest memory so the second plugin sees the patched bytes.
        assert saved and addr not in g.hooks
        words = (0xE92D4FF0, 0xE24DD004) if addr == MONSTER else (0xE5D80001, 0xE3A01902)
        code = bytes(g.cpu.mem_read(addr, 8))
        assert code == struct.pack("<II", *words)
        resume = g.alloc(16)
        g.cpu.mem_write(resume, code + branch(addr + 8))
        g.put(saved, resume)
        g.trampolines[addr] = g.originals[addr] = resume
        g.hooks[addr] = detour
        g.cpu.mem_write(addr, branch(detour))
        g.cpu.mem_write(ret, bytes(24))
        return ret

    g.hook = install
    order = [(sdk, 0x9000000), (replay.PLUGIN, replay.BASE)]
    for path, base in order if monster_first else reversed(order):
        ex = g.load(path, base, {"mhgu_sdk_runtime_wait_for_host": lambda *_: 0})
        for name in ("forge_onLoad", "forge_onInit"):
            if name in ex:
                g.run(ex[name], replay.MANAGER)
        if path == sdk:
            try:
                api = g.get(api_for(g, b"mhgu::MonsterCombatV2", b"MCB2"))
            except AssertionError:
                api = api_for(g, b"mhgu::MonsterHunterHit", b"MHH1")
            callback = g.alloc(4)
            g.stub(callback, lambda *_: g.events.append("monster hit"))
            assert MONSTER not in g.hooks
            assert g.run(g.get(api), KIND, callback) == 1
            assert 0x9000000 <= g.hooks[MONSTER] < replay.BASE
        else:
            g.skill_exports = ex
    g.run(g.skill_exports["forge_onUpdate"], replay.MANAGER)
    services = replay.hit_services(g)
    assert (replay.SITES - services.keys()) <= g.hooks.keys(), g.logs
    assert not services.keys() & g.hooks.keys()
    assert g.hooks[BODY] == g.symbols["skills_body"]
    g.skill_contact = (next(addr for name, addr in g.symbols.items()
                            if name.endswith("7contact10hunter_hit"))
                       if 0x176AD0 in services else 0x176AD0)
    g.skill_resume = g.trampolines.get(0x176AD0, 0x176AD0)
    expected = [MONSTER, BODY] if monster_first else [BODY, MONSTER]
    assert [a for a in g.hooks if a in expected] == expected
    assert g.get(BODY - 4) == 0xEB003317
    for addr in expected:
        assert g.cpu.mem_read(addr, 8) == branch(g.hooks[addr])
    replay.select_character(g, 0)
    g.actor, g.eq, g.remote = replay.hunters(g)
    return g


def contact(g):
    """Run GU's BL, SDK detour, simulated native settlement and E529 detour."""
    lion.set_level(g, 1)
    actor, body, point = g.actor, g.alloc(184), g.alloc(16)
    g.put(body + 12, g.enemy)
    lion.write(g, body + 16, "B", 1)
    lion.write(g, body + 52, "H2xHB", 77, 21, 1)
    lion.write(g, body + 109, "B", 2)

    def pending(manager, raw, target, pos):
        sp = g.cpu.reg_read(arm.UC_ARM_REG_SP)
        assert (manager, raw, target, pos) == (g.collision, body, actor, point)
        assert g.get(sp) == g.get(sp + 4) == point
        g.put(actor + 12768, 1)
        lion.write(g, actor + 12820, "HBBHHh", 0, 1, 0, 0, 17, 5)
        g.events.append("GU")
        return 1

    def observe(cpu, *_):
        assert cpu.reg_read(arm.UC_ARM_REG_R0) == actor
        assert cpu.reg_read(arm.UC_ARM_REG_R1) == body
        g.events.append("E529")

    resume = g.trampolines[MONSTER]
    g.stub(resume, pending)
    incoming = g.symbols["skills_incoming"]
    spy = g.cpu.hook_add(UC_HOOK_CODE, observe, begin=incoming, end=incoming)
    lion.settle_body(g, g.collision, body, actor, point)
    assert g.events == ["GU", "monster hit", "E529"], g.events
    assert g.cpu.reg_read(arm.UC_ARM_REG_SP) == STACK
    g.cpu.hook_del(spy)
    g.cpu.hook_del(g.traps.pop(resume))
    # The real E529 handler must have retained this attack's power. An
    # unguarded type-1 hit at 21 crosses its threshold and drops one stage.
    g.stub(g.trampolines[0x2F0F04], lambda *_: 9)
    assert g.run(0x2F0F04, actor, 5, 0) == 9
    lion.tick(g)
    assert lion.state(g) == (6000, 6000, 0), lion.state(g)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    args = parser.parse_args()
    for first in (True, False):
        contact(lion.prepare(start(args.sdk, first)))
        lion.combat(lion.prepare(start(args.sdk, first)))
        hit.verify(start(args.sdk, first), both=True)
        print(f"Monster hit {'before' if first else 'after'} E529: contact, combat and reflection passed")


if __name__ == "__main__":
    main()
