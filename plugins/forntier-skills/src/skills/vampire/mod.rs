//! T183. E460/E461 share a single local, quest-bound attack accumulator.
use super::{
    MenuEntry, Skill,
    buildup::{Owner, attacker},
    equipment,
    events::{Event, Source, Subscription},
};
use mhgu_sdk::{
    combat::collision::hurt::MonsterSpawn,
    sync::Shared,
    weapon::style::{hunter, particle},
};

pub(super) const MENU: MenuEntry = MenuEntry {
    bit: 38,
    effect_id: 461,
    name: c"吸血",
    help: c"武器命中时有机会回复体力并累积物攻。\r\n受击扣血后清空物攻加成。",
    sections: sections!(
        "每次成功增加物攻3至7，最多80。\r\n满血也能累积，收刀保留。",
        "每段有效伤害分别判定。\r\n受击扣血、力尽或换武器时清空。",
        "只影响本人，双刀鬼人化也能回复。\r\n反射、爆桶和环境伤害不触发。"
    ),
};

const fn node<const E: u16>() -> Skill {
    Skill {
        system_id: 183,
        effect_id: E,
        children: &[],
        install: None,
        changed: Some(changed),
        events: Some(Subscription::active(
            &[
                Source::Contact,
                Source::DamageTotal,
                Source::CollisionStart,
                Source::Stats,
                Source::Unguarded,
                Source::Health,
            ],
            apply::<E>,
        )),
    }
}
pub(super) const ONE: Skill = node::<460>();
pub(super) const TWO: Skill = node::<461>();

// PC 0xAA4 +0 -> 14 halfwords, +4 cap, +30 Q016 probability bonus.
const GAIN: [i16; 14] = [7, 4, 5, 4, 4, 3, 3, 4, 5, 4, 4, 3, 4, 6];
const CAP: i16 = 80;
#[derive(Clone, Copy)]
struct Run {
    owner: Owner,
    bonus: i16,
    pending: bool,
}

static RUN: Shared<Option<Run>> = Shared::new(None);

pub(super) fn running() -> bool {
    RUN.with(|s| s.is_some())
}

pub(super) fn reset() {
    RUN.with(Option::take);
}

pub(crate) fn changed() {
    if RUN.with(Option::take).is_some() {
        equipment::request_refresh();
    }
}

#[cfg(skill_fx)]
pub(crate) static BANK: particle::Bank = particle::Bank::new_async(
    cr"effect\frontier_vampire\particles",
    include_bytes!(concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/target/skills-fx/vampire.bin"
    )),
);

#[cfg(skill_fx)]
pub(crate) unsafe fn play(actor: u32, variant: u16) {
    unsafe {
        if variant < 2
            && hunter::in_displayed_area(actor)
            && let Some(parent) = particle::parent(actor)
        {
            BANK.emit(
                variant as usize,
                particle::Anchor::Joint {
                    parent,
                    joint: 2,
                    offset: None,
                },
            );
        }
    }
}

unsafe fn receive<const E: u16>(owner: Owner, amount: u16) {
    // 816F1DF4. Only promotion beyond E461 satisfies Q016.
    let (chance, percent, cap) = if E == 460 {
        (60, 3, 20)
    } else if crate::menu::selected_rank(&MENU) + crate::menu::boost(13) > 2 {
        (100, 5, 30)
    } else {
        (80, 5, 30)
    };
    if chance < 100 && unsafe { particle::random_u32() } % 100 >= chance {
        return;
    }
    let hp = (i32::from(amount) * percent / 100).clamp(1, cap);
    let actor = owner.actor;
    unsafe {
        let recover: unsafe extern "C" fn(u32, i32, u32) -> u32 =
            core::mem::transmute(forge::mem::text_addr() + 0x2a451c);
        recover(actor, hp, 0);
        let direct = super::direct::active(MENU.effect_id);
        let _variant = RUN.with(|run| {
            // Keep GU's current snapshot intact through the sword follow-up.
            let previous = run.filter(|s| s.owner == owner);
            let old = previous.map_or(0, |s| s.bonus);
            let bonus = if direct {
                CAP
            } else {
                (old + GAIN[owner.weapon]).min(CAP)
            };
            *run = Some(Run {
                owner,
                bonus,
                pending: old != bonus || previous.is_some_and(|s| s.pending),
            });
            u16::from(bonus == CAP)
        });
        #[cfg(skill_fx)]
        {
            play(actor, _variant);
            super::events::party::visuals::pulse(actor, 461, true, _variant);
        }
    }
}

// 45FEA0 and 46034C share the first shell class. 460B80 and 467D54
// use two others. A player-placed bomb also has a local projectile owner.
unsafe fn weapon_contact(contact: u32) -> bool {
    unsafe {
        match *((contact + 16) as *const u8) {
            0 => true,
            2 => {
                let shell = *((contact + 12) as *const u32);
                if shell == 0 {
                    return false;
                }
                let class = (*(shell as *const u32)).wrapping_sub(forge::mem::text_addr());
                !matches!(class, 0x175ee8c | 0x175eff0 | 0x175fb08)
            }
            _ => false,
        }
    }
}

unsafe fn apply<const E: u16>(event: Event<'_>) {
    unsafe {
        match event {
            Event::DamageTotal { hit, observe, .. } => {
                let c = hit.contact;
                // Direct hunter contacts and hunter-owned weapon projectiles.
                if *((c + 58) as *const u8) != 29
                    && let Some(actor) = attacker(c)
                    && hunter::local() == Some(actor)
                    && weapon_contact(c)
                {
                    observe.grant();
                }
            }
            Event::Dealt { hit, amount } => {
                if let Some(actor) = attacker(hit.contact)
                    && let Some(owner) = Owner::current(actor)
                    && MonsterSpawn::from_damage_target(actor, hit.target).is_some()
                {
                    receive::<E>(owner, amount);
                }
            }
            Event::Stats { actor, modifiers } => {
                if let Some(Run { owner, bonus, .. }) = RUN.with(|s| *s)
                    && Owner::current(actor) == Some(owner)
                {
                    modifiers.add_attack(bonus);
                }
            }
            Event::CollisionStart { .. } => {
                // Seed only the attack accumulator. Healing and its flash still
                // require an accepted hit and the selected rank's normal roll.
                if super::direct::active(MENU.effect_id)
                    && let Some(owner) = hunter::local().and_then(|a| Owner::current(a))
                {
                    RUN.with(|run| {
                        if run.is_none_or(|s| s.owner != owner || s.bonus != CAP) {
                            *run = Some(Run { owner, bonus: CAP, pending: true });
                        }
                    });
                }
                if let Some(run) = RUN.with(|s| *s) {
                    let actor = run.owner.actor;
                    if Owner::current(actor) != Some(run.owner) {
                        changed();
                        equipment::finish_changes();
                    } else if run.pending {
                        RUN.with(|s| s.as_mut().map(|r| r.pending = false));
                        equipment::refresh(actor);
                    }
                }
            }
            Event::DamageSettled {
                actor,
                lost_hp: true,
                ..
            }
            | Event::ChipLost { actor }
                if RUN.with(|s| s.is_some_and(|r| r.owner.actor == actor))
                    && !(super::direct::active(MENU.effect_id) && hunter::is_alive(actor)) =>
            {
                changed();
                equipment::finish_changes();
            }
            _ => {}
        }
    }
}
