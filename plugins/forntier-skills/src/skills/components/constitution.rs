//! GU skillTypeData 79 / skillData 156. Keep the native cost and command rules.
use super::{Event, Skill, Source, local};
use crate::skills::gu_id;

pub(in crate::skills) const CONSTITUTION_2: Skill =
    Skill::passive(gu_id(79), gu_id(156), &[Source::Resistance], apply);

unsafe fn apply(event: Event<'_>) {
    if let Event::StaminaSkill {
        actor,
        skill: 156,
        grant,
        ..
    } = event
        && unsafe { local(actor) }
    {
        grant.grant();
    }
}
