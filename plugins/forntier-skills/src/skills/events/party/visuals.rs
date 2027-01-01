//! Particle-only replication over GU 1.4 hunter stat snapshots.
//! GU calls and skill callbacks always execute outside Shared locks.
mod catalog;
mod wire;

use super::{Identity, identity, publish};
use crate::skills::events::Source;
use catalog::{ENTRIES, Entry};
use mhgu_sdk::{
    combat::collision::scene_frames,
    sync::Shared,
    weapon::style::{hunter, movement, remote::Roster},
};
use wire::{Frame, GROUPS, LEGACY, MASK, Sequence, TAG, Tx};

pub(in crate::skills) fn slot(effect: u16) -> Option<usize> {
    ENTRIES
        .iter()
        .find(|e| e.effect == effect)
        .map(|e| e.slot as usize)
}

fn point_route(code: u8) -> Option<(&'static Entry, &'static catalog::Point)> {
    ENTRIES
        .iter()
        .find_map(|e| Some((e, e.points.iter().find(|p| p.code == code)?)))
}

fn pulse_route(effect: u16, joint: bool, variant: u16) -> Option<&'static catalog::Pulse> {
    let entry = ENTRIES.iter().find(|e| e.effect == effect)?;
    let route = if joint { &entry.joint } else { &entry.flash };
    route.as_ref().filter(|p| variant < p.variants)
}

unsafe fn hunter_id(actor: u32) -> Option<Identity> {
    unsafe {
        if !super::is_hunter(actor) || !hunter::is_alive(actor) || !hunter::is_quest(actor) {
            return None;
        }
        identity(actor)
    }
}

struct Sender {
    owner: Option<Identity>,
    tx: Tx,
}
static SENDER: Shared<Sender> = Shared::new(Sender {
    owner: None,
    tx: Tx::new(),
});
static IN_FLIGHT: Shared<Option<(Identity, Frame)>> = Shared::new(None);
static SERIAL: Shared<u16> = Shared::new(0);

impl Sender {
    fn bind(&mut self, owner: Option<Identity>) {
        if self.owner != owner {
            self.owner = owner;
            self.tx = Tx::new();
        }
    }
}

unsafe fn sender(roster: &Roster) -> Option<Identity> {
    if !Source::SendStats.ready()
        || !Source::CollisionStart.ready()
        || !(0..4).any(|i| roster.peer(i).is_some())
    {
        return None;
    }
    unsafe { hunter_id(roster.local()) }
}

unsafe fn enqueue(actor: u32, frame: Frame) {
    unsafe {
        let Some(roster) = Roster::current() else {
            return;
        };
        if roster.local() != actor {
            return;
        }
        let Some(owner) = sender(&roster) else { return };
        SENDER.with(|s| {
            s.bind(Some(owner));
            s.tx.push(frame)
        });
    }
}

/// Called once at the actual local particle trigger, never from a playback callback.
pub(in crate::skills) unsafe fn point(actor: u32, effect: u16, code: u8, point: [f32; 3]) {
    unsafe {
        if point_route(code).is_some_and(|(e, _)| e.effect == effect)
            && let Some(f) = Frame::point(code, movement::position(actor), point)
        {
            enqueue(actor, f);
        }
    }
}

#[allow(dead_code)] // Public skill entry for one-shot joint and flash routes.
pub(in crate::skills) unsafe fn pulse(actor: u32, effect: u16, joint: bool, variant: u16) {
    if pulse_route(effect, joint, variant).is_some()
        && let Some(f) = Frame::pulse(effect, joint, variant)
    {
        unsafe { enqueue(actor, f) }
    }
}

// 203ADC/203C68 use +10/+12 and bits 11..32 only for cats. The GU
// hunter's own fields and E252/E528 flags are outside this mask.
pub(in crate::skills) unsafe fn pack(actor: u32, packet: u32) {
    unsafe {
        if hunter::local() != Some(actor) || !super::is_hunter(actor) {
            return;
        }
        let tag = (packet + 10) as *mut u16;
        let header = (packet + 12) as *mut u16;
        let param = (packet + 16) as *mut u64;
        let msg = IN_FLIGHT.with(|f| *f).filter(|(o, _)| o.actor == actor);
        let (previous, ranks) = super::split_tag(tag.read());
        let (magic, head, data) = if let Some((owner, f)) = msg {
            let seq = SERIAL.with(|n| {
                *n = (*n + 1) & 63;
                *n
            });
            (f.tag, (owner.area as u16) << 8 | seq << 2 | f.kind, f.data)
        } else if matches!(previous, LEGACY | TAG) {
            // GU reuses the stack. Don't repeat a previous event.
            (0, 0, 0)
        } else {
            return;
        };
        tag.write(super::join_tag(magic, ranks));
        header.write(head);
        param.write_unaligned(
            (param.read_unaligned() & !((MASK as u64) << 11)) | ((data as u64) << 11),
        );
    }
}

#[derive(Clone, Copy)]
struct Live {
    stage: usize,
    next: f32,
    ttl: f32,
}
const OFF: Live = Live {
    stage: 0,
    next: 0.,
    ttl: 0.,
};
struct Peer {
    owner: Option<Identity>,
    sequence: Sequence,
    active: [Live; ENTRIES.len()],
}
impl Peer {
    const fn new() -> Self {
        Self {
            owner: None,
            sequence: Sequence::new(),
            active: [OFF; ENTRIES.len()],
        }
    }
    fn bind(&mut self, o: Option<Identity>) {
        if self.owner != o {
            self.owner = o;
            self.sequence = Sequence::new();
            self.active.fill(OFF);
        }
    }
}
static PEERS: Shared<[Peer; 4]> = Shared::new([const { Peer::new() }; 4]);

unsafe fn visible_peer(roster: &Roster, i: usize) -> Option<Identity> {
    let actor = roster.peer(i)?;
    unsafe {
        if !hunter::visible_to(actor, roster.local()) {
            return None;
        }
        hunter_id(actor)
    }
}

unsafe fn play_state(entry: &Entry, actor: u32, stage: usize, rise: bool) {
    if let Some(state) = &entry.state
        && crate::menu::show_peer(entry.effect)
    {
        unsafe { (state.play)(actor, stage, rise) }
    }
}

unsafe fn update_group(slot: usize, actor: u32, data: u32) {
    let group = (data >> 16) & 31;
    let changed = data & (1 << 21) != 0;
    for (i, e) in ENTRIES.iter().enumerate() {
        let Some(state) = &e.state else { continue };
        if e.slot as u32 / 8 != group {
            continue;
        }
        let stage = ((data >> (2 * (e.slot % 8))) & 3) as usize;
        let cue = PEERS.with(|peers| {
            let s = &mut peers[slot].active[i];
            if stage == 0 {
                *s = OFF;
                return None;
            }
            // A heartbeat only renews the lease. Never double-play a pulse.
            s.ttl = 300.;
            if s.stage == stage {
                return None;
            }
            let rise = changed && stage > s.stage;
            s.stage = stage;
            s.next = if rise { state.first[stage - 1] } else { state.period[stage - 1] };
            Some(rise)
        });
        if let Some(rise) = cue {
            unsafe { play_state(e, actor, stage, rise) }
        }
    }
}

pub(in crate::skills) unsafe fn receive(slot: usize, packet: u32) {
    unsafe {
        let (tag, _) = super::split_tag(*((packet + 10) as *const u16));
        if !matches!(tag, TAG | LEGACY) {
            return;
        }
        let Some(roster) = Roster::current() else {
            return;
        };
        let Some(owner) = visible_peer(&roster, slot) else {
            return;
        };
        let header = *((packet + 12) as *const u16);
        if owner.area != (header >> 8) as u8 {
            return;
        }
        let seq = (header >> 2) & 63;
        let kind = header & 3;
        let actor = owner.actor;
        let data = (((packet + 16) as *const u64).read_unaligned() >> 11) as u32 & MASK;
        if !PEERS.with(|all| {
            let p = &mut all[slot];
            p.bind(Some(owner));
            p.sequence.accept(seq)
        }) {
            return;
        }
        match (tag, kind) {
            (TAG, 0) => update_group(slot, actor, data),
            (TAG, 1 | 2) => {
                let effect = (data >> 12) as u16;
                let variant = (data & 4095) as u16;
                if let Some(route) = pulse_route(effect, kind == 1, variant)
                    && crate::menu::show_peer(effect)
                {
                    (route.play)(actor, variant);
                }
            }
            (LEGACY, 0) => {
                // v1.12 sent each lion emission separately, with no timer.
                if matches!(data,1..=3|5..=7)
                    && let Some(e) = ENTRIES.iter().find(|e| e.effect == 529)
                {
                    play_state(e, actor, (data & 3) as usize, data & 4 != 0);
                }
            }
            _ => {
                let code = if tag == LEGACY {
                    kind as u8
                } else {
                    4 + (data >> 16) as u8
                };
                if let Some((e, p)) = point_route(code)
                    && crate::menu::show_peer(e.effect)
                {
                    let point = Frame { tag, kind, data }.position(movement::position(actor));
                    if point.iter().all(|x| x.is_finite()) {
                        (p.play)(actor, &point);
                    }
                }
            }
        }
    }
}

unsafe fn playback(slot: usize, owner: Option<Identity>, dt: f32) {
    PEERS.with(|all| {
        let peer = &mut all[slot];
        peer.bind(owner);
        peer.sequence.advance(dt);
    });
    let Some(owner) = owner else { return };
    for (i, e) in ENTRIES.iter().enumerate() {
        let Some(state) = &e.state else { continue };
        let stage = PEERS.with(|peers| {
            let s = &mut peers[slot].active[i];
            if s.stage == 0 {
                return 0;
            }
            s.ttl -= dt;
            if s.ttl <= 0. {
                *s = OFF;
                return 0;
            }
            s.next -= dt;
            if s.next > 0. {
                return 0;
            }
            s.next = state.period[s.stage - 1];
            s.stage
        });
        if stage != 0 {
            unsafe { play_state(e, owner.actor, stage, false) }
        }
    }
}

pub(in crate::skills) unsafe fn tick() {
    unsafe {
        let roster = Roster::current();
        let dt = scene_frames();
        for i in 0..4 {
            if PEERS.with(|all| all[i].owner.is_some()) {
                playback(i, roster.as_ref().and_then(|r| visible_peer(r, i)), dt);
            }
        }
        let owner = roster.as_ref().and_then(|r| sender(r));
        SENDER.with(|s| s.bind(owner));
        let Some(owner) = owner else { return };
        if dt <= 0. {
            return;
        }
        let mut now = [0u16; GROUPS];
        for e in ENTRIES {
            if crate::jewel_only() && e.effect != 518 { continue; }
            if let Some(state) = &e.state {
                let stage = (state.read)(owner.actor);
                if stage <= 3 {
                    now[e.slot as usize / 8] |= (stage as u16) << (2 * (e.slot % 8));
                }
            }
        }
        SENDER.with(|s| s.tx.advance(dt));
        for _ in 0..2 {
            let Some(frame) = SENDER.with(|s| s.tx.next(&now)) else {
                break;
            };
            IN_FLIGHT.with(|f| *f = Some((owner, frame)));
            publish(owner.actor);
            IN_FLIGHT.with(|f| *f = None);
        }
    }
}
