//! T131 E313. Extreme uses its own FZ charge clock and reads HID1.
use super::{Event, Source};
use core::sync::atomic::{AtomicU32, Ordering::Relaxed};
use mhgu_sdk::weapon::style::{guard, hunter};

pub(super) const SOURCES: &[Source] = &[
    Source::GreatCharge,
    Source::GuardCost,
    Source::Guard,
    Source::Sharpness,
    Source::CollisionEnd,
];

// 2F0888 precedes recoil and its optional 2AD288 debit, and 2EE5B8 closes
// that synchronous call. Do not rely on LR inside SDK/paired trampolines.
static NATIVE_BLOCK: AtomicU32 = AtomicU32::new(0);

pub(super) fn changed() {
    NATIVE_BLOCK.store(0, Relaxed);
}

#[cfg(skill_fx)]
pub(in crate::skills) unsafe fn play(actor: u32, variant: u16) {
    use mhgu_sdk::weapon::style::particle::{self, Anchor, Bank};
    const ROUTES: &[u8] = include_bytes!(concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/target/skills-fx/hiden.bin"
    ));
    static BANK: Bank = Bank::new(cr"effect\frontier_hiden\particles", ROUTES);
    if variant != 0 || !unsafe { hunter::in_displayed_area(actor) } {
        return;
    }
    // 81F96C06 case 21, FZ node 18 maps to GU 12.
    if let Some(matrix) = unsafe { particle::joint_matrix(actor, 12) } {
        let matrix = unsafe { (matrix as *const [f32; 16]).read_unaligned() };
        let point = particle::transform_offset(&matrix, [10., -2., 190.]);
        if point.iter().all(|v| v.is_finite()) {
            let roll = unsafe { particle::random_u32() } as u16;
            unsafe { BANK.emit(0, Anchor::RotatedWorld(point, [0, 0, roll])) };
        }
    }
}

unsafe fn restore(actor: u32, ordinary: bool) {
    // Vita 81744DA0 uses unmodified power, before Guard skill adjustments.
    let power = unsafe { *((actor + 12823) as *const u8) };
    let restricted = unsafe { *((actor + 12820) as *const u16) } & 0x20 != 0;
    let tier = match power {
        0..=14 => 1,
        15..=39 => 2,
        _ => 10,
    };
    let cost = if power >= 40 || restricted { tier } else { 0 };
    let amount = if ordinary && unsafe { crate::skills::setsuna::active(actor, false) } {
        10
    } else {
        let total = cost + if ordinary { tier } else { 0 };
        if total > 1 { total / 2 } else { total }
    };
    if amount == 0 {
        return;
    }
    unsafe {
        if *((actor + 10100) as *const i32) < *((actor + 10104) as *const i32) {
            let add: unsafe extern "C" fn(u32, i32, u32) -> u32 =
                core::mem::transmute(forge::mem::text_addr() + 0x2ad288);
            add(actor, amount, 0);
        }
        #[cfg(skill_fx)]
        {
            play(actor, 0);
            crate::skills::events::party::visuals::pulse(actor, 313, true, 0);
        }
    }
}

pub(super) unsafe fn apply(event: Event<'_>) {
    match event {
        Event::GreatCharge { actor, threshold } if unsafe { hunter::local() } == Some(actor) => {
            threshold.set((threshold.get() - 6.).max(0.));
        }
        Event::GuardCost { actor, .. } if unsafe {
            hunter::local() == Some(actor) && guard::is_monster_contact(actor)
        } => NATIVE_BLOCK.store(actor, Relaxed),
        Event::SharpnessLoss { actor, loss, fixed: false } if NATIVE_BLOCK.load(Relaxed) == actor => {
            loss.set(0);
        }
        Event::Guard { actor, dual: false, .. } => {
            let ordinary = NATIVE_BLOCK.swap(0, Relaxed) == actor;
            if unsafe { hunter::local() == Some(actor) && guard::is_monster_contact(actor) } {
                unsafe { restore(actor, ordinary) };
            }
        }
        Event::CollisionEnd { .. } => changed(),
        _ => {}
    }
}
