//! E529 uses four selectors from MHF-Z effect family 3020.
use mhgu_sdk::weapon::style::{
    hunter,
    particle::{self, Anchor, Bank},
};

// The converter writes a (first, count) pair of u16s per selector, in ID order.
const ROUTES: &[u8; 16] = include_bytes!(concat!(
    env!("CARGO_MANIFEST_DIR"),
    "/target/skills-fx/routes.bin"
));
pub(in crate::skills) static BANK: Bank = Bank::new_async(cr"effect\frontier_lion\particles", ROUTES);

// Called on the game thread after the gauge update. GU owns each finite
// emission and follows the parent until the converted layers expire.
core::arch::global_asm!(".hidden lion_emit");
#[inline(never)]
#[unsafe(export_name = "lion_emit")]
pub(in crate::skills) unsafe extern "C" fn emit(actor: u32, stage: usize, rise: bool) {
    // 8114AC40 / 8114AD4A call 81F49E98 with no offset. FZ nodes
    // 1, 2, 14 and 18 map to the GU actor root, pelvis and two wrists.
    let (route, joints): (usize, &[i16]) = match (rise, stage) {
        (true, 1 | 2) => (1, &[-1]),
        (true, 3) => (0, &[-1]),
        (false, 1) => (3, &[8]),
        (false, 2) => (3, &[8, 12]),
        (false, 3) => (2, &[0]),
        _ => return,
    };
    unsafe {
        if !hunter::in_displayed_area(actor)
            || (hunter::local() != Some(actor)
                && mhgu_sdk::weapon::style::remote::Roster::current()
                    .and_then(|r| r.peer_index(actor))
                    .is_none())
        {
            return;
        }
        let Some(parent) = particle::parent(actor) else {
            return;
        };
        for &joint in joints {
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
