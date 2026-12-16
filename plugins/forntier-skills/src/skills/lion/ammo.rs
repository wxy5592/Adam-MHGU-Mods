//! Attributes carried independently of the action's weapon snapshot.
use super::{read, stats};
use mhgu_sdk::weapon::style::hunter;
use crate::skills::buildup::imported_shell;

use crate::skills::equipment::{setup, status_round};

// 81DC6DE8 uses ammo number + 1 for the HDP row, but 8114AFBE compares
// the unmodified number against 14. Do not match GU's weapon ID 14.
pub(super) unsafe fn cluster3(actor: u32, contact: u32) -> bool {
    unsafe {
        matches!(hunter::equipped_weapon(actor), Some(4 | 6))
            && setup(actor, contact, 42).is_some_and(|p| read::<u8>(p, 8) == 14)
    }
}

// 816FA324 admits type 6 shots without a positive power test. In particular
// sleep rounds 26/27 have zero motion in 8270E96C but still earn the floor.
pub(super) unsafe fn status_only(actor: u32, contact: u32) -> bool {
    unsafe {
        let Some(weapon @ (4 | 6)) = hunter::equipped_weapon(actor) else {
            return false;
        };
        read::<i16>(contact, 56) == 0
            && read::<u16>(contact, 80) != 0
            && independent(actor, contact, weapon, read(contact, 72))
    }
}

unsafe fn independent(actor: u32, contact: u32, weapon: u8, flags: u32) -> bool {
    unsafe {
        match weapon {
            4 | 6 if matches!(flags, 16 | 32 | 64 | 128 | 512) => {
                setup(actor, contact, 42).is_some_and(|p| matches!(read::<u8>(p,8),15..=19|50..=62))
            }
            4 | 6 | 10 => status_round(actor, contact, weapon, flags),
            9 if flags == 16 => {
                // GU 476564 separates the repeating Wyvern Fire rows.
                if let Some(p) = setup(actor, contact, 48) {
                    return matches!(read::<u8>(p, 8), 0..=8 | 15..=20 | 24..=29 | 33..=41);
                }
                // The second attribute wave (raw 1) already uses 27C708.
                // Vita 81E482A0 skips E529 on Wyvern Fire and its variants.
                read::<i16>(contact, 56) > 1
                    && matches!(imported_shell(actor, contact), Some(id)
                        if !matches!(id, 48 | 50 | 59..=61 | 73 | 74 | 87..=105 | 107 | 108))
            }
            _ => false,
        }
    }
}

/// BeforeStrike has checked the contact's local hunter and skill stage.
/// 176AD0 reads +80 on entry. Its wrapper restores the value on return.
pub(super) unsafe fn adjust(
    actor: u32,
    contact: u32,
    stage: usize,
    combined: &core::cell::Cell<f32>,
) {
    unsafe {
        let amount = (contact + 80) as *mut u16;
        let value = amount.read();
        if value == 0 {
            return;
        }
        let Some(weapon @ (4 | 6 | 9 | 10)) = hunter::equipped_weapon(actor) else {
            return;
        };
        if independent(actor, contact, weapon, read(contact, 72)) {
            let factor = stats::multiplier(stage);
            // Bowgun elements share the capped +80 path with E337.
            if matches!(weapon, 4 | 6) || matches!(read::<u32>(contact, 72), 1 | 2 | 4 | 0x20000) {
                combined.set(combined.get() * factor);
                return;
            }
            let boosted = if weapon == 9 {
                // 81E474FA/81E46BA2 truncate the multiplier to a whole
                // percentage before applying it to the type 38 numerator.
                let n = u32::from(value) * (factor * 100.) as u32 / 100;
                n.min(u32::from(u16::MAX)) as u16
            } else {
                // GU 470E70/4718CC and 11B7AF4 cap these amounts at 400.
                ((f32::from(value) * factor) as u16).min(400).max(value)
            };
            amount.write(boosted);
        }
    }
}
