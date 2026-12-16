"""Sigil 54: Vita contact and FX dispatch, paired PC SDT and GU shell hit tests."""
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zlib

from unicorn import arm_const as arm

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from azure_lance import arguments, scene, quest_entries
from azure_source import Machine, MEM


def sdt(dat):
    # The PC companion is ECD/JKR. Compile only the repository's two readers.
    data = dat.with_name("mhfsdt.bin").read_bytes()
    if not data.startswith(b"ecd\x1a"):
        return data
    src = b"""
pub mod crypto;
pub mod decoded;
pub mod jkr;
pub use decoded::Decoded;
pub struct Error;
impl Error {
    fn new(offset: usize, text: impl Into<String>) -> String {
        format!("{offset:#x}: {}", text.into())
    }
}
type Result<T> = std::result::Result<T, String>;
fn main() -> Result<()> {
    use std::io::{Read, Write};
    let mut input = Vec::new();
    std::io::stdin().read_to_end(&mut input).unwrap();
    let packed = crypto::Ecd::parse(&input)?.decode()?.into_inner();
    let raw = jkr::Jkr::parse(&packed)?.decode()?.into_inner();
    std::io::stdout().write_all(&raw).unwrap();
    Ok(())
}
"""
    with tempfile.TemporaryDirectory(dir=ROOT / "target") as tmp:
        exe = Path(tmp) / ("sdt.exe" if os.name == "nt" else "sdt")
        command = ["rustc", "--edition=2024", "-O", "-o", exe, "-"]
        if linker := os.environ.get("CARGO_TARGET_X86_64_PC_WINDOWS_GNU_LINKER"):
            command.extend(["-C", "linker=" + linker])
        subprocess.run(command, input=src, check=True,
                       cwd=ROOT.parents[1] / "tools/mhfz2mhgu/crates/mhf-resource/src")
        return subprocess.check_output([exe], input=data)


def source(args):
    data = sdt(args.dat)
    _, family, count, _, rows, _, groups = struct.unpack_from("<4H3I", data, 0x5E8)
    assert (family, count) == (321, 26)
    for i, expected in ((15, 1500.), (16, 2250.)):
        group, = struct.unpack_from("<H", data, rows + i * 40 + 16)
        p, = struct.unpack_from("<I", data, groups + group * 32)
        assert struct.unpack_from("<3If", data, p) == (127, 0, 0, expected)

    m = Machine(args.vita, True)
    owner, item, obj, manager = (MEM + n * 0x10000 for n in range(1, 5))
    m.put(0x82C3B320, manager)
    m.put(item + 172, owner)
    emitted, cues, queries = [], [], []

    def flag(a, k, *_):
        queries.append((a, k))
        return int(on)

    m.trap(0x816D6DC4, flag)
    m.trap(0x81DDB6A2, lambda a, pos, row, _: emitted.append((a, pos, row)))
    m.trap(0x811AD3BE, lambda a, _, row, pos: emitted.append((a, pos, row)))
    m.trap(0x8183B4F2, lambda *_: 1)
    m.trap(0x81F9D1A2, lambda pos, cue, flags, _:
           cues.append((pos, cue, flags, m.c.reg_read(arm.UC_ARM_REG_S0))))
    m.trap(0x81DBAD70, lambda *_: obj)

    def radius(row):
        table, = struct.unpack("<I", m.c.mem_read(0x827152E0, 4))
        group, = struct.unpack("<H", m.c.mem_read(table + (row + 1) * 40 + 16, 2))
        shape, = struct.unpack("<I", m.c.mem_read(0x82C77E64 + group * 4, 4))
        node, zero, zero2, r = struct.unpack("<3If", m.c.mem_read(shape, 16))
        assert (node, zero, zero2) == (127, 0, 0)
        return r

    for on in (False, True):
        for song in (False, True):
            # Start at the query in 81DC0E94 or 811FF9E6, stop after the cue.
            start, end = (0x811FFEE8, 0x811FFF36) if song else (0x81DC1B9C, 0x81DC1BF0)
            sp = MEM + 0x3FF000
            pos = sp + 8 if song else item + 56
            for reg, value in ((arm.UC_ARM_REG_SP, sp), (arm.UC_ARM_REG_R0, owner),
                               (arm.UC_ARM_REG_R4, pos), (arm.UC_ARM_REG_R6, owner if song else item)):
                m.c.reg_write(reg, value)
            m.c.emu_start(start | 1, end, count=1000)
            assert m.c.reg_read(arm.UC_ARM_REG_PC) == end
            assert queries == [(owner, 54)]
            queries.clear()
            rows = ((108, 110, 16) if on else (85, 100, 15)) if song else (
                (107, 109, 16) if on else (13, 99, 15))
            assert emitted == [(owner, pos, i) for i in rows]
            emitted.clear()
            assert cues == [(pos, 4, 0, 0x3F333333 if song else 0x3F000000)]
            cues.clear()
            assert all(radius(i) == (2250 if on else 1500) for i in rows[:2])
        for trigger, before, after, base in ((0, 9, 111, 400), (2, 10, 112, 600),
                                             (20, 21, 113, 600), (22, 23, 114, 900)):
            m.put(item + 4, trigger << 16)
            m.call(0x81DDB304, item)
            row, = struct.unpack("<H", m.c.mem_read(obj + 6, 2))
            assert queries == [(owner, 54)] and row == (after if on else before)
            queries.clear()
            assert radius(row) == base * (1.5 if on else 1)
    print("Vita sonic bomb, song and four barrel sound rows: radius x1.5, same FX. PC 321:15/16 passed")


def check(args):
    source(args)
    s = scene(args, 3)
    g, a, manager = s.g, s.actor, s.collision
    shell, setup, archive, vt, raw, slots = (g.alloc(n) for n in (5700, 64, 256, 72, 64, 160))
    g.put(a + 12, 1)
    g.put(shell + 4972, setup)
    g.put(shell + 4996, archive)
    g.put(archive, vt)
    g.put(raw + 16, slots)
    g.put(vt + 64, g.alloc(4))
    g.stub(g.get(vt + 64), lambda *_: raw)
    fup, entry, obj = g.alloc(72), g.alloc(32), g.alloc(16)
    g.put(fup + 68, g.alloc(4))
    g.put(entry + 16, obj)
    s.write(entry + 4, "f", 1.)
    g.put(obj, fup)
    g.stub(g.get(fup + 68), lambda _, key, *__: params[key] & 0xFFFFFFFF)
    peer, peer_eq = g.alloc(14000), g.alloc(1500)
    g.put(peer, g.get(a))
    g.put(peer + 12, 1)
    g.put(peer + 5060, peer_eq)
    g.put(g.get(0x1885B58) + 32, peer)
    s.write(shell + 4180, "B", 7)
    s.write(shell + 64, "3f", 11., 22., 33.)
    for off in (5032, 5216):
        g.run(0x1687A8, shell + off)
    contacts = []
    g.stub(0x170968, lambda mgr, hit, target, _: contacts.append((hit, target)))
    part = g.run(0x710B0, s.monster)
    shell_data = {(name.split(b"\\")[-1].decode(), kind): zlib.decompress(blob)
                  for arc in ("com", "w12")
                  for name, kind, blob in quest_entries("../../shell/pl/" + arc + ".arc")}

    def equip(stem, vtable):
        g.put(shell, vtable)
        assert g.get(vtable + 320) == 0x4A2790
        for ext, kind, off in (("_hitdata", 0x4EB68CEE, 188), ("_hitsize", 0x5653C1B0, 192)):
            name = stem if stem == "pl_com_001" else stem + ext
            blob = shell_data[name, kind]
            obj, methods, buf = g.alloc(112), g.alloc(72), g.alloc(len(blob))
            g.put(archive + off, obj)
            g.put(obj, methods)
            g.put(obj + 80, 1)
            g.put(obj + 100, buf)
            g.cpu.mem_write(buf, blob)
            if off == 188:
                g.put(methods + 64, 0x270D8C)
                g.put(methods + 68, 0x270D98)
                g.put(obj + 104, buf + 16)
            else:
                g.put(methods + 64, 0x16A4D8)
                g.put(methods + 68, 0x16A4E4)
                assert g.run(0x16A1D8, obj) == 1

    def probe(hit, r, enabled):
        g.put(manager + 10288, 0)
        assert g.run(0x1696FC, hit) == g.get(manager + 10288) == 1
        kind, radius, x, y, z = struct.unpack("<B3x4f", g.cpu.mem_read(manager + 8240, 20))
        assert kind == 1 and radius == r, (hex(g.get(shell)), kind, radius, r)
        if enabled:
            # Keep GU's target mask and sphere overlap; stop at accepted contact.
            for flags, delta, accepted in ((4, 3, False), (0, 1, False), (4, 1, True)):
                s.write(part + 10, "H", flags)
                s.write(manager + 28, "B3x4f", 1, 2., x, y, z + r + delta)
                contacts.clear()
                g.run(0x16C0C0, manager, hit, s.monster)
                assert contacts == ([(hit, s.monster)] if accepted else []), (flags, delta, contacts)

    for stem, vtable, selector, key, row, slot, weapon, base, target in (
        ("pl_com_000", 0x1761D04, 9, 1, 14, 0, 3, 1500, True),
        ("pl_w12_001", 0x1762130, 0, 0, 0, 0, 12, 1000, True),
        ("pl_w12_001", 0x1762130, 1, 0, 1, 0, 12, 1500, True),
        ("pl_com_001", 0x175EA60, 5, 1, 1, 1, 3, 400, True),
        ("pl_com_001", 0x175EA60, 9, 1, 1, 1, 3, 400, True),
        ("pl_com_004", 0x175EE8C, 0, 1, 1, 1, 3, 200, True),
        ("pl_com_005", 0x175EFF0, 0, 1, 1, 1, 3, 600, True),
        ("pl_com_005", 0x175EFF0, 1, 1, 3, 1, 3, 900, True),
        ("pl_com_005", 0x175EFF0, 1, 0, 2, 0, 3, 450, False),
        ("pl_com_013", 0x175FB08, 0, 0, 0, 0, 3, 2000, False),
    ):
        equip(stem, vtable)
        s.write(s.eq + 1236, "B", weapon)
        g.put(setup + 12, a)
        s.write(peer_eq + 1236, "B", weapon)
        g.put(setup + 8, selector)
        g.put(slots + 4 * selector, entry)
        info = shell_data[f"{stem}_hit{selector:03}", 0x496F8F22]
        params = struct.unpack_from(f"<{(len(info)-20)//4}i", info, 20)
        assert g.run(0x4A3060, shell, key) == row
        g.run(0x4A2790, shell, slot, row, 0xFFFFFFFF, 2, 8, 0xFFFF)
        hit = shell + 5032 + slot * 184
        assert g.get(hit + 12) == shell and g.get(hit + 112) == a
        assert g.cpu.mem_read(hit + 110, 1)[0] == 0
        probe(hit, base, target)
        if not args.live:
            continue
        assert g.run(s.setter, 544 + weapon, 1)
        for _ in range(2):
            probe(hit, base * 1.5 if target else base, target)
        g.put(setup + 12, peer)
        probe(hit, base, False)
        g.run(0x4A2790, shell, slot, row, 0xFFFFFFFF, 2, 8, 0xFFFF)
        assert g.get(hit + 112) == peer
        probe(hit, base, False)
        g.put(setup + 12, a)
        g.put(hit + 112, a)
        assert g.run(s.setter, 544 + weapon, 0)
        probe(hit, base, target)
    print("GU sonic HDS, target mask and reach boundaries passed", "with 07" if args.live else "without 07")


if __name__ == "__main__":
    check(arguments())
