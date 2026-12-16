//! GU skillTypeData 78 / skillData 154 (长跑健将). Not MHF-Z E184.
use super::{Event, Skill, Source, local};
use crate::skills::gu_id;

pub(in crate::skills) const RUNNER: Skill =
    Skill::passive(gu_id(78), gu_id(154), &[Source::Resistance], apply);

unsafe fn apply(event: Event<'_>) {
    if let Event::StaminaSkill {
        actor,
        skill: 154,
        grant,
        ..
    } = event
        && unsafe { local(actor) }
    {
        grant.grant();
    }
}
