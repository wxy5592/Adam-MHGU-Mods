"""Local GU 1.4 + HDM2 + DPS Meter replay. Runs only with --dps."""
from hashlib import sha256
import struct

from unicorn import arm_const as arm

DPS_SHA = "41f59fed488a8228343a215145f7ac157e1b44d553909c548ab050b9c629f061"
DPS_BASE = 0xA400000
DPS_SITES = {0x170968: 0x46BC, 0x9D6F8: 0x3C3C}


def chain_hook(g, ret, addr, detour, save):
    # Preserve the existing jump and its destination in the trampoline.
    c = g.cpu
    old = bytes(c.mem_read(addr, 8))
    assert struct.unpack("<II", old) == (0xE51FF004, g.hooks[addr])
    tr = g.alloc(16)
    c.mem_write(tr, old + struct.pack("<II", 0xE51FF004, addr + 8))
    c.mem_write(addr, struct.pack("<II", 0xE51FF004, detour))
    g.put(save, tr)
    g.hooks[addr] = detour
    c.mem_write(ret, struct.pack("<6I", addr, detour, tr, 0, 0, 0))
    return ret


def install_dps(g, path):
    assert sha256(path.read_bytes()).hexdigest() == DPS_SHA, "unknown DPS build"
    cfg = b"[display]\nenabled = true\n"
    c = g.cpu
    c.reg_write(arm.UC_ARM_REG_C13_C0_3, 0x7040000)
    chain = {}

    def hook(ret, addr, detour, save):
        # DPS defers both registrations until Update. The first two words
        # already form each HDM2 hook. Preserve this pair together.
        assert save and detour == DPS_BASE + DPS_SITES[addr]
        chain[addr] = detour - DPS_BASE
        return chain_hook(g, ret, addr, detour, save)

    def open_ini(out, path, mode, *_):
        assert g.string(path) == "savedata:/mhgu_dps_meter.ini" and mode == 1
        g.put(out, 1)
        return 0

    def size(out, handle, *_):
        assert handle == 1
        c.mem_write(out, struct.pack("<Q", len(cfg)))
        return 0

    def read(handle, _, offset, high):
        assert handle == 1 and not offset and not high
        sp = c.reg_read(arm.UC_ARM_REG_SP)
        dst, size = g.get(sp), g.get(sp + 4)
        assert size == len(cfg)
        c.mem_write(dst, cfg)
        return 0

    exports = g.load(path, DPS_BASE, {
        "forge_hook_create": hook,
        "forge_log": lambda *_: 0,
        "_ZN2nn2fs8OpenFileEPNS0_10FileHandleEPKci": open_ini,
        "_ZN2nn2fs9CloseFileENS0_10FileHandleE": lambda *_: 0,
        "_ZN2nn2fs11GetFileSizeEPxNS0_10FileHandleE": size,
        "_ZN2nn2fs8ReadFileENS0_10FileHandleExPvj": read,
    })
    manager = g.alloc(300)
    for name in ("forge_onLoad", "forge_onInit", "forge_onUpdate", "forge_onUpdate"):
        g.run(exports[name], manager)
    assert chain == DPS_SITES, chain
