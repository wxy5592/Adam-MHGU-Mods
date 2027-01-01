//! Read-only prefix of the EQM1 equipment manager, for older SDK clients.
//! Layout matches equipment::{EquipmentSlot, EquipmentView, ServiceV1}.
use crate::{armor::ArmorPart, service::Endpoint};
use core::mem::MaybeUninit;

#[allow(dead_code)]
#[repr(u8)]
enum Slot {
    Weapon,
    Armor(ArmorPart),
    Amulet,
}

#[allow(dead_code)]
#[repr(u8)]
enum View {
    Weapon {
        class: u16,
        id: u16,
        model_id: u16,
        level: u16,
    },
    Armor {
        part: ArmorPart,
        series: u16,
        model_id: u16,
        level: u16,
    },
    Amulet {
        tier: u8,
    },
}

#[repr(C)]
struct EquipmentManager {
    catalogue: [usize; 4],
    armor: usize,
    amulets: usize,
    slot: unsafe extern "C" fn(u32, Slot, bool, *mut View) -> bool,
}
const API: Endpoint<EquipmentManager> = Endpoint::new(c"mhgu::EquipmentManagerV1", *b"EQM1");

/// Actual class, full ID, one-based level. Does not follow preview equipment.
/// # Safety
/// The actor must be a live hunter on the game thread.
pub unsafe fn weapon(actor: u32) -> Option<(u16, u16, u16)> {
    let api = unsafe { API.find_on_game_thread()? };
    let mut view = MaybeUninit::uninit();
    if !unsafe { (api.slot)(actor, Slot::Weapon, false, view.as_mut_ptr()) } {
        return None;
    }
    match unsafe { view.assume_init() } {
        View::Weapon {
            class, id, level, ..
        } => Some((class, id, level)),
        _ => None,
    }
}

/// Run the same per-element equipment modifiers as E2DB4, before the
/// per-channel cap. No status query, synthetic attack or RNG advancement.
/// # Safety
/// The actor and its equipment must be live on the game thread.
pub unsafe fn adjusted_element(actor: u32, kind: u16, amount: u16) -> u16 {
    if !(1..=5).contains(&kind) || amount == 0 || actor == 0 {
        return 0;
    }
    unsafe {
        let eq = ((actor + 5060) as *const u32).read_unaligned();
        if eq == 0 {
            return 0;
        }
        let apply: unsafe extern "C" fn(u32, u32, u32, *mut i32, *mut f32) -> u32 =
            core::mem::transmute(crate::memory::entry(0xe690c));
        let mut index = i32::from(kind);
        let mut value = f32::from(amount);
        apply(
            eq + 4,
            actor,
            ((eq + 1296) as *const u32).read_unaligned(),
            &mut index,
            &mut value,
        );
        (value as u16).min(128)
    }
}
