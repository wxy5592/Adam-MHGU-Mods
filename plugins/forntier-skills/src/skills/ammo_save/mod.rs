//! T180. 81209016 keeps one sequence for all ammunition on the same hunter.
use super::{
    MenuEntry, Skill,
    buildup::Owner,
    events::{Event, Source, Subscription},
};
use mhgu_sdk::sync::Shared;

pub(super) const MENU: MenuEntry = MenuEntry {
    bit: 39,
    effect_id: 454,
    name: c"弹丸节约术",
    help: c"弩射击时有机会保留装填和携带弹药。\r\n弓射击时有机会保留瓶。",
    sections: sections!(
        "连续8次未节约后，下次必定节约。\r\n随后两次按特殊概率判定，再重新计数。",
        "轻弩速射按每次实际耗弹判定。\r\n重弩蹲射成功时也保留剩余发数。",
        "只影响自己的弩弹和弓瓶。\r\n与弹药节约共用一次判定。",
    ),
};

const SOURCES: &[Source] = &[Source::AmmoLoad, Source::Resistance, Source::CollisionStart];

const fn node<const E: u16>() -> Skill {
    Skill {
        system_id: 180,
        effect_id: E,
        children: &[],
        install: None,
        changed: Some(reset),
        // E453 keeps the shared sequence clean even while a melee weapon
        // suppresses both menu roots. Only the effective E receives a roll.
        events: Some(if E == 453 {
            Subscription::new(SOURCES, apply::<E>)
        } else {
            Subscription::active(SOURCES, apply::<E>)
        }),
    }
}

pub(super) const SKILLS: [Skill; 2] = [node::<453>(), node::<454>()];

#[derive(Clone, Copy)]
struct Sequence {
    owner: Owner,
    rates: (u32, u32),
    count: u8,
}

static RUN: Shared<Option<Sequence>> = Shared::new(None);

pub(super) fn running() -> bool {
    RUN.with(|s| s.is_some())
}

pub(crate) fn reset() {
    RUN.with(Option::take);
    super::events::ammo::clear();
    #[cfg(skill_fx)]
    super::ranged_fx::clear_hud();
}

// PC 0x648 +83/+84 = 8/11. A normal success resets the counter. The two
// checks after the guaranteed save advance on both success and failure.
fn roll(owner: Owner, rates: (u32, u32), value: u32) -> bool {
    RUN.with(|state| {
        let n = state
            .filter(|s| s.owner == owner && s.rates == rates)
            .map_or(0, |s| s.count);
        let (saved, count) = match n {
            8 => (true, 9),
            9 | 10 => (value < rates.1, if n == 10 { 0 } else { 10 }),
            _ if value < rates.0 => (true, 0),
            _ => (false, n + 1),
        };
        *state = Some(Sequence {
            owner,
            rates,
            count,
        });
        saved
    })
}

unsafe fn apply<const E: u16>(event: Event<'_>) {
    match event {
        Event::CollisionStart { .. } if E == 453 => {
            if let Some(run) = RUN.with(|s| *s)
                && unsafe { Owner::current(run.owner.actor) } != Some(run.owner)
            {
                reset();
            }
        }
        Event::AmmoSave {
            actor,
            item,
            roll: value,
            grant,
        } => {
            if E == 453 && !SKILLS[0].enabled() {
                return;
            }
            let Some(owner) = (unsafe { Owner::current(actor) }) else {
                return;
            };
            if !matches!(
                (owner.raw, item),
                (4 | 6, 100..=204 | 253) | (10, 208..=218 | 254)
            ) {
                return;
            }
            // +86..+96. Q019 is reached only after promotion past E454.
            let rates = if E == 453 {
                (15, 20)
            } else if crate::menu::selected_rank(&MENU) + crate::menu::boost(16) > 2 {
                (47, 90)
            } else {
                (30, 60)
            };
            if super::direct::active(MENU.effect_id) || roll(owner, rates, value) {
                grant.grant();
                #[cfg(skill_fx)]
                unsafe {
                    super::ranged_fx::saved(actor, item)
                };
            } else {
                #[cfg(skill_fx)]
                super::ranged_fx::clear_hud();
            }
        }
        _ => {}
    }
}
