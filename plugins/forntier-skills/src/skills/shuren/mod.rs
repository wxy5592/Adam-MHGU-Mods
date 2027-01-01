//! T222 / E528. The owner grants Focus and Martial King to themselves.
//! Friendly reactions instead depend on the attacking peer's advertised state.
use super::{
    Skill,
    events::{Event, Source, Subscription},
};
use mhgu_sdk::weapon::style::{hunter, remote::Roster};

pub(super) mod kick;
mod peer;

pub(super) const SKILL: Skill = Skill {
    system_id: 222,
    effect_id: 528,
    children: &[302, 359],
    install: None,
    events: Some(Subscription::new(
        &[
            Source::CollisionStart,
            Source::Incoming,
            Source::Unguarded,
            Source::SendStats,
            Source::ReceiveStats,
        ],
        on_event,
    )),
    changed: Some(peer::changed),
};

pub(super) const FIRST: Skill = Skill {
    effect_id: 527,
    children: &[303, 219],
    events: None,
    changed: None,
    ..SKILL
};
pub(super) const FOCUS_ONE: Skill = Skill::passive(128, 303, &[Source::Resistance], |event| {
    if let Event::FocusOne { actor, grant } = event
        && unsafe { local(actor) }
    {
        grant.grant()
    }
});
pub(super) const MARTIAL: Skill = Skill::passive(91, 219, &[Source::HandAttack], |event| {
    if let Event::HandAttack {
        actor,
        contact,
        flags,
    } = event
        && unsafe { local(actor) }
    {
        unsafe { kick::ordinary(actor, contact, flags) }
    }
});
pub(super) const MENU: super::MenuEntry = super::MenuEntry {
    effect_id: SKILL.effect_id,
    bit: 4,
    name: c"手练+2",
    help: c"集中+2、格斗王。收刀踢击变为回旋踢，\r\n冲刺时飞踢。攻击不打断队友的动作。\r\n队友也需安装本插件，仍可救援。",
    sections: sections!(
        "集中+2、格斗王。回旋踢动作值15，\r\n飞踢动作值25。攻击不打断队友动作。",
        "收刀时出回旋踢，冲刺时出飞踢。\r\n保护队友需双方安装，攻击者开启。",
        "集中和踢击强化仅对自己生效。\r\n队友仍可防御，也能被攻击解除异常。",
    ),
};

unsafe fn read<T: Copy>(base: u32, offset: u32) -> T {
    unsafe { ((base + offset) as *const T).read() }
}

unsafe fn local(actor: u32) -> bool {
    unsafe {
        actor != 0
            && hunter::local() == Some(actor)
            && read::<u8>(actor, 5068) & 13 == 1
            && hunter::is_quest(actor)
    }
}

pub(super) const FOCUS: Skill = Skill::passive(128, 302, &[Source::Resistance], |event| {
    if let Event::ChargeSkill { actor, focus } = event
        && unsafe { local(actor) }
    {
        focus.grant();
    }
});

pub(super) const MARTIAL_KING: Skill = Skill {
    system_id: 91,
    effect_id: 359,
    children: &[],
    install: None,
    events: Some(Subscription::new(
        &[Source::HandAttack, Source::CollisionStart],
        martial,
    )),
    changed: None,
};

unsafe fn martial(event: Event<'_>) {
    unsafe {
        match event {
            Event::HandAttack {
                actor,
                contact,
                flags,
            } => {
                if (MARTIAL_KING.enabled() && local(actor)) || peer::enabled(actor) {
                    kick::start(actor, contact, flags);
                }
            }
            Event::CollisionStart { .. } if MARTIAL_KING.enabled() => {
                if let Some(roster) = Roster::current()
                    && local(roster.local())
                {
                    kick::tick(roster.local());
                }
            }
            _ => {}
        }
    }
}

// Only E528 grants party protection and advertises the E528 network marker.
unsafe fn on_event(event: Event<'_>) {
    unsafe {
        match event {
            Event::SendStats { actor, packet } => peer::send(actor, packet),
            Event::ReceiveStats { slot, packet } => peer::receive(slot as usize, packet),
            Event::CollisionStart { .. } => peer::tick(Roster::current().as_ref()),
            Event::Incoming {
                actor,
                contact,
                kind,
                ..
            } => peer::remember(actor, contact, kind),
            Event::Unguarded {
                actor,
                kind,
                protection,
                ..
            } => {
                if peer::consume(actor, kind) {
                    protection.grant();
                }
            }
            _ => {}
        }
    }
}
