"""Replay the standard SDK and GU periodic position packet with 07 Azure levels."""
from unicorn import UC_HOOK_CODE, arm_const
from verify_menu import BASE, ROOT
from verify_skills import symbols


def check(g, actor, eq, frame, toggle, write):
    so = ROOT / "target/armv7a-none-eabi/release/libpaired_weapons.so"
    level = dict(symbols(so, BASE))["azure_level"]
    mgr = g.get(0x1885B58)
    peer = g.get(mgr + 32)
    assert peer and peer != actor
    process, packet, other = g.alloc(48), g.alloc(64), g.alloc(1500)
    g.put(process + 36, 1)
    saved = [(p, bytes(g.cpu.mem_read(p, n))) for p, n in (
        (mgr + 32, 4), (actor + 64, 12), (actor + 5078, 2), (actor + 4180, 1), (eq + 1236, 1), (peer + 4180, 1),
        (peer + 28, 4), (peer + 5060, 4), (peer + 5078, 4), (peer + 5092, 4), (peer + 5248, 36))]
    g.cpu.mem_write(other, bytes(g.cpu.mem_read(eq, 1500)))
    g.put(peer + 5060, other)
    # GU copies HP into the snapshot. The viewer suppresses flames on fainted hunters.
    write(actor + 5078, "h", 100)
    for who in (actor, peer):
        write(who + 4180, "B", 7)
    for gear in (eq, other):
        write(gear + 1236, "B", 1)

    # Inject pre-existing flags before GU's charge nibble. Run 200510,
    # SDK 9FC3D8 and both receive hooks in situ, replacing only transport.
    incoming = 0

    def seed(cpu, *_):
        cpu.reg_write(arm_const.UC_ARM_REG_R0, incoming)

    def capture(owner, target, message, priority):
        assert (owner, target, priority) == (process, 1, 4)
        g.cpu.mem_write(packet, bytes(g.cpu.mem_read(message, 48)))
        return 1

    def send(n, flags=0):
        nonlocal incoming
        incoming = flags
        frame()
        write(actor + 64, "3f", 10., 20., -30.)
        g.put(packet, 0)
        g.run(0x200438, process, actor)
        assert g.get(packet) == 0x17423E4
        assert g.cpu.mem_read(packet + 16, 12) == g.cpu.mem_read(actor + 64, 12)
        kind = g.cpu.mem_read(eq+1236,1)[0]
        marker = 0
        if n:
            idx = (1,3,0,7,11,2).index(kind)
            marker = (n << 25) if kind in (7,11) else ((0x05740000 + (idx << 16)) | (n << 8))
        assert g.get(packet + 44) == flags | marker | (0x10 if kind in (0,2) else 0), (n, hex(flags), hex(g.get(packet + 44)))
        return bytes(g.cpu.mem_read(packet, 48))

    def receive(data, expected):
        g.cpu.mem_write(packet, data)
        g.run(0x1FFFF4, packet, peer)
        assert g.cpu.mem_read(peer + 5248, 12) == data[16:28]
        assert g.cpu.mem_read(packet, 48) == data
        actual = g.run(level, peer)
        assert actual == expected, (actual, expected, data[44:].hex())

    hook = g.cpu.hook_add(UC_HOOK_CODE, seed, begin=0x2004B8, end=0x2004B8)
    stubs = []
    try:
        for pc, fn in ((0x9FBA6C, lambda *_: 0), (g.originals[0x9FC3D8], capture)):
            assert pc not in g.traps
            g.stub(pc, fn)
            stubs.append(pc)
        for bit in range(512, 515):
            toggle(bit, 0)
        plain = send(0, 0xA0)
        receive(plain, 0)
        for n in range(1, 4):
            toggle(511 + n, 1)
            marked = send(n, 0xA0)
            assert g.run(level, actor) == n
            receive(marked, n)
            receive(marked, n)
            receive(plain, 0)
        for flags in (1, 0x080000A0, 0x40000001, 0x80000040, 0x05740000, 0x05740301):
            receive(marked, 3)
            # SDK events are separate from position snapshots.
            receive(send(0, flags), 3 if flags & 0x80000000 else 0)
        write(eq + 1236, "B", 7)
        send(0)
        write(eq + 1236, "B", 1)
        toggle(514, 0)
        receive(marked, 3)  # Peer state is independent of local selection.
        assert g.run(level, actor) == 0
        receive(send(0), 0)
        receive(bytes(4) + marked[4:], 0)
        receive(marked, 3)
        g.put(mgr + 32, 0)
        frame()  # No more callbacks on the departing hunter.
        receive(marked, 0)
        g.put(mgr + 32, peer)
        assert g.run(level, peer) == 0
        write(peer + 4180, "B", 8)
        receive(marked, 0)
        write(peer + 4180, "B", 7)
        assert g.run(level, peer) == 0
        write(other + 1236, "B", 7)
        receive(marked, 0)
        write(other + 1236, "B", 1)
        assert g.run(level, peer) == 0
        receive(marked, 3)
        for dt, expected in ((239., 3), (1., 0)):
            write(peer + 28, "f", dt)
            g.run(0x281EF8, peer)
            assert g.run(level, peer) == expected
        receive(marked, 3)
        write(other + 1236, "B", 7)
        g.run(0x281EF8, peer)
        write(other + 1236, "B", 1)
        assert g.run(level, peer) == 0
        receive(marked, 3)
        g.put(peer + 5060, eq)
        g.run(0x281EF8, peer)
        g.put(peer + 5060, other)
        assert g.run(level, peer) == 0
        receive(marked, 3)
        write(peer + 4180, "B", 8)
        g.run(0x281EF8, peer)
        write(peer + 4180, "B", 7)
        assert g.run(level, peer) == 0
        snapshots = {}
        for index,kind in enumerate((1,3,0,7,11,2)):
            first = 512 + index * 3
            for gear in (eq,other):
                write(gear+1236,"B",kind)
            # 2004D4 selects GS and hammer here. Their native charge sets bit 4.
            stock=0xa0
            receive(send(0,stock),0)
            for n in (1,2,3):
                toggle(first+n-1,1)
                data = send(n,stock)
                snapshots[kind, n] = data
                receive(data,n)
                if kind in (7,11):
                    # SDK ORs in action ID, serial, bit 24, weapon revision and state.
                    for extension in (0x7000c00f,0x79c4d803,0x08c41800):
                        flags = int.from_bytes(data[44:], "little")
                        shared = data[:44]+(flags|extension).to_bytes(4,"little")
                        receive(shared,n)
                    receive(data[:44]+(0x80000000 | flags).to_bytes(4,"little"),n)
                write(other+1236,"B",9)
                g.run(0x281ef8,peer)
                write(other+1236,"B",kind)
                assert g.run(level,peer)==0
                receive(data,n)
            toggle(first+2,0)
            snapshots[kind, 0] = send(0, stock)
            receive(snapshots[kind, 0], 0)
        print("07 Azure: six weapons, SDK action/weapon stamp coexistence, event isolation passed")
        print("07 Azure: position, levels 1-3, GU nibble, occupied bits, off, expiry, weapon and area passed")
    finally:
        g.cpu.hook_del(hook)
        for pc in stubs:
            g.cpu.hook_del(g.traps.pop(pc))
        for p, data in saved:
            g.cpu.mem_write(p, data)
    return snapshots


def check_viewer(args, snapshots, *, combo=False):
    """Replay the sender's real GU position messages in a fresh observer VM."""
    import struct
    import reflect_fx
    from verify_menu import start
    from verify_style import api_for, hunters, select_character

    g = start(args, combo=combo)
    select_character(g, 0)
    local, eq, peer = hunters(g)
    mgr = g.get(0x1885B58)
    g.put(mgr + 32, peer)
    remote_eq = g.alloc(1500)
    g.put(peer + 5060, remote_eq)
    for who in (local, peer):
        g.put(who, 0x174D838)
        g.cpu.mem_write(who + 4180, b"\x07")
        g.cpu.mem_write(who + 28, struct.pack("<f", 1.))
        g.cpu.mem_write(who + 5078, struct.pack("<h", 100))
        g.cpu.mem_write(who + 10057, b"\x01")
    g.cpu.mem_write(eq + 1236, b"\x01")
    query = g.get(api_for(g, b"frontier::WeaponFlavorV1", b"WFL1"))
    assert not any(g.run(query, i) for i in range(512, 530))

    # As in verify_sigils, omit native movement after GU/Forge's prologues.
    g.cpu.mem_write(0x281F08, struct.pack("<II", 0xECBD8B04, 0xE8BD88F0))
    reflect_fx.NX = (ROOT / "dist/Adam-2-武器纹章/romfs/nativeNX")
    pel = reflect_fx.load_pel(g, "frontier_azure", 70)
    g.put(pel + 80, 1)
    units, stopped = [], []

    def load(_, kind, path, flags):
        assert g.string(path) == r"effect\frontier_azure\particles"
        return pel

    _, manager = reflect_fx.scene_queue(g, units, load)
    g.put(0x188A0D4, manager)
    g.put(0x2126F48, g.alloc(16))
    g.put(0x2126554, g.alloc(16))
    g.stub(0x32A400, lambda unit, *_: stopped.append(unit))

    def attach(who, offset):
        model, parent, vt, getter = (g.alloc(n) for n in (1400, 128, 320, 4))
        g.put(who + offset, model)
        g.put(model, vt)
        g.put(model + 1172, 1)
        g.put(model + 1176, 1)
        g.put(vt + 304, getter)
        g.stub(getter, lambda *_: parent)
        return parent

    own = attach(local, 9120)
    main = attach(peer, 9120)
    offhand = attach(peer, 9124)
    packet = g.alloc(48)

    def tick(data=None):
        if data is not None:
            g.cpu.mem_write(packet, data)
            g.run(0x1FFFF4, packet, peer)
        g.run(0x281EF8, peer)
        g.run(0x281EF8, local)

    def active(expected, parents):
        assert len(set(stopped)) == len(stopped)
        live = [u for u in units if u not in stopped]
        layers = [g.get(u + 68) for u in live]
        assert layers == list(expected) * len(parents), (expected, layers, g.half(peer + 5078))
        assert [g.get(u + 320) for u in live] == [p for p in parents for _ in expected]
        assert all(g.half(u + 194) == 0 and g.get(u + 320) != own for u in live)

    for index, kind in enumerate((1, 3, 0, 7, 11, 2)):
        g.cpu.mem_write(remote_eq + 1236, bytes([kind]))
        parents = [main, offhand] if kind == 11 else [main]
        first = 10 + 10 * index
        tick(snapshots[kind, 1])
        active(range(first, first + 5), parents)
        tick(snapshots[kind, 2])
        active(range(first + 5, first + 10), parents)
        tick(snapshots[kind, 3])
        active(range(first + 5, first + 10), parents)
        tick(snapshots[kind, 0])
        active([], [])

    g.cpu.mem_write(remote_eq + 1236, b"\x01")
    sword = snapshots[1, 1]
    tick(sword)
    for _ in range(41):
        tick()
    active(range(10, 15), [main])
    emitted = len(units)
    for _ in range(85):
        tick()
    active(range(10, 15), [main])
    assert len(units) == emitted
    g.cpu.mem_write(peer + 10057, b"\x00")
    tick()
    active([], [])
    g.cpu.mem_write(peer + 10057, b"\x01")
    tick()
    active(range(10, 15), [main])
    g.cpu.mem_write(peer + 5078, struct.pack("<h", 0))
    tick()
    active([], [])
    tick(sword)
    active(range(10, 15), [main])
    g.cpu.mem_write(peer + 4180, b"\x08")
    tick(sword)
    active([], [])
    g.cpu.mem_write(peer + 4180, b"\x07")
    tick()
    active([], [])
    tick(sword)
    active(range(10, 15), [main])
    g.put(mgr + 32, 0)
    g.run(0x281EF8, local)
    active([], [])
    print(f"07 Azure peer PEL: six weapons, viewer off, peer joints, continuous loop, sheathe, faint, area, leave passed (05={combo})")
