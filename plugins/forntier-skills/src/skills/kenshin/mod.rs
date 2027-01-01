//! T200 / E525. PC type-1 rows 231..=234, in source order.
use super::{
    Skill, equipment,
    events::{Event, Source, Subscription},
};
use mhgu_sdk::{
    combat::collision::{hurt::MonsterSpawn, scene_frames},
    sync::Shared,
    weapon::style::hunter,
};

pub(super) const SKILL: Skill = Skill {
    system_id: 200,
    effect_id: 525,
    children: &[33, 293, 368, 38],
    install: None,
    events: Some(Subscription::new(
        &[
            Source::Resistance,
            Source::Sharpness,
            Source::CollisionStart,
        ],
        polish,
    )),
    changed: Some(clear),
};

pub(super) const FIRST: Skill = Skill {
    effect_id: 492,
    children: &[33, 31, 367],
    events: None,
    changed: None,
    ..SKILL
};
pub(super) const SECOND: Skill = Skill {
    effect_id: 493,
    children: &[33, 293, 368],
    ..FIRST
};
pub(super) const RAZOR_ONE: Skill = Skill::passive(15, 31, &[Source::Sharpness], |event| {
    if let Event::SharpnessLoss {
        actor,
        loss,
        fixed: false,
    } = event
        && loss.get() < -1
        && unsafe { live(actor) }
        // 2AD320..2AD394 will halve this debit if any native source is present.
        && ![85, 268, 286, 303, 278, 296]
            .into_iter()
            .any(|id| unsafe { hunter::has_skill(actor, id) })
    {
        loss.set(loss.get() / 2);
    }
});
pub(super) const SWORD_ONE: Skill = Skill::passive(147, 367, &[Source::Resistance], |event| {
    if let Event::BladeSkill {
        actor,
        skill: 87 | 88,
        grant,
        ..
    } = event
        && unsafe { live(actor) }
    {
        grant.grant()
    }
});
pub(super) const MENU: super::MenuEntry = super::MenuEntry {
    effect_id: SKILL.effect_id,
    bit: 6,
    name: c"剑神+3",
    help: c"匠+2、业物+2、剑术+2、高速磨刀。\r\n近战不弹刀，追加一次20%威力的攻击。\r\n磨刀回满斩味，15秒内不消耗斩味。",
    sections: sections!(
        "匠+2、业物+2、剑术+2、高速磨刀。\r\n近战不弹刀，追加一次20%威力的攻击。",
        "近战命中时追加第二击，不额外耗斩。\r\n磨刀完成后回满斩味，15秒内不耗斩。",
        "仅限自己带斩味的近战武器。\r\n双持时两把刀分别计算斩味上限。",
    ),
};

unsafe fn read<T: Copy>(base: u32, offset: u32) -> T {
    unsafe { ((base + offset) as *const T).read() }
}

// Equipment construction can precede the initial HP and sharpness writes.
unsafe fn equipped(actor: u32) -> bool {
    unsafe {
        actor != 0
            && hunter::local() == Some(actor)
            && read::<u8>(actor, 5068) & 13 == 1
            && hunter::is_quest(actor)
            && equipment::blade(actor)
    }
}

// 275A30 selects separate Prowler equipment. In the village the local
// hunter has a cEquip, but no initialized quest HP or sharpness fields.
unsafe fn village_melee(actor: u32) -> bool {
    unsafe {
        let manager = read::<u32>(forge::mem::text_addr(), 0x1885b58);
        manager != 0
            && read::<u8>(manager, 40028) == 0
            && !hunter::is_quest(actor)
            && equipment::blade(actor)
    }
}

unsafe fn live(actor: u32) -> bool {
    unsafe { equipped(actor) && hunter::is_alive(actor) && read::<i32>(actor, 10104) > 0 }
}

// Optional paired-weapons service. Only GU's game thread borrows the API.
#[repr(C)]
struct PairedSharpness {
    refresh: unsafe extern "C" fn(u32, i32),
    is_detail: extern "C" fn(u32) -> bool,
}

unsafe fn paired() -> Option<&'static PairedSharpness> {
    unsafe {
        mhgu_sdk::service::find_on_game_thread::<PairedSharpness>(
            c"paired::SharpnessV1",
            u32::from_le_bytes(*b"PSH1"),
        )
    }
}

// E033: E1EEC and both 5859F4 widgets query ID 83 via E0DA0.
static CHECKED: Shared<Option<Owner>> = Shared::new(None);

pub(super) const HANDICRAFT: Skill = Skill {
    changed: Some(refresh),
    ..Skill::passive(
        32,
        33,
        &[Source::Equipment, Source::CollisionStart],
        handicraft,
    )
};

unsafe fn handicraft(event: Event<'_>) {
    unsafe {
        match event {
            Event::EquipmentSkill {
                calc,
                skill: 83,
                detail_record,
                pause_copy,
                grant,
                ..
            } => {
                let Some(actor) = hunter::local() else {
                    return;
                };
                if !equipped(actor) && !village_melee(actor) {
                    return;
                }
                // 674880 passes a temporary cEquip to 57F468, but keeps
                // the original weapon record from DF814(local + 4, 0).
                let eq = read::<u32>(actor, 5060);
                if eq + 4 == calc
                    || detail_record == Some(eq + 24)
                    // 26E600 copies the 26FD90 owner and E175C's seven
                    // equipment indices. Exclude other hunters and previews.
                    || (pause_copy
                        && read::<u32>(calc, 1288) == actor
                        && read::<[u16; 7]>(calc, 4) == read::<[u16; 7]>(eq, 8)
                        && matches!(equipment::local_kind(actor), Some(16..=18)))
                    || (hunter::equipped_weapon(actor) == Some(11)
                        && paired().is_some_and(|api| (api.is_detail)(calc)))
                {
                    grant.grant();
                }
            }
            Event::CollisionStart { .. } => {
                // 29B7D4 can run before the local hunter or FSK1 is ready.
                // Check once per live owner even when the main hand is capped.
                let current = hunter::local().and_then(|a| equipment_owner(a));
                if CHECKED.with(|last| core::mem::replace(last, current)) != current
                    && let Some(who) = current
                {
                    recalculate(who.actor);
                }
            }
            _ => {}
        }
    }
}

fn refresh() {
    unsafe {
        let actor = hunter::local();
        let current = actor.and_then(|a| equipment_owner(a));
        CHECKED.with(|last| *last = current);
        if let Some(actor) = actor {
            if live(actor) {
                recalculate(actor);
            } else if village_melee(actor) {
                recalculate_rank(read(actor, 5060));
            }
        }
    }
}

unsafe fn recalculate_rank(eq: u32) -> i16 {
    unsafe {
        let recalc: unsafe extern "C" fn(u32) -> u32 =
            core::mem::transmute(forge::mem::text_addr() + 0xe1eec);
        recalc(eq + 4);
        read(eq, 828)
    }
}

unsafe fn recalculate(actor: u32) {
    unsafe {
        let old = read::<i32>(actor, 10104);
        let points = read::<i32>(actor, 10100);
        // Recompute from the base row and all native skills on both transitions.
        let rank = recalculate_rank(read(actor, 5060));
        if !(0..=12).contains(&rank) {
            return;
        }
        let maximum = 150 + 25 * i32::from(rank);
        if old != maximum {
            ((actor + 10104) as *mut i32).write(maximum);
            // Growing adds the unlocked segment. Shrinking only clips the
            // points above the new cap, never charging for wear a second time.
            let value = if points > 0 && maximum > old {
                points + (maximum - old)
            } else {
                points.min(maximum)
            };
            hunter::set_sharpness_points(actor, value);
        }
        if hunter::equipped_weapon(actor) == Some(11)
            && let Some(api) = paired()
        {
            (api.refresh)(actor, points);
        }
        trace!(
            "kenshin handicraft actor={:x} max={} -> {}",
            actor, old, maximum
        );
    }
}

// 818431FE halves first, clamps to at least one, then rolls for a one-point
// cost. GU 2AD398 rolls before halving, so normalize -2/-3 to -1 on entry.
// The query short-circuits native Razor Sharp and its several composite IDs.
pub(super) const RAZOR: Skill = Skill::passive(
    15,
    293,
    &[Source::Sharpness, Source::Resistance],
    |event| unsafe {
        match event {
            Event::SharpnessLoss {
                actor,
                loss,
                fixed: false,
            } if matches!(loss.get(), -3 | -2) && live(actor) => loss.set(-1),
            Event::BladeSkill {
                actor,
                skill: 85,
                caller: 0x2ad32c,
                grant,
            } if live(actor) => grant.grant(),
            _ => {}
        }
    },
);

pub(super) const SPEED: Skill = Skill::passive(45, 38, &[Source::Resistance], |event| {
    if let Event::BladeSkill {
        actor,
        skill,
        caller,
        grant,
    } = event
        && matches!((skill, caller), (81, 0x2d670c) | (82, 0x2d6828 | 0x2d6a0c))
        && unsafe { live(actor) }
    {
        grant.grant();
    }
});

// Same gate as GU 176AD0 -> 178030. Exclude shells, projectiles,
// fixed explosions and synthetic taps before requesting either display or damage.
unsafe fn sword_contact(contact: u32) -> bool {
    unsafe {
        read::<u8>(contact, 16) == 0
            && read::<u8>(contact, 109) == 1
            && read::<u32>(contact, 48) & 0x20 != 0
            && read::<i16>(contact, 56) > 0
            && !matches!(read::<u8>(contact, 58), 29 | 66)
    }
}

pub(super) const SWORD: Skill = Skill {
    system_id: 147,
    effect_id: 368,
    children: &[],
    install: None,
    changed: None,
    events: Some(
        Subscription::active(&[Source::Resistance, Source::Contact], |event| unsafe {
            match event {
                // 2A87A8 and BladeDeflectionV1 both query 87.
                Event::BladeSkill {
                    actor,
                    skill: 87 | 88,
                    grant,
                    ..
                } if live(actor) => grant.grant(),
                Event::BeforeStrike {
                    contact,
                    merge_followup,
                    ..
                } if sword_contact(contact) && !crate::menu::separate_numbers(525) => {
                    merge_followup.set(true);
                }
                Event::FollowUp {
                    contact,
                    target,
                    scale,
                } => {
                    if !sword_contact(contact) {
                        return;
                    }
                    let actor = read::<u32>(contact, 12);
                    if live(actor) && MonsterSpawn::from_damage_target(actor, target).is_some() {
                        scale.set(Some(20));
                    }
                }
                _ => {}
            }
        })
        .with_optional(Source::DamageTotal)
        .with_optional(Source::PartReport)
        .with_optional(Source::DamageRoll),
    ),
};

#[derive(Clone, Copy, PartialEq)]
struct Owner {
    actor: u32,
    equipment: u32,
    weapon: u8,
    slot: usize,
    quest: u32,
}

unsafe fn equipment_owner(actor: u32) -> Option<Owner> {
    unsafe {
        let manager = read::<u32>(forge::mem::text_addr(), 0x188ad90);
        if manager == 0 || !live(actor) || read::<u8>(actor, 4) == 0 {
            return None;
        }
        let quest = read::<u32>(manager, 164);
        if quest == 0 {
            return None;
        }
        Some(Owner {
            actor,
            equipment: read(actor, 5060),
            weapon: hunter::equipped_weapon(actor)?,
            slot: crate::menu::slot()?,
            quest,
        })
    }
}

unsafe fn owner(actor: u32) -> Option<Owner> {
    unsafe {
        let mut who = equipment_owner(actor)?;
        who.weapon = equipment::local_kind(actor)?;
        Some(who)
    }
}

static POLISH: Shared<Option<(Owner, f32)>> = Shared::new(None);

pub(super) unsafe fn polished(actor: u32) -> bool {
    if super::direct::rank(MENU.effect_id) == Some(SKILL.effect_id) && unsafe { owner(actor) }.is_some() {
        return true;
    }
    POLISH.with(|p| *p).is_some_and(|(who, _)| who.actor == actor && unsafe { owner(actor) } == Some(who))
}

fn clear() {
    POLISH.with(|p| *p = None);
}

unsafe fn polish(event: Event<'_>) {
    if !SKILL.enabled() {
        if matches!(event, Event::CollisionStart { .. }) {
            clear();
        }
        return;
    }
    unsafe {
        match event {
            // Only the successful whetstone commit calls 89 here. Leave GU's
            // own Protective Polish flag and duration entirely under GU control.
            Event::BladeSkill {
                actor,
                skill: 89,
                caller: 0x2d6898,
                ..
            } => {
                if let Some(who) = owner(actor) {
                    let max = read::<i32>(actor, 10104);
                    if read::<i32>(actor, 10100) < max {
                        hunter::restore_sharpness(actor, max as u16);
                        if read::<i32>(actor, 10100) < max {
                            return;
                        }
                        ((actor + 10704) as *mut u32).write(0);
                    }
                    POLISH.with(|p| *p = Some((who, 900.)));
                    trace!("kenshin polish actor={:x} frames=900", actor);
                }
            }
            Event::CollisionStart { .. } if POLISH.with(|p| p.is_some()) => {
                let current = hunter::local().and_then(|a| owner(a));
                let dt = scene_frames();
                POLISH.with(|p| {
                    if let Some((who, remaining)) = p {
                        *remaining -= dt;
                        if Some(*who) != current || *remaining <= 0. {
                            *p = None
                        }
                    }
                });
            }
            Event::SharpnessLoss { actor, loss, .. } => {
                if polished(actor)
                {
                    loss.set(0);
                }
            }
            _ => {}
        }
    }
}
