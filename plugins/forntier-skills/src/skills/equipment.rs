//! Local quest equipment. Expanded hunters may inherit a native category
//! or use a private great sword cEquip. The registry identifies the weapon.
use mhgu_sdk::weapon::{EquippedWeapon, registry::WeaponRegistry, style::hunter};

// WPN9 and WPN8 share the first two ARM words. Use the typed V8 API on V8.
#[repr(C)]
struct RegistryPrefix {
    _register: usize,
    equipped: Option<extern "C" fn() -> u32>,
}

pub(super) const ACCEL_AXE: u8 = 18;

// Use the equipment category even in town, before a quest gauge exists.
// The village carrier may still be a bow or bowgun. In that case consult
// the registry before rejecting an equipped expanded melee weapon.
pub(super) unsafe fn blade(actor: u32) -> bool {
    match unsafe { hunter::equipped_weapon(actor) } {
        Some(0..=3 | 7..=9 | 11..=14 | 16..=18) => true,
        Some(4 | 6 | 10) => matches!(unsafe { local_kind(actor) }, Some(16..=18)),
        _ => false,
    }
}

pub(super) fn local_ranged() -> bool {
    unsafe {
        let manager = read::<u32>(forge::mem::text_addr(), 0x1885b58);
        manager != 0
            && read::<u8>(manager, 40028) == 0
            && matches!(hunter::local().and_then(|actor| local_kind(actor)), Some(4 | 6 | 10))
    }
}

pub(super) fn can_charge() -> bool {
    unsafe {
        let manager = read::<u32>(forge::mem::text_addr(), 0x1885b58);
        manager != 0
            && read::<u8>(manager, 40028) == 0
            && matches!(
                hunter::local().and_then(|actor| local_kind(actor)),
                Some(0 | 2 | 3 | 7 | 8 | 10 | 13 | 14 | 16..=18)
            )
    }
}

// The display uses the same eligible guard categories as fortress::apply.
// Heavy bowgun can guard but never receives Z017 promotion.
pub(crate) fn can_promote_guard() -> bool {
    unsafe {
        matches!(
            hunter::local().and_then(|actor| local_kind(actor)),
            Some(0 | 1 | 3 | 7 | 8 | 9 | 14 | 16..=18)
        )
    }
}

pub(super) fn local_blade() -> bool {
    unsafe {
        let manager = read::<u32>(forge::mem::text_addr(), 0x1885b58);
        manager != 0
            && read::<u8>(manager, 40028) == 0
            && hunter::local().is_some_and(|actor| blade(actor))
    }
}

/// Call on the game thread, after verifying the local hunter.
pub(super) unsafe fn local_kind(actor: u32) -> Option<u8> {
    let native = unsafe { hunter::equipped_weapon(actor)? };
    let v9 = unsafe {
        mhgu_sdk::service::find_on_game_thread::<RegistryPrefix>(
            c"mhgu::WeaponRegistryV9",
            u32::from_le_bytes(*b"WPN9"),
        )
    };
    let custom = if let Some(api) = v9 {
        api.equipped.and_then(|equipped| match equipped() {
            key @ 0x10010..=0x1ffff => Some(key as u16),
            _ => None,
        })
    } else {
        WeaponRegistry::current().and_then(|r| match r.equipped() {
            Some(EquippedWeapon::Custom(id)) => Some(id.get()),
            _ => None,
        })
    };
    match custom {
        Some(id @ 16..=18) => Some(id as u8),
        // Other registered classes have no Frontier mapping. Their GU
        // carrier and the low byte of a wide ID are not their weapon type.
        Some(_) => None,
        None => Some(native),
    }
}

// One confirmed menu change may affect multiple status modifiers. Refresh
// the local action snapshot once, when all changed callbacks have finished.
static REFRESH: mhgu_sdk::sync::Shared<bool> = mhgu_sdk::sync::Shared::new(false);

pub(super) fn request_refresh() {
    REFRESH.with(|pending| *pending = true);
}

pub(super) fn finish_changes() {
    if !REFRESH.with(core::mem::take) {
        return;
    }
    unsafe {
        if let Some(actor) = hunter::local()
            && hunter::is_quest(actor)
            && hunter::is_alive(actor)
            && ((actor + 5068) as *const u8).read() & 13 == 1
            && ((actor + 4) as *const u8).read() != 0
        {
            refresh(actor);
        }
    }
}

pub(super) fn frontier_row(raw: u8) -> Option<usize> {
    // Registry keys override the GU category. IG follows DB, CB follows GS.
    match raw {
        16 => Some(13),
        17 => Some(11),
        ACCEL_AXE => Some(12),
        _ => {
            const FZ: [usize; 15] = [0, 4, 2, 3, 1, usize::MAX, 5, 7, 12, 9, 10, 6, 8, 6, 0];
            FZ.get(raw as usize).copied().filter(|&w| w < 14)
        }
    }
}

unsafe fn read<T: Copy>(base: u32, offset: u32) -> T {
    unsafe { ((base + offset) as *const T).read() }
}

// Called on the live local quest hunter. Keep the existing ELF replay symbol.
// Rebuild the panel as in 27B9C8, then refresh the current attack snapshot as
// in 283090 so the switch also takes effect during a long-running action.
core::arch::global_asm!(".hidden lion_refresh");
#[inline(never)]
#[unsafe(export_name = "lion_refresh")]
pub(super) unsafe extern "C" fn refresh(actor: u32) {
    unsafe {
        let equipment = ((actor + 5060) as *const u32).read();
        if equipment == 0 {
            return;
        }
        let base = forge::mem::text_addr();
        let recalc: unsafe extern "C" fn(u32, u32, u32, u32, u32) -> u32 =
            core::mem::transmute(base + 0xe1fe4);
        let snapshot: unsafe extern "C" fn(u32, u32) -> u32 = core::mem::transmute(base + 0xe6890);
        let table = (actor as *const u32).read();
        let style = ((table + 360) as *const unsafe extern "C" fn(u32) -> u32).read();
        let context = ((equipment + 1296) as *const u32).read();
        recalc(equipment + 4, actor, context, 0, style(actor) & 7);
        snapshot(equipment + 4, actor);
    }
}

fn coating(id: u32, flags: u32) -> bool {
    // 11B7AF4 replaces the weapon's own element only for these status bottles.
    matches!((id, flags), (5, 2) | (6, 4) | (7, 1) | (9, 0x20000))
}

// 4A1B38/50/6C. A projectile retains its own type and owner even if the
// hunter changes ammo while it is in flight.
pub(super) unsafe fn setup(actor: u32, contact: u32, family: u32) -> Option<u32> {
    unsafe {
        if read::<u8>(contact, 16) != 2 {
            return None;
        }
        let projectile: u32 = read(contact, 12);
        if projectile == 0 {
            return None;
        }
        let setup: u32 = read(projectile, 4972);
        (setup != 0 && read::<u32>(setup, 12) == actor && read::<u32>(setup, 4) == family)
            .then_some(setup)
    }
}

// 470E70, 4718CC and 11B7AF4. Weapon blast already uses the panel multiplier.
pub(super) unsafe fn status_round(actor: u32, contact: u32, weapon: u8, flags: u32) -> bool {
    unsafe {
        match weapon {
            4 | 6 => setup(actor, contact, 42).is_some_and(|p| {
                // GU 470E70 and 4718CC apply independent element/status
                // skills. The flags exclude fixed explosions and exhaust.
                match read::<u8>(p, 8) {
                    22..=28 | 71 => matches!(flags, 1 | 2 | 4),
                    38 | 44 => flags == 0x20000,
                    _ => false,
                }
            }),
            10 => {
                if read::<u8>(contact, 16) == 0 {
                    return coating(read(actor, 11128), flags); // 11B7A94, 2FF984
                }
                setup(actor, contact, 52).is_some_and(|p| coating(read(p, 28), flags)) // 4792FC
                    || setup(actor, contact, 53).is_some_and(|p| coating(read(p, 44), flags)) // 47BE2C
            }
            _ => false,
        }
    }
}
