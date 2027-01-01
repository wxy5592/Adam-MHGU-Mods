//! MHF-Z T206 / E501. PC rows 335..352. Only 180 and 33 are type-1 edges.
use super::{
    Skill, equipment,
    events::{Event, Hit, Source, Subscription, party::FUTAI},
};
use mhgu_sdk::{
    sync::Shared,
    weapon::style::{hunter, remote::Roster},
};

pub(super) const MENU: super::MenuEntry = super::MenuEntry {
    effect_id: 501,
    bit: 12,
    name: c"不退之构",
    help: c"攻击力+100，会心率+100%。\r\n强化会心、肉质、斩味及火事场力。\r\n根性、猫饭根性和真根性失效。",
    sections: sections!(
        "攻击力+100，会心率+100%。\r\n正会心1.50倍，物理肉质+5。",
        "开启即生效。体力1至40时防御+30，\r\n攻击力1.5倍，轻弩和重弩1.3倍。",
        "属性肉质+5至15，近战匠+2。\r\n所有根性失效，含熟练和猫饭。",
    ),
};

pub(super) const SKILL: Skill = Skill {
    system_id: 206,
    effect_id: 501,
    children: &[180, 33],
    install: None,
    changed: Some(changed),
    events: Some(Subscription::new(
        &[
            Source::Stats,
            Source::Equipment,
            Source::Health,
            Source::Critical,
            Source::Contact,
            Source::PhysicalRow,
            Source::ShotRow,
            Source::ElementRow,
            Source::CollisionStart,
            Source::SendStats,
            Source::ReceiveStats,
        ],
        apply,
    )),
};

pub(super) const HEROICS: Skill = Skill {
    system_id: 65,
    effect_id: 180,
    children: &[],
    install: None,
    changed: Some(equipment::request_refresh),
    events: Some(Subscription::new(
        &[Source::Stats, Source::Equipment, Source::CollisionStart],
        heroics,
    )),
};

pub(super) const HEROICS_ONE: Skill = Skill {
    effect_id: 179,
    events: Some(Subscription::new(
        &[Source::Stats, Source::Equipment, Source::CollisionStart],
        heroics_one,
    )),
    ..HEROICS
};

unsafe fn read<T: Copy>(addr: u32, off: u32) -> T {
    unsafe { ((addr + off) as *const T).read() }
}

unsafe fn local(a: u32) -> bool {
    unsafe {
        a != 0
            && hunter::local() == Some(a)
            && read::<u8>(a, 5068) & 13 == 1
            && read::<u8>(a, 4) != 0
            && read::<u32>(a, 5060) != 0
            && hunter::is_quest(a)
            && hunter::is_alive(a)
            && equipment::local_kind(a)
                .and_then(equipment::frontier_row)
                .is_some()
    }
}

unsafe fn active(a: u32) -> bool {
    unsafe { SKILL.enabled() && local(a) }
}

unsafe fn owner(calc: u32) -> Option<u32> {
    unsafe {
        let a = hunter::local()?;
        (local(a) && (calc == read::<u32>(a, 5060) + 4 || read::<u32>(calc, 1288) == a))
            .then_some(a)
    }
}

unsafe fn triggered(a: u32, attack: bool) -> bool {
    let hp = unsafe { read::<i16>(a, 5078) };
    hp > 0 && (hp <= 40 || super::direct::heroics(if attack { 180 } else { 179 }))
}

#[cfg(skill_fx)]
pub(super) unsafe fn heroics_icon(actor: u32) -> bool {
    unsafe {
        (triggered(actor, true) && HEROICS.enabled() || triggered(actor, false) && HEROICS_ONE.enabled())
            && local(actor)
    }
}

type Previous = Shared<Option<(u32, u32)>>;

unsafe fn heroics_one(event: Event<'_>) {
    static LAST: Previous = Shared::new(None);
    // A forced +1 at high HP must not activate a separately equipped +2.
    let enabled = HEROICS_ONE.enabled()
        && (!HEROICS.enabled()
            || super::direct::heroics(179)
                && unsafe { hunter::local().is_some_and(|a| !triggered(a, true)) });
    unsafe { low_health(event, &LAST, enabled, false) }
}

unsafe fn heroics(event: Event<'_>) {
    static LAST: Previous = Shared::new(None);
    unsafe { low_health(event, &LAST, HEROICS.enabled(), true) }
}

unsafe fn low_health(event: Event<'_>, last: &Previous, enabled: bool, attack: bool) {
    unsafe {
        match event {
            Event::CollisionStart { .. } => {
                let actor = hunter::local().filter(|&a| enabled && local(a));
                let next = actor.filter(|&a| triggered(a, attack)).map(|a| (a, read::<u32>(a, 5060)));
                if last.with(|v| core::mem::replace(v, next)) != next
                    && let Some(a) = actor
                {
                    equipment::refresh(a);
                }
            }
            Event::EquipmentSkill {
                calc,
                caller,
                suppress,
                ..
            } if enabled
                && (matches!(caller, 0xe3270..=0xe32d4)
                    || attack && matches!(caller, 0xe2af0..=0xe2b2c))
                && owner(calc).is_some_and(|a| triggered(a, attack)) => suppress.grant(),
            Event::Stats { actor, modifiers }
                if enabled && local(actor) && triggered(actor, attack) =>
            {
                modifiers.add_defense(30);
                if !attack {
                    return;
                }
                let factor: f32 = if matches!(equipment::local_kind(actor), Some(4 | 6)) {
                    1.3
                } else {
                    1.5
                };
                // E23C8 takes the native meal branch before equipment checks.
                let context = read::<u32>(read::<u32>(actor, 5060), 1296);
                let meal: unsafe extern "C" fn(u32, u32) -> u32 =
                    core::mem::transmute(forge::mem::text_addr() + 0x4d3a08);
                let food = read::<i16>(actor, 5078) <= 10 && context != 0 && meal(context, 18) == 1;
                modifiers.scale_attack(factor, if food { 1.35 } else { 1. });
            }
            _ => {}
        }
    }
}

fn changed() {
    FUTAI.changed();
    equipment::request_refresh();
}

// 470E70, 46C724 and 4793CC. Contact +82 is the impact band, not the
// affinity roll. Read the projectile's immutable type after a reload.
unsafe fn strike(hit: Hit) -> Option<(usize, bool)> {
    unsafe {
        let c = hit.contact;
        if read::<u8>(c, 109) != 1 || matches!(read::<u8>(c, 58), 29 | 66) {
            return None;
        }
        let shot = read::<u8>(c, 16) == 2;
        let a = match read::<u8>(c, 16) {
            0 if read::<u32>(c, 48) & 0x20 != 0 => read::<u32>(c, 12),
            2 if read::<u8>(c, 110) == 0 && read::<u32>(c, 48) & 0x18000 == 0 => {
                read::<u32>(c, 112)
            }
            _ => return None,
        };
        if a == 0 {
            return None;
        }
        let kind = if active(a) {
            equipment::local_kind(a)?
        } else if FUTAI.enabled(a) {
            hunter::equipped_weapon(a)?
        } else {
            return None;
        };
        let row = equipment::frontier_row(kind)?;
        let precise = if shot {
            let eligible = match kind {
                4 | 6 => {
                    matches!(read::<u8>(equipment::setup(a, c, 42)?, 8), 0..=5 | 9..=11 | 84..=86)
                }
                10 => {
                    equipment::setup(a, c, 52).or_else(|| equipment::setup(a, c, 53))?;
                    true
                }
                _ => return None,
            };
            eligible && read::<u8>(c, 82) == 12
        } else {
            false
        };
        Some((row, precise))
    }
}

unsafe fn apply(event: Event<'_>) {
    unsafe {
        match event {
            Event::Stats { actor, modifiers } if active(actor) => {
                modifiers.add_attack(100);
                modifiers.add_affinity(100);
            }
            // Suppress only the positive native Attack and Expert branches.
            // Composite skills keep their other checks, including weak spots.
            Event::EquipmentSkill {
                calc,
                caller,
                suppress,
                ..
            } if matches!(caller, 0xe2400..=0xe2464 | 0xe2c70 | 0xe2c84 | 0xe2d18 | 0xe4068..=0xe40b8 | 0xe4474 | 0xe4488 | 0xe44e0)
                && SKILL.enabled()
                && owner(calc).is_some() =>
            {
                suppress.grant()
            }
            Event::Lethal {
                actor,
                route: 0 | 2 | 5,
                disable_guts,
                ..
            } if SKILL.enabled() && super::components::local(actor) => disable_guts.grant(),
            Event::PositiveCritical {
                actor,
                contact,
                multiplier,
                native,
                flash,
            } if actor != 0
                && contact != 0
                && read::<u8>(contact, 58) != 66
                && (active(actor) || FUTAI.enabled(actor)) =>
            {
                multiplier.set(multiplier.get() + (1.5 - native).max(0.));
                flash.set(Some((501, 4)));
            }
            Event::PhysicalRow {
                hit,
                bonus,
                precise,
                ..
            } => {
                if let Some((_, band)) = strike(hit) {
                    bonus.set(bonus.get().saturating_add(5));
                    if band {
                        precise.grant();
                    }
                }
            }
            Event::ElementRow { hit, bonus } => {
                const ELEMENT: [u8; 14] = [15, 5, 15, 15, 15, 10, 10, 15, 15, 10, 5, 5, 15, 15];
                if let Some((row, _)) = strike(hit) {
                    bonus.set(bonus.get().saturating_add(ELEMENT[row]));
                }
            }
            Event::SendStats { actor, packet } => FUTAI.send(actor, packet, active(actor)),
            Event::ReceiveStats { slot, packet } => FUTAI.receive(slot as usize, packet),
            Event::CollisionStart { .. } => {
                let actor = hunter::local().filter(|&a| active(a));
                #[cfg(skill_fx)]
                {
                    static PREPARED: Shared<Option<(u32, u32)>> = Shared::new(None);
                    let visible = actor
                        .filter(|&a| hunter::in_displayed_area(a))
                        .map(|a| (a, read::<u32>(a, 5060)));
                    if PREPARED.with(|v| core::mem::replace(v, visible)) != visible
                        && visible.is_some()
                    {
                        super::garou::BANK.preload();
                    }
                }
                FUTAI.tick(Roster::current().as_ref(), actor.is_some());
            }
            _ => {}
        }
    }
}
