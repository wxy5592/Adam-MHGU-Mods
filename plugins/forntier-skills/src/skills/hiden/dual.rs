//! E309. Native and Extreme share GU's two blade slots and demon bit.
use super::{Event, Source};
use crate::skills::buildup::{Owner, attacker};
use mhgu_sdk::{
    combat::collision::hurt::MonsterSpawn,
    sync::Shared,
    weapon::style::{
        self,
        action::{self, melee::BLADE_CONTACT_OFFSETS},
        hunter,
    },
};

pub(super) const SOURCES: &[Source] = &[
    Source::MotionRate,
    Source::HandAttack,
    Source::CollisionStart,
    Source::Contact,
];

// 81DBF4C8 / 81DBF600 -> 81843C08. 75 FZ units = 150 GU units (one roll).
const FZ_STAMINA: f32 = 6.;
const GU_STAMINA: f32 = FZ_STAMINA * 2.;

unsafe fn speed(actor: u32) -> Option<f32> {
    let (group, slot) = unsafe { action::current(actor) };
    // GU 11BB0F8 -> 11BC390 / 11BC4E0. Exclude the aerial 11BCDC8.
    if group == action::GROUP && matches!(slot, 13..=15 | 68) {
        return Some(1.2);
    }
    // 8182CA22. Only interpret private slots with the w06 controller selected.
    let state = action::custom_id(group, slot)?;
    if style::selected(11) != Some(11) {
        return None;
    }
    match state {
        7 | 18 | 34 | 35 | 64 => Some(1.2),
        65..=71 => Some(1.1),
        _ => None,
    }
}

#[derive(Clone, Copy, PartialEq)]
struct Start {
    action: (u16, u16),
    frame: f32,
    hdp_start: i16,
}

#[derive(Default)]
struct Blades {
    pending: [Option<Start>; 2],
    serial: [Option<u16>; 2],
    paid: [bool; 2],
    paired: bool,
}

static BLADES: Shared<Option<(Owner, Blades)>> = Shared::new(None);

pub(super) fn changed() {
    BLADES.with(|state| *state = None);
}

fn hand(actor: u32, contact: u32) -> Option<usize> {
    BLADE_CONTACT_OFFSETS
        .iter()
        .position(|&offset| actor + offset == contact)
}

impl Blades {
    // The style SDK patches delay (+92) *after* 2B76CC returns. Read both
    // final windows before collision, not just the zeroes in its HDP copies.
    // Example: w06 state 0 issues both at frame zero, active at 10 and 14.
    unsafe fn resolve(&mut self, actor: u32) {
        if let [Some(left), Some(right)] = self.pending {
            let delay = BLADE_CONTACT_OFFSETS
                .map(|offset| unsafe { *((actor + offset + 92) as *const f32) });
            self.paired = left == right && delay[0] == delay[1];
        }
        self.pending = [None; 2];
    }

    unsafe fn pay(&mut self, actor: u32, index: usize, serial: u16) -> bool {
        unsafe { self.resolve(actor) };
        if self.serial[index] != Some(serial) {
            // GU's Wolf's Maw (11BA074) reuses a blade with a fresh serial.
            self.serial[index] = Some(serial);
            self.paid[index] = false;
            self.paired = false;
        }
        if self.paid[index] {
            return false;
        }
        self.paid[index] = true;
        if self.paired {
            self.paid[1 - index] = true;
        }
        true
    }
}

pub(super) unsafe fn apply(event: Event<'_>) {
    unsafe {
        match event {
            Event::MotionRate { actor, rate }
                if hunter::local() == Some(actor)
                    && hunter::is_quest(actor)
                    && hunter::is_alive(actor) =>
            {
                if let Some(factor) = speed(actor) {
                    rate.request(factor);
                }
            }
            Event::WeaponAttack {
                actor,
                contact,
                row,
            } => {
                let Some(i) = hand(actor, contact) else {
                    return;
                };
                let Some(owner) = Owner::current(actor) else {
                    return;
                };
                BLADES.with(|state| {
                    if state.as_ref().map(|s| s.0) != Some(owner) {
                        *state = Some((owner, Blades::default()));
                    }
                    let blades = &mut state.as_mut().unwrap().1;
                    blades.pending[i] = Some(Start {
                        action: action::current(actor),
                        frame: *((actor + 1280) as *const f32),
                        hdp_start: *(row as *const i16),
                    });
                    blades.serial[i] = Some(*((contact + 52) as *const u16));
                    blades.paid[i] = false;
                    blades.paired = false;
                });
            }
            Event::CollisionStart { .. } => {
                let owner = hunter::local().and_then(|a| Owner::current(a));
                BLADES.with(|state| {
                    if let Some((old, blades)) = state {
                        if Some(*old) == owner {
                            blades.resolve(old.actor);
                        } else {
                            *state = None;
                        }
                    }
                });
            }
            Event::Strike { contact, target } => {
                let Some(actor) = attacker(contact) else {
                    return;
                };
                let Some(i) = hand(actor, contact) else {
                    return;
                };
                let Some(owner) = Owner::current(actor) else {
                    return;
                };
                // 11C1624 tests bit 0. Bit 1 alone is Archdemon (11C1664).
                if *((actor + 13168) as *const u8) & 1 == 0
                    || *((contact + 56) as *const i16) <= 0
                    || MonsterSpawn::from_damage_target(actor, target).is_none()
                {
                    return;
                }
                let serial = *((contact + 52) as *const u16);
                if BLADES.with(|state| {
                    state
                        .as_mut()
                        .is_some_and(|(old, blades)| *old == owner && blades.pay(actor, i, serial))
                }) {
                    // GU discrete gain, not a continuous drain or an evade.
                    // 2A3E50 takes s0 and r1=1, clamps at the live capacity.
                    core::arch::asm!(
                        "blx r3",
                        in("r3") forge::mem::text_addr() + 0x2a3e50,
                        in("r0") actor, in("r1") 1u32, in("s0") GU_STAMINA,
                        clobber_abi("C")
                    );
                }
            }
            _ => (),
        }
    }
}
