//! T179/E456. Capture the move at creation, scale only during monster settlement.
use super::{
    Skill, equipment,
    events::{Event, Source, Subscription},
};
use mhgu_sdk::{
    sync::Shared,
    weapon::style::{action, hunter},
};

pub(super) const SKILL: Skill = Skill {
    system_id: 179,
    effect_id: 456,
    children: &[],
    events: Some(Subscription::active(
        &[Source::HandAttack, Source::Contact],
        apply,
    )),
    install: None,
    changed: Some(clear),
};

pub(super) const FIRST: Skill = Skill {
    effect_id: 455,
    ..SKILL
};

// PC 0x984, +4/+5. Keys follow the already matched attack, not a global ratio.
fn first_add(weapon: u8, add: u16) -> u16 {
    match (weapon, add) {
        (0, 10) => 7,
        (0, 15) => 10,
        (0, 20) => 13,
        (2, 7) => 5,
        (2, 10) => 7,
        (2, 12) => 8,
        (7, 9) => 6,
        (7, 18) => 12,
        (7, 14) => 9,
        (7, 16) => 11,
        (7, 22) => 15,
        (8, 8) => 6,
        (8, 4) => 2,
        (16, 35) => 25,
        (17, 11) => 7,
        (17, 22) => 15,
        (17, 7) => 4,
        (_, 2) => 1,
        (_, 3) => 2,
        (_, 4 | 5) => 3,
        (_, 6) => 4,
        (_, 8) => 5,
        (_, 14) => 9,
        (_, 16) => 11,
        _ => 0,
    }
}
pub(super) const MENU: super::MenuEntry = super::MenuEntry {
    effect_id: SKILL.effect_id,
    bit: 8,
    name: c"蓄力威力提升+2",
    help: c"强化指定蓄力攻击的动作值与属性。\r\n大剑属性×1.30，其他适用武器×1.10。\r\n弓只强化属性，不提升异常积蓄。",
    sections: sections!(
        "提高指定蓄力攻击的动作值和属性。\r\n大剑属性+30%，其余适用武器+10%。",
        "用指定蓄力招式命中目标时生效。\r\n不改变蓄力时间。",
        "仅限适用招式，弓只强化属性。\r\n异常积蓄、铳枪炮击和狩技不受影响。",
    ),
};

#[derive(Clone, Copy)]
struct Entry {
    actor: u32,
    contact: u32,
    serial: u16,
    weapon: u8,
    add: u16,
}

// Two hunter slots and two independent long sword wave contacts. No borrowed
// HDP, projectile or actor pointer is dereferenced from a previous event.
static STRIKES: Shared<[Option<Entry>; 4]> = Shared::new([None; 4]);

fn clear() {
    STRIKES.with(|slots| slots.fill(None));
}

unsafe fn read<T: Copy>(p: u32, offset: u32) -> T {
    unsafe { ((p + offset) as *const T).read() }
}

// GU pl_weXX_hitdata indices. The four-column GS table at 16ABEEC starts
// each family with an uncharged row. GU-only equivalents are documented.
fn native(weapon: u8, row: u32) -> u16 {
    match (weapon, row) {
        (0, 2 | 3 | 12 | 13 | 16 | 17 | 28 | 29 | 41 | 42 | 51 | 52 | 54 | 55 | 58 | 59) => 10,
        (0, 4 | 14 | 18 | 30 | 43 | 53 | 56 | 60) => 15,
        (2, 5 | 15 | 21 | 74 | 81 | 90 | 103) => 6,
        (2, 6 | 8 | 10..=12 | 75 | 76 | 82 | 83 | 94 | 95 | 106 | 108) => 2,
        (2, 7 | 14 | 16 | 85) => 4,
        (2, 9 | 84 | 107 | 109) => 14,
        (2, 13 | 17..=20 | 86..=89 | 91 | 92 | 96..=102 | 104 | 105) => 8,
        (3, 8 | 33) => 8,
        (3, 19) => 16,
        (14, 4 | 63) => 8,
        (14, 5 | 64) => 4,
        _ => 0,
    }
}

// SDK styles pass a stack copy of the HDP row. Use the custom state and
// authored row power together, before affinity, gauges and weapon bonuses.
fn imported(weapon: u8, state: u8, motion: u16, body: bool) -> u16 {
    if !body {
        return match (weapon, state, motion) {
            (7, 54..=65, 20 | 26 | 35) => 9,
            (7, 65, 70) => 18,
            _ => 0,
        };
    }
    match (weapon, state, motion) {
        (0, 29..=32, 85 | 105) | (0, 55, 92) | (0, 56, 112) => 10,
        (0, 29..=32, 146) | (0, 57, 157) => 15,
        (0, 58, 200) | (0, 59 | 60, 27) => 20,
        (7, 48..=50, 26) => 4,
        (7, 48..=50, 13) => 3,
        (7, 51..=53, 25) => 5,
        (7, 51..=53, 12) => 2,
        (7, 51..=53, 31) => 6,
        (7, 54..=56, 40) | (7, 66, 23 | 26) => 14,
        (7, 57..=59, 60) | (7, 72, 70) => 16,
        (7, 60..=62, 70) => 18,
        (7, 63..=65, 90) => 22,
        (7, 72, 18) => 8,
        (8, 116 | 117 | 122, 33) | (8, 155..=157 | 177, 35) => 4,
        (8, 125 | 127 | 130 | 133 | 136, 75) | (8, 134 | 135 | 160 | 161 | 166, 79) => 8,
        (16, 35, 338) => 35,
        // Tonfa: media::strike truncates the 5% evade bonus before submit.
        (17, 47 | 133, 16) => 4,
        (17, 50 | 134, 50 | 52) => 11,
        (17, 51 | 135, 110 | 115) => 22,
        (17, 88 | 98 | 127, 11) => 2,
        (17, 89 | 128, 38 | 39) => 4,
        (17, 90 | 129, 58 | 60) => 7,
        (18, 12, 25) => 4,
        (18, 12, 50 | 67) => 8,
        _ => 0,
    }
}

// PC +984, weapon 2. Each row is the SDT index reported during STA1,
// independent of the GU template, motion power or current recoil state.
fn hammer(actor: u32, state: u8) -> u16 {
    match mhfz_sdk::flavor::hammer::Snapshot::for_slot(actor, state) >> 16 {
        8 | 10 | 116 => 6,
        9 | 13 | 14 | 148 => 2,
        11 => 14,
        200 | 259 => 10,
        12 | 123 | 215 | 217 => 4,
        15 => 8,
        199 | 258 => 7,
        149 | 219 => 12,
        214 | 218 => 3,
        216 => 5,
        _ => 0,
    }
}

unsafe fn remember(actor: u32, contact: u32, row: u32, weapon: u8) {
    unsafe {
        let (group, slot) = action::current(actor);
        let hand = match contact.wrapping_sub(actor) {
            12320 => Some(0),
            12504 => Some(1),
            _ => None,
        };
        let add = if let Some(state) = action::custom_id(group, slot) {
            if weapon == 2 && hand.is_some() {
                hammer(actor, state)
            } else {
                imported(weapon, state, read(row, 4), hand.is_some())
            }
        } else if hand.is_some() {
            // GU 270D98 computes base + 56 * index. Reject common rows,
            // stack copies and unrelated resources even at identical power.
            let hdp: u32 = read(actor, 12696);
            let base: u32 = if hdp != 0 { read(hdp, 104) } else { 0 };
            let offset = row.wrapping_sub(base);
            if base != 0 && offset % 56 == 0 {
                native(weapon, offset / 56)
            } else {
                0
            }
        } else {
            0
        };
        let serial = read(contact, 52);
        STRIKES.with(|slots| {
            let index = if let Some(index) = hand {
                index
            } else if let Some(index) = slots[2..]
                .iter()
                .position(|slot| slot.is_some_and(|e| e.contact == contact))
            {
                index + 2
            } else if add != 0 {
                // Unrelated contacts must not displace waves still in flight.
                if slots[2].is_some() {
                    slots.swap(2, 3);
                }
                2
            } else {
                return;
            };
            slots[index] = (add != 0).then_some(Entry {
                actor,
                contact,
                serial,
                weapon,
                add,
            });
        });
    }
}

unsafe fn bonus(actor: u32, c: u32, weapon: u8) -> Option<u16> {
    unsafe {
        if read::<u8>(c, 109) != 1 || read::<u8>(c, 58) == 66 || read::<i16>(c, 56) <= 0 {
            return None;
        }
        if read::<u8>(c, 16) == 0 && read::<u32>(c, 12) == actor {
            let serial: u16 = read(c, 52);
            return STRIKES.with(|slots| {
                slots
                    .iter()
                    .flatten()
                    .find(|e| {
                        e.actor == actor
                            && e.contact == c
                            && e.weapon == weapon
                            && e.serial == serial
                    })
                    .map(|e| e.add)
            });
        }
        if read::<u8>(c, 110) != 0 || read::<u32>(c, 112) != actor {
            return None;
        }
        match weapon {
            // 4792FC/47BE2C pass a zero-based charge to 11B7AF4. Read
            // the projectile's immutable setup, not the hunter's next shot.
            10 if read::<u8>(c, 16) == 2 => {
                let level: u8 = if let Some(p) = equipment::setup(actor, c, 52) {
                    read(p, 17)
                } else {
                    read(equipment::setup(actor, c, 53)?, 48)
                };
                (1..=3).contains(&level).then_some(0)
            }
            13 if read::<u8>(c, 16) == 6 => {
                let insect = c.checked_sub(5032)?;
                if insect == 0
                    || read::<u32>(c, 12) != insect
                    || read::<u32>(insect, 0) != forge::mem::text_addr() + 0x17623f8
                    || read::<u16>(c, 54) != 16
                    || read::<u8>(c, 58) != 1
                    || read::<u32>(c, 48) != 66560
                {
                    return None;
                }
                // 4816C0 rewrites source 2 to 6 and scales motion (+56)
                // and potentially stagger (+156). 168E98 retains the HDS
                // +46/+48 pair. Exclude normal commands and art variants.
                let state = read::<u16>(insect, 5566);
                match (state, read::<u16>(c, 166), read::<u16>(c, 168)) {
                    (1 | 4, 120, 40) | (7..=9, 100, 80) => Some(8),
                    (5 | 6, 0, 0) | (15, 120, 30) => Some(4),
                    _ => None,
                }
            }
            _ => None,
        }
    }
}

unsafe fn apply(event: Event<'_>) {
    unsafe {
        let Some(actor) = hunter::local() else { return };
        if !hunter::is_quest(actor) || !hunter::is_alive(actor) || read::<u8>(actor, 5068) & 13 != 1
        {
            return;
        }
        let Some(weapon) = equipment::local_kind(actor) else {
            return;
        };
        match event {
            Event::WeaponAttack {
                actor: owner,
                contact,
                row,
            } if owner == actor => {
                remember(actor, contact, row, weapon);
            }
            Event::BeforeStrike {
                contact,
                independent_elements,
                motion_add,
                element_factor,
                ..
            } => {
                let Some(add) = bonus(actor, contact, weapon) else {
                    return;
                };
                let first = FIRST.enabled();
                let add = if first { first_add(weapon, add) } else { add };
                motion_add.set(motion_add.get().saturating_add(add));
                let flags: u32 = read(contact, 72);
                if flags & 0x2f0 != 0 && (flags & 0x20007 == 0 || independent_elements) {
                    element_factor.set(
                        element_factor.get()
                            * match (weapon, first) {
                                (0, true) => 1.20,
                                (0, false) => 1.30,
                                (_, true) => 1.05,
                                _ => 1.10,
                            },
                    );
                }
                trace!(
                    "E456 weapon={} contact={:x} motion=+{} element={}",
                    weapon,
                    contact,
                    add,
                    element_factor.get()
                );
            }
            _ => {}
        }
    }
}
