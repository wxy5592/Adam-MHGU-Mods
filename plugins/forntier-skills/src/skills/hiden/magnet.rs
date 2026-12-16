//! T224 E530. The timer belongs to the attacker. MGS1 only owns
//! the local gauge and the w13 particle bank, never a remote gameplay effect.
use super::{Event, Source, equipment};
use crate::skills::buildup::Owner;
use mhfz_sdk::flavor::hiden::MagnetStar;
use mhgu_sdk::{
    combat::collision::attack::AttackScene,
    sync::Shared,
    weapon::style::{action, hunter, movement},
};

pub(super) const SOURCES: &[Source] = &[
    Source::CollisionStart,
    Source::MotionRate,
    Source::Unguarded,
];

struct Star {
    owner: Owner,
    area: u8,
    pending: bool,
    frames: f32,
}
static STAR: Shared<Option<Star>> = Shared::new(None);

pub(super) fn changed() {
    if STAR.with(Option::take).is_some_and(|s| s.frames > 0.) {
        if let Some(api) = MagnetStar::find() {
            (api.refill_owner)(0);
        }
        equipment::request_refresh();
    }
}

// Execute the group-1 predicate in Vita 81227520 for all 165 w13 slots.
// This list differs from event 42, which only arms the enhanced impact.
fn eligible(group: u16, slot: u16) -> bool {
    matches!(
        action::custom_id(group, slot),
        Some(
            11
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
            | 106..=108
            | 116
            | 117
            | 135
            | 136
            | 138
            | 146
            | 158,
        )
    )
}

#[cfg(skill_fx)]
pub(in crate::skills) unsafe fn play(actor: u32, variant: u16) {
    let Some(api) = MagnetStar::find() else {
        return;
    };
    if variant == 0 {
        unsafe { (api.emit)(actor, 42) }
    }
}

unsafe fn pass(manager: u32) {
    let Some(owner) = (unsafe { hunter::local().and_then(|a| Owner::current(a)) }) else {
        changed();
        return;
    };
    let actor = owner.actor;
    let Some(scene) = (unsafe { AttackScene::from_raw(manager, actor) }) else {
        return;
    };
    let dt = scene.frames();
    if !(dt > 0. && dt <= 120.) {
        return;
    }
    let (group, slot) = unsafe { action::current(actor) };
    let area = unsafe { hunter::area(actor) };
    let invincible = unsafe { movement::evade_invulnerability_remaining(actor) } > 0.;
    let interrupted =
        matches!(group, 64 | 256) || unsafe { *((actor + 9488) as *const u32) } & 16 != 0;
    let mut overlap = false;
    if invincible && !interrupted && eligible(group, slot) && unsafe { action::weapon_drawn(actor) }
    {
        scene.visit_body_hits(|_, _| overlap = true);
    }
    let (before, after, rise, spark, remote) = STAR.with(|saved| {
        let before = saved.as_ref().is_some_and(|s| s.frames > 0.);
        if saved.as_ref().is_none_or(|s| s.owner != owner) {
            *saved = Some(Star {
                owner,
                area,
                pending: false,
                frames: 0.,
            });
        }
        let s = saved.as_mut().unwrap();
        if interrupted || area != s.area {
            s.pending = false;
            s.area = area;
        }
        s.pending |= overlap;
        // 81F04F48 commits the pending flag when invulnerability reaches zero.
        let rise = !invincible && core::mem::take(&mut s.pending);
        let prior = s.frames;
        s.frames = if rise { 1800. } else { (prior - dt).max(0.) };
        // 812275F0 emits every 15 local or 30 remote ticks, including zero.
        let crossed =
            |period: f32| !rise && libm::ceilf(prior / period) > libm::ceilf(s.frames / period);
        (before, s.frames > 0., rise, crossed(30.), crossed(60.))
    });
    if before != after {
        if let Some(api) = MagnetStar::find() {
            (api.refill_owner)(if after { actor } else { 0 });
        }
        unsafe { equipment::refresh(actor) };
    }
    #[cfg(skill_fx)]
    unsafe {
        use crate::skills::events::party::visuals;
        if rise {
            // E502 (巧击) suppresses 41 on the originating client only.
            if let Some(api) = MagnetStar::find() {
                (api.emit)(actor, 40);
                if !crate::skills::NODES
                    .iter()
                    .any(|s| s.effect_id == 502 && s.enabled())
                {
                    (api.emit)(actor, 41);
                }
            }
        } else if spark {
            play(actor, 0);
            if remote {
                visuals::pulse(actor, 530, true, 0);
            }
        }
    }
    #[cfg(not(skill_fx))]
    let _ = (rise, spark, remote);
}

fn after_frames(actor: u32) -> f32 {
    STAR.with(|s| {
        s.as_ref()
            .filter(|s| s.owner.actor == actor)
            .map_or(0., |s| s.frames)
    })
}

pub(super) unsafe fn apply(event: Event<'_>) {
    match event {
        Event::CollisionStart { manager } => unsafe { pass(manager) },
        Event::MotionRate { actor, rate } if unsafe { hunter::local() } == Some(actor) => {
            let (group, slot) = unsafe { action::current(actor) };
            let drawn = unsafe { action::weapon_drawn(actor) };
            if drawn
                && ((group, slot) == (2, 30)
                    || matches!(action::custom_id(group, slot), Some(40 | 41 | 44 | 45)))
            {
                rate.request(1.20);
            } else if !drawn && matches!((group, slot), (2, 1 | 2 | 5 | 13..=15)) {
                rate.request(1.10);
            }
        }
        Event::Stats { actor, modifiers }
            if unsafe { hunter::local() } == Some(actor) && after_frames(actor) > 0. =>
        {
            modifiers.scale_hiden(1.03)
        }
        Event::Unguarded { actor, .. } => STAR.with(|s| {
            if let Some(s) = s
                && s.owner.actor == actor
            {
                s.pending = false;
            }
        }),
        _ => {}
    }
}
