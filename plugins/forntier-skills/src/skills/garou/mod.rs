//! T116 断食 / E252. No passive E178 edge: evasion is conditional.
use super::{
    Skill, equipment,
    events::{Event, Source, Subscription, party::GAROU},
};
use mhgu_sdk::{
    sync::Shared,
    weapon::style::{hunter, remote::Roster},
};

pub(super) const SKILL: Skill = Skill {
    system_id: 116,
    effect_id: 252,
    children: &[],
    install: None,
    events: Some(Subscription::new(
        &[
            Source::CollisionStart,
            Source::Stats,
            Source::Resistance,
            Source::Critical,
            Source::SendStats,
            Source::ReceiveStats,
        ],
        on_event,
    )),
    changed: Some(changed),
};

pub(super) const FIRST: Skill = Skill {
    effect_id: 251,
    events: Some(Subscription::active(
        &[Source::Stats, Source::CollisionStart, Source::Resistance],
        |event| unsafe {
            match event {
                Event::Stats { actor, modifiers } if owner(actor).is_some() && eligible(actor) => {
                    modifiers.add_affinity(50)
                }
                Event::EvasionOne { actor, grant } if owner(actor).is_some() && eligible(actor) => {
                    grant.grant()
                }
                Event::CollisionStart { .. } => {
                    let new = hunter::local()
                        .filter(|&a| eligible(a))
                        .and_then(|a| owner(a));
                    if FIRST_ACTIVE.with(|last| core::mem::replace(last, new)) != new {
                        if let Some(a) = hunter::local() {
                            equipment::refresh(a)
                        }
                    }
                }
                _ => {}
            }
        },
    )),
    changed: Some(|| {
        FIRST_ACTIVE.with(|s| *s = None);
        equipment::request_refresh();
    }),
    ..SKILL
};
static FIRST_ACTIVE: Shared<Option<Owner>> = Shared::new(None);

pub(super) const MENU: super::MenuEntry = super::MenuEntry {
    effect_id: SKILL.effect_id,
    bit: 9,
    name: c"饿狼+2",
    help:
        c"耐力上限不超过25且无强走时，\r\n会心率+50%，回避性能+2。\r\n正会心倍率+0.10，可叠加超会心。",
    sections: sections!(
        "会心率+50%，回避性能+2。\r\n正会心倍率+0.10，可叠加超会心。",
        "耐力上限不超过25，且没有强走效果。\r\n只耗尽当前耐力无法发动。",
        "仅限自己的猎人，近战和弓弩均有效。\r\n不改变负会心和里会心的倍率。",
    ),
};

#[derive(Clone, Copy, PartialEq)]
struct Owner {
    actor: u32,
    quest: u32,
    equip: u32,
    slot: usize,
}

unsafe fn owner(actor: u32) -> Option<Owner> {
    unsafe {
        if actor == 0
            || hunter::local() != Some(actor)
            || *((actor + 5068) as *const u8) & 13 != 1
            || *((actor + 4) as *const u8) == 0
            || !hunter::is_quest(actor)
        {
            return None;
        }
        let world = *((forge::mem::text_addr() + 0x188ad90) as *const u32);
        if world == 0 {
            return None;
        }
        let quest = *((world + 164) as *const u32);
        let equip = *((actor + 5060) as *const u32);
        if quest == 0 || equip == 0 {
            return None;
        }
        Some(Owner {
            actor,
            quest,
            equip,
            slot: crate::menu::slot()?,
        })
    }
}

// GU stores six units per displayed point. Ignore an uninitialized capacity
// and never inspect current stamina (+5088) or modify its decay.
unsafe fn eligible(actor: u32) -> bool {
    unsafe {
        let value = |offset: u32| *((actor + offset) as *const f32);
        hunter::is_alive(actor)
            && value(5092) > 0.
            && (super::direct::active(MENU.effect_id)
                || (value(5092) <= 150. && value(10500) <= 0. && value(10768) <= 0.))
    }
}

#[cfg(skill_fx)]
pub(super) unsafe fn icon(actor: u32) -> bool {
    // The two ranks share case 3, including the rank without a critical flash.
    unsafe { eligible(actor) && (FIRST.enabled() || SKILL.enabled()) && owner(actor).is_some() }
}

unsafe fn active(actor: u32) -> bool {
    SKILL.enabled() && unsafe { owner(actor).is_some() && eligible(actor) }
}

// This only tracks refreshes. Every query rechecks the live conditions.
static LAST: Shared<Option<Owner>> = Shared::new(None);

fn changed() {
    let next = unsafe {
        hunter::local()
            .filter(|&a| active(a))
            .and_then(|a| owner(a))
    };
    LAST.with(|old| *old = next);
    GAROU.changed();
    equipment::request_refresh();
}

unsafe fn tick() {
    unsafe {
        let current = if SKILL.enabled() {
            hunter::local().and_then(|a| owner(a))
        } else {
            None
        };
        // Queue the two hit layers before the first critical, even if the
        // stamina threshold has not been reached yet. Never emit on activation.
        #[cfg(skill_fx)]
        {
            static PREPARED: Shared<Option<Owner>> = Shared::new(None);
            let visible = current.filter(|o| hunter::in_displayed_area(o.actor));
            if PREPARED.with(|last| core::mem::replace(last, visible)) != visible
                && visible.is_some()
            {
                BANK.preload();
            }
        }
        let next = current.filter(|o| eligible(o.actor));
        let old = LAST.with(|state| core::mem::replace(state, next));
        if old != next {
            GAROU.changed();
            if let Some(id) = current {
                trace!("garou active={} actor={:x}", next.is_some(), id.actor);
                equipment::refresh(id.actor);
            }
        }
        GAROU.tick(Roster::current().as_ref(), next.is_some());
    }
}

unsafe fn on_event(event: Event<'_>) {
    unsafe {
        match event {
            Event::CollisionStart { .. } => tick(),
            Event::SendStats { actor, packet } => GAROU.send(actor, packet, active(actor)),
            Event::ReceiveStats { slot, packet } => GAROU.receive(slot as usize, packet),
            Event::Stats { actor, modifiers } if active(actor) => modifiers.add_affinity(50),
            Event::Evasion { actor, grant } if active(actor) => grant.grant(),
            Event::PositiveCritical {
                actor,
                contact,
                multiplier,
                flash,
                ..
            } if actor != 0
                && contact != 0
                && *((contact + 58) as *const u8) != 66
                && (active(actor) || GAROU.enabled(actor)) =>
            {
                multiplier.set(multiplier.get() + 0.10);
                flash.set(Some((SKILL.effect_id, 3)));
            }
            _ => {}
        }
    }
}

#[cfg(skill_fx)]
use mhgu_sdk::weapon::style::particle::Bank;

#[cfg(skill_fx)]
pub(super) static BANK: Bank = Bank::new_async(
    cr"effect\frontier_garou\particles",
    include_bytes!(concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/target/skills-fx/garou.bin"
    )),
);

#[cfg(skill_fx)]
core::arch::global_asm!(".hidden garou_impact");
#[cfg(skill_fx)]
#[inline(never)]
#[unsafe(export_name = "garou_impact")]
pub(super) unsafe extern "C" fn impact(actor: u32, point: &[f32; 3]) {
    use mhgu_sdk::weapon::style::particle::Anchor;
    unsafe {
        if hunter::in_displayed_area(actor) && point.iter().all(|v| v.is_finite()) {
            BANK.emit(0, Anchor::World(*point, 0));
        }
    }
}
