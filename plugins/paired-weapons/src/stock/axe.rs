//! Frontier Switch Axe F, stock build 43dd24799923a3c64363e114406717f74328c2d5.
//! Keep stock action dispatch, gauge clamping, HUD and three-bit phial packets.
use super::{Frame, Site};
use core::sync::atomic::{AtomicU32, Ordering::Relaxed};
use mhfz_sdk::{combat::PRECISE_GUARD_IMPACT, flavor};
use mhgu_sdk::weapon::style::{
    action, guard, movement,
    particle::{self, Anchor, Bank},
    remote,
};

pub(super) static SITES: &[Site] = &[
    Site::new(0x12e8, [0xe1d51cf2, 0xe6610f10], guard_gain),
    Site::new(0x1304, [0xe3001000, 0xe1a00008], swing),
    Site::new(0x1528, [0xe6ff0077, 0xe2600000], debit),
    Site::new(0x1560, [0xe1d50cf2, 0xe6600f77], debit),
    Site::new(0x15488, [0xe3033344, 0xe6620f70], riot),
    Site::new(0x2934, [0xe6610f10, 0xe6ff0070], light),
    Site::new(0x5188, [0xe34420c0, 0xe1a00004], slash),
    Site::new(0x17b8, [0xe59d2018, 0xe20200fe], burst),
    Site::new(0xa730, [0xe92d4800, 0xe1a0b00d], send),
    Site::new(0xa768, [0xe92d4ff0, 0xe28db01c], receive),
];

static BASE: AtomicU32 = AtomicU32::new(0);
const OWNER: u32 = 0x5709c;
const PHIAL: u32 = 0x570b8;

unsafe fn local_event(f: &Frame) -> bool {
    unsafe { *((f.r[5] + 0xca) as *const u8) == 0 }
}

// Event 16/4 on 90 or 92. Double after Focus rounding, before the 300 cap.
unsafe fn guard_gain(f: &mut Frame) {
    if unsafe { local_event(f) } && flavor::enabled(flavor::AXE_DAY) {
        f.r[0] *= 2;
    }
}

// Event 13 alone. Skip the MOVT which supplies the original -100.
unsafe fn swing(f: &mut Frame) {
    if unsafe { local_event(f) } && flavor::hiden::active(8) {
        f.r[0] = f.r[8];
        f.r[1] = (-50f32).to_bits();
        f.pc = f.base + 0x1310;
    }
}

// 81211680 / 81211704 truncate after the actual debit, including Riot.
fn discount(amount: u32) -> u32 {
    (amount as f32 * 0.8) as u32
}

unsafe fn debit(f: &mut Frame) {
    if unsafe { local_event(f) } && flavor::hiden::active(8) {
        f.r[7] = discount(f.r[7]);
    }
}

unsafe fn riot(f: &mut Frame) {
    if flavor::hiden::active(8) {
        f.r[0] = discount(f.r[0]);
    }
}

unsafe fn light(f: &mut Frame) {
    // R4 is the count of local axe contacts. Rounded gains are 6, 7 or
    // 4 each. Slow Charge rounds the separate +1 transaction to zero.
    if f.r[0] != f.r[4].saturating_mul(4) && flavor::hiden::active(8) {
        f.r[0] = f.r[0].saturating_add(f.r[4]).min(65535);
    }
}

unsafe fn slash(f: &mut Frame) {
    // Two transactions so GU applies the equipped skill to each separately.
    // R3 already holds GU's 11A7968. Keep the controller's VFP call adapter.
    if flavor::hiden::active(8) {
        unsafe {
            let add: unsafe extern "C" fn(u32, u32, u32, u32) =
                core::mem::transmute(f.base + 0x5a68);
            add(f.r[4], 0, 6f32.to_bits(), f.r[3]);
        }
        f.r[2] = 2f32.to_bits();
        f.r[0] = f.r[4];
        f.pc = f.base + 0x5190;
    }
}

static PEERS: remote::PeerStates<(u32, u8)> = remote::PeerStates::new();

unsafe fn release(actor: u32) -> Option<u8> {
    let (group, slot) = unsafe { action::current(actor) };
    action::custom_id(group, slot).filter(|id| matches!(id, 60 | 63 | 75 | 85 | 86 | 177))
}

unsafe fn send(f: &mut Frame) {
    let actor = f.r[0];
    if actor != 0
        && unsafe { *((f.base + OWNER) as *const u32) == actor && release(actor).is_some() }
        && flavor::enabled(flavor::AXE_STUN)
    {
        f.r[0] = u32::from(unsafe { *((f.base + PHIAL) as *const u8) }) | 3;
        f.pc = f.lr;
    }
}

unsafe fn receive(f: &mut Frame) {
    let actor = f.r[0];
    let bits = f.r[1] as u8;
    let Some(idx) = unsafe { remote::Roster::current() }.and_then(|r| r.peer_index(actor)) else {
        return;
    };
    super::watch_peers();
    let state = unsafe { release(actor) }.filter(|_| bits != 255 && bits & 3 == 3);
    PEERS.update(idx, actor, |entry, _| {
        *entry = state.map(|id| (unsafe { *((actor + 5060) as *const u32) }, id));
    });
    // Only the special tier uses 3. Give stock playback the corresponding
    // real discharge tier and the original lit bit, including low releases.
    if let Some(id) = state {
        f.r[1] = u32::from(bits & 4)
            | match id {
                85 => 1,
                86 | 177 => 2,
                _ => 0,
            };
    }
}

// After a successful contact submission, preserve the equipped phial's KO.
unsafe fn burst(f: &mut Frame) {
    if f.r[9] != 5 {
        return;
    }
    let Some(&bonus) = [30i8, 20, 70, 20, 10].get(f.r[7].wrapping_sub(1) as usize) else {
        return;
    };
    let actor = f.r[8];
    let mut enabled = false;
    if unsafe { *((f.base + OWNER) as *const u32) == actor } {
        enabled = flavor::enabled(flavor::AXE_STUN);
    } else if let Some(idx) = unsafe { remote::Roster::current() }.and_then(|r| r.peer_index(actor))
    {
        let key = unsafe {
            (
                *((actor + 5060) as *const u32),
                *((f.sp() + 0x18) as *const u8),
            )
        };
        PEERS.update(idx, actor, |saved, _| enabled = *saved == Some(key));
    }
    if enabled {
        let ko = (actor + action::melee::BLADE_CONTACT_OFFSETS[1] + 86) as *mut i8;
        unsafe { ko.write(ko.read().max(0).saturating_add(bonus)) };
    }
}

unsafe extern "C" fn policy(actor: u32) -> *const guard::InPlaceGuard {
    static RULE: guard::InPlaceGuard = guard::InPlaceGuard {
        half_angle: 18204,
        settle: recover,
    };
    static BOOST: guard::InPlaceGuard = guard::InPlaceGuard {
        half_angle: 18204,
        settle: absorb,
    };
    static BOTH: guard::InPlaceGuard = guard::InPlaceGuard {
        half_angle: 20025,
        settle: recover,
    };
    let (group, slot) = unsafe { action::current(actor) };
    if !matches!(action::custom_id(group, slot), Some(89 | 91))
        || unsafe { *((actor + 9488) as *const u32) } & 16 == 0
    {
        return core::ptr::null();
    }
    match (
        flavor::enabled(flavor::AXE_GUARD),
        flavor::guard_boost(actor),
    ) {
        (true, true) => &BOTH,
        (true, false) => &RULE,
        (false, true) => &BOOST,
        _ => core::ptr::null(),
    }
}

unsafe extern "C" fn absorb(actor: u32, _: u16, _: u32, _: i32) -> i32 {
    unsafe {
        movement::grant_evade_invulnerability(actor, PRECISE_GUARD_IMPACT);
        movement::grant_body_push_ignore(actor, PRECISE_GUARD_IMPACT);
        let record_guard: unsafe extern "C" fn(u32) =
            core::mem::transmute(BASE.load(Relaxed) + 0x504c);
        record_guard(actor);
    }
    0
}

unsafe extern "C" fn recover(actor: u32, _: u16, _: u32, _: i32) -> i32 {
    unsafe {
        absorb(actor, 0, 0, 0);
        if guard::is_monster_contact(actor) && *((actor + 5078) as *const i16) > 0 {
            let heal: unsafe extern "C" fn(u32, u32) =
                core::mem::transmute(forge::mem::text_addr() + 0x2f4930);
            heal(actor, 15);
        }
    }
    0
}

// 4014/14,15 are the two additional routes of Adam's sa.arc. The stock
// controller continues owning its original selectors and motion timelines.
static BANK: Bank = Bank::new_async(
    cr"effect\frontier_sa\particles",
    &[0xfa, 0x0e, 11, 0, 0x05, 0x0f, 12, 0],
);
unsafe extern "C" fn hiden(actor: u32, selector: u32) {
    let (route, joint) = match selector {
        0 => return unsafe { BANK.preload() },
        14 => (0, 2),
        15 => (1, 12),
        _ => return,
    };
    if actor != 0
        && let Some(parent) = unsafe { particle::parent(actor) }
    {
        unsafe {
            BANK.emit(
                route,
                Anchor::JointPose {
                    parent,
                    joint,
                    offset: Some([0.; 3]),
                },
            );
        }
    }
}

pub(super) unsafe fn ready(base: u32) {
    BASE.store(base, Relaxed);
    static PLAY: unsafe extern "C" fn(u32, u32) = hiden;
    unsafe {
        guard::bind_in_place(13, policy);
        mhgu_sdk::service::publish(c"adam::AxeHidenFxV1", u32::from_le_bytes(*b"AXF1"), &PLAY);
    }
}

pub(super) unsafe fn retire() {
    if BASE.load(Relaxed) != 0 {
        unsafe {
            PEERS.visit_live(8, |_, _, _| {});
        }
    }
}
