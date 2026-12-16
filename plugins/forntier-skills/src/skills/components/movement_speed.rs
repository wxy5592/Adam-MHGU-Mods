//! T181 / E452. Ratios measured on the original sheathed locomotion.
use super::{Event, Skill, Source, action, local};

pub(in crate::skills) const MOVEMENT_SPEED_2: Skill =
    Skill::passive(181, 452, &[Source::MotionRate], apply);

unsafe fn apply(event: Event<'_>) {
    if let Event::MotionRate { actor, rate } = event {
        // 2E5810. Exclude idle, stopping, carrying, jumps and drawn sprints.
        let factor = match unsafe { action::current(actor) } {
            (2, 1 | 5) => 1.265,
            (2, 2 | 13..=15) => 1.15,
            _ => return,
        };
        if unsafe { local(actor) } {
            rate.request(factor);
        }
    }
}
