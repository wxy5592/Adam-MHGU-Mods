//! M06 main-part draw groups. Use the scene clock even on a stationary weapon.
use crate::{magnet, motion, peer};
use core::sync::atomic::{AtomicU32, Ordering};
use mhgu_sdk::{
    equipment_effect::{
        EffectTemplate, EquipmentEffectRegistry, EquipmentTarget, InstanceHandle, ParamView,
        PartUpdateContext, part_fx,
    },
    weapon::style::hunter,
    sync::Shared,
    weapon::{
        EquipmentId,
        style::{
            action,
            remote::{PLAYER_COUNT, Roster},
        },
    },
};

const TARGET: EquipmentTarget = EquipmentTarget::extended_weapon(EquipmentId::new(4198).unwrap());
const MODEL: &core::ffi::CStr = cr"weapon\frontier\magnet_spike\m06";
const NAME: &core::ffi::CStr = c"eclipse:magnet_light";
const FLOW: u8 = 36;
const SUN: u8 = 12;
const BREATH: u8 = 60;
const FIRST_BREATH: u8 = FLOW + SUN + 1;
// The seven-material M06 separates the resting flames from the fixed body.
// Groups 37..=48 each carry their own pair of opening flames.
const FLAME_MATERIALS: u32 = 7;
const RESTING_FLAMES: u8 = FLOW + SUN + BREATH + 1;
const BREATH_PERIOD: f64 = BREATH as f64 * 2.;
// Never use f64 % or libm::fmod on the port. Their ARM implementation can
// emit VQSUB.U64, which the 0.22.4 interpreter rejects. Inputs are finite,
// nonnegative scene deltas (f32) plus the previous sub-period phase.
// Binary multiples are exact, even for a large catch-up step after a delay.
fn wrap_breath(mut frames: f64) -> f64 {
    if frames < BREATH_PERIOD * 2. {
        return frames - BREATH_PERIOD;
    }
    let mut span = BREATH_PERIOD;
    while span * 2. <= frames {
        span *= 2.;
    }
    while span >= BREATH_PERIOD {
        if frames >= span {
            frames -= span;
        }
        span *= 0.5;
    }
    frames
}

static LAST_LOCAL: AtomicU32 = AtomicU32::new(u32::MAX);

#[derive(Clone, Copy, Default)]
struct Phase {
    // Only identity checks. No saved address is dereferenced after the callback.
    key: (u32, u32, u32),
    time: f32,
    light: f32,
    breath: f64,
}
static PHASES: Shared<[Option<Phase>; PLAYER_COUNT + 1]> = Shared::new([None; PLAYER_COUNT + 1]);

unsafe extern "C" fn create(target: EquipmentTarget, _: *const ParamView) -> InstanceHandle {
    usize::from(target.key() == TARGET.key())
}

unsafe fn owner(
    actor: u32,
    part: u32,
    target: EquipmentTarget,
    slot: u8,
) -> Option<u32> {
    if slot != 0 || part == 0 || target.key() != TARGET.key() {
        return None;
    }
    if actor == 0 || part == 0 || unsafe { word(actor, 9120) } != part {
        return None;
    }
    // Standard PR models share these paths but not the custom draw groups.
    if !matches!(unsafe { word(part, 252) }, 5 | 6 | FLAME_MATERIALS) {
        return None;
    }
    unsafe { hunter::uses_primary_model(actor, MODEL) }.then_some(actor)
}

unsafe fn word(part: u32, offset: u32) -> u32 {
    unsafe { ((part + offset) as *const u32).read_unaligned() }
}

// Retain the previous M06's three groups when that resource is still bound.
// Reconcile the live flags rather than trusting cached flags from a previous model.
unsafe fn display(part: u32, violet: u8, level: u8) {
    let materials = unsafe { word(part, 252) };
    let last = match materials {
        6 => 2,
        5 => FLOW + SUN + BREATH,
        FLAME_MATERIALS => RESTING_FLAMES,
        _ => return,
    };
    for group in 0..=last {
        let on = group == 0
            || if materials == 6 {
                group == 1 && violet > 0 || group == 2 && level > 0
            } else if group == RESTING_FLAMES {
                level == 0
            } else {
                group == violet || (level > 0 && group == FLOW + level)
            };
        if unsafe { part_fx::get_draw_group(part, group) } != on {
            unsafe { part_fx::set_draw_group(part, group, on) };
        }
    }
}

unsafe extern "C" fn detach(_: InstanceHandle, actor: u32, part: u32) {
    PHASES.with(|slots| {
        for slot in slots {
            if slot.is_some_and(|s| (s.key.0, s.key.1) == (actor, part)) {
                *slot = None;
            }
        }
    });
}

unsafe extern "C" fn attach(
    handle: InstanceHandle,
    actor: u32,
    part: u32,
    target: EquipmentTarget,
    slot: u8,
) {
    if unsafe { owner(actor, part, target, slot) }.is_some() {
        unsafe {
            detach(handle, actor, part);
            display(part, 0, 0);
        }
    }
}

unsafe extern "C" fn update(handle: InstanceHandle, raw: *const PartUpdateContext) {
    let Some(ctx) = (unsafe { raw.as_ref() }) else {
        return;
    };
    let (actor, part) = (ctx.actor, ctx.part);
    let Some(hunter) = (unsafe { owner(actor, part, ctx.target, ctx.part_slot) }) else {
        return;
    };
    let local = unsafe { hunter::local() } == Some(actor);
    let drawn = ctx.is_quest && ctx.role != 3 && unsafe { action::weapon_drawn(actor) };
    if !drawn {
        unsafe {
            detach(handle, actor, part);
            display(part, 0, 0);
        }
        if local && LAST_LOCAL.swap(0, Ordering::Relaxed) != 0 {
            forge::log::prelude::info!("Eclipse-MS-4198: sheathed");
        }
        return;
    }
    let (index, form, bits) = if local {
        let Some(active) = magnet::visual_boosts(actor) else {
            // The meter may already be borrowed by a nested native update.
            return;
        };
        (
            PLAYER_COUNT,
            motion::local_pose(actor).unwrap_or_default().mode,
            active,
        )
    } else {
        let Some(index) = (unsafe { Roster::current() }).and_then(|r| r.peer_index(actor)) else {
            unsafe { display(part, FIRST_BREATH, 0) };
            return;
        };
        let pose = unsafe { peer::pose(actor) }.unwrap_or_default();
        (index, pose.mode, pose.boosts)
    };
    let mode = unsafe { motion::active_mode(actor, form) };
    let boosted = bits & (1 << mode as u8) != 0;
    // The actor's clock can be valid before a freshly attached weapon has a delta.
    let elapsed = if ctx.delta_frames > 0. {
        ctx.delta_frames
    } else {
        unsafe { mhgu_sdk::weapon::style::movement::scene_frames(hunter) }
    };
    let dt = if elapsed.is_finite() {
        elapsed.max(0.)
    } else {
        0.
    };
    let key = (actor, part, unsafe { word(part, 240) });
    // Keep the same 60 authored poses. Only the dual-flame M06 spends four
    // scene frames on each pose instead of two (8 seconds instead of 4).
    let breath_dt = if unsafe { word(part, 252) } == FLAME_MATERIALS {
        f64::from(dt) * 0.5
    } else {
        f64::from(dt)
    };
    let (violet, level) = PHASES.with(|slots| {
        let mut phase = slots[index].filter(|s| s.key == key).unwrap_or(Phase {
            key,
            ..Phase::default()
        });
        // delta_frames is measured in 30 Hz scene units. Never restart the
        // violet cycle during a form change or interrupt a pending reversal.
        phase.time += dt;
        if phase.time >= FLOW as f32 {
            phase.time = libm::fmodf(phase.time, FLOW as f32);
        }
        // Both clocks keep advancing, even when the other track is visible.
        // Absorb roundoff at the loop boundary for non-binary deltas (e.g. 144 Hz).
        phase.breath += breath_dt;
        if phase.breath >= BREATH_PERIOD {
            phase.breath = wrap_breath(phase.breath);
        }
        if phase.breath >= BREATH_PERIOD - 0.00001 || phase.breath < 0.00001 {
            phase.breath = 0.;
        }
        phase.light = (phase.light + if boosted { dt } else { -dt * 1.25 }).clamp(0., SUN as f32);
        let violet = if boosted || phase.light > 0. {
            1 + phase.time as u8
        } else {
            FIRST_BREATH + ((phase.breath + 0.00001) * 0.5) as u8
        };
        slots[index] = Some(phase);
        (violet, (phase.light + 0.5) as u8)
    });
    unsafe { display(part, violet, level) };
    let state = if boosted { 2 } else { 1 };
    if local && LAST_LOCAL.swap(state, Ordering::Relaxed) != state {
        let kind = if boosted { "boosted" } else { "drawn" };
        forge::log::prelude::info!("Eclipse-MS-4198: {kind}");
    }
}

static LIGHT: EffectTemplate = {
    let mut entry = EffectTemplate::new(NAME, &[], create);
    entry.on_attach = Some(attach);
    entry.on_part_update = Some(update);
    entry.on_detach = Some(detach);
    entry
};

pub(super) fn register() {
    let Some(registry) = EquipmentEffectRegistry::current() else {
        forge::log::prelude::warn!("Eclipse-MS-4198: EEF1 unavailable");
        return;
    };
    if let Err(err) = registry.register_template(&LIGHT) {
        forge::log::prelude::warn!("Eclipse-MS-4198: EEF1 registration failed {err:?}");
        return;
    }
    match registry.attach_json(TARGET, NAME, b"{}", false) {
        // The base equipment table has no expansion weapons.
        Err(mhgu_sdk::equipment_effect::RegisterError::NotFound) => (),
        Ok(()) => {
            forge::log::prelude::info!("Eclipse-MS-4198: M06 breath and flow groups registered")
        }
        Err(err) => forge::log::prelude::warn!("Eclipse-MS-4198: EEF1 registration failed {err:?}"),
    }
}
