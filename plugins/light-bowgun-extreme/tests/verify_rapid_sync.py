"""Compare local and peer GU projectiles at the fourth super-rapid transition.

Use verify_peer's GU 1.4 / SDK / LBG NRO quest and its fixtures. WFL1 grants
only the shooter's chosen ammo. All action and position packets come from
the actual local controller, including its ammo and accepted continuation.
The in-memory delivery schedule replaces transport. No collision, monster
authority or real saves. --baseline explicitly checks the pre-fix mismatch.
"""

import argparse
from dataclasses import dataclass
import hashlib
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_peer import COUNTS, DISPATCH, NX, REPO, ROUNDS, SCALES, SEND, Network


@dataclass
class Shot:
    before: bytes
    after: bytes
    power: float


def state(packet):
    flags = int.from_bytes(packet[44:48], "little")
    if flags & (1 << 27):
        return ((flags >> 24) & 7) | ((flags & 15) << 3)
    return None


class Pair(Network):
    def __init__(self, main, sdk, nro, baseline):
        super().__init__(main, sdk, nro)
        self.baseline = baseline
        g, a = self.g, self.actor
        dti, name, api, query = (g.alloc(n) for n in (40, 40, 4, 4))
        g.cpu.mem_write(name, b"frontier::WeaponFlavorV1\0")
        g.cpu.mem_write(dti + 32, b"WFL1")
        g.put(dti + 36, api)
        g.put(api, query)
        self.enabled = None
        g.stub(query, lambda bit, *_: int(bit == self.enabled))
        g.run(0x7AEDCC, dti, name, 0, 0, 0, 0, 0)
        g.put(a + 240, g.alloc(128))
        self.put(a + 10057, "B", 1)
        self.put(a + 28, "f", 1.)
        g.put(a + 10068, 3)
        self.put(a + 5088, "ff", 1000., 1000.)
        self.put(a + 1292, "f", 1.)
        g.put(a + 9536, 1)
        # This hunter is local in the sender's roster and player 1 on receipt.
        self.put(a + 4177, "B", 1)
        scene = g.get(0x188CA48)
        g.put(scene + 28, 5)
        self.put(scene + 73, "B", 1)
        # Restore GU's process lookup. Session mode 2 has a quest-position
        # process in slot 6. Capture the outgoing SDK packet before transport.
        net, session = g.alloc(2048), g.alloc(512)
        g.put(0x18843F0, net)
        g.put(net + 520, session)
        g.put(session + 232, 2)
        g.put(net + 1016, self.process)
        g.put(self.process + 16, 1)
        g.cpu.hook_del(g.traps.pop(0x227B3C))
        assert g.run(0x227B3C, net, 6) == self.process
        self.sent = []
        transport = g.trampolines[0x9FC3D8]
        g.cpu.hook_del(g.traps.pop(transport))
        g.stub(transport, lambda _, __, p, ___: self.sent.append(bytes(g.cpu.mem_read(p, 48))) or 1)

    def tick(self, peer):
        def inventory():
            return self.counters(), self.get(peer + 11138, "B"), len(self.callers), len(self.debits)

        before = inventory()
        self.g.run(DISPATCH, peer)
        assert before == inventory(), "the receiver spent ammo"

    def host(self, frame=1, press=False):
        self.put(self.actor + 5328, "f", frame - 1)
        self.g.put(self.inputs + 16, 0x100010 if press else 0)
        assert self.g.run(self.update, self.actor, self.inputs) == 0

    def sample(self):
        g = self.g
        # Separate periodic updates requested by this fixture from the
        # controller's own immediate sends when the decision changes.
        count = len(self.sent)
        g.run(0x200438, self.process, self.actor)
        assert len(self.sent) == count + 1
        packet = self.sent.pop()
        if state(packet) is not None:
            flags = int.from_bytes(packet[44:48], "little")
            assert (flags >> 8) & 63 == g.get(self.packet + 16) >> 26 != 0
            assert (flags >> 16) & 255 == 85
        return packet

    def shell(self, actor, first):
        shell = self.g.get(self.manager + 28044)
        assert shell, ("missing projectile", actor, self.get(actor + 5, "3B"))
        power, = self.get(shell + 5544, "f")
        self.check(self.aim(), power, first, actor=actor)
        return power

    def record(self, index, window, *, between=False, announce=True):
        """Send every group with the GU action routine. Record both sides
        of frame 4 so a missed decision can be recovered on the next loop.
        """
        g, a = self.g, self.actor
        row = ROUNDS.index(index)
        self.sent.clear()
        self.enabled = 270 + row
        g.exit_controller(self.update, a)
        self.select(index, rapid=True, loaded=6, capacity=6)
        mode = int(index in (6, 9))
        self.put(a + 9482, "H", 103 + mode)
        self.put(self.row + 8, "3B", COUNTS[row], int(SCALES[row] * 100), mode)
        g.put(a + 4, 0)
        self.host()
        groups = []
        count = 0
        for group in range(5 if window else 4):
            g.run(SEND, self.packet, a, 0)
            assert self.get(self.packet + 54, "HH") == (16, 0x8000 + 82 + group)
            assert g.half(self.packet + 106) == index
            assert (g.get(self.packet + 16) >> 16) & 15 == self.counters()[0]
            shots = []
            groups.append((bytes(g.cpu.mem_read(self.packet, 200)), shots))
            size = COUNTS[row] + group
            trigger = min(2, size - 1) if group < 3 else window if group == 3 else 0
            for i in range(size):
                assert self.get(a + 5, "B") == (1,)
                before = self.sample()
                press = trigger != 0 and size - i - 1 == trigger
                defer = press and between and group == 3
                self.host(4, press and not defer)
                power = self.shell(a, i == 0)
                count += 1
                expected = .30 if index == 3 and window and count >= 19 - window else SCALES[row]
                assert abs(power - expected) < 1e-6, (index, count, window, power)
                if defer:
                    assert state(self.sample()) == (64 if trigger == 2 else 65)
                    self.host(6, True)
                    self.empty()
                shots.append(Shot(before, self.sample(), power))
                assert self.counters() == (5 - group, 9 if not index else 8 - group)
                self.host(26)
                self.empty()
        assert len(self.debits) == (len(groups) if index else 0)
        self.enabled = None
        emitted = list(map(state, self.sent))
        active = index == 3 and not self.baseline and announce
        expected = {2: [68], 1: [65, 67], 0: [65, 66]}[window] if active else []
        assert emitted == expected, ("immediate sends", index, window, emitted)
        return groups

    def begin(self, peer, packet, early=None):
        self.g.cpu.mem_write(self.packet, packet)
        self.receive(peer, dispatch=False)
        if early:
            self.correction(peer, early)
        self.tick(peer)
        self.empty()
        self.receive(peer)
        self.empty()

    def peer_frame(self, peer, frame):
        self.put(peer + 5328, "f", frame - 1)
        self.tick(peer)

    def repeat(self, peer):
        phase = self.get(peer + 5, "3B")
        self.receive(peer)
        self.empty()
        assert self.get(peer + 5, "3B") == phase, "duplicate changed the rapid clock"

    def play(self, groups):
        peer = self.hunter(1)
        different = []
        count = 0
        for packet, shots in groups:
            self.begin(peer, packet)
            for i, shot in enumerate(shots):
                self.correction(peer, shot.before)
                self.peer_frame(peer, 4)
                power = self.shell(peer, i == 0)
                count += 1
                if power != shot.power:
                    different.append((count, round(shot.power, 4), round(power, 4)))
                self.correction(peer, shot.after)
                self.correction(peer, shot.after)
                self.repeat(peer)
                self.peer_frame(peer, 26)
                self.empty()
        return different


def check_samples(groups, window):
    packet, shots = groups[3]
    assert int.from_bytes(packet[56:58], "little") == 0x8055
    # Before the 17th shot the sender has either committed to the early
    # window, or ruled it out. The final sample always resolves shot 18.
    before = [state(shot.before) for shot in shots]
    after = [state(shot.after) for shot in shots]
    assert before[:4] == [64] * 4 and before[4:] == [68 if window == 2 else 65, 66 + window], before
    assert after[3:] == [68 if window == 2 else 64, 66 + window if window else 65, 66 + window], after
    for group, (_, shots) in enumerate(groups):
        if group != 3:
            assert all(state(s.before) is None and state(s.after) is None for s in shots)


def reschedule(t, fourth, window, mode):
    packet, shots = fourth
    decision = t.sent[-1]
    assert decision[44:48] == shots[-1].before[44:48]
    peer = t.hunter(1)
    t.put(peer + 28, "f", 1.)
    t.begin(peer, packet, decision if mode == "first" else None)
    for i, shot in enumerate(shots):
        frame = 4
        if mode == "late" and (i == 4 or (i == 5 and window != 2)):
            # Drop the previous after-shot packet. Keep moving GU's clock.
            # Receipt 1 or 2 frames past launch must still release ONE shot.
            for _ in range(i - 3):
                t.peer_frame(peer, frame)
                t.empty()
                t.repeat(peer)
                frame += 1
        if mode == "ahead" and i == (4 if window == 1 else 3):
            # A faster sender already accepted the next group. Ensure the
            # shot on the acceptance frame is still worth 0.375.
            t.correction(peer, decision)
        if mode == "first":
            # Only old undecided data after the final answer. This exercises
            # buffering before the first animation tick and monotonicity.
            t.correction(peer, shots[0].before)
        else:
            t.correction(peer, shot.before)
        t.peer_frame(peer, frame)
        assert t.shell(peer, i == 0) == shot.power, (window, mode, i + 13)
        t.repeat(peer)
        t.peer_frame(peer, 26)
        t.empty()


def sparse(t, fourth, window):
    # Drop every immediate decision. Deliver only the initial Open sample
    # and a periodic snapshot nine frames late for each unresolved round.
    packet, shots = fourth
    peer = t.hunter(1)
    t.put(peer + 28, "f", 1.)
    t.begin(peer, packet, shots[0].before)
    for i, shot in enumerate(shots):
        wait = 9 if i == 4 or (i == 5 and window != 2) else 0
        for offset in range(wait):
            t.peer_frame(peer, 4 + offset)
            t.empty()
        if wait:
            t.correction(peer, shot.after if i == 5 else shot.before)
            t.correction(peer, shots[0].before)
        t.peer_frame(peer, 4 + wait)
        assert t.shell(peer, i == 0) == shot.power, (window, i + 13)
        t.peer_frame(peer, 26)
        t.empty()


def interrupt(t, groups):
    # The native dispatcher can replace an unresolved fourth group.
    # The next accepted group must not release the interrupted round.
    packet, shots = groups[3]
    peer = t.hunter(1)
    t.begin(peer, packet, shots[0].before)
    for i in range(4):
        t.peer_frame(peer, 4)
        assert t.shell(peer, i == 0) == shots[i].power
        t.peer_frame(peer, 26)
        t.empty()
    t.peer_frame(peer, 4)
    t.empty()
    next_packet, following = groups[4]
    t.begin(peer, next_packet, shots[-1].before)
    for i, shot in enumerate(following):
        t.peer_frame(peer, 4)
        assert t.shell(peer, i == 0) == shot.power
        t.peer_frame(peer, 26)
        t.empty()


def isolation(t, previous, fresh):
    old_packet, old_shots = previous
    packet, shots = fresh
    old = old_shots[-1].before
    assert state(old) == 68 and state(shots[-1].before) == 66
    assert old_packet[19] >> 2 != packet[19] >> 2
    peer = t.hunter(1)
    t.begin(peer, old_packet, old)
    # The fourth group in a different chain can reuse both the private
    # slot and the roster index. Discard its predecessor's pending answer.
    replacement = t.hunter(1)
    t.begin(replacement, packet, old)
    for i, shot in enumerate(shots):
        t.correction(replacement, shot.before)
        t.correction(replacement, old)
        t.peer_frame(replacement, 4)
        assert t.shell(replacement, i == 0) == shot.power
        t.peer_frame(replacement, 26)
        t.empty()


def timeout(t, fourth):
    # With no conclusive packet at all, the remote clock must eventually
    # advance without manufacturing a continuation. Run at two ticks/frame.
    packet, shots = fourth
    peer = t.hunter(1)
    t.put(peer + 28, "f", .5)
    t.begin(peer, packet, shots[0].before)
    for i in range(5):
        for step in range(26):
            t.peer_frame(peer, 4 + step / 2)
            if t.g.get(t.manager + 28044):
                break
        assert step in ((23, 24) if i == 4 else (0,)), ("timeout", i, step)
        assert t.shell(peer, i == 0) == .375
        if i == 4:
            # Receipt after timeout cannot retroactively replay shot 17.
            t.correction(peer, shots[-1].before)
            t.peer_frame(peer, 17)
            t.empty()
        t.peer_frame(peer, 26)
        t.empty()
    t.peer_frame(peer, 4)
    assert t.shell(peer, False) == shots[-1].power


def unavailable(t, fourth):
    packet, shots = fourth
    scene = t.g.get(0x188CA48)
    for cross_area in (False, True):
        peer = t.hunter(1)
        t.begin(peer, packet)
        if cross_area:
            # An otherwise valid decision while changing zones must not
            # contaminate playback once this hunter is visible again.
            t.put(scene + 73, "B", 2)
            t.correction(peer, shots[-1].before)
            t.put(scene + 73, "B", 1)
        # No accepted sample (including older senders): no wait or guessed
        # transition. Keep the old row through the end of the fourth group.
        for i in range(len(shots)):
            t.peer_frame(peer, 4)
            assert t.shell(peer, i == 0) == .375
            t.peer_frame(peer, 26)
            t.empty()
    t.put(scene + 73, "B", 2)
    t.record(3, 2, announce=False)
    t.put(scene + 73, "B", 1)
    t.g.put(t.process + 16, 0)
    t.record(3, 2, announce=False)
    t.g.put(t.process + 16, 1)
    print("PASS no sample, zone mismatch, inactive room")


def verify(t):
    tails = {}
    for window in (2, 1, 0):
        groups = t.record(3, window)
        delta = t.play(groups)
        expected = [(n, .30, .375) for n in range(19 - window, 19)] if t.baseline else []
        assert delta == expected, (window, delta, expected)
        print("PASS pierce 1, fourth continuation", window, "mismatches", delta)
        if not t.baseline:
            check_samples(groups, window)
            tails[window] = groups[3]
            sparse(t, groups[3], window)
            if window:
                interrupt(t, groups)
            for mode in ("first", "ahead", "late"):
                reschedule(t, groups[3], window, mode)
    if not t.baseline:
        isolation(t, tails[2], tails[0])
        timeout(t, tails[2])
        print("PASS immediate send, first tick, ahead, reorder, drops, delays, timeout, stale serial, roster reuse")
        print("PASS 9-frame periodic recovery with all direct decisions dropped, interruption while waiting")
        for window in (2, 1):
            assert not t.play(t.record(3, window, between=True))
        print("PASS continuation between projectile launch and animation restart")
        unavailable(t, tails[2])


def controls(t):
    for index in ROUNDS:
        if index == 3:
            continue
        groups = t.record(index, 2)
        assert all(state(s.before) is None and state(s.after) is None for _, shots in groups for s in shots)
        assert not t.play(groups), index
    print("PASS all eight non-pierce super-rapid rows unchanged on sender and peer")


def mixed(old, new):
    # Two separate GU instances. Neither direction can assume both ends
    # have the fourth-group protocol. Verify exactly the old discrepancy.
    for window in (2, 1, 0):
        expected = [(n, .30, .375) for n in range(19 - window, 19)]
        for sender, receiver in ((old, new), (new, old)):
            actual = receiver.play(sender.record(3, window))
            assert actual == expected, (sender.baseline, window, actual)
    print("PASS mixed versions in both directions preserve the old fourth-group discrepancy")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path, help="standard mhgu-sdk.nro")
    parser.add_argument("--nro", type=Path, default=NX / "plugins/light_bowgun_extreme.nro")
    comparison = parser.add_mutually_exclusive_group()
    comparison.add_argument("--baseline", action="store_true", help="expect the original fourth-group mismatch")
    comparison.add_argument("--previous", type=Path, help="also test both directions with this pre-fix NRO")
    args = parser.parse_args()
    main = (REPO / "mhgu/main.elf").read_bytes()
    print("GU 1.4 SHA-256", hashlib.sha256(main).hexdigest())
    verify(Pair(main, args.sdk, args.nro, args.baseline))
    if not args.baseline:
        controls(Pair(main, args.sdk, args.nro, False))
    if args.previous:
        mixed(Pair(main, args.sdk, args.previous, True), Pair(main, args.sdk, args.nro, False))
