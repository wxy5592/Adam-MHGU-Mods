//! E506. The Extreme controller settles its two gauges locally.
//! The timed raw increase belongs to the shared panel, including native w08.
use super::{Event, Source, equipment};
use crate::skills::buildup::{Owner, attacker};
use mhgu_sdk::{
    combat::collision::{hurt::MonsterSpawn, scene_frames},
    sync::Shared,
    weapon::style::{action, guard, hunter},
};

pub(super) const SOURCES: &[Source] = &[
    Source::SlashGauge,
    Source::StaminaLoss,
    Source::CollisionStart,
    Source::HandAttack,
    Source::Contact,
    Source::Guard,
];

#[derive(Clone, Copy, PartialEq, Eq)]
struct Pose {
    action: (u16, u16),
    sword: bool,
    drawn: bool,
}

#[derive(Clone, Copy)]
struct Hit {
    serial: u16,
    gain: bool,
    morph: bool,
}

#[derive(Default)]
struct State {
    owner: Option<Owner>,
    pose: Option<Pose>,
    morph: bool,
    hits: [Option<Hit>; 2],
    remaining: f32,
    next: f32,
}

static RUN: Shared<State> = Shared::new(State {
    owner: None,
    pose: None,
    morph: false,
    hits: [None; 2],
    remaining: 0.,
    next: 0.,
});

pub(super) fn changed() {
    if RUN.with(|s| core::mem::take(s).remaining > 0.) {
        equipment::request_refresh();
    }
}

impl State {
    // 11A91F4 sets the real w08 mode at +13096. Sample both the scene
    // boundary and hit construction. Only the action that changed a drawn
    // stance can qualify. A draw or a mode change without a hit never pays.
    unsafe fn sample(&mut self, owner: Owner) -> bool {
        let actor = owner.actor;
        let fresh = self.owner != Some(owner);
        if fresh {
            *self = Self {
                owner: Some(owner),
                ..Self::default()
            };
        }
        let now = unsafe {
            Pose {
                action: action::current(actor),
                sword: *((actor + 13096) as *const u32) == 1,
                drawn: action::weapon_drawn(actor),
            }
        };
        if let Some(old) = self.pose.replace(now) {
            if old.action != now.action || !now.drawn {
                self.morph = false;
            }
            if old.sword != now.sword {
                self.morph = old.drawn
                    && now.drawn
                    && now.action.0 == 16
                    // 11A0900 entries 14/40 call 2A264C for a draw,
                    // even if the drawn flag changed before a mode write.
                    && !matches!(now.action.1, 14 | 40)
                    && !action::custom(now.action.0, now.action.1);
            }
        }
        fresh
    }
}

#[cfg(skill_fx)]
pub(in crate::skills) unsafe fn fx(actor: u32, selector: u32) {
    type Play = unsafe extern "C" fn(u32, u32);
    unsafe {
        if let Some(play) = mhgu_sdk::service::find_on_game_thread::<Play>(
            c"adam::AxeHidenFxV1",
            u32::from_le_bytes(*b"AXF1"),
        ) {
            play(actor, selector);
        }
    }
}

#[cfg(skill_fx)]
pub(in crate::skills) unsafe fn play(actor: u32, variant: u16) {
    if unsafe { hunter::equipped_weapon(actor) } == Some(8) {
        unsafe { fx(actor, if variant == 0 { 14 } else { 15 }) };
    }
}

#[cfg(skill_fx)]
pub(in crate::skills) unsafe fn level(actor: u32) -> usize {
    usize::from(super::rank(8) >= 4 && unsafe { active(actor) })
}

unsafe fn active(actor: u32) -> bool {
    let Some(owner) = (unsafe { Owner::current(actor) }) else {
        return false;
    };
    RUN.with(|s| s.owner == Some(owner) && s.remaining > 0.)
}

unsafe fn trigger(owner: Owner) {
    let actor = owner.actor;
    let first = RUN.with(|s| {
        unsafe { s.sample(owner) };
        let first = s.remaining <= 0.;
        // 81214C46 chooses row 61 even for Extreme. Keep 8102AC0C's
        // pulse phase on refresh. One Frontier tick is two GU scene frames.
        s.remaining = 1500. * 2.;
        if first {
            s.next = 2.;
        }
        first
    });
    if first {
        unsafe { equipment::refresh(actor) };
    }
    #[cfg(skill_fx)]
    unsafe {
        fx(actor, 14);
        crate::skills::events::party::visuals::pulse(actor, 506, true, 0);
    }
}

unsafe fn advance() {
    let Some(owner) = (unsafe { hunter::local().and_then(|a| Owner::current(a)) }) else {
        changed();
        return;
    };
    let dt = scene_frames();
    let (_fresh, ended, _pulse) = RUN.with(|s| {
        let fresh = unsafe { s.sample(owner) };
        if s.remaining <= 0. || !(dt > 0. && dt <= 120.) {
            return (fresh, false, false);
        }
        s.remaining -= dt;
        if s.remaining <= 0. {
            return (fresh, true, false);
        }
        s.next -= dt;
        let pulse = s.next <= 0.;
        while s.next <= 0. {
            s.next += 26.;
        }
        (fresh, false, pulse)
    });
    if ended {
        unsafe { equipment::refresh(owner.actor) };
    }
    #[cfg(skill_fx)]
    unsafe {
        if _fresh {
            fx(owner.actor, 0);
        }
        if _pulse {
            fx(owner.actor, 15);
        }
    }
}

fn hand(actor: u32, contact: u32) -> Option<usize> {
    match contact.wrapping_sub(actor) {
        12320 => Some(0),
        12504 => Some(1),
        _ => None,
    }
}

unsafe fn remember(actor: u32, contact: u32, row: u32) {
    let Some(index) = hand(actor, contact) else {
        return;
    };
    let Some(owner) = (unsafe { Owner::current(actor) }) else {
        return;
    };
    RUN.with(|s| unsafe {
        s.sample(owner);
        s.hits[index] = None;
        let (group, slot) = action::current(actor);
        let hdp = *((actor + 12696) as *const u32);
        if group != 16 || action::custom(group, slot) || hdp == 0 {
            return;
        }
        let base = *((hdp + 104) as *const u32);
        let offset = row.wrapping_sub(base);
        // pl_we08_hitdata has 115 rows. Reject kicks, copied rows, explosions
        // and the controller's stack copies. Axe rows use types 0 and 3.
        if base == 0 || offset % 56 != 0 || !(1..115).contains(&(offset / 56)) {
            return;
        }
        let kind = *((row + 32) as *const u8);
        let gain = matches!(kind, 0 | 3);
        if gain || kind == 1 {
            s.hits[index] = Some(Hit {
                serial: *((contact + 52) as *const u16),
                gain,
                morph: s.morph,
            });
        }
    });
}

unsafe fn strike(contact: u32, target: u32) {
    unsafe {
        let Some(actor) = attacker(contact) else {
            return;
        };
        let Some(index) = hand(actor, contact) else {
            return;
        };
        let Some(owner) = Owner::current(actor) else {
            return;
        };
        if MonsterSpawn::from_damage_target(actor, target).is_none() {
            return;
        }
        let Some(hit) = RUN.with(|s| {
            s.hits[index]
                .filter(|h| s.owner == Some(owner) && h.serial == *((contact + 52) as *const u16))
        }) else {
            return;
        };
        if hit.gain {
            // Param 68, independently truncated. GU applies Focus/Slow
            // and the 100 cap. Never feed a positive change back into a cost.
            let addr = forge::mem::text_addr() + 0x11a7968;
            core::arch::asm!(
                "blx r3", in("r3") addr, in("r0") actor, in("s0") 1f32,
                clobber_abi("C")
            );
        }
        if hit.morph {
            trigger(owner);
        }
    }
}

pub(super) unsafe fn apply(event: Event<'_>) {
    unsafe {
        match event {
            Event::SlashGauge {
                actor,
                delta,
                caller,
            } if hunter::local() == Some(actor)
                && hunter::is_quest(actor)
                && caller < 0x13f1dec
                && !action::custom(action::current(actor).0, action::current(actor).1) =>
            {
                // A NRO-originated change has already been discounted by
                // the Extreme controller. Do not multiply that debit twice.
                delta.set(delta.get() * 0.8);
            }
            Event::StaminaLoss {
                actor,
                caller: 0x11a6684 | 0x11a6698,
                halve,
                ..
            } if hunter::local() == Some(actor) => halve.grant(),
            Event::WeaponAttack {
                actor,
                contact,
                row,
            } => remember(actor, contact, row),
            Event::Strike { contact, target } => strike(contact, target),
            Event::Guard {
                actor, dual: false, ..
            } if guard::is_monster_contact(actor) => {
                let (group, slot) = action::current(actor);
                if matches!(action::custom_id(group, slot), Some(89 | 91))
                    && let Some(owner) = Owner::current(actor)
                {
                    trigger(owner);
                }
            }
            Event::CollisionStart { .. } => advance(),
            Event::Stats { actor, modifiers } if active(actor) => modifiers.scale_hiden(1.05),
            _ => {}
        }
    }
}
