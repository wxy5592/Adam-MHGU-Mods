//! T139. Deflection begins at Expert. Only the two full ranks change arrows.
use super::{Event, Source, hunter, rank};

pub(super) const SOURCES: &[Source] = &[
    Source::CollisionStart,
    Source::CollisionEnd,
];

pub(super) const FULL: &[Source] = &[Source::BowCharge, Source::BowSnapshot, Source::BowCoating];

pub(super) fn changed() {}

pub(super) unsafe fn apply(event: Event<'_>) {
    match event {
        Event::CollisionStart { manager } => unsafe { super::light::arrows(manager) },
        // Only the ordinary arc's row selection and charge snapshot. GU
        // already accepts charge index 1, but uses the low row (16).
        Event::BowCharge { actor, caller: 0x11b4e48 | 0x11b4ec4, level }
            if level.get() == 1 && unsafe { hunter::local() } == Some(actor) && rank(10) >= 4 =>
        {
            level.set(2);
        }
        // GU 0/1 Power, 5/6/7 Poison/Paralysis/Sleep. Frontier's fixed
        // explosion is *its* bottle 5. No raw bonus for GU-only coatings.
        Event::BowCoating { actor, bottle: 0 | 1 | 5..=7, physical }
            if unsafe { hunter::local() } == Some(actor) && rank(10) >= 4 =>
        {
            physical.set(physical.get() + 0.10);
        }
        _ => {}
    }
}
