"""Run the exact Rust scheduler, then GU 1.4 ARM stat send/receive with four roster slots."""
import struct
import subprocess
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from verify_skills import start, boot, hunters, ELF
import lion_stats
from lion import write, tick
import menu
import garou
import peer_fx


def cat(g, actor, enabled):
    write(g, g.get(actor + 5060) + 1236, "B", 15 if enabled else 0)
    g.put(actor + 5068, 5 if enabled else 1)


def mixed(sdk):
    src = garou.setup(start(sdk))
    dest = garou.setup(start(sdk, reverse=True))
    menu.set_shuren(src)
    menu.set_garou(src)
    take = peer_fx.capture(src)
    output = peer_fx.observer(dest)
    # Two additional live replicas for the same four-player roster.
    def add(slot):
        a, eq = dest.alloc(14000), dest.alloc(1500)
        dest.cpu.mem_write(a, bytes(dest.cpu.mem_read(dest.remote, 14000)))
        dest.cpu.mem_write(eq, bytes(dest.cpu.mem_read(dest.lion_remote_eq, 1500)))
        dest.put(a + 5060, eq)
        dest.put(dest.get(0x1885B58) + 28 + 4*slot, a)
        return a

    prowler, other = add(2), add(3)
    cat(dest, prowler, True)
    eq = dest.get(prowler + 5060)
    scratch = dest.alloc(24)

    def receive(slot, raw):
        dest.cpu.mem_write(scratch, raw)
        dest.run(0x203C68, 0, scratch, slot)

    # Real guard against transition: an already queued cue must not leak into a cat packet.
    garou.capacity(src, 150)
    garou.roll(src, 100, 1.35)
    cat(src, src.actor, True)
    tick(src)
    assert not take.pending

    # Feed known values to GU's native stat getter while retaining actual packet
    # creation, the entire plugin, and the native receiver and stat setters.
    vt, getter = src.alloc(2240), src.alloc(4)
    original = src.get(src.actor)
    src.cpu.mem_write(vt, bytes(src.cpu.mem_read(original, 2240)))
    src.put(vt+348, getter)
    src.put(src.actor, vt)
    src.stub(getter, lambda actor, i, *_: values[i])
    proc = src.get(src.get(0x18843F0)+1072)
    from unicorn import UC_HOOK_CODE, arm_const as arm
    seen = []
    def collect(cpu, *_):
        ptr = cpu.reg_read(arm.UC_ARM_REG_R2)
        seen.append(bytes(cpu.mem_read(ptr, 24)))
    pc = src.originals.get(0x9FC3D8, 0x9FC3D8)
    spy = src.cpu.hook_add(UC_HOOK_CODE, collect, begin=pc, end=pc)
    for n in range(512):
        cat(dest, dest.actor, n % 2)
        values = (100+n, n%101-50, n%120, (n+50)%120, 1150+n%120, 50-n%101)
        src.run(0x203ADC, proc, src.actor)
        raw = seen.pop()
        x = int.from_bytes(raw[16:24], "little")
        near, far = struct.unpack_from("<hh", raw, 10)
        assert (x>>11 & 2047, near, x>>33 & 127, x>>40 & 127, x>>22 & 2047, far) == values
        receive(2, raw)
        assert struct.unpack("<6h", dest.cpu.mem_read(eq+800,12)) == values
        assert not output.units and not take.pending
    src.cpu.hook_del(spy)
    src.put(src.actor, original)
    cat(src, src.actor, False)
    garou.capacity(src, 150)
    cat(dest, dest.actor, True)
    # Confirm that a Prowler on the receiving console can watch hunters.
    garou.roll(src, 100, 1.35)
    tick(src, 4)
    pkt = take(3)
    # The unmodified receiver must see the same panel when FX slots contain
    # coordinates, a batch or plain stock fields, including opposite viewer types.
    stock = boot(ELF, None, order=())
    stock.actor,stock.eq,stock.remote=hunters(stock)
    lion_stats.prepare(stock)
    buf=stock.alloc(24)
    for viewing_cat in (False,True):
        cat(stock,stock.actor,viewing_cat)
        cat(stock,stock.remote,True)
        stock.cpu.mem_write(buf,raw)
        stock.run(0x203C68,0,buf,1)
        assert struct.unpack("<6h",stock.cpu.mem_read(stock.lion_remote_eq+800,12))==values
        cat(stock,stock.remote,False)
        for magic,data in [(0,0),(peer_fx.TAG,0x3fffff),(peer_fx.LEGACY,0x204080)]:
            wire=bytearray(pkt)
            struct.pack_into("<HH",wire,10,magic,7<<8)
            param=int.from_bytes(pkt[16:],"little")
            struct.pack_into("<Q",wire,16,(param&~(0x3fffff<<11))|(data<<11))
            stock.cpu.mem_write(buf,bytes(wire))
            stock.run(0x203C68,0,buf,1)
            assert struct.unpack("<4h",stock.cpu.mem_read(stock.lion_remote_eq+800,8))==(240,40,37,22)
    print("Stock GU without SDK or plugin decoded original hunter/Prowler panels in both viewer modes")
    assert len(output(pkt, "garou")) == 2
    receive(3, pkt)
    assert len(output.units) == 4  # same sequence, different sender
    receive(3, pkt)
    assert len(output.units) == 4
    assert struct.unpack("<4h",dest.cpu.mem_read(dest.get(other+5060)+800,8)) == (240,40,37,22)
    assert struct.unpack("<6h", dest.cpu.mem_read(eq+800,12)) == values
    menu.mode(dest, "默认开", "强制全关")
    garou.roll(src, 100, 1.35)
    tick(src, 4)
    output(take(3))
    print("512 Prowler snapshots x six fields, hunter/cat viewers, mixed four slots and sender transition passed")


def isolation(sdk):
    for site in (0x203C44,0x203C68,0x2864C4):
        g=garou.setup(start(sdk,missing=site))
        take=peer_fx.capture(g)
        write(g,g.gauge+12,"B",1)
        tick(g,4)
        assert g.cues[-1]==(g.actor,1,1)
        if site==0x2864C4:
            assert take(0)
        else:
            assert not take.pending
    print("Absent send/receive preserved local FX, absent resistance preserved FX transport")


def pressure(sdk):
    g = garou.setup(start(sdk))
    menu.set_shuren(g)
    menu.set_garou(g)
    take = peer_fx.capture(g)
    garou.capacity(g, 150)
    # Reuse the same scratch contact for positive critical rolls under load.
    hit, target, part, out = [g.alloc(n) for n in (184,48000,64,4)]
    write(g, hit+12, "IB", g.actor, 0)
    g.put(hit+48, 0x20020)
    write(g, hit+58, "B", 1)
    write(g, hit+109, "B", 1)
    for frame in range(320):
        g.put(g.eq+396, g.skills)
        for i in range(8):
            write(g, hit+32, "3f", i*12.,7.,11.)
            write(g, hit+144, "hH", 100, 12)
            write(g, out, "f", 1.)
            assert g.run(0x17885C, 0, hit, target, part, g.actor, out) == 2
            assert abs(struct.unpack("<f",g.cpu.mem_read(out,4))[0]-1.35)<1.e-6
        g.put(g.eq+396, 0)
        tick(g, 2)
        assert len(take.pending) <= 2+(frame+1)//2
    packets = list(take.pending)
    assert 159 <= len(packets) <= 162, len(packets)
    dest = garou.setup(start(sdk, reverse=True))
    ptr = dest.alloc(24)
    calls=[]
    dest.stub(dest.symbols["garou_impact"],lambda actor,point,*_:calls.append(
        (actor,struct.unpack("<3f",dest.cpu.mem_read(point,12)))))
    for n,p in enumerate(packets):
        assert (p[12]>>2)==((n+1)&63)
        assert int.from_bytes(p[20:24],"little") & 0xffff8000 == 0xa6538000
        before=len(calls)
        if n%7!=0:  # drop one in seven
            for packet in (p,p,packets[max(0,n-1)]):
                dest.cpu.mem_write(ptr,packet)
                dest.run(0x203C68,0,ptr,1)
            assert len(calls)==before+1
            assert calls[-1]==(dest.remote,(84.,12.,12.))
            assert struct.unpack("<4h",dest.cpu.mem_read(dest.lion_remote_eq+800,8))==(240,40,37,22)
    garou.roll(dest,100,1.35,dest.remote)
    print(f"2,560 real critical rolls over 640 scene frames -> {len(packets)} FX packets, {len(calls)} accepted after loss, duplicates, reorder and wrap")


def lifecycle(sdk):
    g = garou.setup(start(sdk))
    peer = garou.setup(start(sdk, reverse=True))
    menu.set_lion(peer,False)
    take = peer_fx.capture(g)
    ptr = peer.alloc(24)
    def receive(p):
        peer.cpu.mem_write(ptr,p)
        peer.run(0x203C68,0,ptr,1)
    write(g,g.gauge+12,"B",1)
    tick(g)
    lost=take(0)
    for _ in range(10):
        tick(g,30)
    assert len(take.pending)==3
    for _ in range(3):
        receive(take(0))
    assert peer.cues==[(peer.remote,1,0)]  # recovered, no invented rise
    receive(lost)
    assert len(peer.cues)==1
    tick(peer,30)
    assert len(peer.cues)==2
    menu.set_lion(g,False)
    tick(g,4)
    take(0)  # lose the stop
    for _ in range(10):
        tick(peer,30)
    n=len(peer.cues)
    assert n==10, n
    tick(peer,90)
    assert len(peer.cues)==n
    # V1.12 and unregistered selectors. These must never start a persistent timer.
    def inject(tag,kind,data,seq):
        pkt=bytearray(lost)
        struct.pack_into("<HH",pkt,10,tag,(7<<8)|(seq<<2)|kind)
        x=int.from_bytes(pkt[16:],"little")
        struct.pack_into("<Q",pkt,16,(x&~(0x3fffff<<11))|(data<<11))
        receive(bytes(pkt))
    inject(peer_fx.LEGACY,0,6,10)
    assert peer.cues[-1]==(peer.remote,2,1)
    for t in range(1,4):
        inject(peer_fx.TAG,t,0x3fffff,10+t)
    tick(peer,60)
    assert len(peer.cues)==n+1
    inject(peer_fx.TAG,0,0x200030,14)
    assert peer.cues[-1]==(peer.remote,3,1)
    inject(peer_fx.TAG,0,0x200010,15)
    assert peer.cues[-1]==(peer.remote,1,0)
    write(peer,peer.remote+4180,"B",8)
    tick(peer)
    write(peer,peer.remote+4180,"B",7)
    tick(peer,60)
    assert len(peer.cues)==n+3
    print("Dropped rise/stop, heartbeat repair, stale timer expiry, legacy, unknown routes, demotion and area cleanup passed")


if __name__=="__main__":
    sdk=Path(sys.argv[1]).resolve()
    exe=ROOT/"target/fx_scheduler.exe"
    opts=["-C","linker=rust-lld"] if sys.platform=="win32" else []
    subprocess.run(["rustc","--edition=2024",*opts,"-O","tests/fx_scheduler.rs","-o",exe],cwd=ROOT,check=True)
    subprocess.run([exe],check=True)
    mixed(sdk)
    lifecycle(sdk)
    isolation(sdk)
    pressure(sdk)
