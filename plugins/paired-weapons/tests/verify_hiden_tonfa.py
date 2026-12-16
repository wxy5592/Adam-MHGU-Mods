"""Exercise the real HID1 and the Tonfa controller together in a single GU session."""
from pathlib import Path
import os
import sys

ROOT = Path(__file__).resolve().parents[2]
os.environ["MHGU_SDK"] = sys.argv[1]
os.environ["MHFZ_ELF"] = sys.argv[2]
sys.path.insert(0, str(ROOT / "tonfa/tests"))
import verify_port as tf
sys.path.insert(0, str(ROOT / "forntier-skills/tests"))
import verify_skills as skills


def scenario(g, actor, callbacks, charge, dispatch_time, sprite, set_action, pad,
             meter, hit, local_hit):
    set_action(1, 0)
    pad.poll(0)
    dispatch_time(3000)
    api = tf.api_for(g, b"adam::HidenV1", b"HID1")
    write, rank = g.get(api + 4), g.get(api + 8)
    assert g.run(rank, 17) == 0
    position = g.get(callbacks[b"StylePositionState"])
    physical = g.get(callbacks[b"StylePhysicalPowerV1"] + 4)
    for raw in (3, 4, 0):
        level = raw
        assert g.run(write, 17, raw)
        assert not g.run(write, 17, 12)
        assert g.run(rank, 17) == level
        assert g.run(rank, 0) == 0
        limit = 6 if level >= 4 else 5
        dispatch_time(2)
        for _ in range(76 if raw == 3 else 13 if raw == 4 else 0):
            local_hit(36)
        assert charge() == limit * 500
        assert g.cpu.mem_read(meter + 4, 1)[0] == limit
        code = g.run(position, actor) & 255
        assert code == (7 if limit == 6 else 5), (raw, code, charge())
        assert sprite(1) == (335 if limit == 6 else 130)
        assert g.run(physical, actor, 100) == 100 + 10 * limit
    print("Real WPN9 Tonfa + HID1: carrier exclusion, 5/6 cells, power, HUD and disable passed")


def start(*args, **kwargs):
    g = boot(*args, **kwargs)
    g.put(0x188C76C, tf.MANAGER)
    g.inline_hooks |= skills.SITES | {0x2AD288}
    g.grid_hooks |= g.inline_hooks | {0x16C0C0, 0x17885C}
    skills.adam.load(g)
    skills.load_registration(g)
    plugin = g.load(skills.PLUGIN, 0xA000000, {"mhgu_sdk_runtime_wait_for_host": lambda *_: 0})
    for name in ("forge_onLoad", "forge_onInit"):
        g.run(plugin[name], tf.MANAGER)
    return g


if __name__ == "__main__":
    from unittest.mock import patch
    boot = tf.boot
    with patch.object(tf, "boot", start):
        tf.replay(hiden_test=scenario)
