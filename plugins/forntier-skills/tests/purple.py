"""Optional GU 1.4 replay with the user's Purple-lib r34 (API 5) NRO."""
from hashlib import sha256
from pathlib import Path
import struct
from unittest.mock import patch

from unicorn import UC_HOOK_CODE, arm_const as arm


BASE = 0x9500000
SHA256 = "4a304b896b94e43ff459825ff2f315c483151c6812e4c0300819f2a0215549f2"
sites = set()  # Purple installs its own hooks. The skills plugin uses vtable slots.


def _image(path):
    data = bytearray(Path(path).read_bytes())
    assert sha256(data).hexdigest() == SHA256, "expected purple_lib.nro r34 (API 5)"

    def word(offset):
        return struct.unpack_from("<I", data, offset)[0]

    # The shared loader accepts RELATIVE, GLOB_DAT and JUMP_SLOT. Fold the
    # seven local ABS32 references in the API table into RELATIVE addends.
    mod = word(4)
    entry = mod + word(mod + 4)
    tags = {}
    while word(entry):
        tags[word(entry)] = word(entry + 4)
        entry += 8
    for entry in range(tags[17], tags[17] + tags[18], 8):
        dest, info = struct.unpack_from("<II", data, entry)
        if info & 255 == 2:
            value = word(tags[6] + (info >> 8) * 16 + 4)
            assert value and 0x13758 <= dest <= 0x13770
            struct.pack_into("<I", data, dest, word(dest) + value)
            struct.pack_into("<I", data, entry + 4, 23)
    return bytes(data)


def _add_option(g, ex):
    # One API 5 client, matching purplelib_on_register's descriptor layout.
    # Let Purple itself check the row and decide whether Mod Options is active.
    title, labels = g.alloc(16), g.alloc(8)
    g.cpu.mem_write(title, b"Replay\0Off\0On\0")
    g.put(labels, title + 7)
    g.put(labels + 4, title + 11)

    def describe(_, language, row, out):
        assert row == 0
        g.cpu.mem_write(out, struct.pack("<4I", title, title, labels, 2))
        return 1

    name, row, noop = (g.alloc(4) for _ in range(3))
    g.stub(name, lambda *_: title)
    g.stub(row, describe)
    g.stub(noop, lambda *_: 0)
    desc = g.alloc(52)
    g.cpu.mem_write(desc, struct.pack("<7I", 52, 0, name, 1, row, noop, noop))
    assert g.run(ex["purplelib_add_options"], desc) == 1


def install(g, path, *, register=True):
    """Boot Purple alone in this VM. No installed files are changed."""
    cpu = g.cpu
    before = set(g.hooks)

    def hook(ret, addr, detour, save):
        # r34 reads back the ARM jump and trampoline to validate each hook.
        # The replay harness's usual PC callback cannot model that readback.
        assert all(abs(addr - other) >= 8 for other in g.hooks), hex(addr)
        tr = g.alloc(16)
        cpu.mem_write(tr, bytes(cpu.mem_read(addr, 8)) + struct.pack("<II", 0xE51FF004, addr + 8))
        cpu.mem_write(addr, struct.pack("<II", 0xE51FF004, detour))
        g.put(save, tr)
        g.hooks[addr] = detour
        g.trampolines[addr] = tr
        cpu.mem_write(ret, struct.pack("<6I", addr, detour, tr, 0, 0, 0))
        return ret

    def create_patch(ret, addr, src, length):
        original = g.alloc(length)
        cpu.mem_write(original, bytes(cpu.mem_read(addr, length)))
        cpu.mem_write(ret, struct.pack("<5I", addr, length, src, original, 0))
        return ret

    host = {
        "forge_hook_create": hook,
        "forge_patch_create": create_patch,
        "forge_patch_destroy": lambda *_: 0,
        "forge_input_isDown": lambda *_: 0,
    }
    with patch.object(Path, "read_bytes", return_value=_image(path)):
        ex = g.load(Path(path).name, BASE, host)
    assert g.run(ex["purplelib_api_version"]) == 5
    assert g.get(BASE + 0x13758) == ex["purplelib_add_options"]

    def query_memory(out, _, addr, high):
        for lo, hi, attr in cpu.mem_regions():
            if lo <= addr <= hi:
                cpu.mem_write(out, struct.pack("<QQIIII", lo, hi + 1 - lo, 3, 0, attr, 0))
                return 0
        return 1

    def get_info(out, kind, *_):
        assert kind == 18
        cpu.mem_write(out, struct.pack("<Q", 0x0100770008DD8000))

    g.stub(BASE + 0x7CD0, query_memory)
    g.stub(BASE + 0x7CE8, get_info)
    g.run(ex["forge_onLoad"], g.alloc(128))

    def zero_based_main(c, *_):
        # The ELF is mapped at zero in gu_replay. Only adjust the temporary
        # value for r34's non-null base check. Keep the actual base in r7.
        assert c.reg_read(arm.UC_ARM_REG_R7) == 0
        c.reg_write(arm.UC_ARM_REG_R0, 0x2000000)

    check = BASE + 0x83D8
    handle = cpu.hook_add(UC_HOOK_CODE, zero_based_main, begin=check, end=check)
    try:
        g.run(ex["forge_onInit"])
    finally:
        cpu.hook_del(handle)
    assert len(set(g.hooks) - before) == 13, g.logs
    if register:
        _add_option(g, ex)
    g.run(ex["forge_onUpdate"])
    g.purple_registered = register
    return ex


def _table(g, vt, index, capacity):
    owner = g.alloc(0x800)
    g.put(owner, vt)
    g.put(owner + 0x4C, index)
    entries = 16 if index == 14 else 13
    main, help_main = g.alloc(entries * 8), g.alloc(entries * 12)
    rows, help_rows = g.alloc(7 * 8), g.alloc(7 * 12)
    for off, addr, count in ((0xA8, main, entries), (0xB0, rows, capacity),
                             (0xC0, help_main, entries), (0xC8, help_rows, capacity)):
        g.put(owner + off, addr)
        g.put(owner + off + 4, count)
    # GU supplies the localized parent row and its help resource identifiers.
    label = g.alloc(16)
    g.cpu.mem_write(label, "选项".encode() + b"\0")
    g.put(main + index * 8, 1)
    g.put(main + index * 8 + 4, label)
    g.put(help_main + index * 12 + 4, 0x00090000)
    g.put(help_main + index * 12 + 8, 0xFFFF000D)
    assert g.run(g.get(vt + 176), owner, index) == 1
    assert g.cpu.mem_read(owner + 266, 1)[0] == g.half(owner + 272) == 2
    g.put(owner + 0x48, 1)
    g.cpu.mem_write(owner + 265, b"\x01")  # Returning from Mod Options
    g.run(g.get(vt + 156), owner)
    count = 2  # Adam is a top-level menu. Do not append entries to Purple.
    assert g.cpu.mem_read(owner + 265, 1)[0] == 1
    assert g.cpu.mem_read(owner + 266, 1)[0] == g.half(owner + 272) == count
    assert g.get(rows + 4) == label
    assert g.get(help_rows + 4) == 0x00090000 and g.get(help_rows + 8) == 0xFFFF000D
    assert g.cpu.mem_read(help_rows + 16, 1)[0] == 0xFF
    actual = [(g.get(rows + 8 * i) & 255, g.string(g.get(rows + 8 * i + 4))) for i in range(count)]
    expected = [(1, "选项"), (int(g.purple_registered), "Mod选项")]
    assert actual == expected[:count], (actual, g.logs)
    if capacity == 2:
        assert not any(g.cpu.mem_read(rows + 16, 8))
        assert not any(g.cpu.mem_read(help_rows + 24, 12))


def verify(g):
    old = g.get(0x188CA48)
    game = g.alloc(0x200)
    g.put(0x188CA48, game)
    g.cpu.mem_write(game + 0xA5, b"\x08")  # Simplified Chinese
    try:
        for vt, index in ((0x177E424, 14), (0x177AEB8, 10)):
            for capacity in (7, 2):
                _table(g, vt, index, capacity)
    finally:
        g.put(0x188CA48, old)
    print("Purple-lib r34: preserved Options and Mod Options in both GU menus")
