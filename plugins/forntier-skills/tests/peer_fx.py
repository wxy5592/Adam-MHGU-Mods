"""Replay the GU hunter snapshots and actual packaged particle banks on two clients."""
import struct
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from verify_skills import start
from unicorn import arm_const as arm
import garou
import hit
import lion
import lion_fx
import lion_stats
import menu
import reflect_fx
from lion import write, tick

LEGACY, TAG = 0xf51c, 0xf51d
OPTION = "显示队友特效"


def capture(g, tags=(LEGACY, TAG)):
    net, proc, state = [g.alloc(n) for n in (1700, 128, 256)]
    g.put(0x18843F0, net)
    g.put(net + 520, state)
    g.put(state + 232, 2)
    g.put(net + 1072, proc)
    packets = []

    def send(owner, _, ptr, size):
        assert owner == proc and size == 16
        assert g.get(g.cpu.reg_read(arm.UC_ARM_REG_SP)) == 0x1040
        if g.half(ptr + 10) in tags:
            packets.append(bytes(g.cpu.mem_read(ptr, 24)))

    g.stub(g.originals.get(0x9FC3D8, 0x9FC3D8), send)

    def take(kind):
        assert packets
        data = packets.pop(0)
        assert data[12] & 3 == kind, data.hex()
        # A subsequent normal packet must not repeat a cue from stack residue.
        n = len(packets)
        g.run(0x203ADC, proc, g.actor)
        assert len(packets) == n
        return data
    take.pending = packets
    return take


def observer(g, *, preload=False):
    menu.set_lion(g, False)
    g.cpu.hook_del(g.traps.pop(g.symbols["lion_emit"]))
    actor = g.remote
    g.put(actor + 1172, g.alloc(20 * 160))
    g.put(actor + 1176, g.alloc(256))
    g.cpu.mem_write(g.get(actor + 1176), bytes(range(20)) + b"\xff" * 236)
    banks = {"frontier_gap": reflect_fx.load_pel(g, "frontier_gap", 57),
             "frontier_ammo_save": reflect_fx.load_pel(g, "frontier_ammo_save", 10),
             "frontier_vampire": reflect_fx.load_pel(g, "frontier_vampire", 12),
             "frontier_adapt": reflect_fx.load_pel(g, "frontier_adapt", 4),
             "frontier_shifuku": reflect_fx.load_pel(g, "frontier_shifuku", 84),
             "frontier_makunashi": reflect_fx.load_pel(g, "frontier_makunashi", 20),
             "frontier_kougeki": reflect_fx.load_pel(g, "frontier_kougeki", 32),
             "frontier_kouryu": reflect_fx.load_pel(g, "frontier_kouryu", 12),
             "frontier_katsu": reflect_fx.load_pel(g, "frontier_katsu", 35),
             "frontier_moushin": reflect_fx.load_pel(g, "frontier_moushin", 35),
             "frontier_thunder": reflect_fx.load_pel(g, "frontier_thunder", 21),
             "frontier_lion": lion_fx.particle_list(g),
             "frontier_reflect": reflect_fx.particle_list(g),
             "frontier_garou": reflect_fx.load_pel(g, "frontier_garou", 2)}
    for pel in banks.values():
        g.put(pel + 80, 1)
    units, requests = [], []
    if preload:
        banks["frontier_hiden"] = reflect_fx.load_pel(g, "frontier_hiden", 15)
        g.put(banks["frontier_hiden"] + 80, 1)
    def load(_, kind, path, flags):
        if preload and kind == 0x2125210:
            assert flags == 1 and g.string(path) == r"player\mot\frontier_shuren\kicks"
            return 0
        assert kind == 0x1889FDC and flags == 2
        key = g.string(path).split("\\")[1]
        requests.append(key)
        return banks[key]
    scene, manager = reflect_fx.scene_queue(g, units, load)
    g.put(0x188A0D4, manager)
    g.put(0x2126F48, g.alloc(16))
    ptr = g.alloc(24)
    if preload:
        g.run(g.skill_exports["forge_onUpdate"])
        assert sorted(requests) == sorted(banks) and not units, requests

    def deliver(data, bank=None):
        units.clear()
        before = lion_stats._snapshot(g, g.actor)
        hp = g.get(g.get(g.enemy + 5160) + 880)
        for _ in range(2):
            g.cpu.mem_write(ptr, data)
            g.run(0x203C68, 0, ptr, 1)
        assert lion_stats._snapshot(g, g.actor) == before
        assert g.get(g.get(g.enemy + 5160) + 880) == hp
        if preload:
            assert len(requests) == len(banks), requests
        if not bank:
            assert not units
        else:
            assert units and all(g.get(u + 52) == banks["frontier_" + bank] for u in units)
        return [(g.get(u + 68), g.half(u + 194), g.get(u + 320),
                 struct.unpack("<3f", g.cpu.mem_read(u + 304, 12))) for u in units]
    deliver.units = units
    return deliver


def verify(sdk):
    src = garou.setup(start(sdk))
    dest = garou.setup(start(sdk, reverse=True))
    deliver = observer(dest, preload=True)
    take = capture(src)
    menu.set_garou(src)
    menu.set_shuren(src)
    garou.capacity(src, 150)

    def crit():
        garou.roll(src, 100, 1.35)
        tick(src, 4)
        return take(3)

    first = crit()
    assert int.from_bytes(first[20:], "little") & 0xffff8000 == 0xa6538000
    assert [x[0] for x in deliver(first, "garou")] == [0, 1]
    assert lion_stats._snapshot(dest, dest.remote) == (240, 40, 37, 22)
    deliver(first)
    menu.mode(dest, "默认开", "默认关")
    deliver(crit())
    menu.preference(dest, "饿狼+2", OPTION, "跟随默认", "开")
    assert len(deliver(crit(), "garou")) == 2
    menu.mode(dest, "默认关", "强制全关")
    deliver(crit())
    garou.roll(dest, 100, 1.35, dest.remote)
    menu.mode(dest, "强制全关", "默认开")
    assert len(deliver(crit(), "garou")) == 2
    write(dest, dest.remote + 4180, "B", 8)
    deliver(crit())
    write(dest, dest.remote + 4180, "B", 7)
    write(dest, dest.lion_remote_eq + 1236, "B", 15)
    deliver(crit())
    write(dest, dest.lion_remote_eq + 1236, "B", 0)
    write(dest, dest.remote + 5078, "h", 0)
    deliver(crit())
    write(dest, dest.remote + 5078, "h", 100)
    menu.preference(dest, "狮子奋迅", OPTION, "跟随默认", "关")
    write(src, src.gauge + 12, "B", 1)
    tick(src)
    tick(src)
    deliver(take(0))
    menu.mode(dest, "默认开", "强制全开")
    tick(src, 36)
    tick(src)
    assert not take.pending  # first sustained pulse is generated on the receiver
    tick(dest, 36)
    assert not deliver.units
    tick(dest)
    assert [(dest.half(u+194), dest.get(u+320)) for u in deliver.units] == [(8, dest.remote+0xfd0)]*6
    write(src, src.gauge + 12, "B", 1)
    tick(src)
    tick(src)
    assert [x[0] for x in deliver(take(0), "lion")] == list(range(41,56))
    menu.mode(dest, "强制全开", "默认开")
    deliver.units.clear()
    tick(dest, 38)
    assert not deliver.units
    tick(src, 88)
    heartbeat=take(0)
    assert not (int.from_bytes(heartbeat[16:], "little") >> 32 & 1)
    deliver(heartbeat)
    menu.mode(dest, "默认开", "强制全开")
    tick(dest, 30)
    assert len(deliver.units)==12
    menu.set_lion(src, False)
    tick(src)
    deliver(take(0))
    tick(dest, 60)
    assert not deliver.units
    menu.mode(dest,"强制全开","默认开")

    guard = lion.prepare(start(sdk))
    take = capture(guard)
    def reflect(manager, check):
        menu.set_enabled(guard)
        assert guard.run(0x2EE508, guard.actor) == 1
        check([102])
        write(guard, guard.get(0x2126764)+104, 'f', 2.)
        tick(guard)
    hit.verify(guard, guard_scene=reflect)
    start_fx, hit_fx = take(1), take(2)
    # The sender's sequence starts over when a different peer takes this slot.
    dest.put(dest.get(0x1885B58) + 32, 0)
    tick(dest)
    dest.put(dest.get(0x1885B58) + 32, dest.remote)
    seen = deliver(start_fx, "reflect")
    assert [x[0] for x in seen] == reflect_fx.FLASH
    assert seen[0][-1] == (36., 84., 12.), seen[0]
    seen = deliver(hit_fx, "reflect")
    assert len(seen) == 2 and seen[0][-1] == (36., 84., 300.)
    deliver(start_fx)
    print("Two clients: actual GU stat packets, duplicate rejection, E252/E518/E529 particles, area, slot, cat and HUD isolation passed")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
