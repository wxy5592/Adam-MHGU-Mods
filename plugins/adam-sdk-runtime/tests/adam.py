"""Load Adam SDK in the same independent ARM machine as the client."""
from pathlib import Path
BASE = 0x9C00000
PLUGIN = Path(__file__).resolve().parents[1] / "adam_sdk_runtime.nro"
def load(g):
    from verify_style import MANAGER
    g.inline_hooks = g.inline_hooks | {0xE3FF8}
    g.grid_hooks = g.grid_hooks | {0xE3FF8}
    exports = g.load(PLUGIN, BASE, {})
    for name in ("forge_onLoad", "forge_onInit", "forge_onUpdate"):
        if name in exports:
            g.run(exports[name], MANAGER)
    return exports

from contextlib import contextmanager

from unicorn import arm_const as arm

LOBBY, QUEST = (0x177E424, 14), (0x177AEB8, 10)
PAD, SAVE, GAME = 0x188C670, 0x188C76C, 0x1772C88
A, B, LEFT, RIGHT, DOWN = 0x2000, 0x4000, 0x80, 0x20, 0x40
sites = set()
NAME_COLOR, VALUE_COLOR, GREY = 0xFFFFFFFF, 0xFF60F0FF, 0xFF808080


@contextmanager
def window(g, slot, menu=LOBBY):
    """Build character menu fixtures without touching a real save."""
    prev = set(g.traps)
    pad, owner, panel = g.alloc(28000), g.alloc(2120), g.alloc(256)
    vt, options = menu
    old_pad = g.get(PAD)
    g.put(PAD, pad)
    if not g.get(SAVE):
        g.put(SAVE, g.alloc(200))
    g.put(g.get(SAVE) + 64, slot)
    g.put(owner, vt)
    g.put(owner + 56, 2)
    g.put(owner + 76, options)
    entries = 16 if menu == LOBBY else 13
    for offset, count, stride in ((168, entries, 8), (176, 7, 8), (192, entries, 12), (200, 7, 12)):
        g.put(owner + offset, g.alloc(count * stride))
        g.put(owner + offset + 4, count)
    label = g.alloc(12)
    g.cpu.mem_write(label, "选项".encode() + b"\0")
    top = g.get(owner + 168) + 8 * options
    g.put(top, 1)
    g.put(top + 4, label)

    length = 8 if menu == LOBBY else 7
    for i in range(entries):
        g.run(0x54F9C0, g.get(owner + 192) + 12*i)
    g.run(0x54ED74, owner + 216)
    g.run(0x67006C, owner, length, 1, entries, 3)
    heap, allocvt = g.alloc(4), g.alloc(56)
    g.put(heap, allocvt)
    def allocate(heap_id, n, align, *_):
        assert align == 16
        return g.alloc(n)
    g.stub(0x7AA47C, lambda *_: heap)
    for off, fn in ((28,allocate),(52,lambda *_:0)):
        f=g.alloc(4)
        g.stub(f, fn)
        g.put(allocvt+off,f)
    # Guard allocations and the real GU pager are active. Scene loading,
    # localized row setup and the two bottom-bar callbacks are substituted.
    for addr in (0x78F784,0x677D0C,0x791408,0x678E80,0x79D3A4,0x678CF8):
        g.stub(addr,lambda *_:0)
    g.run(g.get(vt+72),owner)
    assert g.get(owner+172)==g.get(owner+196)==entries+1
    assert g.half(owner+236)==entries+1
    assert g.half(owner+234)==(entries+length)//length
    g.run(g.get(vt+148),owner)
    rows=g.get(owner+168)
    assert g.get(rows+8*options+4)==label
    assert g.string(g.get(rows+8*entries+4))=="Adam模组设置"
    page,line=divmod(entries,length)
    g.cpu.mem_write(owner+229,bytes([line]))
    g.cpu.mem_write(owner+232,page.to_bytes(2,"little"))
    g.put(panel, GAME)
    g.run(0x54ED74, panel + 76)
    pager = g.alloc(200)
    g.put(panel + 112, pager)
    g.put(pager, g.alloc(128))
    for off, addr in ((24, 0x56DC28), (28, 0x56DC88), (64, 0x56E2D8)):
        g.put(g.get(pager) + off, addr)
    text = {}

    def help_text(flags, kind, bank, msg):
        if (flags, kind, bank, msg) == (4, 0, 1, 14):
            sp = g.cpu.reg_read(arm.UC_ARM_REG_SP)
            text["help"] = g.string(g.get(sp + 8))

    # Keep GU's real show/hide dispatcher (56DE60/56DFAC) and 5E635C.
    # Only replace layout backends, the slot lookup, sound and help formatting.
    g.cpu.hook_del(g.traps.pop(0x65CB3C))
    g.stub(0x65CB3C, lambda _, i, *_a: panel if i == 31 else 0)
    g.stub(0x56E808, lambda _, group, child, s: text.update({(group, child): g.string(s)}))
    # GU keeps each widget's color across text changes and page switches.
    # The value column has its own layout color, distinct from palette 0.
    layout = g.alloc(4)
    g.put(panel + 36, layout)
    colors = {}

    def get_color(gui, group, child, corner):
        assert gui == layout and corner == 0 and child in (1, 2)
        return colors.get((group, child), NAME_COLOR if child == 1 else VALUE_COLOR)

    def set_color(window, group, child, rgba):
        assert window == panel
        colors[group, child] = text["color", group, child] = rgba

    g.stub(0x547288, get_color)
    if 0x56E6FC not in g.traps:
        g.stub(0x56E6FC, set_color)
    g.stub(0x65E5BC, help_text)
    g.stub(0x56E528, lambda _, group, show, *rest: text.update({("visible", group): show}))
    for addr in (0x561220, 0x65E794, 0x57033C, 0x56E558, 0x54533C, 0x4EEB78):
        if addr not in g.traps:
            g.stub(addr, lambda *_: 0)


    def press(key=0, repeat=0):
        g.put(pad+27644,key)
        g.put(pad+27700,repeat)
        if g.get(owner+72)==0:
            result=g.run(0x66F868,owner)
            if result==1:
                g.put(owner+72,3)
            return result
        if g.get(panel+24)&255:
            g.run(g.get(g.get(panel)+76),panel)
        result=g.run(g.get(vt+104),owner)
        if result==2:
            assert g.run(g.get(vt+176),owner,entries)==0
            g.run(0x54ECC0,owner+216,0)
            g.put(owner+72,0)
            assert g.half(owner+232)==page and g.cpu.mem_read(owner+229,1)[0]==line
        return result
    try:
        g.run(g.get(vt+132),owner)
        assert 'Adam' in text["help"]
        yield press,owner,panel,text
    finally:
        if g.get(panel)!=GAME:
            g.run(g.get(vt+120),owner)
        assert g.get(panel)==GAME
        g.put(PAD,old_pad)
        for addr in set(g.traps)-prev | {0x65CB3C}:
            g.cpu.hook_del(g.traps.pop(addr))
        g.stub(0x65CB3C, lambda *_: 0)
        assert not g.io_mount and not g.opened
