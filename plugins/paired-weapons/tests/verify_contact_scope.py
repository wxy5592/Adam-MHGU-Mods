"""Exercise nested GU contacts through both live ARM entry bridges.

The GU collision search body at 16C0D0 is replaced to guarantee reentry.
The equipment menu, callbacks, sharpness debit and both prologues are live.
"""
import argparse
from hashlib import sha256
from pathlib import Path
import struct
import sys
from types import SimpleNamespace

from unicorn import UC_HOOK_CODE, arm_const as arm

HERE = Path(__file__).resolve().parent


def prepare(sdk, reverse=False, *, root=HERE.parent, paired=None, extra=(), prepare_game=None):
    """Reuse verify_pair's menu fixture, with an all-init-before-update loader."""
    root = root.resolve()
    paired = (paired or root).resolve()
    sdk = sdk.resolve()
    source = root / "tests/verify_pair.py"
    sys.path[:0] = [str(root / "tests"), str(root.parent / "zin-weapons/tests")]
    ns = {"__file__": str(source), "paired_dir": paired}
    code = source.read_text(encoding="utf8")
    header = code[:code.index("sdk=Path(sys.argv[1])")].replace(
        'plugin=ROOT/"paired_weapons.nro"', 'plugin=paired_dir/"paired_weapons.nro"')
    init = code[code.index("def symbols("):code.index("cb(5,actor,11,hit,1)")].replace(
        'def symbols(path=ROOT/', 'def symbols(path=paired_dir/')
    exec(compile(header, str(source), "exec"), ns)
    import components
    import adam
    from verify_style import MANAGER, boot, select_character

    def start(provider):
        g = boot(ns["elf"], None, order=())
        g.put(0x188c76c, MANAGER)
        sites = ns["sites"] | {0x5530b8, 0x2ad288, 0x16c0c0, 0x17885c,
                               0x178030, 0x1748a8, 0x16db68, 0xe3ff8} | components.HXE1
        g.inline_hooks |= sites
        g.grid_hooks |= sites
        paths = [(provider, 0x9000000), (adam.PLUGIN, adam.BASE), (ns["plugin"], ns.get("PAIR_BASE", 0x9200000))]
        paths += [(root.parent / name / (name.replace("-", "_") + ".nro"), 0xA000000+i*0x100000)
                  for i, name in enumerate(components.NAMES)]
        paths.extend(extra)
        if reverse:
            paths.reverse()
        after_init = prepare_game(g) if prepare_game else None
        exports = []
        for path, base in paths:
            print(path.name, sha256(path.read_bytes()).hexdigest())
            exports.append(g.load(path, base, {"mhgu_sdk_runtime_wait_for_host": lambda *_: 0}))
        for fn in ("forge_onLoad", "forge_onInit", "forge_onUpdate", "forge_onUpdate"):
            for ex in exports:
                if fn in ex:
                    g.run(ex[fn], MANAGER)
        assert {0x16c0c0, 0x16c0c8, 0x2ad288, 0x2ad290} <= set(g.hooks)
        if after_init:
            after_init()
        select_character(g, 0)
        return g

    ns.update(start=start, sdk=sdk)
    exec(compile(init, str(source), "exec"), ns)
    s = SimpleNamespace(**ns)
    s.g.put(s.hit + 16, 0)
    s.g.put(s.hit + 48, 0x1000)
    s.g.put(s.hit + 52, 20)
    s.g.put(s.parts + 4, s.bone + 8)
    s.g.put(s.bone + 8, 12)
    s.g.cpu.mem_write(s.hit + 184, bytes(s.g.cpu.mem_read(s.hit, 184)))
    s.g.put(s.hit + 184 + 52, 21)
    s.g.put(s.hit + 184 + 48, 0)

    def group(bone):
        s.g.put(s.group + 4, 2 if bone == 3 else 1)
        s.g.put(s.bone, 8 if bone == 3 else bone)

    s.select_group = group
    return s


def check(s, reverse):
    g, a, h, cb = s.g, s.actor, s.hit, s.cb
    other = h + 184
    manager, target = g.alloc(40000), g.alloc(80000)
    g.put(target, 20)
    g.put(target + 0x8000, 21)
    g.cpu.hook_del(g.traps.pop(0x27c8f8))
    g.stub(0x27bcd0, lambda *_: 1)
    g.stub(0x27b918, lambda *_: 0)
    g.stub(0x2864c4, lambda *_: 0)
    g.stub(g.get(g.get(a) + 508), lambda *_: 4)
    g.stub(g.originals[0x29cdfc], lambda *_: 4)
    draws = []
    g.stub(0x27c8f8, lambda *_: draws.append(1) or 1)
    entry = 0x16C0C0
    body = entry + 16

    def install(nested, same):
        branch = 0xEB000000 | (((entry - body - 6*4 - 8) // 4) & 0xffffff)
        # r8 saves the incoming hit. The nested target is 0x8000 bytes after
        # the first one. Both paths return zero as an unaccepted contact.
        code = [
            0xe1a08001, 0xe5923000, 0xe3530014, 0x1a000009,
            0xe1a00000 if same else 0xe28110b8, 0xe2822902,
            branch if nested else 0xe1a00000,
            0xe598000c, 0xe3e01000, 0xe3a02000, 0xe3a03000,
            0xe59fc010, 0xe12fff3c, 0xe1a00000,
            0xe3a00000, 0xe24bd01c, 0xe8bd8ff0, 0x2ad288,
        ]
        g.cpu.mem_write(body, struct.pack("<18I", *code))
        g.cpu.ctl_remove_cache(body, body + 72)

    def observe(cpu, pc, *_):
        if pc == body + 24:
            s.select_group(inner)
        else:
            ptr = cpu.reg_read(arm.UC_ARM_REG_R1) if pc == body else h
            seen.append((pc, s.fields(), g.half(ptr+86)))
        if pc == body + 28:
            s.select_group(outer)

    for pc in (body, body + 24, body + 28):
        g.cpu.hook_add(UC_HOOK_CODE, observe, begin=pc, end=pc)
    expected = {12: s.stock, 8: (240,10,40,0,4,5), 3: (180,10,40,30,4,5), 9: (180,10,40,30,4,5)}
    total = 0
    for azure in (False, True):
        s.setting(524, azure)
        s.setting(395, azure)
        for ptr in (h, other):
            g.put(ptr+48, (0x1000 if ptr == h else 0) | (0x20 if azure else 0))
            g.cpu.mem_write(ptr+86, b"\x14\0")
        for outer in (8, 12, 3, 9):
            for nested, same, inner in ((False, False, 12), (True, False, outer),
                                        (True, True, outer), (True, True, 12), (True, False, 8)):
                seen = []
                draws.clear()
                install(nested, same)
                s.select_group(outer)
                old = g.get(a+10100)
                original = [bytes(g.cpu.mem_read(p+72,18)) for p in (h,other)]
                assert not g.run(entry, manager, h, target)
                assert g.cpu.reg_read(arm.UC_ARM_REG_SP) == s.STACK
                assert g.get(a+10100) == old-1 and not draws, (draws,old,g.get(a+10100))
                assert s.fields() == s.stock
                assert original == [bytes(g.cpu.mem_read(p+72,18)) for p in (h,other)]
                order = [outer] + ([inner] if nested else []) + [outer]
                for (_, actual, ko), joint in zip(seen, order, strict=True):
                    power, *rest = expected[joint]
                    assert actual == (power - 25*azure, *rest), (azure,order,seen)
                    assert ko == 20 + 2*azure, (azure,order,seen)
                total += 1
    # The inner primary has no projection. Test same-pointer and other-slot
    # exits plus an out-of-order exit, which must not steal the outer frame.
    query = g.get(s.api_for(g, b"paired::ElementHandsV1", b"PEH1"))
    output = g.alloc(48)
    def hands(ptr):
        assert g.run(query, a, ptr, output)
        return tuple(g.get(output + i) for i in (0,24))
    s.select_group(3)
    cb(5, a, 11, h, 1)
    assert hands(h) == (5,3)
    assert not g.run(query, s.remote, h, output)
    assert not g.run(query, a, other, output)
    for ptr in (h, other):
        s.select_group(12)
        cb(5, a, 11, ptr, 1)
        assert hands(ptr) == (3,0) and s.fields() == s.stock
        if ptr == other:
            cb(5, a, 11, h, 0)
            assert hands(ptr) == (3,0)
        cb(5, a, 11, ptr, 0)
        assert hands(h) == (5,3) and s.fields() == expected[3]
    cb(5, a, 11, h, 0)
    assert s.fields() == s.stock and not g.run(query, a, h, output)
    s.select_group(8)
    cb(5, a, 11, h, 1)
    assert s.observed[-1] == 373 - total
    cb(5, a, 11, h, 0)
    # Simulate an inner debit notified before the outer callback and a
    # separate refund written directly after the GU debit returns.
    now = g.get(a+10100)
    g.put(a+10100, now-1)
    cb(4, a, 11, now, now-1, 0xffffffff)
    g.put(a+10100, now-2)
    cb(4, a, 11, now, now-2, 0xffffffff)
    g.put(a+10100, now-1)
    cb(5, a, 11, h, 1)
    assert s.observed[-1] == 373 - total - 1
    cb(5, a, 11, h, 0)
    print("PASS reverse", reverse, "ARM contacts", total, "same slot, second slot, target switch,"
          " miss, primary passthrough, stun, Azure, PEH1, nested debit/refund, extra draws", len(draws))


def retail(s):
    """Resolve w11's own HTS rows using the real GU 16A1D8 and 16A4E4."""
    import zlib
    from verify_style import quest_entries, select_character
    g, a = s.g, s.actor
    payload = {kind: zlib.decompress(blob) for _, kind, blob in quest_entries("w11.arc")
               if kind in (0x4E2EF008, 0x5653C1B0)}
    hdp, hts = payload[0x4E2EF008], payload[0x5653C1B0]
    assert len(hdp) == 16 + 152 * 56
    used = set(hdp[48::56])
    assert used == set(range(12)) - {2}
    for pc in (0x7AF3A0, 0x7AF37C):
        g.stub(pc, lambda size, *_: g.alloc(size))
    obj, vt, data = g.alloc(112), g.alloc(72), g.alloc(len(hts))
    g.put(obj, vt)
    g.put(obj + 80, 1)
    g.put(obj + 100, data)
    g.cpu.mem_write(data, hts)
    g.put(vt + 64, 0x16A4D8)
    g.put(vt + 68, 0x16A4E4)
    assert g.run(0x16A1D8, obj) == 1
    query = g.get(s.api_for(g, b"paired::ElementHandsV1", b"PEH1"))
    output = g.alloc(48)
    rows = {}
    # Group 2 exists on disk but none of the retail HDP rows select it.
    for group in sorted(used | {2}):
        row = g.run(0x16A4E4, obj, group)
        rows[group] = tuple(g.half(g.get(g.get(row + 8) + 4*i)) for i in range(g.get(row + 4)))
    assert rows[0] == (8, 8) and rows[1] == (12, 12) and rows[2] == (8, 12, 8, 12)
    assert all(rows[n] == (255,) for n in (5, 6, 7))
    for key, main in ((0x40, 12), (0x10, 8)):
        assert [s.press(k) for k in (0, key, 0x2000)] == [1, 1, 3] and s.press(0x2000, 1) == 0
        s.cb(2, a, 11)
        for hit in (s.hit, s.hit + 184):
            g.put(hit + 132, obj)
            for group, joints in rows.items():
                g.put(hit + 136, group)
                g.put(hit + 52, group + 100)
                selected = set(joints) & {8, 12}
                expected = ((3, 0) if main in selected else (5, 0)) if len(selected) == 1 else (5, 3)
                s.cb(5, a, 11, hit, 1)
                assert g.run(query, a, hit, output)
                assert (g.get(output), g.get(output + 24)) == expected, (key, group, joints, expected)
                s.cb(5, a, 11, hit, 0)
                assert s.fields() == s.stock and not g.run(query, a, hit, output)
    print("GU retail w11 152 HDP rows, 12 HTS groups x both slots x hand swaps passed", rows)

    def state():
        s.cb(5, a, 11, s.hit, 1)
        valid = g.run(query, a, s.hit, output)
        s.cb(5, a, 11, s.hit, 0)
        return s.option(0), s.option(755), s.option(756), valid

    s.setting(755, False)
    s.setting(756, False)
    assert state() == (1, 0, 0, 1)
    select_character(g, 1)
    assert state() == (1, 1, 1, 0)
    select_character(g, 0)
    assert state() == (1, 0, 0, 1)
    s.cb(2, a, 11)
    assert state() == (1, 0, 0, 1)
    print("Character 0 -> 1 -> 0, pair validity, sharpness options and quest restart passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("--root", type=Path, default=HERE.parent, help="paired-weapons fixture directory")
    parser.add_argument("--paired", type=Path, help="alternative NRO and symbols directory")
    args = parser.parse_args()
    for order in (False, True):
        check(prepare(args.sdk, order, root=args.root, paired=args.paired), order)
        retail(prepare(args.sdk, order, root=args.root, paired=args.paired))
