//! 81812400: a zero-offset joint emitter. 3003:17/18/20 share the same timer.
use mhgu_sdk::weapon::style::{
    hunter,
    particle::{self, Anchor, Bank},
};

static BANK: Bank = Bank::new_async(
    cr"effect\frontier_makunashi\particles",
    include_bytes!(concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/target/skills-fx/makunashi.bin"
    )),
);

pub(crate) unsafe fn preload() {
    unsafe {
        BANK.preload();
        super::super::garou::BANK.preload();
    }
}

pub(crate) unsafe fn play(actor: u32, stage: usize, _rise: bool) {
    unsafe {
        if (1..=3).contains(&stage)
            && hunter::in_displayed_area(actor)
            && let Some(parent) = particle::parent(actor)
        {
            BANK.emit(
                stage - 1,
                Anchor::Joint {
                    parent,
                    joint: 8,
                    offset: None,
                },
            );
        }
    }
}
