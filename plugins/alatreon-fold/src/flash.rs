//! Both magnetic actions and boost use one non-stacking open pose and peak pigment.
use super::{PLAYER_COUNT, read};
use mhgu_sdk::{sync::Shared, weapon::style::action};
enum Motion {
    Ordinary,
    Magnetic { id: u8, pending: bool },
    Landing { id: u8, from: Option<u8> },
}

impl Motion {
    unsafe fn current(actor: u32) -> Self {
        let (group, slot) = unsafe { action::current(actor) };
        match action::custom_id(group, slot) {
            // Same 26 paid and 10 free starts as magnet-spike/src/twin_light.rs.
            Some(
                id @ (11
                | 12
                | 38
                | 39
                | 51
                | 53
                | 58
                | 61
                | 62
                | 66..=68
                | 71
                | 72
                | 94
                | 97
                | 106..=108
                | 116
                | 117
                | 135
                | 136
                | 138
                | 146
                | 158
                | 82
                | 84
                | 95
                | 96
                | 105
                | 157
                | 159..=162),
            ) => Self::Magnetic {
                id,
                pending: unsafe { action::waiting_to_start(actor) },
            },
            Some(id @ (65 | 75 | 98)) => {
                let (group, slot) = unsafe { action::previous(actor) };
                Self::Landing {
                    id,
                    from: action::custom_id(group, slot),
                }
            }
            _ => Self::Ordinary,
        }
    }

    fn live(self, lit: Option<u8>) -> Option<u8> {
        match self {
            // A pending magnetic chain may borrow the existing light, never
            // start one. Clip loops, hitstop and same-slot dodges cannot end it.
            Self::Magnetic { id, pending: false } => Some(id),
            Self::Magnetic { pending: true, .. } => lit,
            // Only inherit the three automatic landing branches from
            // program::flight_landing. A direct entry cannot light up. GU's
            // previous slot must agree with our observed launch on the handoff.
            Self::Landing { id, from }
                if lit == Some(id)
                    || (lit == from
                        && matches!(
                            (lit, id),
                            (Some(58 | 61 | 62), 65)
                                | (Some(68 | 71 | 72), 75)
                                | (Some(94 | 97), 98)
                        )) =>
            {
                Some(id)
            }
            _ => None,
        }
    }
}

#[derive(Clone, Copy)]
struct Light {
    actor: u32,
    part: u32,
    model: u32,
    lit: Option<u8>,
}
static SLOTS: Shared<[Option<Light>; PLAYER_COUNT + 1]> = Shared::new([None; PLAYER_COUNT + 1]);

pub fn forget(part: u32) {
    SLOTS.with(|slots| {
        for slot in slots {
            if slot.is_some_and(|light| light.part == part) {
                *slot = None;
            }
        }
    })
}

pub unsafe fn display(actor: u32, part: u32, state: Option<(usize, bool)>) -> bool {
    if unsafe { read::<u32>(part, 252) } != 8 {
        forget(part);
        return false;
    }
    let on = if let Some((index, boosted)) = state {
        let model = unsafe { read(part, 240) };
        let motion = unsafe { Motion::current(actor) };
        SLOTS.with(|slots| {
            for (i, other) in slots.iter_mut().enumerate() {
                if i != index && other.is_some_and(|p| p.part == part || p.actor == actor) {
                    *other = None;
                }
            }
            let prior =
                slots[index].filter(|p| p.actor == actor && p.part == part && p.model == model);
            let lit = motion.live(prior.and_then(|p| p.lit));
            slots[index] = Some(Light {
                actor,
                part,
                model,
                lit,
            });
            boosted || lit.is_some()
        })
    } else {
        forget(part);
        false
    };
    let group = if on { 6 } else { 1 };
    // equipment_effect::part_fx uses part + 272. Commit precisely seven low
    // bits as one word, preserving all other visibility flags on this instance.
    let mask = (part + 272) as *mut u32;
    let previous = unsafe { mask.read_unaligned() };
    let next = (previous & !0x7f) | 1 | (1 << group);
    if previous != next {
        unsafe { mask.write_unaligned(next) };
    }
    on
}
