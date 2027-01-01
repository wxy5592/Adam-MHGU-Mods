//! Optional Frontier weapon skills. The combat provider owns FSK1 and applies
//! the equipped-weapon restriction. The weapon menu edits any supported family.
use mhgu_sdk::service;

const NAME: &core::ffi::CStr = c"adam::HidenV1";
const TAG: u32 = u32::from_le_bytes(*b"HID1");
const MENU: &core::ffi::CStr = c"adam::HidenMenuV1";
const READY: u32 = u32::from_le_bytes(*b"HIM1");

/// Actual GU weapon IDs in T order, including both extensions. No carrier IDs.
pub const WEAPONS: [u32; 14] = [1, 11, 0, 7, 2, 12, 3, 9, 4, 6, 10, 17, 8, 16];

#[repr(C)]
pub struct Api {
    /// 0..=4: off, untrained, adept, expert, full. Legacy bit 3 is retired.
    /// Invalid weapon or unavailable slot returns u32::MAX.
    pub read: extern "C" fn(u32) -> u32,
    pub write: extern "C" fn(u32, u32) -> bool,
    /// Effective rank for the current local weapon, capped at 4.
    pub rank: extern "C" fn(u32) -> u32,
}

#[repr(C)]
pub struct Menu(pub extern "C" fn());

/// # Safety
/// Publish once from the resident combat provider on the GU init thread.
pub unsafe fn publish(api: &'static Api) -> bool {
    if !unsafe { service::publish(NAME, TAG, api) } {
        return false;
    }
    if let Some(menu) = unsafe { service::find::<Menu>(MENU, READY) } {
        (menu.0)();
    }
    true
}

/// # Safety
/// Register once from the resident weapon menu on the GU init thread.
pub unsafe fn when_ready(menu: &'static Menu) -> bool {
    if api().is_some() {
        (menu.0)();
        true
    } else {
        unsafe { service::publish(MENU, READY, menu) }
    }
}

pub fn api() -> Option<&'static Api> {
    unsafe { service::find_on_game_thread(NAME, TAG) }
}

pub fn rank(weapon: u32) -> u32 {
    api().map_or(0, |api| (api.rank)(weapon))
}

pub fn active(weapon: u32) -> bool {
    rank(weapon) >= 4
}

const STAR: &core::ffi::CStr = c"adam::MagnetStarV1";
const STAR_TAG: u32 = u32::from_le_bytes(*b"MGS1");

/// Optional w13 controller. Combat owns the timer, the controller owns
/// the gauge and the 4038 particle bank. Zero ends the local boost.
#[repr(C)]
pub struct MagnetStar {
    pub refill_owner: extern "C" fn(u32),
    /// # Safety
    /// Pass a live quest hunter on the game thread. Selector 0 queues the bank
    /// without emitting anything (ignored by older controllers). 40..42 play FX.
    pub emit: unsafe extern "C" fn(u32, u16),
}

impl MagnetStar {
    /// # Safety
    /// Publish once from the resident Magnet Spike controller on the init thread.
    pub unsafe fn publish(&'static self) -> bool {
        unsafe { service::publish(STAR, STAR_TAG, self) }
    }

    pub fn find() -> Option<&'static Self> {
        unsafe { service::find_on_game_thread(STAR, STAR_TAG) }
    }
}
