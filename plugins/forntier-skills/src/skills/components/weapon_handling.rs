//! T141 / E353. PC mhfdat +1268 points to 1.333. GU Quick Sheath
//! already changes the base to 1.3, so only request the missing difference.
use super::{Event, Skill, Source, action, local};

pub(in crate::skills) const WEAPON_HANDLING: Skill =
    Skill::passive(141, 353, &[Source::MotionRate], apply);

unsafe fn apply(event: Event<'_>) {
    if let Event::MotionRate { actor, rate } = event
        && matches!(
            unsafe { action::current(actor) },
            (1, 1..=3 | 22 | 161 | 162)
        )
        && unsafe { local(actor) }
    {
        // 2CBFCC -> 2CD978 / 2CDB38. Excludes attacks and Valor sheathing.
        let base = unsafe { *((actor + 5296) as *const f32) };
        if base > 0. && base < 1.333 {
            rate.request(1.333 / base.max(1.));
        }
    }
}
