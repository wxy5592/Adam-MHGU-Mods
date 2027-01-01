//! GU 1.4 horizontal root motion. The first resident subscriber owns 281F00.
use core::ffi::c_void;
use mhgu_sdk::{
    service,
    sync::Shared,
    weapon::style::{self, action, movement},
};

pub enum Motion {
    Walk,
    Hammer,
    Axe,
}

/// The mapped actions using Frontier's common drawn movement bonus.
/// # Safety
/// Pass a live local quest hunter and its actual weapon on the game thread.
pub unsafe fn motion(actor: u32, weapon: u8) -> Option<Motion> {
    let (group, slot) = unsafe { action::current(actor) };
    // GU 2E5810 routes all three slots through the same weapon switch.
    // Slot 16, like 0 and 30, requests 5004 or a carrier-specific walk.
    if group == 2 && matches!(slot, 0 | 16 | 30) && unsafe { action::weapon_drawn(actor) } {
        Some(Motion::Walk)
    } else if weapon == 2
        && group == 16
        && unsafe { *((actor + 5) as *const u8) } == 2
        && matches!(slot, 7..=10 | 22 | 23 | 28 | 29 | 39 | 40 | 71 | 86 |
                96 | 99..=101 | 126 | 130 | 131 | 133..=135)
    {
        Some(Motion::Hammer)
    } else if weapon == 8
        && matches!(action::custom_id(group, slot), Some(113 | 164))
        && style::selected(8) == Some(13)
    {
        Some(Motion::Axe)
    } else {
        None
    }
}

pub type Skill = unsafe extern "C" fn(u32) -> f32;

#[repr(C)]
pub struct Weapon {
    /// Merge the skill's common bonus with weapon effects before the native step.
    pub before: unsafe extern "C" fn(u32, f32) -> f32,
    pub after: unsafe extern "C" fn(u32),
}

type Clients = (Option<Skill>, Option<&'static Weapon>);
static CLIENTS: Shared<Clients> = Shared::new((None, None));
static mut RESUME: *const c_void = core::ptr::null();

#[repr(C)]
struct Travel(extern "C" fn(Option<Skill>, Option<&'static Weapon>) -> bool);

extern "C" fn connect(skill: Option<Skill>, weapon: Option<&'static Weapon>) -> bool {
    CLIENTS.with(|(s, w)| {
        if let Some(cb) = skill {
            if let Some(old) = *s {
                return core::ptr::fn_addr_eq(old, cb);
            }
            *s = Some(cb);
        } else if let Some(cb) = weapon {
            if let Some(old) = *w {
                return core::ptr::eq(old, cb);
            }
            *w = Some(cb);
        }
        true
    })
}

/// # Safety
/// Register exactly one process-lifetime client during serialized GU initialization.
pub unsafe fn subscribe(skill: Option<Skill>, weapon: Option<&'static Weapon>) -> bool {
    const NAME: &core::ffi::CStr = c"frontier::TravelV1";
    const TAG: u32 = u32::from_le_bytes(*b"TRV1");
    static API: Travel = Travel(connect);
    if skill.is_some() == weapon.is_some() {
        return false;
    }
    unsafe {
        if let Some(api) = service::find::<Travel>(NAME, TAG) {
            return (api.0)(skill, weapon);
        }
        let site = (forge_sys::mem::forge_mem_getMainTextAddr() + 0x281f00) as *const u32;
        if site.cast::<[u32; 2]>().read() != [0xe1a04000, 0xe3000fe8] {
            return false;
        }
        forge_sys::hook::forge_hook_create(site.cast(), enter as *const _, &raw mut RESUME);
        !RESUME.is_null() && service::publish(NAME, TAG, &API) && connect(skill, weapon)
    }
}

// Keep 281EF8 free for the SnS controller. Undo and reconstruct the original
// two pushes. Forge replays mov r4,r0 and movw r0,#0xfe8 at 281F00.
#[unsafe(naked)]
unsafe extern "C" fn enter(_actor: u32) {
    core::arch::naked_asm!(
        "vpop {{d8-d9}}", "pop {{r4-r7,fp,lr}}", "b {}", sym step
    );
}

#[unsafe(naked)]
unsafe extern "C" fn native(_actor: u32, _resume: *const c_void) {
    core::arch::naked_asm!("push {{r4-r7,fp,lr}}", "vpush {{d8-d9}}", "bx r1");
}

unsafe extern "C" fn step(actor: u32) {
    let (skill, weapon) = CLIENTS.with(|c| *c);
    unsafe {
        let common = skill.map_or(0., |query| query(actor));
        let bonus = weapon.map_or(common, |w| (w.before)(actor, common));
        let start = (bonus > 0.).then(|| movement::position(actor));
        native(actor, RESUME);
        if let Some(start) = start {
            for axis in [0, 2] {
                let at = (actor + 64 + axis as u32 * 4) as *mut f32;
                let end = at.read();
                at.write(end + (end - start[axis]) * bonus);
            }
        }
        if let Some(w) = weapon {
            (w.after)(actor);
        }
    }
}
