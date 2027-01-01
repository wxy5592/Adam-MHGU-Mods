//! Source-bound weapon elements. No private damage hook or extra status roll.
#![no_std]
mod data;
mod trio;

use core::sync::atomic::{AtomicU32, Ordering};
use mhgu_sdk::{
    combat::{
        elements::{self, Elements},
        hit::extensions::{self, AttackInput, Resolution, Subscriber},
        loadout,
    },
    equipment_effect::{
        self, EffectTemplate, EquipmentEffectRegistry, EquipmentTarget, EquipmentTargetKind,
        InstanceHandle, ParamView, TemplateId,
    },
    service,
};

static TEMPLATE: AtomicU32 = AtomicU32::new(0);
static EFFECT: EffectTemplate = EffectTemplate::new(c"adam:compound", &[], create);
const FLAGS: [u32; 5] = [16, 32, 64, 128, 512];
const ELEMENTS: u32 = 0x2f0;

unsafe extern "C" fn create(target: EquipmentTarget, _: *const ParamView) -> InstanceHandle {
    let class = match target.kind {
        EquipmentTargetKind::NativeWeapon => u16::from(target.sub_kind),
        // The linked manifests use the class as the high byte of every
        // extended ID. The generator verifies this before emitting ROWS.
        EquipmentTargetKind::ExtendedWeapon => target.id >> 8,
        _ => return 0,
    };
    if data::lookup(class, target.id, 1).is_none() {
        return 0;
    }
    (usize::from(class) << 16) | usize::from(target.id)
}

#[forge::entry]
fn main() {
    equipment_effect::when_ready(register);
}

extern "C" fn register() {
    if let Some(reg) = EquipmentEffectRegistry::current()
        && let Ok(id) = reg.register_template(&EFFECT)
    {
        TEMPLATE.store(id.get(), Ordering::Release);
        // NWP1 binds native rows on table load, possibly after the first frame.
        // Resolve each identity at use time, never cache the current hunter.
        if !elements::available()
            || !extensions::subscribe(&Subscriber {
                id: u32::from_le_bytes(*b"ACMP"),
                priority: 20,
                before: Some(before),
                ..Default::default()
            })
        {
            forge::log::prelude::warn!("Weapon elements unavailable, using original GU attributes");
        } else {
            unsafe {
                service::publish(
                    c"adam::ElementDetailV1",
                    u32::from_le_bytes(*b"EDT1"),
                    &DETAIL,
                );
                service::publish(
                    c"adam::ElementDetailV2",
                    u32::from_le_bytes(*b"EDT2"),
                    &DETAIL_V2,
                );
                trio::publish();
            }
        }
    }
}

// Optional, read-only query from the shared GU detail-page callback.
// Never infer light from a translated label or from the current status value.
#[repr(C)]
struct ElementDetailV1 {
    light: extern "C" fn(class: u16, id: u16, level: u16) -> u16,
}

static DETAIL: ElementDetailV1 = ElementDetailV1 { light };

// Keep EDT1's one-function ABI intact. EDT2 shares the exact same EEF1 guard
// and level lookup with combat. The caller owns the record, never the name.
#[repr(C)]
struct ElementDetailV2 {
    query: unsafe extern "C" fn(class: u16, id: u16, level: u16, out: *mut Detail) -> bool,
}

#[repr(C)]
struct Detail {
    name: *const core::ffi::c_char,
    base: u16,
    primary: u16,
    secondary: u16,
    compound: u16,
}

static DETAIL_V2: ElementDetailV2 = ElementDetailV2 { query };

unsafe extern "C" fn query(class: u16, id: u16, level: u16, out: *mut Detail) -> bool {
    if out.is_null() {
        return false;
    }
    let Some(row) = bound(class, id, level) else {
        return false;
    };
    unsafe {
        out.write_unaligned(Detail {
            name: row.name.as_ptr(),
            base: row.base,
            primary: row.channels[0].0,
            secondary: row.channels[1].0,
            compound: row.compound,
        });
    }
    true
}

extern "C" fn light(class: u16, id: u16, level: u16) -> u16 {
    if class != 1 {
        return 0;
    }
    bound(class, id, level)
        .filter(|row| {
            matches!(row.channels, [(7, _), (0, 0)])
                && matches!(row.parts, [(3, _), (1, _), (0, 0)])
        })
        .map_or(0, |row| row.base)
}

fn bound(class: u16, id: u16, level: u16) -> Option<&'static data::Row> {
    let row = data::lookup(class, id, level)?;
    let template = TemplateId::new(TEMPLATE.load(Ordering::Acquire))?;
    let target = if matches!(class, 16 | 17) {
        EquipmentTarget::extended_weapon(mhgu_sdk::weapon::EquipmentId::new(id)?)
    } else {
        EquipmentTarget::native_weapon(mhgu_sdk::weapon::WeaponKind::from_gu(class as u8)?, id, 0)
    };
    let key = EquipmentEffectRegistry::current()?.resolve_for_target(target, template)?;
    (key == (usize::from(class) << 16) | usize::from(id)).then_some(row)
}

#[repr(C)]
#[derive(Clone, Copy, Default)]
struct Hand {
    id: u32,
    upgrade: u32,
    flags: [u32; 2],
    values: [u16; 2],
    scale: f32,
}

#[repr(C)]
struct ElementHandsV1 {
    query: unsafe extern "C" fn(u32, u32, *mut [Hand; 2]) -> bool,
}

// The combat component observes 2B76CC and owns Adam panel rules.
// Missing service keeps GU-only modifiers and the native slot selection.
#[repr(C)]
struct ElementStatsV1 {
    adjust: unsafe extern "C" fn(u32, u16, u16) -> u16,
    eligible: unsafe extern "C" fn(u32, u32) -> u32,
}

fn skill_stats() -> Option<&'static ElementStatsV1> {
    unsafe { service::find_on_game_thread(c"adam::ElementStatsV1", u32::from_le_bytes(*b"EST1")) }
}

fn add(out: &mut Elements, index: usize, value: u16, scale: f32) {
    if value == 0 {
        return;
    }
    let prev = out.values[index];
    let total = prev.saturating_add(value);
    out.weights[index] =
        (out.weights[index] * f32::from(prev) + scale * f32::from(value)) / f32::from(total);
    out.values[index] = total;
}

unsafe fn append(actor: u32, out: &mut Elements, parts: &[(u16, u16)], scale: f32) {
    let stats = skill_stats();
    for &(kind, base) in parts {
        if kind > 0 {
            let value = unsafe { loadout::adjusted_element(actor, kind, base) };
            let value = stats.map_or(value, |api| unsafe { (api.adjust)(actor, kind, value) });
            add(out, usize::from(kind - 1), value, scale);
        }
    }
}

unsafe fn paired(actor: u32, hit: u32, out: &mut Elements) -> Option<bool> {
    let api = unsafe {
        service::find_on_game_thread::<ElementHandsV1>(
            c"paired::ElementHandsV1",
            u32::from_le_bytes(*b"PEH1"),
        )
    }?;
    let mut hands = [Hand::default(); 2];
    if !unsafe { (api.query)(actor, hit, &mut hands) } {
        return None;
    }
    let mut changed = false;
    for hand in hands {
        if hand.id == 0 {
            continue;
        }
        let row = u16::try_from(hand.upgrade)
            .ok()
            .and_then(|upgrade| bound(11, hand.id.try_into().ok()?, upgrade.checked_add(1)?));
        for (bits, amount) in hand.flags.into_iter().zip(hand.values) {
            if let Some(index) = FLAGS.iter().position(|f| bits & ELEMENTS == *f) {
                if index == 3
                    && let Some(row) = row
                {
                    unsafe { append(actor, out, &row.parts, hand.scale) };
                    changed = true;
                } else {
                    add(out, index, amount, hand.scale);
                }
            }
        }
    }
    Some(changed)
}

unsafe extern "C" fn before(r: &Resolution, input: &mut AttackInput) -> u32 {
    let actor = r.context.actor;
    let hit = r.context.hit;
    if !matches!(hit.wrapping_sub(actor), 12320 | 12504) || r.part == 0 || input.motion <= 0 {
        return 0;
    }
    if skill_stats().is_some_and(|api| unsafe { (api.eligible)(actor, hit) == 2 }) {
        return 0;
    }
    let mut out = Elements::default();
    if let Some(changed) = unsafe { paired(actor, hit, &mut out) } {
        return u32::from(changed && elements::submit(r, &out));
    }
    let Some((class, id, level)) = (unsafe { loadout::weapon(actor) }) else {
        return 0;
    };
    let Some(row) = bound(class, id, level) else {
        return u32::from(unsafe { trio::submit(r, input, class, id, level) });
    };
    let eq = unsafe { ((actor + 5060) as *const u32).read_unaligned() };
    if eq == 0 {
        return 0;
    }
    let types = unsafe { ((eq + 834) as *const [u16; 2]).read_unaligned() };
    if types != row.channels.map(|(k, _)| k) {
        return 0;
    }
    // Unpaired dual blades keep GU's actual slot selection: only replace
    // a rolled dragon channel. The poison blade stays a poison blade.
    let mut required = 0;
    for kind in types {
        if (1..=5).contains(&kind) {
            required |= FLAGS[usize::from(kind - 1)];
        }
    }
    if types[0] == 0 || input.elements & ELEMENTS != required {
        return 0;
    }
    let mut parts = &row.parts[..];
    if let [1..=5, secondary @ 1..=5] = types {
        // 4472: GU has already applied equipment and skill modifiers to the
        // second element. Keep it once in HEL1, which replaces the HXA1 pair.
        let amount = unsafe { ((eq + 840) as *const i16).read_unaligned() };
        if amount <= 0 || row.parts[2].0 != secondary {
            return 0;
        }
        add(&mut out, usize::from(secondary - 1), amount as u16, 1.0);
        parts = &row.parts[..2];
    }
    unsafe { append(actor, &mut out, parts, 1.0) };
    u32::from(elements::submit(r, &out))
}
