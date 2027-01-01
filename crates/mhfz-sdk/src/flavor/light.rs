//! Optional read-only services. WFL1 and HID1 retain their existing ABIs.
use mhgu_sdk::service;

/// FWP1 rows 128 + 142..150. Select the current round, not the gun's first
/// supported round. The paired component owns exclusivity with rows 47/49.
pub const SUPER_RAPID: u32 = 128 + 142;

pub fn super_rapid(index: u8, chain: u8) -> Option<(u8, f32)> {
    let (row, count, scale) = rapid_recipe(index, chain)?;
    super::enabled(SUPER_RAPID + row).then_some((count, scale))
}

/// MHF-Z 811DCCA0, 811DE082. PC A0[ammo].byte2 counts extra projectiles.
/// PC 794 holds nine 68-byte rows with sixteen multipliers each. Only
/// pierce changes over the chain, at index four. The launch scale is 0.5.
/// Excludes the separate skill that adds one shot to ordinary rapid fire.
pub fn rapid_recipe(index: u8, chain: u8) -> Option<(u32, u8, f32)> {
    let (row, count, coefficient): (u32, u8, f32) = match index {
        0 => (0, 5, 1.0),
        1 => (1, 5, 0.9),
        3 => (2, 3, if chain < 4 { 0.75 } else { 0.60 }),
        6 => (3, 3, 0.75),
        9 => (4, 2, 0.9),
        15 => (5, 5, 0.7),
        16..=18 => (u32::from(index - 10), 3, 0.7),
        _ => return None,
    };
    Some((row, count.saturating_add(chain), coefficient * 0.5))
}

/// True only while the local E523 gauge is in its timed phase.
#[repr(C)]
pub struct Gap(pub extern "C" fn() -> bool);
const GAP: &core::ffi::CStr = c"adam::RangedGapV1";
const GAP_TAG: u32 = u32::from_le_bytes(*b"RGP1");

impl Gap {
    /// # Safety
    /// Publish once from the resident combat NRO on the GU thread.
    pub unsafe fn publish(&'static self) -> bool {
        unsafe { service::publish(GAP, GAP_TAG, self) }
    }

    pub fn charged() -> bool {
        unsafe { service::find_on_game_thread::<Self>(GAP, GAP_TAG) }
            .is_some_and(|api| (api.0)())
    }
}

/// For a live primary shell within 16C0C8, return the motion value for the
/// E523 band instead of the normal day band. Zero means no matching scope.
#[repr(C)]
pub struct DayBand(pub extern "C" fn(shell: u32, power: u16) -> u16);
const BAND: &core::ffi::CStr = c"adam::LightBowgunDayBandV1";
const BAND_TAG: u32 = u32::from_le_bytes(*b"LDB1");

impl DayBand {
    /// # Safety
    /// Publish once from the resident weapon component on the GU thread.
    pub unsafe fn publish(&'static self) -> bool {
        unsafe { service::publish(BAND, BAND_TAG, self) }
    }

    pub fn precise(shell: u32, power: u16) -> Option<u16> {
        let api = unsafe { service::find_on_game_thread::<Self>(BAND, BAND_TAG) }?;
        let result = (api.0)(shell, power);
        (result > 0).then_some(result)
    }
}
