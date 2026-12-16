"""Optional MHGURecomp 0.22.1 / 0.22.4 two-endpoint damage replay, entirely in memory.

Use the local Windows build's hit, report_send, hitsync_aux_received and
en_apply. Unicorn replaces the OS, clock, LDN transport and ARM call boundary.
Only the sender uses the skills NRO. No game, save or network I/O.
"""
import hashlib
import struct

from unicorn import Uc, UC_ARCH_X86, UC_MODE_64, UC_HOOK_CODE, arm_const as arm
from unicorn import x86_const as x

import hit

DIGEST = "4e1c52debe74552739b7da8e5ad0ca7fb052fd5a3bc11a103a4b9f7a23383413"
DIGEST_224 = "039c02bc3397045a590e9b1feea8a107066cf0781f38e065c3e318f5265b743e"
# PCs below use 0.22.1 RVAs. 0.22.4 moved the entire hit-sync block
# by 0x2410, but each imported helper and TLS index moved separately.
RVA_224 = {
    0x9EB090: 0x9F6270, 0x12E20: 0x12EC0, 0x1292F0: 0x12B700,
    0x129360: 0x12B770, 0x1A9F70: 0x1ABEC0, 0xD1A40: 0xD16B0,
    0x362F10: 0x365730, 0x363300: 0x365B20, 0x38E918: 0x391118,
    0x38EB00: 0x391300, 0x129F00: 0x12C310, 0x15790: 0x15990, 0x15A60: 0x15B70,
    **{r: r + 0x2410 for r in (0x125780, 0x125CD1, 0x125EF0, 0x127110, 0x1268D0, 0x127180)},
}
MEM = 1 << 40
MONSTER, STATUS, HUNTER = 0xC000000, 0xC010000, 0xC020000
CONTACT, ROOM, ROSTER = 0xC030000, 0xC040000, 0xC050000
CTX, STACK, STOP = 0x3000000, 0x3040000, 0x3050000


class Endpoint:
    def __init__(self, exe, member):
        digest = hashlib.sha256(exe).hexdigest()
        assert digest in (DIGEST, DIGEST_224), "expected tested MHGURecomp 0.22.1 or 0.22.4"
        self.rva = RVA_224.__getitem__ if digest == DIGEST_224 else lambda addr: addr
        self.outbox, self.credits, self.calls, self.pending = [], [], [], []
        cpu = self.cpu = Uc(UC_ARCH_X86, UC_MODE_64)
        cpu.mem_map(0x1000, 0x1800000)
        pe, = struct.unpack_from("<I", exe, 60)
        count, = struct.unpack_from("<H", exe, pe + 6)
        opt, = struct.unpack_from("<H", exe, pe + 20)
        for i in range(count):
            section = pe + 24 + opt + i * 40
            name, _, addr, size, start = struct.unpack_from("<8sIIII", exe, section)
            if name.rstrip(b"\0") in (b".text", b".rdata", b".data"):
                cpu.mem_write(addr, exe[start:start + size])
        cpu.mem_map(CTX, 0x90000)
        cpu.mem_map(MEM + MONSTER, 0x80000)
        cpu.mem_map(MEM + 0x1A80000, 0x10000)
        self.put(self.rva(0x9EB090), 0)  # Windows loader TLS index
        cpu.reg_write(x.UC_X86_REG_GS_BASE, CTX + 0x1000)
        cpu.mem_write(CTX + 0x1058, struct.pack("<Q", CTX + 0x2000))
        cpu.mem_write(CTX + 0x2000, struct.pack("<Q", CTX + 0x3000))
        self.put(MEM + 0x1A8CA48, ROOM)
        self.put(MEM + ROOM + 48, member)
        self.put(MEM + 0x1A85B58, ROSTER)
        self.put(MEM + ROSTER + 28 + 4 * 2, HUNTER)
        self.put(CTX + 0x34, 0xC070000)
        for pc, fn in {
            0x12E20: lambda *_: 1,  # LagCompensation on
            0x1292F0: lambda *_: 1,  # active room
            0x129360: lambda *_: 0,  # no crossplay
            0x1A9F70: lambda *_: 10**10,
            0xD1A40: lambda *_: 0,
            0x362F10: lambda *_: 0,
            0x363300: lambda *_: 0,
            0x38E918: lambda dst, value, n: cpu.mem_write(dst, bytes([value & 255]) * n),
            0x38EB00: lambda dst, src, n: cpu.mem_write(dst, bytes(cpu.mem_read(src, n))),
            0x129F00: lambda data, n, _: self.outbox.append(bytes(cpu.mem_read(data, n))),
            0x15790: self.original,
            0x15A60: self.guest,
        }.items():
            self.stub(self.rva(pc), fn)
        # Run the port's own heartbeat through the in-memory transport.
        self.run(0x125780, until=0x125CD1)
        assert len(self.outbox) == 1

    def put(self, addr, value):
        self.cpu.mem_write(addr, struct.pack("<I", value))

    def stub(self, pc, fn):
        def invoke(cpu, *_):
            regs = (x.UC_X86_REG_RCX, x.UC_X86_REG_RDX, x.UC_X86_REG_R8)
            result = fn(*(cpu.reg_read(reg) for reg in regs))
            cpu.reg_write(x.UC_X86_REG_RAX, result or 0)
        self.cpu.mem_write(pc, b"\xc3")
        self.cpu.hook_add(UC_HOOK_CODE, invoke, begin=pc, end=pc)

    def run(self, pc, first=CTX, second=0, until=STOP):
        cpu = self.cpu
        cpu.mem_write(STACK - 8, struct.pack("<Q", STOP))
        cpu.reg_write(x.UC_X86_REG_RSP, STACK - 8)
        cpu.reg_write(x.UC_X86_REG_RCX, first)
        cpu.reg_write(x.UC_X86_REG_RDX, second)
        pc, until = self.rva(pc), STOP if until == STOP else self.rva(until)
        cpu.emu_start(pc, until, count=50000)
        assert cpu.reg_read(x.UC_X86_REG_RIP) == until

    def deliver(self, peer):
        data = self.outbox.pop(0)
        peer.cpu.mem_write(CTX + 0x400, data)
        peer.run(0x125EF0, CTX + 0x400, len(data))

    def original(self, ctx, guest, _):
        self.calls.append(guest)
        if guest == 0x370968:
            # Replay the actual ARM contact changes captured below. The
            # original 9DD40 is supplied by the ordinary hit fixture.
            self.cpu.mem_write(MEM + STATUS, self.after)
            self.credit_ctx = ctx + 0x200
        if guest in (0x370968, 0x29DD40) and self.pending:
            ctx = self.credit_ctx - 0x200
            self.cpu.mem_write(ctx + 0x200, struct.pack("<4I", MONSTER, *self.pending.pop(0)))
            self.put(ctx + 0x234, 0xC070000)
            # Continue via the port's aggro callback in the same TLS frame.
            # Save the return address of fnhook_call_original.
            sp = self.cpu.reg_read(x.UC_X86_REG_RSP)
            self.cpu.reg_write(x.UC_X86_REG_RCX, ctx + 0x200)
            self.cpu.reg_write(x.UC_X86_REG_RSP, sp - 8)
            self.cpu.mem_write(sp - 8, struct.pack("<Q", self.rva(0x127110)))
        else:
            assert guest in (0x29DD40, 0x297DDC)

    def guest(self, ctx, guest, _):
        if guest == 0x267254:  # GU hit-reaction priority, same neutral table as the ARM fixture
            self.put(ctx, 0)
            return
        assert guest == 0x29DD40, hex(guest)
        self.credits.append(struct.unpack("<4I", self.cpu.mem_read(ctx, 16)))

    def load(self, actor, status, owned):
        self.cpu.mem_write(MEM + MONSTER, actor)
        self.put(MEM + MONSTER + 5160, STATUS)
        self.cpu.mem_write(MEM + MONSTER + 29728, bytes([owned]))
        self.cpu.mem_write(MEM + STATUS, status)


def replay(exe, g, actor, status, flush, credits, *, amounts=(102,), damage=71, hp=2898):
    sender, owner = Endpoint(exe, 2), Endpoint(exe, 1)
    sender.deliver(owner)
    owner.deliver(sender)
    before = bytes(g.cpu.mem_read(status, 25000))
    enemy = bytes(g.cpu.mem_read(actor, 48000))
    sender.load(enemy, before, False)
    owner.load(enemy, before, True)
    contacts, hooks = [], []

    def enter(cpu, *_):
        ptr = cpu.reg_read(arm.UC_ARM_REG_R1)
        assert cpu.reg_read(arm.UC_ARM_REG_R2) == actor
        contact = bytearray(cpu.mem_read(ptr, 184))
        assert contact[109] == 1 and contact[16] in (0, 2)
        owner_offset = 12 if contact[16] == 0 else 112
        assert struct.unpack_from("<I", contact, owner_offset)[0] == g.actor
        struct.pack_into("<I", contact, owner_offset, HUNTER)
        if contact[16] == 2:
            assert contact[110] == 0
            # MHGURecomp 0.22.1 126B4C checks the projectile vtable before
            # selecting +112. Map the GU fixture's table to the PC image.
            projectile, = struct.unpack_from("<I", contact, 12)
            sender.put(MEM + 0xC060000, g.get(projectile) + 0x200000)
            struct.pack_into("<I", contact, 12, 0xC060000)
        contacts.append(bytes(contact))
        assert not credits and bytes(cpu.mem_read(status, 25000)) == before
        ret = cpu.reg_read(arm.UC_ARM_REG_LR)
        hooks.append(cpu.hook_add(UC_HOOK_CODE, leave, begin=ret, end=ret))

    def leave(cpu, *_):
        assert credits == [(actor, 0, 2, amount) for amount in amounts]
        sender.pending = [credit[1:] for credit in credits]
        sender.after = bytes(cpu.mem_read(status, 25000))

    hooks.append(g.cpu.hook_add(UC_HOOK_CODE, enter, begin=0x170968, end=0x170968))
    try:
        flush()
    finally:
        for hook in hooks:
            g.cpu.hook_del(hook)
    if not hasattr(sender, "after"):
        # Direct 170968 replay returns to Unicorn's stop address (no code hook).
        leave(g.cpu)
    contact, = contacts
    assert bytes(g.cpu.mem_read(status, 25000)) == sender.after
    sender.cpu.mem_write(MEM + CONTACT, contact)
    sender.cpu.mem_write(CTX, struct.pack("<4I", 0, CONTACT, MONSTER, 0))
    sender.run(0x1268D0)
    assert len(sender.outbox) == 1, sender.calls
    sender.deliver(owner)
    owner.put(CTX, MONSTER)
    owner.run(0x127180)
    assert owner.calls == [0x297DDC] and owner.credits == [(MONSTER, 0, 2, sum(amounts))], owner.credits
    applied = bytes(owner.cpu.mem_read(MEM + STATUS, 25000))
    assert struct.unpack_from("<h", applied, 1166)[0] == damage
    assert applied[1176:1192] == sender.after[1176:1192]
    if amounts == (102,):  # E518 is physical only, with impact break enabled
        assert struct.unpack_from("<h", applied, 1182)[0] == damage
    assert applied[1092] == 1
    owner.run(0x127180)
    assert len(owner.credits) == 1
    assert bytes(owner.cpu.mem_read(MEM + STATUS, 25000)) == applied
    # The controller runs the ordinary GU 97DDC. Restore the sender's
    # separate replica afterwards so the rest of hit.verify can check it.
    try:
        g.cpu.mem_write(status, applied)
        g.put(actor, 0x1734D44)
        g.cpu.mem_write(actor + 29728, bytes([1]))
        g.run(0x97DDC, actor, until=0x9A828)
        assert g.get(status + 880) == hp - damage
    finally:
        g.cpu.mem_write(actor, enemy)
        g.cpu.mem_write(status, sender.after)
    print(f"Recomp hit sync {amounts}, one report, owner HP {hp} -> {hp - damage}")


def verify(g, path):
    exe = path.read_bytes()
    hit.verify(g, peer_replay=lambda *args: replay(exe, *args))
