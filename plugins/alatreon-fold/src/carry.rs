use super::MODEL;
use mhgu_sdk::{
    equipment_effect::{
        self, EffectTemplate, EquipmentEffectRegistry, EquipmentTarget, InstanceHandle, ParamView,
        PartUpdateContext, TemplateId,
    },
    weapon::{EquipmentId, style::hunter},
};
const DRAW: [Vec3; 17] = include!("draw.rs");
const TARGET: EquipmentTarget = EquipmentTarget::extended_weapon(EquipmentId::new(4197).unwrap());
const NAME: &core::ffi::CStr = c"alatreon:carry";
type Vec3 = [f32; 3];
const BACK: Vec3 = [0., -8.5, -45.6];
const TURN: [f32; 4] = [0.01742554, -0.7658338, 0.6428017, -0.0009531543];

unsafe fn field<T: Copy>(p: u32, k: u32) -> T {
    unsafe { ((p + k) as *const T).read_unaligned() }
}
fn sample(path: &[Vec3], frame: f32, joint: u32, cut: usize) -> Option<Vec3> {
    if !frame.is_finite() || frame < 0. || frame > (path.len() - 1) as f32 {
        return None;
    }
    let i = frame as usize;
    if joint != if i < cut { 8 } else { 2 } {
        return None;
    }
    let a = path[i];
    // Chest and wrist coordinates must never be interpolated together.
    if i + 1 >= path.len() || i + 1 == cut {
        return Some(a);
    }
    let b = path[i + 1];
    Some(core::array::from_fn(|k| {
        a[k] + (b[k] - a[k]) * (frame - i as f32)
    }))
}

unsafe fn select(ctx: &PartUpdateContext) -> Option<Vec3> {
    let part = ctx.part;
    if ctx.actor == 0
        || part == 0
        || ctx.role == 3
        || ctx.part_slot != 0
        || ctx.target.key() != TARGET.key()
    {
        return None;
    }
    if unsafe {
        field::<u32>(ctx.actor, 9120) != part || !hunter::uses_primary_model(ctx.actor, MODEL)
    } {
        return None;
    }
    // The standard SDK calls EEF1 just after assigning the current part socket.
    // Only handle stock values. Re-entry, missing motion data and other offsets
    // leave the current transform untouched.
    let (joint, offset, rotation, scale): (u32, Vec3, [f32; 4], Vec3) = unsafe {
        if field::<u32>(part, 48) != ctx.actor || field::<u32>(part, 1168) != 54 {
            return None;
        }
        (
            field(part, 5068),
            field(part, 64),
            field(part, 80),
            field(part, 96),
        )
    };
    if joint == 2 && offset == BACK && rotation == TURN && scale == [0.875; 3] {
        return Some([0., -20.5, -45.6]);
    }
    if offset != [0.; 3] || rotation != [0., 0., 0., 1.] || scale != [1.; 3] || !ctx.is_quest {
        return None;
    }
    let clip = unsafe { field::<u16>(part, 1204) };
    if !(8..=15).contains(&(clip >> 8)) {
        return None;
    }
    let frame = unsafe { field::<f32>(part, 1276) };
    // Cutovers use motion::socket in the installed integrated controller.
    let slot = clip as u8;
    if slot == 2 && matches!(ctx.motion_id, 5002 | 0x103ea) {
        return sample(&DRAW, frame, joint, usize::MAX);
    }
    if joint != 2 || !frame.is_finite() || frame < 0. {
        return None;
    }
    let (start, end, draw) = match slot {
        3 => (74., 92., false),
        5 => (84., 102., false),
        8 => (19., 37., false),
        9 => (40., 58., false),
        62 => (30., 48., false),
        63 => (38., 56., false),
        23 => (0., 17., true),
        40 => (0., 23., true),
        _ => return None,
    };
    let t = ((frame - start) / (end - start)).clamp(0., 1.);
    let u = t * t * (3. - 2. * t);
    Some([0., -12. * if draw { 1. - u } else { u }, 0.])
}
unsafe extern "C" fn create(target: EquipmentTarget, _: *const ParamView) -> InstanceHandle {
    usize::from(target.key() == TARGET.key())
}
#[inline(never)]
unsafe extern "C" fn update(handle: InstanceHandle, raw: *const PartUpdateContext) {
    if handle != 1 {
        return;
    }
    let Some(ctx) = (unsafe { raw.as_ref() }) else {
        return;
    };
    if let Some(v) = unsafe { select(ctx) } {
        if v != [0.; 3] {
            unsafe { ((ctx.part + 64) as *mut Vec3).write_unaligned(v) }
        }
    }
}
static CARRY: EffectTemplate = {
    let mut t = EffectTemplate::new(NAME, &[], create);
    t.on_part_update = Some(update);
    t
};
use core::sync::atomic::{AtomicBool, AtomicU32, Ordering};
static TEMPLATE: AtomicU32 = AtomicU32::new(0);

pub unsafe fn equipped(actor: u32) -> bool {
    let Some(id) = TemplateId::new(TEMPLATE.load(Ordering::Acquire)) else {
        return false;
    };
    let Some(reg) = EquipmentEffectRegistry::current() else {
        return false;
    };
    unsafe { reg.resolve_for_actor(actor, id) == Some(1) }
}

static WAIT_FOR_EQUIPMENT: AtomicBool = AtomicBool::new(false);
fn attach(reg: EquipmentEffectRegistry, allow_wait: bool) {
    match reg.attach_json(TARGET, NAME, b"{}", false) {
        Ok(()) => forge::log::prelude::info!("Alatreon carry: 4197 back offset ready"),
        Err(equipment_effect::RegisterError::NotFound) if allow_wait => {
            WAIT_FOR_EQUIPMENT.store(true, Ordering::Release);
        }
        Err(_) => forge::log::prelude::warn!(
            "Alatreon carry: 4197 unavailable, retaining original socket"
        ),
    }
}
extern "C" fn register() {
    let Some(reg) = EquipmentEffectRegistry::current() else {
        return;
    };
    if let Ok(tid) = reg.register_template(&CARRY) {
        TEMPLATE.store(tid.get(), Ordering::Release);
        attach(reg, true);
    }
}
// Forge may start this mod after EEF1 but before the equipment scanner. The
// first game update runs after all entries. Retry only the missing binding.
pub fn retry() {
    if !WAIT_FOR_EQUIPMENT.load(Ordering::Acquire) {
        return;
    }
    if let Some(reg) = EquipmentEffectRegistry::current()
        && WAIT_FOR_EQUIPMENT.swap(false, Ordering::AcqRel)
    {
        attach(reg, false)
    }
}

pub fn init() {
    equipment_effect::when_ready(register);
}
