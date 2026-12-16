//! T071 / E190. Use GU item-specific timings once, even with a compound.
use super::{Event, Skill, Source, local};

pub(in crate::skills) const FAST_EATING: Skill =
    Skill::passive(71, 190, &[Source::Resistance], apply);

unsafe fn apply(event: Event<'_>) {
    if let Event::ItemSpeed { actor, fast } = event
        && unsafe { local(actor) }
    {
        fast.grant();
    }
}
