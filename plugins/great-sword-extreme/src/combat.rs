//! Register Frontier move events through GU's shared weapon collision volume.

use mhfz_sdk::combat::{HitWindow, attacker_hitstop};
use mhgu_sdk::combat::hit::{HitPolicy, PartPriority};
use mhfz_sdk::flavor;
use mhgu_sdk::{
    combat::collision::{CachedHitShape, Contact, HitShape},
    sync::Shared,
    weapon::style::{action::{self, Attack}, physical},
};
use crate::battle::{controlled as local, read, write};

pub(super) static POWER: physical::Rule = physical::Rule {
    scope: physical::Scope::BladeSlots,
    adjust: attack,
};

// The primary blade covers our emitted hits and GU's native jump slash.
// Remember its owner and serial, never a mutable equipment snapshot.
static OVERFLOW: Shared<Option<(u32, u16, i32)>> = Shared::new(None);

pub(super) fn clear_day() {
    OVERFLOW.with(|slot| *slot = None);
}

unsafe extern "C" fn attack(player: u32, raw: i32) -> i32 {
    let Some((owner, serial, bonus)) = OVERFLOW.with(|slot| *slot) else {
        return raw;
    };
    unsafe {
        if owner == player && read::<u16>(player, 12320 + 52) == serial && local(player) {
            return raw + bonus;
        }
    }
    raw
}

unsafe fn day(player: u32, eligible_move: bool) {
    unsafe {
        if !local(player) {
            return;
        }
        clear_day();
        let (group, slot) = action::current(player);
        let counter = matches!(action::custom_id(group, slot), Some(68 | 69));
        let draw = read::<u8>(player, 10057) & 8 != 0;
        if !(draw || counter || eligible_move) || !flavor::enabled(flavor::GS_DAY) {
            return;
        }
        let hit = player + 12320;
        // 16915C prepared GU's roll and included Critical Draw. Leave both
        // the random sample and other draw skill fields alone.
        if read::<u32>(hit, 48) & 0x20000 == 0 {
            return;
        }
        let affinity = read::<i16>(hit, 144).saturating_add(100).min(32766);
        write(hit, 144, affinity);
        if affinity > 100 {
            // 811472B8, PC A1C -> C7A080: 7000/1000 * sqrt(excess).
            let bonus = (49 * (i32::from(affinity) - 100)).isqrt();
            OVERFLOW.with(|slot| *slot = Some((player, read(hit, 52), bonus)));
        }
    }
}

static GUARD_COUNTER: CachedHitShape =
    CachedHitShape::new(c"player\\hit\\frontier_gs\\guard_counter");
static RADIANCE: CachedHitShape = CachedHitShape::new(c"player\\hit\\frontier_gs\\radiance");

pub(super) unsafe fn preload() {
    unsafe {
        GUARD_COUNTER.preload();
        RADIANCE.preload();
    }
}

/// Use GU's equipped sword shape, attributes, owner and collision serial.
/// FZ 81DBE87E subtracts the current motion frame from a nonzero SDT start
/// frame. A zero start uses the event time instead.
pub(super) unsafe fn emit(
    player: u32,
    source: u16,
    late: f32,
    deflectable: bool,
    arm_contact_shake: bool,
    peer_sigil: bool,
) -> Option<u32> {
    let row = crate::program::strike(source)?;
    let frame = unsafe { *((player + 1280) as *const f32) };
    let HitWindow { delay, duration } = HitWindow::new(row.start, row.duration, frame, late)?;
    unsafe {
        if *((player + 12696) as *const u32) == 0 || *((player + 12700) as *const u32) == 0 {
            return None;
        }
        let shape_override = match source {
            247 => Some(GUARD_COUNTER.load()?),
            crate::program::RADIANCE => Some(RADIANCE.load()?),
            _ => None,
        };
        let shape = shape_override.as_ref().map_or(0, HitShape::as_raw);
        let template = match source {
            1 | 164..=168 => 5,
            2 | 261 => 6,
            _ => 1,
        };
        let radiance = source == crate::program::RADIANCE;
        // FZ 816D82B4 rows 37, 38 and 68. Charged uppercuts 165..168
        // and counter sweep 261 are separate SDT records.
        let sigil = match source {
            1 | 164 => Some(flavor::GS_RISE),
            2 => Some(flavor::GS_SWEEP),
            _ => None,
        };
        let enhanced = sigil.is_some_and(|bit| peer_sigil || (local(player) && flavor::enabled(bit)));
        let power = if enhanced {
            (f32::from(row.power) * 1.3 + 0.1) as u16
        } else {
            row.power
        };
        let mut flags = Attack::WEAPON_MODIFIERS;
        // GU w00 templates 6 and 5 lack the vertical slash's conditional
        // KO. The registry applies it only while the draw flag is active.
        if matches!(source, 2 | 164..=168) {
            flags |= Attack::PUNISHING_DRAW;
        }
        if radiance {
            flags |= Attack::NO_ATTACKER_HITSTOP;
        } else if deflectable {
            flags |= Attack::DEFLECTABLE;
        }
        let attack = Attack {
            template,
            power,
            delay,
            duration,
            flags,
            shape,
            no_sharpness_cost: u32::from(radiance),
        };
        let mut policy = HitPolicy::DEFAULT.hitstop(attacker_hitstop(row.source_hitstop));
        if radiance {
            policy = policy.prioritize(PartPriority::BestCut);
        }
        // 811D4328 arms 811D83CE only for attack events 16 and 17.
        if arm_contact_shake {
            let (group, slot) = mhgu_sdk::weapon::style::action::current(player);
            if matches!(
                mhgu_sdk::weapon::style::action::custom_id(group, slot),
                Some(0..=2 | 5..=18 | 29..=32 | 37..=39 | 54..=58 | 64 | 68 | 69)
            ) {
                let impact = if source == 247 { counter_impact } else { blade_impact };
                policy = policy.first_impact(impact);
            }
        }
        let registered = policy.submit(player, &attack);
        if registered {
            day(player, radiance);
            if enhanced {
                flavor::sigil_flash(player);
            }
        }
        shape_override
            .filter(|_| registered)
            .map(|shape| shape.as_raw())
    }
}

pub(super) unsafe extern "C" fn expand(owner: u32, hit: u32) -> u32 {
    unsafe {
        // GU 1163224 and the landing fallback both build the same native
        // jump slash outside emit(). Keep GU's shape and original draw flag.
        if hit == owner + 12320 && crate::battle::first_jump_contact(owner, read(hit, 52)) {
            day(owner, true);
        }
        if let Some(origin) = radiance_origin(owner, hit)
            && let Some(contact) = Contact::from_raw(hit)
        {
            let (radius, offsets) = crate::program::radiance_capsule();
            let ends = offsets.map(|end| core::array::from_fn(|i| origin[i] + end[i]));
            return u32::from(contact.submit_world_capsule(ends, radius));
        }
        0
    }
}

unsafe fn radiance_origin(owner: u32, hit: u32) -> Option<[f32; 3]> {
    if hit != owner + 12320 {
        return None;
    }
    crate::battle::radiance_origin(owner, unsafe { *((hit + 132) as *const u32) })
}

// 811D83CE consumes one contact per blade event. Reactions 2 and 3 use preset 2.
unsafe extern "C" fn blade_impact(actor: u32, hitzone: f32) {
    unsafe { mhfz_sdk::feedback::camera(actor, if hitzone >= 0.45 { 2 } else { 0 }) }
}

unsafe extern "C" fn counter_impact(actor: u32, hitzone: f32) {
    unsafe {
        blade_impact(actor, hitzone);
        crate::sound::PAD.play(actor, 1);
    }
}
