//! F4358. Keep the real ID through the pouch operation. Only the eligibility
//! test and action selector use Mega Potion's case. GU owns the HP update.
use super::hooks::{consume_drink, drinks_ready, local_alive, read, registered_row};

pub(super) const ID: u16 = 24358;

pub(super) fn available() -> bool {
    drinks_ready()
        && registered_row(ID).is_some_and(|row| {
            read::<u8>(row, 12) == 0
                && read::<u8>(row, 13) == 4
                && read::<u8>(row, 14) == 10
                && read::<u16>(row, 16) == 11
                && read::<u16>(row, 24) == 0x0716
                && read::<u32>(row, 28) == 0
                && read::<u32>(row, 32) == 1000
        })
}

#[unsafe(no_mangle)]
extern "C" fn potion_allowed(actor: u32) -> u32 {
    (available() && local_alive(actor) && read::<i16>(actor, 5078) < read::<i16>(actor, 5080))
        as u32
}

// Called only from GU's drink event. A second heal during the windup does
// not cancel an accepted drink. Interrupting before the event costs nothing.
#[unsafe(no_mangle)]
extern "C" fn potion_consume(actor: u32) -> u32 {
    (available() && local_alive(actor) && consume_drink(actor, ID)) as u32
}
