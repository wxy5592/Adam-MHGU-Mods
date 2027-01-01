//! GU 1.4: resolve Eclipse dragon and poison on the same contact.
#![no_std]

use core::sync::atomic::{AtomicBool, AtomicU32, Ordering};
use mhgu_sdk::{
    combat::{
        elements::{self, Elements},
        hit::extensions::{self, AttackInput, Resolution, Subscriber},
    },
    equipment_effect::{
        self, EffectTemplate, EquipmentEffectRegistry, EquipmentTarget, EquipmentTargetKind,
        InstanceHandle, ParamView, TemplateId,
    },
    service,
};

const ECLIPSE: u16 = 4198;
const POISON: u32 = 2;
const DRAGON: u32 = 128;
static TEMPLATE: AtomicU32 = AtomicU32::new(0);
static ATTEMPTED: AtomicBool = AtomicBool::new(false);
static EFFECT: EffectTemplate = EffectTemplate::new(c"adam:eclipse_simultaneous", &[], create);

unsafe extern "C" fn create(target: EquipmentTarget, _: *const ParamView) -> InstanceHandle {
    if target.kind == EquipmentTargetKind::ExtendedWeapon && target.id == ECLIPSE {
        target.id as usize
    } else {
        0
    }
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
    }
}

#[unsafe(no_mangle)]
pub extern "C" fn forge_onUpdate() {
    if !service::on_game_thread() || ATTEMPTED.swap(true, Ordering::AcqRel) {
        return;
    }
    let Some(id) = TemplateId::new(TEMPLATE.load(Ordering::Acquire)) else {
        return;
    };
    let Some(registry) = EquipmentEffectRegistry::current() else {
        return;
    };
    let target =
        EquipmentTarget::extended_weapon(mhgu_sdk::weapon::EquipmentId::new(ECLIPSE).unwrap());
    if registry.resolve_for_target(target, id) != Some(ECLIPSE as usize) {
        return;
    }
    if !elements::available()
        || !extensions::subscribe(&Subscriber {
            id: u32::from_le_bytes(*b"STYG"),
            priority: 0,
            before: Some(before),
            ..Default::default()
        })
    {
        forge::log::prelude::warn!("Eclipse: missing HXE1/HEL1, keeping GU input");
    }
}

unsafe fn read<T: Copy>(base: u32, off: u32) -> T {
    unsafe { ((base + off) as *const T).read_unaligned() }
}

unsafe extern "C" fn before(r: &Resolution, attack: &mut AttackInput) -> u32 {
    let hit = r.context.hit;
    let actor = r.context.actor;
    if actor == 0
        || !matches!(hit.wrapping_sub(actor), 12320 | 12504)
        || r.part == 0
        || attack.motion <= 0
        || attack.amount == 0
        || attack.elements & 0x2f7 != DRAGON
        || unsafe { read::<u32>(hit, 72) } & 0x20000 != 0
        || unsafe { read::<u8>(hit, 16) } != 0
        || unsafe { read::<u8>(hit, 109) } != 1
        || unsafe { read::<u8>(actor, 4177) } >= 4
    {
        return 0;
    }
    let Some(id) = TemplateId::new(TEMPLATE.load(Ordering::Acquire)) else {
        return 0;
    };
    let Some(reg) = EquipmentEffectRegistry::current() else {
        return 0;
    };
    if unsafe { reg.resolve_for_actor(actor, id) } != Some(ECLIPSE as usize) {
        return 0;
    }
    let eq = unsafe { read::<u32>(actor, 5060) };
    if eq == 0 || unsafe { read::<[i16; 2]>(eq, 834) } != [4, 6] {
        return 0;
    }
    let [dragon, poison] = unsafe { read::<[i16; 2]>(eq, 804) };
    if dragon <= 0 || poison <= 0 {
        return 0;
    }
    // The incoming dragon amount already includes the move ratio. Use it
    // once to scale the live poison stat, rounding to the nearest GU unit.
    let base = dragon as u32;
    let buildup = (u32::from(attack.amount) * poison as u32 + base / 2) / base;
    let mut terms = Elements::default();
    terms.values[3] = attack.amount;
    terms.weights[3] = 1.0;
    // GU carries the poison amount; HEL1 restores the independent dragon
    // term after hitzones. A rejected submission leaves the input untouched.
    if buildup > 0 && elements::submit(r, &terms) {
        attack.elements |= POISON;
        attack.amount = buildup.min(u16::MAX as u32) as u16;
    }
    0
}
