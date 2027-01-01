"""Load the actual ARM dispatcher. Only OS enumeration and Forge are simulated."""
from pathlib import Path
from stock_locate import install

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / "hooks/adam_weapon_hooks.nro"
BASE = 0xb800000

def activate(g, controllers, hook_path=HOOKS, base=BASE, require=True):
    install(g)
    prior = dict(g.hooks)
    spans = {addr:addr+g.get(addr+0x24) for addr in controllers.values()}
    # Forge copies *two* instructions from an NRO and redirects subsequent execution.
    original = g.hook
    def capture(ret, addr, detour, saved):
        assert any(lo <= addr < hi-4 for lo,hi in spans.items()), hex(addr)
        assert not any(abs(pc-addr)<8 for pc in g.hooks), hex(addr)
        g.grid_hooks = g.grid_hooks | {addr}
        g.inline_hooks = g.inline_hooks | {addr}
        return original(ret, addr, detour, saved)
    exports=g.load(hook_path,base,{"forge_hook_create":capture})
    for cb in ("forge_onLoad","forge_onInit","forge_onUpdate","forge_onUpdate"):
        if cb in exports: g.run(exports[cb],0x7030000)
    additions = set(g.hooks)-set(prior)
    assert all(g.hooks.get(site)==addr for site,addr in prior.items())
    if require:
        for start,end in spans.items():
            assert any(start <= pc < end for pc in additions), (hex(start),g.logs[-5:])
    return additions
