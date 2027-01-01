//! 3004:9 starts on node 10, then 3004:10 after three ticks.
//! Sustained arcs use 3004:0 and :1 every four source ticks.
use mhgu_sdk::weapon::style::{
    hunter,
    particle::{self, Anchor, Bank},
    remote::Roster,
};
pub(in crate::skills) static BANK: Bank = Bank::new_async(
    cr"effect\frontier_thunder\particles",
    include_bytes!(concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/target/skills-fx/thunder.bin"
    )),
);

core::arch::global_asm!(".hidden thunder_emit");
#[inline(never)]
#[unsafe(export_name = "thunder_emit")]
pub(in crate::skills) unsafe extern "C" fn emit(actor: u32, stage: usize, rise: bool) {
    unsafe {
        if stage != 1
            || !hunter::in_displayed_area(actor)
            || (hunter::local() != Some(actor)
                && Roster::current()
                    .and_then(|r| r.peer_index(actor))
                    .is_none())
        {
            return;
        }
        let Some(parent) = particle::parent(actor) else {
            return;
        };
        let routes: &[(usize, i16)] = if rise {
            &[(0, 2), (1, 2)]
        } else {
            &[(2, 0), (3, 16), (3, 19)]
        };
        for &(route, joint) in routes {
            BANK.emit(
                route,
                Anchor::Joint {
                    parent,
                    joint,
                    offset: None,
                },
            );
        }
    }
}
