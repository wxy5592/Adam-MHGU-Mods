//! E529 bonuses on GU 1.4's current hunter, including paired-weapons' cEquip copy.
use crate::skills::events::Modifiers;

// Total attack, affinity points and element/status multiplier at each stage.
// Vita 817A3340 and 8166D74C truncate the f32 product (e.g. 60 * 1.05 -> 62).
const BONUSES: [(i16, i16, f32); 3] = [(70, 10, 1.05), (100, 25, 1.10), (180, 40, 1.20)];

pub(super) fn multiplier(stage: usize) -> f32 {
    BONUSES.get(stage.wrapping_sub(1)).map_or(1., |row| row.2)
}

pub(super) unsafe fn contribute(actor: u32, modifiers: &Modifiers) {
    if let Some(&(attack, affinity, factor)) =
        BONUSES.get(unsafe { super::level(actor) }.wrapping_sub(1))
    {
        modifiers.add_attack(attack);
        modifiers.add_affinity(affinity);
        modifiers.scale_elements(factor);
    }
}
