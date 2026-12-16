//! F4750 uses GU action 90. Keep the true ID through the commit event.
use super::hooks::{consume_one, local_alive, read, registered_row};
use core::sync::atomic::{AtomicBool, Ordering};
use mhgu_sdk::weapon::style::hunter;

pub(super) const ID: u16 = 24750;
static READY: AtomicBool = AtomicBool::new(false);

pub(super) fn enable() {
    READY.store(true, Ordering::Release);
}

pub(super) fn available() -> bool {
    READY.load(Ordering::Acquire)
        && registered_row(ID).is_some_and(|row| {
            read::<u8>(row, 12) == 0
                && read::<u8>(row, 13) == 4
                && read::<u8>(row, 14) == 10
                && read::<u16>(row, 16) == 57
                && read::<u32>(row, 18) == 0x01000000
                && read::<u16>(row, 22) == 0
                && read::<u16>(row, 24) == 0x082a
                && read::<u32>(row, 28) == 0
                && read::<u32>(row, 32) == 1000
        })
}

#[unsafe(no_mangle)]
extern "C" fn stone_allowed(actor: u32) -> u32 {
    (available()
        && local_alive(actor)
        && read::<u8>(actor, 5068) & 13 == 1
        && unsafe { hunter::is_quest(actor) }
        && unsafe { hunter::equipped_weapon(actor) }.is_some()) as u32
}

// 2D67A8 follows GU's event and quest checks. Resume at 2D6860 so GU
// updates the grade, sends notifications and performs its normal skill 89 query.
#[unsafe(no_mangle)]
extern "C" fn stone_consume(actor: u32) -> u32 {
    if stone_allowed(actor) == 0 || !consume_one(actor, ID) {
        return 0;
    }
    // F4750 doubles the cap. Cover a longer paired blade even with a short
    // main gauge. GU clamps each gauge and sign-extends the low halfword.
    read::<u32>(actor, 10104)
        .saturating_mul(2)
        .clamp(450, i16::MAX as u32)
}
