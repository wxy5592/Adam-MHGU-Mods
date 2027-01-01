"""Load eight stock NROs, the standard SDK and Adam. No disk saves."""
import re
import struct
import sys
from pathlib import Path

import capstone
sys.path.insert(0, str(Path(__file__).resolve().parent))
import stock_replay as bridge
import stock_locate as locate
from verify_components import MANAGER, SAVE, PLUGIN, BASE, boot, skills, adam, components, api_for, SITES

ROOT = locate.ROOT
SOURCES = ("great", "dual", "long", "axe", "sns", "gunlance", "magnet", "tonfa")
ARM = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)

def verify_sites(path, source):
    data = path.read_bytes()
    signatures = (ROOT / "src/stock" / (source + ".rs")).read_text("utf-8")
    entries = {int(addr, 16) for addr in re.findall(r"Site::new\(\s*0x([0-9a-f]+)", signatures)}
    assert entries and len(entries) == signatures.count("Site::new(")
    for pc in entries:
        displaced = list(ARM.disasm(data[pc:pc+8], pc))
        assert len(displaced) == 2
        for op in displaced:
            assert "pc" not in op.op_str and not re.fullmatch(r"b(?:lx?|x)?(?:eq|ne|[gl][te]|hi|lo|hs|ls|mi|pl|cs|cc|vs|vc)?", op.mnemonic), (source, hex(pc), op.mnemonic)
    for pc in range(0x80, struct.unpack_from("<I", data, 36)[0], 4):
        word, = struct.unpack_from("<I", data, pc)
        if word & 0x0e000000 == 0x0a000000:
            displacement = (word & 0xffffff) - (0x1000000 if word & 0x800000 else 0)
            assert pc + 4 + displacement * 4 not in entries, (path.name, hex(pc), "branch inside hook")
    return entries

def run(sdk, folder, reverse=False, mismatch=False):
    g = boot(skills.ELF, None, order=())
    g.put(SAVE, MANAGER)
    g.inline_hooks |= skills.SITES | SITES | {0x116D464,0x11BA074,0x169D44,0x2B4E7C,0x11A4D8C,0x2AD288,0xE3FF8}
    g.grid_hooks |= g.inline_hooks | {0x16C0C0,0x17885C}
    locate.install(g)
    bases = {i+10:0xc000000+i*0x200000 for i in range(8)}
    stock = [(folder / (name + ".nro"), bases[i+10]) for i,name in enumerate(locate.NAMES)]
    sites = {base:verify_sites(path, name) for (path, base), name in zip(stock, SOURCES)}
    client = [(adam.PLUGIN, adam.BASE), (skills.REGISTRATION,0x9d00000), (skills.PLUGIN,skills.BASE),
              (PLUGIN,BASE), (bridge.HOOKS,bridge.BASE)]
    client += [(ROOT.parent / name / (name.replace("-", "_")+".nro"),0xa000000+i*0x100000)
               for i,name in enumerate(components.NAMES)]
    order = [(sdk,0x9000000)] + (list(reversed(client + stock)) if reverse else client + stock)
    exports = []
    added = set()
    expected = {base+pc for base, offsets in sites.items() for pc in offsets}
    def capture(ret, addr, detour, saved):
        assert addr in expected and not any(abs(addr-a)<8 for a in g.hooks), hex(addr)
        added.add(addr)
        g.grid_hooks |= {addr}
        g.inline_hooks |= {addr}
        return g.hook(ret, addr, detour, saved)
    for path, base in order:
        handlers = {"forge_hook_create": capture} if base==bridge.BASE else {}
        handlers["mhgu_sdk_runtime_wait_for_host"] = lambda *_:0
        exports.append((base,g.load(path,base,handlers)))
    for event in ("forge_onLoad", "forge_onInit"):
        for _, ex in exports:
            if event in ex: g.run(ex[event],MANAGER)
    assert not added
    if mismatch:
        base = bases[10]
        last = base + max(sites[base])
        g.put(last,0xe51ff004)
        expected.difference_update(base+pc for pc in sites[base])
    for _ in range(2):
        for base, ex in exports:
            if "forge_onUpdate" not in ex: continue
            previous = dict(g.hooks)
            g.run(ex["forge_onUpdate"],MANAGER)
            if base == bridge.BASE:
                assert all(g.hooks.get(site)==value for site,value in previous.items())
                # EEF1 installs its own part pass lazily at the first registered light.
                extra = set(g.hooks)-previous.keys()-expected
                assert extra <= {0x307b70,0x303c10,0x289670,0x303790}, extra
                assert all(0x9000000 <= g.hooks[pc] < 0x9000000+sdk.stat().st_size for pc in extra)
                assert all(bridge.BASE <= g.hooks[pc] < bridge.BASE+bridge.HOOKS.stat().st_size for pc in added)
    assert added==expected,(len(added),len(expected),g.logs[-8:])
    for address in added:
        resume = g.trampolines[address]
        assert g.cpu.mem_read(address,8)==g.cpu.mem_read(resume,8)
        assert g.get(resume+12)==address+8
    for name, tag in [(b"frontier::WeaponFlavorV1", b"WFL1"),(b"adam::HidenV1",b"HID1"),
                      (b"frontier::SnsWaveV1",b"SNW1"),(b"adam::MagnetStarV1",b"MGS1"),
                      (b"adam::AxeHidenFxV1",b"AXF1")]:
        assert api_for(g,name,tag)
    print("Stock integrations:",len(added),"controller hooks, reverse",reverse,"signature conflict",mismatch)

if __name__ == "__main__":
    sdk, folder = map(Path, sys.argv[1:])
    run(sdk,folder)
    run(sdk,folder,True)
    run(sdk,folder,mismatch=True)
