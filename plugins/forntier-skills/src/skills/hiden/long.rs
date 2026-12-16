//! E317. GU's w07 native actions use the hunter's shared gauge.
use super::{Event, Source, hunter};

pub(super) const SOURCES: &[Source] = &[Source::SpiritThreshold, Source::SpiritLoss];

pub(super) fn changed() {}

pub(super) unsafe fn apply(event: Event<'_>) {
    if let Event::Spirit { actor, amount, .. } = event
        // 119E5DC costs 10. Exclude decay (-1) and reset (-100).
        && matches!(amount.get().unsigned_abs(), 10 | 15 | 20 | 25)
        && unsafe { hunter::local() } == Some(actor)
    {
        amount.set(amount.get() / 2);
    }
}
