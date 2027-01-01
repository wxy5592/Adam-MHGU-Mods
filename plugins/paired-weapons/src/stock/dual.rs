//! Extreme Dual Blades, stock build 7fb44c02d8244012445f81d120a09e5a34ef259c.
//! Only normal-demon upkeep, release timing and the two event bonuses change.
//! The original phase and flame flags remain available to GU and Hiden.
use super::{Frame, Site};
use core::sync::atomic::{AtomicBool, AtomicU32, Ordering::Relaxed};
use mhfz_sdk::flavor;
use mhgu_sdk::weapon::style::{movement, remote};

pub(super) static SITES: &[Site] = &[
    Site::new(0x15404, [0xe92d4c10, 0xe28db008], drain),
    Site::new(0x378c, [0xe6ef0078, 0xe3500001], release),
    Site::new(0x1c70, [0xed9a1a06, 0xee300a01], health),
    Site::new(0x3590, [0xe2800001, 0xe6ef1070], polish),
    Site::new(0x3b80, [0xe28d002c, 0xe1a0100a], sweep),
    Site::new(0x78f8, [0xe92d4800, 0xe1a0b00d], observe),
];

static BASE: AtomicU32 = AtomicU32::new(0);
static DOUBLE_PERIOD: AtomicBool = AtomicBool::new(false);
static BONUS: AtomicBool = AtomicBool::new(false);

unsafe fn read<T: Copy>(base: u32, offset: u32) -> T {
    unsafe { *((base + offset) as *const T) }
}

unsafe fn drain(f: &mut Frame) {
    // This call site excludes sprint and all startup motions.
    if f.lr != f.base + 0x1b7c || !flavor::enabled(flavor::BLADE_DAY) {
        return;
    }
    f.pc = f.lr;
    let actor = f.r[0];
    unsafe {
        let elapsed = read::<f32>(f.r[10], 0);
        let text = forge::mem::text_addr();
        let mark: unsafe extern "C" fn(u32, u32) = core::mem::transmute(text + 0x2a25a8);
        let skill: unsafe extern "C" fn(u32, u32) -> u32 = core::mem::transmute(text + 0x2864c4);
        mark(actor, 1);
        let before = read::<f32>(actor, 5088);
        movement::stamina(actor, -0.5, true);
        let after = read::<f32>(actor, 5088);
        if after <= 0. || after >= before {
            return;
        }
        // 2A5CE4 grants Runner dynamically for Zetsurin. Observe the actual
        // debit, with GU's movement penalties, before applying the remainder.
        let mut half = elapsed
            * match read::<u32>(actor, 0x2850) & 0xc0 {
                0 => 0.25,
                0x40 => 0.5,
                _ => 0.75,
            };
        if read::<u32>(actor, 0x2840) & 0x0200_0000 != 0 {
            if [179, 275, 293].iter().any(|&id| skill(actor, id) != 0) {
                half *= 0.25;
            } else if skill(actor, 180) != 0 {
                half *= 0.5;
            }
        }
        if (before - after - half).abs() <= before * f32::EPSILON {
            movement::stamina(actor, -682. / 4096., true);
        }
    }
}

// Only the local event 13 branch resets the release clock. Peer flags are
// published by a separate branch, with no local upkeep.
unsafe fn release(f: &mut Frame) {
    if f.r[8] as u8 >= 2 {
        DOUBLE_PERIOD.store(flavor::enabled(flavor::BLADE_DAY), Relaxed);
    }
}

unsafe fn health(f: &mut Frame) {
    // The stock clock is in 48-frame units. When the setting changes, only
    // time beyond the next refill uses the new rate. Preserve multi-tick HP
    // and red-HP settlement, including the stock lower bound.
    let clock = unsafe { read::<f32>(f.r[10], 0x18) };
    let delta = f32::from_bits(f.s[0]);
    let long = DOUBLE_PERIOD.load(Relaxed);
    let adjusted = if long { delta * 0.5 } else { delta };
    if clock + adjusted >= 48. {
        let next = flavor::enabled(flavor::BLADE_DAY);
        DOUBLE_PERIOD.store(next, Relaxed);
        if next != long {
            let left = 48. - clock;
            let excess = delta - if long { 2. * left } else { left };
            f.s[0] = (left + if next { excess * 0.5 } else { excess }).to_bits();
            return;
        }
    }
    f.s[0] = adjusted.to_bits();
}

const BATTLE: u32 = 0x280a0;
const PEERS: u32 = 0x286b4;
const STRIDE: u32 = 0x4b8;
const LEVEL: u32 = 0x2c348;
const OWNER: u32 = 0x46c;
const SLOT: u32 = 0x47c;
const REMAINING: u32 = 0x480;
const STACKS: u32 = 0x488;

#[derive(Default)]
struct Peer {
    equipment: u32,
    weapon: u8,
    // Keep the raw count so a late position snapshot can remove a bonus
    // even at saturation. Never restart the original action timer.
    events: u8,
    bonus: bool,
}
static SETTINGS: remote::PeerStates<Peer> = remote::PeerStates::new();

// Follow the controller's own observe callback even when no action is sent.
// The next occupant can reuse both the hunter and equipment addresses.
unsafe fn observe(_: &mut Frame) {
    unsafe { SETTINGS.visit_live(11, |_, _, _| {}) };
}

unsafe fn with_peer(actor: u32, index: usize, visit: impl FnOnce(&mut Peer)) {
    let equipment = unsafe { read(actor, 5060) };
    SETTINGS.update(index, actor, |entry, _| {
        if entry.as_ref().is_none_or(|p| p.equipment != equipment) {
            *entry = Some(Peer {
                equipment,
                ..Peer::default()
            });
        }
        if let Some(peer) = entry {
            visit(peer);
        }
    });
}

unsafe fn polish(f: &mut Frame) {
    let slot = unsafe { read::<u32>(f.r[5], SLOT) };
    if slot == 0 {
        if f.r[0] == 0 {
            let bonus = flavor::enabled(flavor::BLADE_POLISH);
            BONUS.store(bonus, Relaxed);
            f.r[0] = u32::from(bonus);
        }
    } else {
        unsafe {
            with_peer(f.r[10], (slot - 1) as usize, |p| {
                if f.r[0] == 0 {
                    p.events = 0;
                    p.bonus = p.weapon & 1 != 0;
                    f.r[0] = u32::from(p.bonus);
                }
                p.events = (p.events + 1).min(4);
            });
        }
    }
}

unsafe fn sweep(f: &mut Frame) {
    let id = unsafe { read::<u16>(f.sp(), 0x26) };
    if !matches!(id, 43 | 55 | 56) {
        return;
    }
    let actor = f.r[10];
    let slot = unsafe { read::<u32>(f.r[5], SLOT) };
    let mut enabled = false;
    if slot == 0 {
        enabled = flavor::enabled(flavor::BLADE_SWEEP);
    } else {
        unsafe {
            with_peer(actor, (slot - 1) as usize, |p| enabled = p.weapon & 2 != 0);
        }
    }
    if enabled {
        // Replay the stock submission once, including its source hitstop.
        let attack = f.sp() + 0x2c;
        let power = (attack + 2) as *mut u16;
        unsafe {
            power.write(power.read() * 3 / 2);
            let submit: unsafe extern "C" fn(u32, u32, u32) -> u32 =
                core::mem::transmute(f.base + 0x12f70);
            if submit(attack, actor, f.r[2]) != 0 && id != 56 {
                flavor::sigil_flash(actor);
            }
        }
        f.pc = f.base + 0x3300;
    }
}

unsafe extern "C" fn encode(actor: u32) -> remote::PositionSample {
    let battle = BASE.load(Relaxed) + BATTLE;
    let chain = unsafe {
        read::<u32>(battle, 0) != 2
            && read::<u32>(battle, OWNER) == actor
            && read::<u8>(battle, STACKS) != 0
    };
    remote::PositionSample {
        action: if chain {
            u8::from(BONUS.load(Relaxed))
        } else {
            u8::MAX
        },
        weapon: u8::from(flavor::enabled(flavor::BLADE_POLISH))
            | (u8::from(flavor::enabled(flavor::BLADE_SWEEP)) << 1),
    }
}

unsafe extern "C" fn decode(actor: u32, sample: remote::PositionSample) {
    let Some(idx) = unsafe { remote::Roster::current() }.and_then(|r| r.peer_index(actor)) else {
        return;
    };
    let base = BASE.load(Relaxed);
    let battle = base + PEERS + idx as u32 * STRIDE;
    unsafe {
        with_peer(actor, idx, |p| {
            if sample.weapon <= 3 {
                p.weapon = sample.weapon;
            }
            // Other two action bits belong to Azure. 255 means no snapshot.
            let bonus = sample.action & 1 != 0;
            if sample.action > 7
                || bonus == p.bonus
                || p.events == 0
                || read::<u8>(battle, 0x4b4) != 0
                || read::<u32>(battle, 0x4b0) != actor
                || read::<u32>(battle, 0) == 2
                || read::<u8>(battle, STACKS) == 0
            {
                return;
            }
            p.bonus = bonus;
            let stacks = (p.events + u8::from(bonus)).min(4);
            *((battle + STACKS) as *mut u8) = stacks;
            if read::<f32>(battle, REMAINING) > 0. {
                let level = (base + LEVEL + 4 * (idx as u32 + 1)) as *const AtomicU32;
                (*level).store(u32::from(stacks), Relaxed);
            }
        });
    }
}

pub(super) unsafe fn ready(base: u32) {
    BASE.store(base, Relaxed);
    static POSITION: remote::PositionState = remote::PositionState { encode, decode };
    remote::bind_position_state(11, &POSITION);
}
