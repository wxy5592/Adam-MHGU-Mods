use super::party::visuals;
use mhgu_sdk::weapon::style::{
    hunter, movement,
    particle::{self, Anchor, Bank},
    sound,
};
pub(in crate::skills) static GUARD: sound::Bank = sound::Bank::new_async(cr"sound\se\pl\frontier_katsu\guard");
pub(in crate::skills) static BANK: Bank = Bank::new_async(
    cr"effect\frontier_katsu\particles",
    include_bytes!(concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/target/skills-fx/katsu.bin"
    )),
);
pub(super) unsafe fn emit(a: u32, route: u16) {
    unsafe {
        play(a, route);
        if route == 4 {
            let pos = movement::position(a);
            if pos.iter().all(|v| v.is_finite()) {
                GUARD.play_at(a, 114, pos);
            }
        }
        visuals::pulse(a, 459, true, route);
    }
}
pub(in crate::skills) unsafe fn play(a: u32, route: u16) {
    unsafe {
        if route > 4 || !hunter::in_displayed_area(a) {
            return;
        }
        let Some(parent) = particle::parent(a) else {
            return;
        };
        let joint = Anchor::Joint {
            parent,
            joint: 2,
            offset: None,
        };
        BANK.emit(route as usize, joint);
        if matches!(route, 1 | 3) {
            BANK.emit(
                (route - 1) as usize,
                Anchor::Joint {
                    parent,
                    joint: 2,
                    offset: None,
                },
            );
        }
    }
}
