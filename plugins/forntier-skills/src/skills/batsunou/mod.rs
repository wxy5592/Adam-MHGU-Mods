//! T203 / E497. Vita 81146898 and PC C7A1D8 / C7A1E0.
use super::{
    Skill,
    components::local,
    events::{Event, Source},
    graph::Stance,
};

pub(super) const SKILL: Skill = Skill {
    system_id: 203,
    effect_id: 497,
    children: &[289, 178, 353, 356, 28],
    install: None,
    events: None,
    changed: None,
};

pub(super) const FIRST: Skill = Skill {
    effect_id: 496,
    children: &[184, 177, 353, 357, 27],
    ..SKILL
};
pub(super) const RUN: Skill = Skill {
    system_id: 67,
    effect_id: 184,
    children: &[super::gu_id(154)],
    ..Skill::passive(
        67,
        184,
        &[Source::Resistance, Source::EvadeThreshold],
        |e| match e {
            Event::StaminaSkill {
                actor,
                skill: 157,
                grant,
                ..
            } if unsafe { local(actor) } => grant.grant(),
            Event::StaminaSkill {
                actor,
                skill: 156,
                evade_cost,
                ..
            } if unsafe { local(actor) } => {
                evade_cost.set(Some(evade_cost.get().unwrap_or(112).min(112)));
            }
            Event::EvadeThreshold { actor, cost } if unsafe { local(actor) } => {
                cost.set(cost.get().min(112));
            }
            _ => {}
        },
    )
};
pub(super) const EVADE: Skill = Skill::passive(64, 177, &[Source::Resistance], |e| {
    if let Event::EvasionOne { actor, grant } = e
        && unsafe { local(actor) }
    {
        grant.grant()
    }
});
pub(super) const HP: Skill = Skill::passive(7, 27, &[Source::Resistance], |e| {
    if let Event::RecoveryOne {
        actor,
        skill: 213..=216,
        grant,
    } = e
        && unsafe { local(actor) }
    {
        grant.grant()
    }
});
pub(super) const STAMINA: Skill = Skill::passive(143, 357, &[Source::Resistance], |e| {
    if let Event::RecoveryOne {
        actor,
        skill: 160,
        grant,
    } = e
        && unsafe { local(actor) }
    {
        grant.grant()
    }
});
pub(super) const STATES: &[(u16, u16, Stance)] = &[
    (497, 289, Stance::Drawn),
    (497, 178, Stance::Drawn),
    (497, 356, Stance::Sheathed),
    (497, 28, Stance::Sheathed),
    (496, 184, Stance::Drawn),
    (496, 177, Stance::Drawn),
    (496, 357, Stance::Sheathed),
    (496, 27, Stance::Sheathed),
    (296, 27, Stance::Hot),
];

pub(super) const MENU: super::MenuEntry = super::MenuEntry {
    effect_id: SKILL.effect_id,
    bit: 11,
    name: c"拔纳术+2",
    help: c"持刀时绝伦、回避性能+2。\r\n收刀时红血和耐力回复加快。\r\n普通拔刀、收刀加速。",
    sections: sections!(
        "持刀时耐力消耗减半、回避性能+2。\r\n收刀时红血回复4倍、自然回耐2倍。",
        "随实际持刀状态切换，同类取高档。\r\n普通拔刀、收刀提速至约1.33倍。",
        "25耐力可连滚两次。拔刀攻击和\r\n勇气纳刀不加速，强走免耗仍有效。",
    ),
};

pub(super) const EVASION: Skill = Skill::passive(64, 178, &[Source::Resistance], |event| {
    if let Event::Evasion { actor, grant } = event
        && unsafe { local(actor) }
    {
        grant.grant();
    }
});

pub(super) const STAMINA_RECOVERY: Skill =
    Skill::passive(143, 356, &[Source::Resistance], |event| {
        if let Event::RecoverySkill {
            actor,
            skill: 160,
            grant,
        } = event
            && unsafe { local(actor) }
        {
            grant.grant();
        }
    });

pub(super) const RECOVERY: Skill = Skill::passive(7, 28, &[Source::Resistance], |event| {
    if let Event::RecoverySkill {
        actor,
        skill: 213..=216,
        grant,
    } = event
        && unsafe { local(actor) }
    {
        grant.grant();
    }
});
