//! 怪奇. PC combination rows 368..=370. All three effects can run alone.
use super::{
    Skill, equipment,
    events::{Event, Hit, Source, Subscription},
};
use mhgu_sdk::{combat::collision::hurt::MonsterSpawn, weapon::style::hunter};

pub(super) const SKILL: Skill = Skill {
    system_id: 220,
    effect_id: 522,
    children: &[495, 474, 71],
    install: None,
    events: None,
    changed: None,
};
pub(super) const MENU: super::MenuEntry = super::MenuEntry {
    effect_id: 522,
    bit: 7,
    name: c"怪奇",
    help: c"武器与异常弹瓶强化异常积蓄，\r\n单次积蓄减少，攻击力提高。\r\n同种毒、麻痹追击，睡眠肉质+10。",
    sections: sections!(
        "异常攻击必定积蓄，单次积蓄减少，\r\n攻击力提高。睡眠追击时物理肉质+10。",
        "毒或麻痹命中同种异常的目标时追伤。\r\n睡眠攻击需命中睡眠目标。",
        "适用于异常武器及对应的异常弹、瓶。\r\n爆破不追击，普通弹和普通箭不受影响。",
    ),
};

unsafe fn read<T: Copy>(p: u32, offset: u32) -> T {
    unsafe { ((p + offset) as *const T).read() }
}

unsafe fn local(actor: u32) -> bool {
    unsafe {
        actor != 0
            && hunter::local() == Some(actor)
            && hunter::is_quest(actor)
            && read::<u8>(actor, 5068) & 13 == 1
    }
}

pub(super) const BOOST: Skill = Skill {
    changed: Some(equipment::request_refresh),
    ..Skill::passive(
        47,
        71,
        &[Source::Stats, Source::Contact, Source::HandAttack],
        |event| unsafe {
            match event {
                Event::Stats { actor, modifiers } if local(actor) => modifiers.scale_status(1.125),
                Event::BeforeStrike {
                    contact,
                    factor,
                    status_phial,
                    ..
                } if status_phial || status_round(contact) => {
                    factor.set(factor.get() * 1.125);
                }
                _ => {}
            }
        },
    )
};

// GU 470E70, 4718CC, 11B7AF4. The projectile's setup persists after reload.
// Exclude bow shots using the weapon's own (already scaled) blast value.
unsafe fn status_round(c: u32) -> bool {
    unsafe {
        let bits = read::<u32>(c, 72);
        if !matches!(bits, 1 | 2 | 4 | 0x20000)
            || read::<u8>(c, 109) != 1
            || read::<u8>(c, 58) == 66
        {
            return false;
        }
        let actor = match read::<u8>(c, 16) {
            0 => read(c, 12),
            2 if read::<u8>(c, 110) == 0 => read(c, 112),
            _ => return false,
        };
        local(actor)
            && hunter::equipped_weapon(actor)
                .is_some_and(|weapon| equipment::status_round(actor, c, weapon, bits))
    }
}

// GU extension. Only the projectile's own family, owner, ammo/coating and
// status channel qualify. A weapon's inherent blast was converted in Stats.
unsafe fn shot_owner(c: u32) -> Option<u32> {
    unsafe {
        if read::<u8>(c, 16) != 2 || read::<u8>(c, 58) == 29 || !status_round(c) {
            return None;
        }
        let actor = read(c, 112);
        hunter::is_alive(actor).then_some(actor)
    }
}

fn convert(value: &core::cell::Cell<i16>, attack: &core::cell::Cell<i32>) {
    // 8192E24A / 8182FA72. Two separate truncations matter.
    let ratio = if crate::menu::boost(14) > 0 {
        0.42
    } else {
        0.38
    };
    let n = ((value.get() as f32 * ratio) as i16).max(1);
    value.set(n);
    let raw = ((n as f32 / 0.38) as i32 >> 2).max(1);
    attack.set(attack.get() + raw);
}

pub(super) const EXPERT: Skill = Skill {
    changed: Some(equipment::request_refresh),
    ..Skill::passive(
        190,
        474,
        &[
            Source::Stats,
            Source::AttributeRoll,
            Source::HandAttack,
            Source::Contact,
            Source::ShotRow,
        ],
        |event| unsafe {
            match event {
                Event::Stats { actor, modifiers } if local(actor) => modifiers.scale_status(1.),
                Event::StatusValue {
                    actor,
                    value,
                    attack,
                } if local(actor) => convert(value, attack),
                Event::ShotValue { hit, value, attack } if shot_owner(hit.contact).is_some() => {
                    convert(value, attack)
                }
                Event::AttributeRoll { actor, grant } | Event::PhialRoll { actor, grant }
                    if local(actor) && hunter::is_alive(actor) =>
                {
                    grant.grant()
                }
                _ => {}
            }
        },
    )
};

// PC C7A1BC / C7A1A0. GU uses the same mapping as E529.
fn correction(kind: u8) -> Option<(u32, u32)> {
    const POISON: [u32; 14] = [20, 1, 13, 13, 12, 1, 10, 11, 15, 10, 1, 10, 11, 12];
    const PARA: [u32; 14] = [10, 1, 10, 7, 7, 1, 2, 7, 7, 9, 1, 6, 7, 6];
    let row = equipment::frontier_row(kind)?;
    Some((POISON[row], PARA[row]))
}

#[repr(C)]
struct PairedStatus {
    amounts: unsafe extern "C" fn(u32, u32, *mut [u16; 3]) -> bool,
}

unsafe fn matched(hit: Hit, mask: u8) -> Option<(u8, [u16; 3])> {
    unsafe {
        let c = hit.contact;
        if read::<u8>(c, 109) != 1 || matches!(read::<u8>(c, 58), 29 | 66) {
            return None;
        }
        let actor = match read::<u8>(c, 16) {
            0 if read::<u32>(c, 48) & 0x20 != 0
                && read::<i16>(c, 56) > 0
                && read::<u32>(c, 72) & 0x20007 != 0 =>
            {
                read(c, 12)
            }
            2 if read::<u16>(c, 80) > 0 && read::<u32>(c, 72) & u32::from(mask) != 0 => {
                shot_owner(c)?
            }
            _ => return None,
        };
        if !local(actor) || !hunter::is_alive(actor) {
            return None;
        }
        let kind = equipment::local_kind(actor)?;
        if matches!(kind, 4 | 6 | 10) != (read::<u8>(c, 16) == 2) {
            return None;
        }
        correction(kind)?;
        MonsterSpawn::from_damage_target(actor, hit.target)?;
        let status = read::<u32>(hit.target, 5160);
        if status == 0 {
            return None;
        }
        let active = read::<u8>(status, 24072) & mask;
        if active == 0 {
            return None;
        }
        let mut amounts = [0u16; 3];
        if kind == 11
            && let Some(api) = mhgu_sdk::service::find_on_game_thread::<PairedStatus>(
                c"paired::StatusV1",
                u32::from_le_bytes(*b"PST1"),
            )
            && (api.amounts)(actor, c, &mut amounts)
        {
            for n in &mut amounts {
                if *n > 0 {
                    *n = ((u32::from(*n) * u32::from(hit.percent) / 100) as u16).max(1);
                }
            }
        } else {
            for (i, n) in amounts.iter_mut().enumerate() {
                if read::<u32>(c, 72) & (1 << i) != 0 {
                    *n = read(c, 80);
                }
            }
        }
        for (i, n) in amounts.iter_mut().enumerate() {
            if active & (1 << i) == 0 {
                *n = 0;
            }
        }
        Some((kind, amounts))
    }
}

pub(super) const PURSUIT: Skill = Skill {
    system_id: 202,
    effect_id: 495,
    children: &[],
    install: None,
    changed: None,
    events: Some(
        Subscription::active(
            &[
                Source::Contact,
                Source::PhysicalRow,
                Source::DamageTotal,
                Source::ShotRow,
            ],
            |event| unsafe {
                match event {
                    Event::PhysicalRow { hit, bonus, .. } => {
                        if let Some((_, [sleep, _, _])) = matched(hit, 1)
                            && sleep > 0
                        {
                            bonus.set(bonus.get().saturating_add(10));
                        }
                    }
                    Event::DamageTotal { hit, bonus, .. } => {
                        if let Some((kind, [_, poison, para])) = matched(hit, 6) {
                            let (p, m) = if hit.percent == 100 {
                                correction(kind).unwrap_or_default()
                            } else {
                                (0, 0)
                            };
                            // Vita 816FB27C: paralysis supersedes poison if both qualify.
                            let extra = if para > 0 {
                                (u32::from(para) + m) * 6
                            } else if poison > 0 {
                                (u32::from(poison) + p) * 3 / 2
                            } else {
                                0
                            };
                            bonus.set(bonus.get().saturating_add(extra.min(32767) as u16));
                        }
                    }
                    _ => {}
                }
            },
        )
        .with_optional(Source::PartReport)
        .with_optional(Source::DamageRoll),
    ),
};
