//! MHF-Z hunter jewels 87..89. WFL1 owns every setting, including the default.
//! A collision pass observes eligibility. Only a confirmed GU block can spend it.
use super::{
    buildup::Owner,
    events::{Event, Source, Subscription},
};
use mhfz_sdk::flavor;
use mhgu_sdk::{
    combat::collision::attack::AttackScene,
    sync::Shared,
    weapon::style::{
        action, guard, hunter,
        input::{Pad, PadButton},
    },
};

pub(super) const EVENTS: Subscription = Subscription::new(
    &[
        Source::Guard,
        Source::Valor,
        Source::GuardCost,
        Source::CollisionStart,
        Source::CollisionEnd,
    ],
    on_event,
);

// PC 0x1913E40, +40/+42. GU's scene clock runs twice as fast.

struct Window {
    rank: u8,
    owner: Owner,
    area: u8,
    age: Option<f32>,
    active: bool,
    held: bool,
}

static WINDOW: Shared<Option<Window>> = Shared::new(None);

fn rank(owner: Owner) -> u8 {
    let jewel = jewel_rank(owner);
    if owner.raw == 0 && super::hiden::rank(0) >= 4 {
        jewel.max(2)
    } else {
        jewel
    }
}

fn jewel_rank(owner: Owner) -> u8 {
    let raw = u32::from(owner.raw);
    if !flavor::setsuna_weapon(raw) || !flavor::enabled(flavor::SETSUNA + raw) {
        0
    } else if flavor::enabled(flavor::SETSUNA_SMALL + raw) {
        1
    } else if flavor::enabled(flavor::SETSUNA_MEDIUM + raw) {
        2
    } else {
        3
    }
}

pub(super) unsafe fn still_enabled(owner: Owner) -> bool {
    unsafe { Owner::current(owner.actor) == Some(owner) && rank(owner) == 3 }
}

// Native blades expose GUARD_ACTIVE. Imported InPlace policies and Valor DB
// can succeed without this flag. Do not convert arbitrary Super Armor to a GP.
pub(super) unsafe fn guarding(owner: Owner) -> (bool, bool) {
    let actor = owner.actor;
    let current = unsafe { action::current(actor) };
    let custom = action::custom_id(current.0, current.1);
    let raised = unsafe { ((actor + 9488) as *const u32).read() } & 16 != 0;
    let pad = unsafe { Pad::sample(actor) };
    let native = match owner.raw {
        7 => return (custom == Some(78), false),
        8 => return (matches!(custom, Some(89 | 91)), false),
        11 => return (current == (16, 82), false),
        16 => return (matches!(custom, Some(14 | 112)), false),
        18 => return (custom == Some(12), false),
        9 if custom.is_some() => return (matches!(custom, Some(3 | 37 | 38 | 47 | 49)), false),
        14 => raised || unsafe { ((actor + 13120) as *const u8).read() } & 32 != 0,
        17 if custom.is_some() => raised,
        0 | 1 | 3 | 9 | 17 => raised || matches!(current, (32, 0 | 1 | 6 | 9)),
        _ => false,
    };
    // A fresh input while the old stance is still up can rearm after release.
    (native, native && pad.held(PadButton::R))
}

unsafe fn sample(manager: u32) -> Option<()> {
    let actor = unsafe { hunter::local()? };
    let owner = unsafe { Owner::current(actor)? };
    let rank = rank(owner);
    let open = if rank == 1 { 6. } else { 8. };
    if rank == 0 {
        return None;
    }
    let area = unsafe { hunter::area(actor) };
    let dt = unsafe { AttackScene::from_raw(manager, actor)? }.frames();
    if !(0. ..=120.).contains(&dt) {
        return None;
    }
    let (guarding, held) = unsafe { guarding(owner) };
    let stamina = unsafe { ((actor + 5088) as *const f32).read() };
    let fresh = WINDOW.with(|slot| {
        if slot
            .as_ref()
            .is_some_and(|w| w.rank != rank || w.owner != owner || w.area != area)
        {
            *slot = None;
        }
        let fresh = slot.is_none();
        let w = slot.get_or_insert(Window {
            rank,
            owner,
            area,
            age: None,
            active: false,
            held: false,
        });
        // 81818AB2 starts the lock on expiry or early release. A held key
        // cannot start a second window even if stamina recovers meanwhile.
        let down = guarding && (!w.held || held);
        if down && w.age.is_none() {
            w.age = Some(if stamina >= 150. { 0. } else { 16. });
        }
        w.active = down && w.age.is_some_and(|a| a < open);
        w.age = w.age.and_then(|a| {
            let age = if down { a } else { a.max(open) };
            (down || age < 16.).then_some((age + dt).min(16.))
        });
        w.held = guarding && (held || w.held);
        fresh
    });
    // Queue the shared chime before a block, even without skill registration.
    // Only the large jewel can launch its own counter.
    #[cfg(skill_fx)]
    if fresh {
        unsafe {
            super::reflect::fx::CHIME.preload();
            if rank == 3 {
                super::reflect::fx::BANK.preload();
            }
        }
    }
    #[cfg(not(skill_fx))]
    let _ = fresh;
    Some(())
}

unsafe fn timed(actor: u32, dual: bool) -> Option<Owner> {
    let owner = WINDOW.with(|slot| {
        let w = slot.as_ref()?;
        (w.active
            && w.owner.actor == actor
            && (w.owner.raw == 11) == dual
            && unsafe { hunter::area(actor) } == w.area)
            .then_some(w.owner)
    })?;
    unsafe {
        (Owner::current(actor) == Some(owner)
            && guard::is_monster_contact(actor)
            && WINDOW.with(|s| s.as_ref().is_some_and(|w| w.rank == rank(owner))))
        .then_some(owner)
    }
}

pub(super) unsafe fn timed_owner(actor: u32, dual: bool) -> Option<Owner> {
    unsafe { timed(actor, dual) }.filter(|&o| rank(o) == 3)
}

pub(super) unsafe fn active(actor: u32, dual: bool) -> bool {
    unsafe { timed(actor, dual).is_some() }
}

unsafe fn on_event(event: Event<'_>) {
    match event {
        Event::CollisionStart { manager } => {
            if unsafe { sample(manager) }.is_none() {
                WINDOW.with(|slot| *slot = None);
            }
        }
        // 2:60 emits type 17 on a successful timed block, even when
        // there is no counter. GuardCost is only a probe for ordinary blocks.
        #[cfg(skill_fx)]
        Event::Guard { actor, dual, .. } if unsafe { active(actor, dual) } => unsafe {
            super::reflect::fx::timed_guard(actor);
        },
        Event::GuardCost { actor, waive } if unsafe { active(actor, false) } => {
            // 2C5054 starts a 26-frame minimum hold. Let 2C515C process
            // release on the next update, without forcing a roll, ending a
            // GP, or clearing the timer belonging to another action.
            if unsafe { action::current(actor) } == (32, 0) {
                unsafe { ((actor + 9512) as *mut f32).write(0.) };
            }
            waive.grant();
        }
        _ => {}
    }
}
