"""Four GU clients with distinct Adam dependencies and GS day settings."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from verify_components import API, BASE, DAY, MANAGER, PLUGIN, SETTER, adam, api_for, components
import azure_sdk
import verify_style
import verify_gs_db_multiplayer as net


def prepare(g, slot):
    # First two clients run the same GS with no Adam services / Adam SDK alone.
    if slot == 0:
        return
    before = dict(g.hooks)
    g.put(0x188C76C, MANAGER)
    g.inline_hooks |= DAY | {0xE3FF8}
    g.grid_hooks |= DAY | {0xE3FF8}
    plugins = [(adam.PLUGIN, adam.BASE)]
    if slot >= 2:
        plugins.extend([
            (PLUGIN, BASE),
            (components.ROOT.parent / "weapon-day/weapon_day.nro", 0xA200000),
        ])
    exports = [g.load(path, base) for path, base in plugins]
    for callback in ("forge_onLoad", "forge_onInit", "forge_onUpdate"):
        for module in exports:
            if callback in module:
                g.run(module[callback], MANAGER)
    assert all(g.hooks[pc] == fn for pc, fn in before.items())
    assert set(g.hooks) - before.keys() == (DAY if slot >= 2 else set())
    if slot >= 2:
        query = g.get(api_for(g, API, b"WFL1"))
        active = int(slot == 3)
        assert g.run(SETTER, 9, active) and g.run(query, 9) == active


if __name__ == "__main__":
    azure_sdk.use_sdk(verify_style, Path(sys.argv[1]))
    net.character_save = azure_sdk.selected_styles
    net.verify_guard_network(prepare)
    net.verify_guard_without_block()
    net.verify_repeat_guard()
    print("GS guard: no Adam, SDK only, day off/on, re-guard and negative control passed")
