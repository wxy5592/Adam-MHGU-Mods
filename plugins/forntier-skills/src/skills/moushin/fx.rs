//! 8181F964..8181FA82: node 10, offset (0,10,0), rise and loop on the same tick.
use mhgu_sdk::weapon::style::{
    hunter, movement,
    particle::{self, Anchor, Bank},
    remote::Roster,
    sound,
};
pub(in crate::skills) static BANK: Bank = Bank::new_async(
    cr"effect\frontier_moushin\particles",
    include_bytes!(concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/target/skills-fx/moushin.bin"
    )),
);
pub(in crate::skills) static RISE: sound::Bank = sound::Bank::new_async(cr"sound\se\pl\frontier_moushin\rise");

core::arch::global_asm!(".hidden moushin_emit");
#[inline(never)]
#[unsafe(export_name = "moushin_emit")]
pub(in crate::skills) unsafe extern "C" fn emit(actor: u32, stage: usize, rise: bool) {
    unsafe {
        if !(1..=3).contains(&stage) || !hunter::in_displayed_area(actor) {
            return;
        }
        let local = hunter::local() == Some(actor);
        if !local
            && Roster::current()
                .and_then(|r| r.peer_index(actor))
                .is_none()
        {
            return;
        }
        let Some(parent) = particle::parent(actor) else {
            return;
        };
        let route = (stage - 1) * 2;
        let anchor = || Anchor::Joint {
            parent,
            joint: 2,
            offset: Some([0., 10., 0.]),
        };
        if rise {
            BANK.emit(route, anchor());
            if local {
                let pos = movement::position(actor);
                if pos.iter().all(|v| v.is_finite()) {
                    RISE.play_at(actor, 89, pos);
                }
            }
        }
        BANK.emit(route + 1, anchor());
    }
}
