//! Optional, per-character settings supplied by 07 on the game thread.
//! Each consumer still owns its style, actor and action checks.
use mhgu_sdk::service;

const NAME: &core::ffi::CStr = c"frontier::WeaponFlavorV1";
const MAGIC: u32 = u32::from_le_bytes(*b"WFL1");

// Permanent bit indices. New options append regardless of display order.
pub const PAIR: u32 = 0;
pub const INVERSION: u32 = 1;
pub const AXE_DAY: u32 = 2;
pub const BLADE_POLISH: u32 = 3;
pub const BLADE_DAY: u32 = 4;
pub const TONFA_DAY: u32 = 5;
pub const SNS_DAY: u32 = 6;
pub const LS_DAY: u32 = 7;
pub const GL_DAY: u32 = 8;
pub const GS_DAY: u32 = 9;
pub const MAGNET_DAY: u32 = 10;
pub const SNS_VACUUM: u32 = 11;
pub const TONFA_EX: u32 = 12;
pub const TONFA_COMBO: u32 = 13;
pub const BLADE_SPIN: u32 = 14;
pub const BLADE_SWEEP: u32 = 15;
pub const LS_THRUST: u32 = 16;
pub const LS_RISE: u32 = 17;
pub const LS_FADE: u32 = 18;
pub const LS_FLASH: u32 = 19;
pub const LS_DRAW: u32 = 20;
pub const GL_RISE: u32 = 21;
pub const GL_SWEEP: u32 = 22;
pub const GL_DRAW: u32 = 23;
pub const SNS_SLIDE: u32 = 24;
pub const SNS_BASH: u32 = 25;
pub const SNS_COMBO: u32 = 26;
pub const GS_RISE: u32 = 27;
pub const GS_SWEEP: u32 = 28;
pub const GS_GUARD: u32 = 29;
pub const AXE_STUN: u32 = 30;
pub const AXE_GUARD: u32 = 31;
pub const AXE_MOVE: u32 = 32;
pub const LANCE_BASH: u32 = 33;
pub const LANCE_FINISH: u32 = 34;
pub const LANCE_DRAW: u32 = 35;
pub const HAMMER_RISE: u32 = 36;
pub const HORN_PLAY: u32 = 37;
pub const HORN_HANDLE: u32 = 38;
pub const HAMMER_MOVE: u32 = 39;
pub const GL_LEVEL: u32 = 42;

/// Per-weapon 96/1. The argument is the GU equipment ID, including 16/17.
pub const DRAWN_MOVE: u32 = 64;
pub const CARVE_MEAT: u32 = 96;
pub const REWARD: u32 = 115;
/// Sigil 75, rows 185..187 (normal, wide, long). One active at a time.
pub const GL_FAMILY: u32 = 313;
pub const BOW_CUT_ARC: u32 = 340;
pub const SIGIL_STUN: u32 = 384;
pub const BALLOON: u32 = 416;
pub const BALLISTA: u32 = 448;
pub const DECOY: u32 = 480;
pub const AZURE_SWORD: u32 = 512;
pub const AZURE_LANCE: u32 = 515;
pub const AZURE_GREAT: u32 = 518;
pub const AZURE_LONG: u32 = 521;
pub const AZURE_DUAL: u32 = 524;
pub const AZURE_HAMMER: u32 = 527;
pub const LBG_CLUSTER: u32 = 530;
pub const LBG_SCATTER: u32 = 531;
pub const LANCE_DRILL: u32 = 532;
pub const HBG_CLUSTER: u32 = 533;
pub const HBG_SCATTER: u32 = 534;
pub const BOW_NEUTRAL: u32 = 535;
pub const SNS_NEUTRAL: u32 = 536;
pub const SONIC: u32 = 544;
pub const TREASURE: u32 = 576;
/// Rank overrides for jewels 87 and 88. A legacy enabled row with neither bit is 89.
pub const SETSUNA_SMALL: u32 = 344;
pub const SETSUNA_MEDIUM: u32 = 363;
/// Hunter jewel 89. Indexed by the equipped GU/extension ID, never the carrier.
pub const SETSUNA: u32 = 736;
pub const fn setsuna_weapon(id: u32) -> bool {
    matches!(id, 0 | 1 | 3 | 7 | 8 | 9 | 11 | 14 | 16..=18)
}

#[repr(C)]
pub struct SigilFx(pub extern "C" fn(u32));

const FX_NAME: &core::ffi::CStr = c"frontier::SigilFxV1";
const FX_MAGIC: u32 = u32::from_le_bytes(*b"SFX1");

/// # Safety
/// Publish once from the resident 07 Forge entry point.
pub unsafe fn publish_fx(api: &'static SigilFx) -> bool {
    unsafe { service::publish(FX_NAME, FX_MAGIC, api) }
}

/// Notify 07 when a matching attack is armed. It owns clip deduplication,
/// the delayed 87/3 effect and its resources. No effect without the provider.
pub fn sigil_flash(actor: u32) {
    if let Some(api) = unsafe { service::find_on_game_thread::<SigilFx>(FX_NAME, FX_MAGIC) } {
        (api.0)(actor);
    }
}

/// A v2.0 provider rejects unknown indices. Probe support separately because
/// the two existing vacuum effects are normally on without a provider.
pub const HAS_SNS_VACUUM: u32 = 0x8000_0000 | SNS_VACUUM;
/// Resource capability, independent of the local player's toggle for peer playback.
pub const HAS_SNS_VACUUM_FX: u32 = 0x4000_0000 | SNS_VACUUM;

pub fn sns_vacuum() -> bool {
    !enabled(HAS_SNS_VACUUM) || enabled(SNS_VACUUM)
}

#[repr(C)]
pub struct Settings {
    pub enabled: extern "C" fn(u32) -> bool,
}

/// # Safety
/// Call once in the provider's Forge initialization, with a resident NRO.
pub unsafe fn publish(settings: &'static Settings) -> bool {
    unsafe { service::publish(NAME, MAGIC, settings) }
}

/// Query at the action event, never cache a missing provider at startup.
pub fn enabled(index: u32) -> bool {
    // SAFETY: only this ABI is published with the WFL1 tag. GU rejects other threads.
    unsafe { service::find_on_game_thread::<Settings>(NAME, MAGIC) }
        .is_some_and(|settings| (settings.enabled)(index))
}

/// Only the magnet controller recognizes its own submitted slash resources
/// and knows whether a remote attack has weapon day enabled.
#[repr(C)]
pub struct MagnetCut(pub extern "C" fn(actor: u32, shape: u32) -> u32);
const CUT_NAME: &core::ffi::CStr = c"frontier::MagnetCutV1";
const CUT_TAG: u32 = u32::from_le_bytes(*b"MCU1");

/// # Safety
/// The provider must remain resident and use the MCU1 ABI.
pub unsafe fn publish_magnet_cut(api: &'static MagnetCut) -> bool {
    unsafe { service::publish(CUT_NAME, CUT_TAG, api) }
}
pub fn magnet_cut(actor: u32, shape: u32) -> u32 {
    unsafe { service::find_on_game_thread::<MagnetCut>(CUT_NAME, CUT_TAG) }
        .map_or(0, |api| (api.0)(actor, shape))
}

// A clear bit retains legacy half wear.
pub const DUAL_WEAR: u32 = 755;
pub const TONFA_WEAR: u32 = 756;
// 128 + sigil row 232 is already a Setsuna bit. DB01 begins at 768.
pub const LBG_DAY: u32 = 757;
pub const LBG_JUST: u32 = 758;
pub const HAMMER_DAY: u32 = 759;
pub const HAMMER_SWING: u32 = 760;
pub mod component;
pub mod hammer;
pub mod hiden;
pub mod light;
pub mod travel;

/// Live local defense overflow. Independent of WFL1 and its saved settings.
#[repr(C)]
pub struct GuardBoost(pub extern "C" fn(u32) -> bool);
const GUARD_NAME: &core::ffi::CStr = c"frontier::GuardBoostV1";
const GUARD_TAG: u32 = u32::from_le_bytes(*b"FGB1");

/// # Safety
/// Publish only a permanent provider during Forge initialization.
pub unsafe fn publish_guard_boost(api: &'static GuardBoost) -> bool {
    unsafe { service::publish(GUARD_NAME, GUARD_TAG, api) }
}

pub fn guard_boost(actor: u32) -> bool {
    unsafe { service::find_on_game_thread::<GuardBoost>(GUARD_NAME, GUARD_TAG) }
        .is_some_and(|api| (api.0)(actor))
}
