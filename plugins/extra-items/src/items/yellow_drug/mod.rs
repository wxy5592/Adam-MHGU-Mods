//! F1548 劇薬【黄】. Only the owner changes stamina at the drink event.
use super::hooks::{base, consume_drink, drinks_ready, local_alive, read, registered_row};

pub(super) const ID: u16 = 21548;

pub(super) fn available() -> bool {
    drinks_ready()
        && registered_row(ID).is_some_and(|row| {
            read::<u8>(row, 12) == 0
                && read::<u8>(row, 13) == 4
                && read::<u8>(row, 14) == 3
                && read::<u16>(row, 16) == 17
                && read::<u32>(row, 18) == 0x01000000
                && read::<u16>(row, 22) == 0
                && read::<u16>(row, 24) == 0x0416
                && read::<u32>(row, 28) == 0
                && read::<u32>(row, 32) == 500
        })
}

#[unsafe(no_mangle)]
extern "C" fn yellow_allowed(actor: u32) -> u32 {
    (available()
        && local_alive(actor)
        && read::<u8>(actor, 5068) & 13 == 1
        && read::<f32>(actor, 5092) > 0.) as u32
}

#[unsafe(no_mangle)]
extern "C" fn yellow_consume(actor: u32) -> u32 {
    if yellow_allowed(actor) == 0 || !consume_drink(actor, ID) {
        return 0;
    }
    // Vita 81843FDC checks Dash after the debit. GU uses six units per
    // point instead of three. Its setter clamps both the cap and current.
    if read::<f32>(actor, 10500) <= 0. && read::<f32>(actor, 10768) <= 0. {
        let adjust: extern "C" fn(u32, i32) -> u32 =
            unsafe { core::mem::transmute(base() + 0x2a5c2c) };
        adjust(actor, -900);
    }
    1
}
