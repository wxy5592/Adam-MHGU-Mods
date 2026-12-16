//! T067 / E289 絶倫. GU children provide both stamina tiers.
use super::{
    Skill, components,
    events::{Event, Source},
};

pub(super) const SKILL: Skill = Skill {
    children: &[
        components::RUNNER.effect_id,
        components::CONSTITUTION_2.effect_id,
    ],
    ..Skill::passive(
        67,
        289,
        &[Source::Resistance, Source::EvadeThreshold],
        apply,
    )
};

// Keep the native command gate, style preview and GU Constitution +2
// settlement in sync. GU represents a standard evade in sixths (150 / 2).
const EVADE_COST: u16 = 75;

unsafe fn apply(event: Event<'_>) {
    match event {
        Event::StaminaSkill {
            actor,
            skill: 156,
            evade_cost,
            ..
        } if unsafe { components::local(actor) } => {
            evade_cost.set(Some(EVADE_COST));
        }
        Event::EvadeThreshold { actor, cost } if unsafe { components::local(actor) } => {
            cost.set(EVADE_COST);
        }
        _ => {}
    }
}
