//! T134. Move only the native melody commit, never the performance animation.
use super::{Event, Source, hunter};

pub(super) const SOURCES: &[Source] = &[Source::MelodyThreshold];

pub(super) fn changed() {}

pub(super) unsafe fn apply(event: Event<'_>) {
    if let Event::MelodyThreshold { actor, remaining } = event
        && unsafe { hunter::local() } == Some(actor)
        && remaining.get() == 90.0
    {
        // 811FE59A: both initial (40 -> 20) and repeat (60 -> 40)
        // shorten the wait by 20 ticks at 30 Hz. GU counts DOWN at 60 Hz.
        remaining.set(90.0 + 20.0 * 2.0);
    }
}
