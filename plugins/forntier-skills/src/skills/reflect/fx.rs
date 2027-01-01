//! E518 launches 3010:32 at the guard point, independently of the attack sphere.
use mhgu_sdk::weapon::style::{
    hunter, movement, sound,
    particle::{self, Anchor, Bank},
};

const ROUTES: &[u8; 24] = include_bytes!(concat!(
    env!("CARGO_MANIFEST_DIR"),
    "/target/skills-fx/reflect.bin"
));
pub(in crate::skills) static BANK: Bank = Bank::new_async(cr"effect\frontier_reflect\particles", ROUTES);

core::arch::global_asm!(".hidden reflect_emit");
#[inline(never)]
#[unsafe(export_name = "reflect_emit")]
pub(in crate::skills) unsafe extern "C" fn emit(actor: u32, origin: &[f32; 3], yaw: u16) {
    unsafe {
        if hunter::in_displayed_area(actor) && origin.iter().all(|value| value.is_finite()) {
            BANK.emit(0, Anchor::World(*origin, yaw));
        }
    }
}

pub(in crate::skills) static CHIME: sound::Bank = sound::Bank::new_async(cr"sound\se\pl\frontier_setsuna\guard");

// Vita 81F9F864, type 17. GU keeps its ordinary block sound.
// The hunter is the positional owner even without a counter joint.
pub(in crate::skills) unsafe fn timed_guard(actor: u32) {
    let position = unsafe { movement::position(actor) };
    if unsafe { hunter::in_displayed_area(actor) } && position.iter().all(|v| v.is_finite()) {
        unsafe { CHIME.play_at(actor, 117, position) }
    }
}

pub(super) unsafe fn counter_sound(actor: u32, origin: [f32; 3]) {
    if unsafe { hunter::in_displayed_area(actor) } && origin.iter().all(|v| v.is_finite()) {
        unsafe { CHIME.play_at(actor, 247, origin) }
    }
}

pub(in crate::skills) unsafe fn setsuna(actor: u32, origin: &[f32; 3], yaw: u16) {
    unsafe {
        if hunter::in_displayed_area(actor) && origin.iter().all(|v| v.is_finite()) {
            BANK.emit(5, Anchor::World(*origin, yaw));
        }
    }
}

// Vita 816EFCC4, type 44. Keep both draws at the actual contact, using
// GU's particle RNG so the visual variation cannot affect combat rolls.
core::arch::global_asm!(".hidden reflect_impact");
#[inline(never)]
#[unsafe(export_name = "reflect_impact")]
pub(in crate::skills) unsafe extern "C" fn impact(actor: u32, point: &[f32; 3]) {
    unsafe {
        if !hunter::in_displayed_area(actor) || !point.iter().all(|value| value.is_finite()) {
            return;
        }
        let scale = 0.8 + (particle::random_u32() & 1023) as f32 * 0.0004;
        let yaw = particle::random_u32() as u16;
        BANK.emit(
            1,
            Anchor::ScaledWorld {
                position: *point,
                angles: [0, yaw, 0],
                scale,
            },
        );
        let flash = 2 + (particle::random_u32() % 3) as usize;
        BANK.emit(flash, Anchor::World(*point, 0));
    }
}
