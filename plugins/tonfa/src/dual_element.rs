//! Zinogre weapon identity for the lightning effect. Combat uses both SDK channels.
use core::sync::atomic::{AtomicU32, Ordering};
use mhgu_sdk::{
    equipment_effect::{
        EffectTemplate, EquipmentEffectRegistry, EquipmentTarget, EquipmentTargetKind,
        InstanceHandle, ParamView, TemplateId,
    },
    weapon::style::RegisterError,
};

const ZIN: u16 = 4356;
static TEMPLATE: AtomicU32 = AtomicU32::new(0);

unsafe extern "C" fn instantiate(target: EquipmentTarget, _: *const ParamView) -> InstanceHandle {
    if target.kind == EquipmentTargetKind::ExtendedWeapon && target.id == ZIN {
        ZIN as usize
    } else {
        0
    }
}

pub(super) fn register() -> Result<(), RegisterError> {
    static DUAL: EffectTemplate =
        EffectTemplate::new(c"frontier_tf:dual_element", &[], instantiate);
    let effects = EquipmentEffectRegistry::current().ok_or(RegisterError::Invalid)?;
    let id = effects.register_template(&DUAL).map_err(|_| RegisterError::Invalid)?;
    TEMPLATE.store(id.get(), Ordering::Release);
    Ok(())
}

/// Resolve the attacking hunter's equipment, including peers before model binding.
pub(crate) unsafe fn is_zin(actor: u32) -> bool {
    let Some(id) = TemplateId::new(TEMPLATE.load(Ordering::Acquire)) else {
        return false;
    };
    EquipmentEffectRegistry::current().is_some_and(|effects| {
        (unsafe { effects.resolve_for_actor(actor, id) }) == Some(ZIN as usize)
    })
}
