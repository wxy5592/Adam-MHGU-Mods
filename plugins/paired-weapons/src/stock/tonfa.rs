//! tonfa.nro 15f9947102e1. The stock Shared guards own all changes to gauge
//! fields and monster slots. The stance override retains stock guard feedback.
use super::{Frame, Site};
use core::sync::atomic::{AtomicBool, AtomicU8, AtomicU32, Ordering::*};
use mhfz_sdk::flavor;
use mhgu_sdk::weapon::style::{
    action, guard,
    hud::{Meter, MeterSprite},
    physical,
    remote::Roster,
};

pub(super) static SITES: &[Site] = &[
    Site::new(0x1b910, [0xe92d4800, 0xe1a0b00d], stance),
    Site::new(0x1b5d8, [0xe92d4830, 0xe28db008], exit),
    Site::new(0xafc, [0xe5d10011, 0xe1c190bc], super::zin::progress),
    Site::new(0x1482c, [0xe58d2024, 0xe3a02000], super::zin::progress_peer),
    Site::new(0x2dc, [0xe58d500c, 0xe3170001], arm),
    Site::new(0x934, [0xe1801806, 0x32810801], send),
    Site::new(0x2b14, [0xe1da13b8, 0xe3510000], receive),
    Site::new(0x1958, [0xe59d1048, 0xe58d2080], burst),
    Site::new(0x1898, [0xe3003000, 0xe1a0000a], stun),
    Site::new(0x1f68, [0xe6ff1070, 0xe30427af], bleed),
    Site::new(0x135cc, [0xe3a01019, 0xe34424e1], attack),
    Site::new(0x135f4, [0xe59d0030, 0xe3a0100f], sharp),
    Site::new(0x9b4, [0xe1600081, 0xe301147b], dragon_tier),
    Site::new(0x5060, [0xe1d170f0, 0xe30055dc], impact),
    Site::new(0x4c20, [0xe1a05009, 0xe59d9014], evade),
    Site::new(0x484c, [0xe353000b, 0xeeb84a00], clock),
    Site::new(0x48c8, [0xe1d130b0, 0xe30250c5], resonate),
    Site::new(0xd5b8, [0xe3a00f49, 0xe3a06000], meter_begin),
    Site::new(0xd6b4, [0xe5c40010, 0xe1c5fc96], meter_end),
    Site::new(0x1b3a4, [0xe92d4800, 0xe1a0b00d], encode_tier),
    Site::new(0x1b4c0, [0xe92d4800, 0xe1a0b00d], encode_position),
    Site::new(0x1b30c, [0xe92d4830, 0xe28db008], decode_tier),
    Site::new(0xb8e4, [0xe3500006, 0x35c7013b], sample),
    Site::new(0x6df4, [0xe304043a, 0xe6ef6076], strike),
];

const TARGETS: u32 = 0x876d0;
const LOCAL: u32 = 0x87378;
const PEERS: u32 = 0x885f8;
const DAY_ARM: u32 = 1 << 24;
const DAY_TAG: u16 = 1 << 15;
static PENDING: [AtomicU8; 10] = [const { AtomicU8::new(0) }; 10];
static ACTIVE: [AtomicU8; 10] = [const { AtomicU8::new(0) }; 10];
static SIX: AtomicBool = AtomicBool::new(false);
static BASE: AtomicU32 = AtomicU32::new(0);
static POWER: AtomicBool = AtomicBool::new(false);
const STANCE: u32 = 0x872b4;
const WIDE: u16 = 21845;
static GUARD_READY: AtomicBool = AtomicBool::new(false);
static WIDENED: AtomicBool = AtomicBool::new(false);

pub(super) unsafe fn ready(base: u32) {
    // The pinned controller does not bind StylePhysicalPowerV1. Do not
    // remove its motion bonus if the standard service declines registration.
    static RULE: physical::Rule = physical::Rule {
        scope: physical::Scope::WeaponContacts,
        adjust: power,
    };
    BASE.store(base, Release);
    POWER.store(unsafe { physical::bind(17, &RULE) }, Release);
    // The ordinary and widened stances share the stock particle/sound
    // callback. Validate the relocated descriptor before borrowing it.
    unsafe {
        if half(base + STANCE) == 20025
            && word(base + STANCE + 4) == base + 0x9bfc
            && super::read::<[u32; 2]>(base, 0x1b80c) == [0xe92d4c70, 0xe28db010]
        {
            GUARD_READY.store(true, Release);
            if !guard::bind_in_place(17, boosted_guard) {
                forge::log::prelude::warn!("Tonfa: guard point service unavailable");
            }
        } else {
            forge::log::prelude::warn!("Tonfa: stock guard signature mismatch");
        }
    }
}

// GU rechecks the angle against the style's own policy even after a native
// block. Retain the stock guard point's action window and guard skill checks.
unsafe fn guard_policy(actor: u32, out: *mut guard::GuardResult) -> guard::Decision {
    let policy: guard::Policy = unsafe { core::mem::transmute(BASE.load(Acquire) + 0x1b80c) };
    unsafe { policy(actor, out) }
}
mhfz_sdk::boosted_guard!(guard_policy, WIDE, None);

unsafe extern "C" fn feedback(actor: u32, point: &[f32; 3], yaw: u16) -> guard::Feedback {
    let emit: guard::GuardFeedback = unsafe { core::mem::transmute(BASE.load(Acquire) + 0x9bfc) };
    unsafe { emit(actor, point, yaw) }
}

fn set_stance(wide: bool) {
    static BOOSTED: guard::GuardStance = guard::GuardStance {
        half_angle: WIDE,
        feedback: Some(feedback),
    };
    if !GUARD_READY.load(Acquire) || WIDENED.load(Relaxed) == wide {
        return;
    }
    let descriptor = if wide {
        &BOOSTED
    } else {
        unsafe { &*((BASE.load(Acquire) + STANCE) as *const guard::GuardStance) }
    };
    if guard::bind_guard_stance(17, descriptor) {
        WIDENED.store(wide, Relaxed);
    }
}

unsafe fn stance(f: &mut Frame) {
    let actor = f.r[0];
    if actor != 0 && matches!(unsafe { action::current(actor) }, (32, 0 | 1 | 9)) {
        set_stance(flavor::guard_boost(actor));
    }
}

unsafe fn exit(_: &mut Frame) {
    set_stance(false);
}

unsafe fn word(a: u32) -> u32 {
    unsafe { *(a as *const u32) }
}
unsafe fn half(a: u32) -> u16 {
    unsafe { *(a as *const u16) }
}
unsafe fn byte(a: u32) -> u8 {
    unsafe { *(a as *const u8) }
}
unsafe fn float(a: u32) -> f32 {
    unsafe { *(a as *const f32) }
}

// Each stock Target is 0x144 bytes, its eight Parts start at +0x80.
// The mask of fresh parts is computed by the controller after sequence,
// owner and duplicate checks. Every fresh arm overwrites the old snapshot.
fn target(f: &Frame, addr: u32) -> usize {
    ((addr - f.base - TARGETS) / 0x144) as usize
}
fn set(mask: &AtomicU8, bits: u8, day: bool) {
    if day {
        mask.fetch_or(bits, Relaxed);
    } else {
        mask.fetch_and(!bits, Relaxed);
    }
}
unsafe fn arm(f: &mut Frame) {
    let hit = f.r[5];
    let fresh = f.r[7] as u8;
    if fresh == 0 {
        f.pc = f.base + 0x65c;
        return;
    }
    let day = if unsafe { byte(hit + 46) } != 0 {
        flavor::enabled(flavor::TONFA_DAY)
    } else {
        unsafe { half(hit + 8) & DAY_TAG != 0 }
    };
    set(&PENDING[target(f, f.r[9])], fresh, day);
}
unsafe fn send(f: &mut Frame) {
    if PENDING[target(f, f.r[8] - 0x104)].load(Relaxed) & f.r[7] as u8 != 0 {
        // Preserve joint and player + 1 in the low 24 bits.
        f.r[0] |= DAY_ARM;
    }
}
unsafe fn receive(f: &mut Frame) {
    let day = unsafe { word(f.sp() + 12) } & DAY_ARM != 0;
    set(&PENDING[target(f, f.r[0])], f.r[6] as u8, day);
}
unsafe fn burst(f: &mut Frame) {
    let slot = target(f, f.r[3]);
    let bit = f.r[2] as u8;
    let day = PENDING[slot].fetch_and(!bit, Relaxed) & bit != 0;
    set(&ACTIVE[slot], bit, day);
}
unsafe fn active_burst(f: &Frame) -> bool {
    let part = unsafe { word(f.sp() + 0x88) };
    let bit = unsafe { word(f.sp() + 0x80) } as u8;
    ACTIVE[target(f, part)].load(Relaxed) & bit != 0
}
unsafe fn stun(f: &mut Frame) {
    if unsafe { active_burst(f) } {
        f.r[0] = f.r[10];
        f.r[1] = 17;
        f.r[2] = 1;
        f.r[3] = 1800f32.to_bits();
        f.pc = f.base + 0x18ac;
    }
}
unsafe fn bleed(f: &mut Frame) {
    if unsafe { active_burst(f) } {
        f.r[0] = (f.r[0] & 0xffff) * 900 / 1000 / 15;
        f.s[18] = f.s[17];
        f.r[7] = unsafe { word(f.sp() + 0x88) };
        f.pc = f.base + 0x1f90;
    }
}
unsafe fn active_effect(f: &Frame) -> bool {
    let slot = target(f, unsafe { word(f.sp() + 0x10) });
    ACTIVE[slot].load(Relaxed) & (1 << f.r[8]) != 0
}
unsafe fn attack(f: &mut Frame) {
    if unsafe { active_effect(f) } {
        f.r[1] = 50;
        f.r[2] = 1800f32.to_bits();
        f.pc = f.base + 0x135d4;
    }
}
unsafe fn sharp(f: &mut Frame) {
    if unsafe { active_effect(f) } {
        f.r[0] = unsafe { word(f.sp() + 0x30) };
        f.r[1] = 30;
        f.pc = f.base + 0x135fc;
    }
}
unsafe fn dragon_tier(f: &mut Frame) {
    if f.r[3] == 6 {
        f.r[1] = 130;
    }
}

const UNIT: u16 = 500;
const COMBO: u32 = 0x122;
const EX: u32 = 0x124;
// The game thread can change the number of cells while the weapon is drawn.
// The HUD can also run on another thread, where HID1 queries are invalid.
unsafe fn sync(g: u32) -> u16 {
    if mhgu_sdk::service::on_game_thread() {
        let six = flavor::hiden::active(17);
        if SIX.swap(six, Relaxed) && !six {
            for field in [COMBO, EX, 0x126, 0x128] {
                let value = (g + field) as *mut u16;
                unsafe { *value = (*value).min(5 * UNIT) };
            }
        }
    }
    5 + u16::from(SIX.load(Relaxed))
}
unsafe fn timer(g: u32, cells: u16) -> f32 {
    let tier = unsafe { half(g + COMBO) } / UNIT;
    (2 * ((300 * cells - 90 * tier) / cells)) as f32
}
// Both call sites are inside LOCAL.with, after stock hit eligibility,
// hitzone normalization, and form scaling. Preserve the order of truncations.
unsafe fn build(g: u32, gain: u32, evade: bool) {
    unsafe {
        let cells = sync(g);
        let limit = cells * UNIT;
        let decay = timer(g, cells);
        *((g + 0x108) as *mut f32) = decay;
        *((g + 0x10c) as *mut f32) = decay;
        let next = half(g + COMBO).saturating_add(gain as u16).min(limit);
        *((g + COMBO) as *mut u16) = next;
        if byte(g + 0x12f) == 0 && float(g + 0x118) == 0. {
            return;
        }
        let scale = if evade {
            1000
        } else {
            [1000, 1250, 1500, 2000, 2500, 3000, 4000][usize::from(next / UNIT)]
        };
        let mut amount = (gain * scale / 1000) as u16;
        if flavor::enabled(flavor::TONFA_EX) {
            amount = (f32::from(amount) * 1.2) as u16;
        }
        *((g + EX) as *mut u16) = half(g + EX).saturating_add(amount).min(limit);
    }
}
unsafe fn impact(f: &mut Frame) {
    unsafe { build(f.r[9], f.r[0], false) };
    f.pc = f.base + 0x5120;
}
unsafe fn evade(f: &mut Frame) {
    unsafe { build(f.r[0], f.r[3] * 15 / 2, true) };
    f.pc = f.base + 0x4d08;
}
unsafe fn clock(f: &mut Frame) {
    let g = f.r[0];
    unsafe { sync(g) };
    f.r[5] = u32::from(unsafe { half(g + 0x128) });
    if f32::from_bits(f.s[10]) > 0. && flavor::enabled(flavor::TONFA_COMBO) {
        let ticks = (f32::from_bits(f.s[0]) * 2048.) as u32 * 700 / 1000;
        f.s[0] = (ticks as f32 / 2048.).to_bits();
    }
}
unsafe fn resonate(f: &mut Frame) {
    if SIX.load(Relaxed) {
        let g = f.r[0];
        f.s[10] = unsafe { timer(g, 6) }.to_bits();
        f.r[5] = 3000;
        unsafe { *((g + COMBO) as *mut [u16; 3]) = [3000; 3] };
        f.pc = f.base + 0x4918;
    }
}

#[path = "../../../tonfa/src/hiden_hud.rs"]
mod hiden_hud;

unsafe fn meter_begin(f: &mut Frame) {
    unsafe { sync(f.r[1]) };
}
unsafe fn meter_end(f: &mut Frame) {
    if !SIX.load(Relaxed) {
        return;
    }
    let g = f.base + LOCAL;
    let m = f.r[4] as *mut Meter;
    // The native routine has filled sprites, but has not yet stored the
    // second track's percentage. Access only initialized fields.
    unsafe {
        (*m).segments = 6;
        (*m).tracks[0].percent = (f.r[7] / 30) as u8;
    }
    let sprites = unsafe { &mut (*m).sprites };
    let sprite = |atlas, frame, x: f32, y: f32| MeterSprite {
        atlas,
        frame,
        centered: false,
        offset: [114. + x * (2. / 3.), 2. + y * (2. / 3.)],
        scale: [2. / 3.; 2],
    };
    let atlas = sprites[0].atlas;
    hiden_hud::set_border(&mut sprites[1]);
    let ratio = unsafe { float(g + 0x118) / float(g + 0x11c).max(1.) };
    let ex = unsafe { half(g + 0x128) };
    let combo = unsafe { half(g + 0x126) };
    let flash = unsafe { half(g + 0x12a) };
    for (slot, width, step, full, partial, x, y) in [
        (2, u32::from(combo) * 24 / 500, 24, 130, 135, 112., 33.),
        (4, u32::from(ex) * 28 / 500, 28, 159, 164, 116., 5.),
        (6, (144. * ratio) as u32, 24, 192, 197, 110., 32.),
        (
            8,
            if ex >= 18 { (168. * ratio) as u32 } else { 0 },
            28,
            221,
            226,
            115.,
            5.,
        ),
    ] {
        let cells = width / step;
        sprites[slot] = match cells {
            6 => hiden_hud::fill((slot / 2 - 1) as u16, sprite(atlas, 0, x, y)),
            0 => MeterSprite::default(),
            _ => sprite(atlas, full + cells as u16, x, y),
        };
        sprites[slot + 1] = if width % step > 0 {
            sprite(
                atlas,
                partial + (width % step) as u16,
                x + (cells * step) as f32,
                y,
            )
        } else {
            MeterSprite::default()
        };
    }
    if flash <= 15 && ex == 3000 {
        sprites[10] = hiden_hud::fill(4 + flash, sprite(atlas, 0, 116., 5.));
    }
}

// At these two function entries stock has not acquired LOCAL yet. Use the
// same guard as 0x1b4d0 and release before calling action or flavor services.
unsafe fn local(base: u32) -> (u32, u8, u8) {
    let g = base + LOCAL;
    unsafe {
        let guard = &*((g + 0x134) as *const AtomicBool);
        while guard
            .compare_exchange_weak(false, true, Acquire, Relaxed)
            .is_err()
        {
            core::hint::spin_loop();
        }
        sync(g);
        let result = (
            word(g + 0x100),
            (half(g + COMBO) / UNIT) as u8,
            byte(g + 0x130) | u8::from(float(g + 0x110) > 0.),
        );
        guard.store(false, Release);
        result
    }
}
unsafe fn encode_tier(f: &mut Frame) {
    unsafe { encode_position(f) };
    f.r[0] &= 255;
}
unsafe fn encode_position(f: &mut Frame) {
    let (_, tier, weapon) = unsafe { local(f.base) };
    let (group, slot) = unsafe { action::current(f.r[0]) };
    let action = if matches!(action::custom_id(group, slot), Some(5 | 9 | 62 | 66 | 86))
        && flavor::enabled(flavor::TONFA_DAY)
    {
        6
    } else if tier == 6 {
        7
    } else {
        tier
    };
    f.r[0] = u32::from(action) | (u32::from(weapon) << 8);
    f.pc = f.lr;
}
unsafe fn decode_tier(f: &mut Frame) {
    if f.r[1] as u8 == 255 {
        f.r[1] = 8;
    }
}
// Both stock decoders converge here, under the actor's PeerSlots guard.
// Only the private tier byte carries the flag. No wire layout changes.
unsafe fn sample(f: &mut Frame) {
    let tier = (f.r[7] + 0x13b) as *mut u8;
    unsafe {
        *tier = match f.r[0] {
            0..=5 => f.r[0] as u8,
            6 => *tier | 0x80,
            7 => 6,
            8 => 0,
            255 => *tier,
            _ => *tier & 0x7f,
        };
    }
    f.pc = f.base + 0xb8ec;
}
unsafe fn strike(f: &mut Frame) {
    // sb is the low byte of the contact tag. Keep the original tier there
    // when replacing the stock motion bonus with the physical service.
    let tier = f.r[6] & 0x7f;
    // A peer may still carry the day action code when the next hit starts.
    // Leaking bit 15 into a regular hit would select the highest gain row.
    if f.r[6] & 0x80 != 0 && matches!(f.r[9] as u8, 12 | 14 | 27 | 28) {
        f.r[9] |= u32::from(DAY_TAG);
    }
    if POWER.load(Acquire) {
        f.r[9] |= tier << 8;
        f.r[6] = 0;
    } else {
        f.r[6] = tier.min(5);
    }
}
unsafe extern "C" fn power(actor: u32, raw: i32) -> i32 {
    let base = BASE.load(Acquire);
    let (owner, mut tier, _) = unsafe { local(base) };
    if actor == 0 {
        return raw;
    }
    if owner != actor {
        let Some(index) = (unsafe { Roster::current() }).and_then(|r| r.peer_index(actor)) else {
            return raw;
        };
        let peer = base + PEERS + 0x144 * index as u32;
        unsafe {
            let guard = &*((peer + 0x140) as *const AtomicBool);
            if guard.swap(true, Acquire) {
                return raw;
            }
            tier = if word(peer) == actor && word(peer + 4) != 2 {
                byte(peer + 0x13b) & 0x7f
            } else {
                0
            };
            guard.store(false, Release);
        }
    }
    if !(1..=6).contains(&tier) {
        return raw;
    }
    (raw as f32 * (f32::from(100 + tier * 10) / 100.)) as i32
}
