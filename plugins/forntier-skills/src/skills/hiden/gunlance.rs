//! E333. Slot 29 and the magazine share a single writer with
//! shell-family sigils in paired-weapons. The Extreme controller owns ignition.
use crate::skills::events::{Event, Source};
use mhgu_sdk::weapon::style::hunter;

pub(super) const SOURCES: &[Source] = &[Source::Wyvern];

pub(super) unsafe fn apply(event: Event<'_>) {
    // 11B0A44 runs once after GU writes the new timer. guard::defense
    // dispatches this event before applying Q020's independent 0.8 factor.
    if let Event::Defense { actor, source: Source::Wyvern, .. } = event
        && unsafe { hunter::local() == Some(actor) && hunter::is_quest(actor) }
    {
        let timer = (actor + 13096) as *mut f32;
        unsafe { timer.write(timer.read() * 0.5) };
    }
}

// Already running timers retain the duration selected at discharge.
pub(super) fn changed() {}
