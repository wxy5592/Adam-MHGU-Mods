//! Six Azure sigils share cost, peer lifecycle and looping particle banks.
//! Change only the expanded frame, never the retained HTS or equipment record.
use super::{
    combat::{get, put},
    enabled, flavor,
};
use core::sync::atomic::{AtomicBool, Ordering::Relaxed};
use mhgu_sdk::{
    sync::Shared,
    weapon::style::{
        hunter, movement,
        particle::{self, Anchor, Bank},
        remote::Roster,
    },
};

mod dual;
mod great;
mod hammer;
mod lance;
mod long;

unsafe extern "C" {
    fn next_azure(hit: u32) -> u32;
}

const TAG: u32 = 0x0574_0000;
static ACTIVE: AtomicBool = AtomicBool::new(false);
static OBSERVING: AtomicBool = AtomicBool::new(false);
static AURA: Bank = Bank::new(
    cr"effect\frontier_azure\particles",
    include_bytes!("../target/azure/routes.bin"),
);

#[derive(Clone, Copy)]
struct Peer {
    actor: u32,
    equip: u32,
    area: u8,
    level: u32,
    first: u32,
    ttl: f32,
}

static PEERS: Shared<[Option<Peer>; 4]> = Shared::new([None; 4]);

pub(super) fn available() -> bool {
    ACTIVE.load(Relaxed)
}

pub(super) fn ready() {
    ACTIVE.store(true, Relaxed);
    static HAMMER: flavor::hammer::Azure = flavor::hammer::Azure(hammer_reach);
    if !unsafe { HAMMER.publish() } {
        forge::log::prelude::warn!("07: duplicate HammerAzureV1");
    }
}

extern "C" fn hammer_reach(actor: u32) -> u32 {
    unsafe {
        if actor != 0 && hunter::equipped_weapon(actor) == Some(2) {
            azure_level(actor)
        } else {
            0
        }
    }
}

// The setting index also selects the corresponding pair of PEL routes.
fn first(kind: u8) -> Option<u32> {
    Some(match kind {
        1 => flavor::AZURE_SWORD,
        3 => flavor::AZURE_LANCE,
        0 => flavor::AZURE_GREAT,
        7 => flavor::AZURE_LONG,
        11 => flavor::AZURE_DUAL,
        2 => flavor::AZURE_HAMMER,
        _ => return None,
    })
}

unsafe fn peer_first(actor: u32) -> Option<u32> {
    unsafe {
        if !hunter::is_quest(actor) {
            return None;
        }
        first(hunter::equipped_weapon(actor)?)
    }
}

#[inline(never)]
#[unsafe(no_mangle)]
unsafe extern "C" fn azure_level(actor: u32) -> u32 {
    unsafe {
        if !ACTIVE.load(Relaxed) {
            return 0;
        }
        let Some(roster) = Roster::current() else {
            return 0;
        };
        if roster.local() == actor {
            let Some(bit) = super::sigils::kind(actor).and_then(first) else {
                return 0;
            };
            return (0..3).find(|i| enabled(bit + i)).map_or(0, |i| i + 1);
        }
        let Some(slot) = roster.peer_index(actor) else {
            return 0;
        };
        PEERS
            .with(|peers| peers[slot])
            .filter(|s| {
                s.actor == actor
                    && s.equip == get::<u32>(actor, 5060)
                    && s.area == hunter::area(actor)
                    && hunter::visible_to(actor, roster.local())
                    && peer_first(actor) == Some(s.first)
            })
            .map_or(0, |s| s.level)
    }
}

// GU 200438 owns the outgoing mPlAttr until the SDK ORs in its stamp.
// Long sword and dual blades use bit 24 for action state, leaving 25..26
// free. Other Azure weapons have no position codec. Keep the v2.2 SnS tag.
fn shared(bit: u32) -> bool {
    matches!(bit, flavor::AZURE_LONG | flavor::AZURE_DUAL)
}
fn marker(bit: u32) -> u32 {
    TAG + (((bit - flavor::AZURE_SWORD) / 3) << 16)
}
#[unsafe(no_mangle)]
unsafe extern "C" fn pair_azure_send(actor: u32, packet: u32) {
    unsafe {
        let flags = get::<u32>(packet, 44);
        if flags & !0xf0 != 0 || hunter::local() != Some(actor) {
            return;
        }
        let level = azure_level(actor);
        let vacuum = super::sns_wave::send(actor);
        if level != 0 || vacuum {
            let Some(bit) = hunter::equipped_weapon(actor).and_then(first) else {
                return;
            };
            let payload = if shared(bit) {
                level << 25
            } else {
                marker(bit) | (level << 8) | (u32::from(vacuum) << 10)
            };
            put(packet, 44, flags | payload);
        }
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn pair_azure_receive(packet: u32, actor: u32) {
    unsafe {
        if packet == 0 || get::<u32>(packet, 0) != forge::mem::text_addr() + 0x17423e4 {
            return;
        }
        let Some(roster) = Roster::current() else {
            return;
        };
        let Some(slot) = roster.peer_index(actor) else {
            return;
        };
        let flags = get::<u32>(packet, 44);
        if flags & 0x80000000 != 0 {
            return;
        } // SDK event, never an ordinary snapshot
        let wave = flags & !0x3f0 == TAG | (1 << 10)
            && peer_first(actor) == Some(flavor::AZURE_SWORD)
            && hunter::visible_to(actor, roster.local());
        super::sns_wave::receive(actor, wave);
        let now = peer_first(actor).and_then(|first| {
            if !hunter::visible_to(actor, roster.local()) {
                return None;
            }
            let level = if shared(first) {
                // Accept a standalone two-bit field or a stamped SDK snapshot.
                if flags & 0x48000000 == 0 && flags & !0x060000f0 != 0 {
                    return None;
                }
                (flags >> 25) & 3
            } else {
                if !wave && flags & !0x3f0 != marker(first) {
                    return None;
                }
                (flags >> 8) & 3
            };
            (level != 0).then(|| Peer {
                actor,
                equip: get(actor, 5060),
                area: hunter::area(actor),
                level,
                first,
                ttl: 240.,
            })
        });
        PEERS.with(|peers| peers[slot] = now);
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn pair_azure(hit: u32) -> u32 {
    unsafe {
        if let Some(count) = super::sigil_cut_arc::expand(hit) {
            return count;
        }
        if let Some(count) = super::sigil_shells::expand(hit) {
            return count;
        }
        if let Some(count) = super::sigil_drill::expand(hit) {
            return count;
        }
        let expanded = super::sns_wave::expand(hit);
        if expanded != 0 {
            return expanded;
        }
        let count = next_azure(hit);
        super::sigil_sonic::expand(hit, count);
        if count == 0 || count > 64 || get::<u8>(hit, 16) != 0 {
            return count;
        }
        let actor = get::<u32>(hit, 12);
        if !matches!(hit.wrapping_sub(actor), 12320 | 12504) {
            return count;
        }
        let level = azure_level(actor);
        if level == 0 {
            return count;
        }
        let manager = get::<u32>(forge::mem::text_addr(), 0x1857830);
        let i = get::<u32>(hit, 28);
        if manager == 0 || i > 64 - count || get::<u32>(manager, 10288) != i + count {
            return count;
        }
        // GU 1706A8 stores one capsule at +2030 with radius, start and end.
        // HTS group zero (8/8) in w01 and blade_6 both encode [30,80], r49.
        // Shield rows use joint 12. Art volumes and world waves are distinct.
        let slot = manager + 0x2030 + 32 * i;
        let Some(kind) = hunter::equipped_weapon(actor) else {
            return count;
        };
        if kind != 1 {
            return match kind {
                3 => lance::apply(actor, hit, slot, count, level),
                0 => great::apply(actor, hit, slot, count, level),
                7 => long::apply(actor, hit, slot, count, level),
                11 => dual::apply(actor, hit, slot, count, level),
                2 => hammer::apply(actor, hit, slot, count, level),
                _ => count,
            };
        }
        if count != 1
            || get::<u32>(hit, 136) != 0
            || get::<u8>(slot, 0) != 2
            || get::<f32>(slot, 4) != 49.
        {
            return count;
        }
        let start = get::<[f32; 3]>(slot, 8);
        let end = get::<[f32; 3]>(slot, 20);
        let delta: [f32; 3] = core::array::from_fn(|j| end[j] - start[j]);
        if !delta.iter().all(|v| v.is_finite()) {
            return count;
        }
        // Extend along the *transformed* joint, including the inner blind spot
        // of the longest shape. The third copy saturates at the second.
        let at = |z: f32| -> [f32; 3] {
            core::array::from_fn(|j| start[j] + delta[j] * ((z - 30.) / 50.))
        };
        if level == 1 {
            put(slot, 20, at(140.));
        } else {
            put(slot, 4, 60f32);
            put(slot, 8, at(170.));
            put(slot, 20, at(240.));
        }
        count
    }
}

// One active adjustment per equipment snapshot, including a nested GU contact.
static ADJUSTED: Shared<[u32; 4]> = Shared::new([0; 4]);

// A nested paired projection temporarily reinstates the unmodified weapon.
// Its own contact may or may not qualify for the cost.
pub(super) fn suspend_cost(eq: u32) -> Option<usize> {
    ADJUSTED.with(|slots| {
        let index = slots.iter().position(|&p| p == eq)?;
        slots[index] = 0;
        Some(index)
    })
}

pub(super) fn resume_cost(eq: u32, index: usize) {
    ADJUSTED.with(|slots| slots[index] = eq);
}

// Paired simultaneous contacts reconstruct both numerators separately.
pub(super) fn paired_raw(eq: u32, raw: i32) -> f32 {
    if raw > 0 && ADJUSTED.with(|slots| slots.contains(&eq)) {
        (raw - 25).max(1) as f32
    } else {
        raw as f32
    }
}

// 818300E4 -> 816D81D4 deducts 25 once. GU 169548 reads the attack
// snapshot on the contact owner, including shield and vacuum contacts.
pub(super) unsafe fn with_cost(actor: u32, hit: u32, run: impl FnOnce() -> u32) -> u32 {
    unsafe {
        if get::<u32>(hit, 48) & 0x100020 != 0x20 || azure_level(actor) == 0 {
            return run();
        }
        let eq = get::<u32>(actor, 5060);
        let before = get::<i16>(eq, 800);
        if before <= 0 {
            return run();
        }
        let Some(slot) = ADJUSTED.with(|slots| {
            if slots.contains(&eq) {
                return None;
            }
            let slot = slots.iter().position(|p| *p == 0)?;
            slots[slot] = eq;
            Some(slot)
        }) else {
            return run();
        };
        let adjusted = (before - 25).max(1);
        put(eq, 800, adjusted);
        let result = run();
        ADJUSTED.with(|slots| slots[slot] = 0);
        if get::<u32>(actor, 5060) == eq && get::<i16>(eq, 800) == adjusted {
            put(eq, 800, before);
        }
        result
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
struct Light {
    actor: u32,
    equip: u32,
    model: u32,
    area: u8,
    route: usize,
    parent: u32,
}
// Local plus a stable offset for each roster slot, including holes.
const HUNTERS: usize = 1 + mhgu_sdk::weapon::style::remote::PLAYER_COUNT;
const LIGHT_COUNT: usize = 2 * HUNTERS;
static LIGHTS: Shared<[Option<Light>; LIGHT_COUNT]> = Shared::new([None; LIGHT_COUNT]);
const LAYERS: usize = 5;
static UNITS: Shared<[[u32; LAYERS]; LIGHT_COUNT]> = Shared::new([[0; LAYERS]; LIGHT_COUNT]);

extern "C" fn released(unit: u32) {
    UNITS.with(|slots| {
        for id in slots.iter_mut().flatten() {
            if *id == unit {
                *id = 0
            }
        }
    });
}

fn stop(index: usize) {
    LIGHTS.with(|slots| slots[index] = None);
    let units = UNITS.with(|slots| core::mem::take(&mut slots[index]));
    for unit in units {
        if unit != 0 {
            unsafe {
                particle::stop_unit(unit);
            }
        }
    }
}

pub(super) fn leave(actor: u32) {
    long::leave(actor);
    PEERS.with(|peers| {
        for p in peers {
            p.take_if(|s| s.actor == actor);
        }
    });
    for i in 0..LIGHT_COUNT {
        if LIGHTS.with(|slots| slots[i].is_some_and(|s| s.actor == actor)) {
            stop(i)
        }
    }
}

pub(super) unsafe fn update(actor: u32) {
    unsafe {
        let Some(roster) = Roster::current() else {
            leave(actor);
            return;
        };
        let dt = movement::scene_frames(actor).max(0.);
        let index = if roster.local() == actor {
            // A disconnected hunter may never receive another travel callback.
            for i in 0..HUNTERS - 1 {
                let live = roster.peer(i);
                PEERS.with(|peers| {
                    peers[i].take_if(|p| Some(p.actor) != live);
                });
                for index in [i + 1, i + 1 + HUNTERS] {
                    if LIGHTS.with(|slots| slots[index].is_some_and(|s| Some(s.actor) != live)) {
                        stop(index)
                    }
                }
            }
            0
        } else {
            let Some(slot) = roster.peer_index(actor) else {
                leave(actor);
                return;
            };
            PEERS.with(|peers| {
                if let Some(p) = &mut peers[slot] {
                    p.ttl -= dt;
                    if p.ttl <= 0.
                        || p.actor != actor
                        || p.area != hunter::area(actor)
                        || p.equip != get::<u32>(actor, 5060)
                        || peer_first(actor) != Some(p.first)
                    {
                        peers[slot] = None;
                    }
                }
            });
            slot + 1
        };
        let level = azure_level(actor);
        if level == 0 {
            long::leave(actor);
        }
        let equip = get::<u32>(actor, 5060);
        let bit = hunter::equipped_weapon(actor).and_then(first);
        let route = bit.map_or(0, |b| {
            1 + 2 * ((b - flavor::AZURE_SWORD) / 3) as usize + level.min(2) as usize
        });
        let main = get::<u32>(actor, 9120);
        hand(index, actor, equip, main, route, level);
        let other = if bit == Some(flavor::AZURE_DUAL) {
            get::<u32>(actor, 9124)
        } else {
            0
        };
        if other != 0 && other != main {
            hand(index + HUNTERS, actor, equip, other, route, level);
        } else if LIGHTS.with(|slots| slots[index + HUNTERS].is_some()) {
            stop(index + HUNTERS)
        }
    }
}

unsafe fn hand(index: usize, actor: u32, equip: u32, model: u32, route: usize, level: u32) {
    unsafe {
        let visible = level != 0
            && model != 0
            && get::<u8>(actor, 10057) & 1 != 0
            && hunter::is_alive(actor)
            && hunter::in_displayed_area(actor);
        let current = if visible {
            particle::parent(model).map(|parent| Light {
                actor,
                equip,
                model,
                area: hunter::area(actor),
                route,
                parent,
            })
        } else {
            None
        };
        let old = LIGHTS.with(|slots| slots[index]);
        if old.is_some() && old != current {
            stop(index);
        }
        let Some(light) = current else {
            return;
        };
        if !OBSERVING.load(Relaxed) {
            if !particle::observe_release(released) {
                return;
            }
            OBSERVING.store(true, Relaxed);
        }
        // GU loops each EFL on its particle clock. Travel callbacks only
        // bind missing layers, including units reclaimed by the engine.
        let pending = UNITS.with(|slots| {
            slots[index]
                .iter()
                .enumerate()
                .fold(0, |mask, (i, &unit)| mask | (u32::from(unit == 0) << i))
        });
        if pending == 0 {
            return;
        }
        LIGHTS.with(|slots| slots[index] = current);
        let anchor = Anchor::JointPose {
            parent: light.parent,
            joint: 0,
            offset: None,
        };
        AURA.emit_layers(route, anchor, pending, |layer, unit| {
            UNITS.with(|slots| slots[index][layer] = unit);
        });
    }
}
