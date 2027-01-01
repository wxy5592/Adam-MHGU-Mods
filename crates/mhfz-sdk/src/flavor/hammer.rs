//! Read-only w02 snapshots. The controller owns timing and the SDT row,
//! while the optional weapon component owns local and peer Azure levels.
use mhgu_sdk::service;

const NAME: &core::ffi::CStr = c"frontier::HammerSnapshotV1";
const TAG: u32 = u32::from_le_bytes(*b"HMS1");
const AZURE: &core::ffi::CStr = c"adam::HammerAzureV1";
const AZURE_TAG: u32 = u32::from_le_bytes(*b"HMA1");
const MOVEMENT: &core::ffi::CStr = c"adam::HammerTravelV1";
const MOVEMENT_TAG: u32 = u32::from_le_bytes(*b"HMT1");
const STUN: &core::ffi::CStr = c"adam::HammerStunV1";
const STUN_TAG: u32 = u32::from_le_bytes(*b"HKO1");

/// Zero means inactive. Bits 0..7 hold the source action plus one, bit 8
/// the instant-strike window, bit 9 moving charge, bit 10 the confirmed
/// primary SDT 259 contact with the same serial. Bits 16..31 contain
/// the exact SDT row only inside the synchronous attack submission.
#[repr(C)]
pub struct Snapshot(pub extern "C" fn(actor: u32) -> u32);

impl Snapshot {
    pub fn available() -> bool {
        unsafe { service::find_on_game_thread::<Self>(NAME, TAG) }.is_some()
    }

    /// # Safety
    /// Publish once from the resident hammer controller on the GU thread.
    pub unsafe fn publish(&'static self) -> bool {
        unsafe { service::publish(NAME, TAG, self) }
    }

    /// The caller must match the actual custom action before using a snapshot.
    pub fn read(actor: u32, action: u8) -> u32 {
        let Some(api) = (unsafe { service::find_on_game_thread::<Self>(NAME, TAG) }) else {
            return 0;
        };
        let value = (api.0)(actor);
        if value & 255 == u32::from(action) + 1 {
            value
        } else {
            0
        }
    }

    /// Undo only the accepted network aliases. A different action must
    /// never inherit a submitted row or an old charge release.
    pub fn for_slot(actor: u32, slot: u8) -> u32 {
        Self::read(
            actor,
            match slot {
                108 => 8,
                131 => 31,
                143 | 144 => 43,
                id => id,
            },
        )
    }

    /// Effective reach: ordinary, long or extra long. A third sigil caps at two.
    pub fn azure(actor: u32) -> u8 {
        unsafe { service::find_on_game_thread::<Azure>(AZURE, AZURE_TAG) }
            .map_or(0, |api| (api.0)(actor).min(2) as u8)
    }

    /// Only for the local controller's active charge walk, outside 281F00.
    /// 817CC7F2 takes the larger common bonus; 811E1D50 adds row 82.
    pub fn movement(actor: u32) -> f32 {
        let skill = unsafe { service::find_on_game_thread::<Movement>(MOVEMENT, MOVEMENT_TAG) }
            .map_or(0., |api| (api.0)(actor));
        let common = if super::enabled(super::DRAWN_MOVE + 2) {
            skill.max(0.2)
        } else {
            skill
        };
        1. + common + charge_bonus()
    }

    pub fn finisher(actor: u32, hit: u32) -> bool {
        hit.wrapping_sub(actor) == 12320 && Self::read(actor, 43) & 1024 != 0
    }

    /// GU uses a signed byte for the effect check and an unsigned byte in
    /// the damage resolver. Only the latter may see a value above 127.
    pub fn resolved_stun(actor: u32, hit: u32, serial: u16) -> u8 {
        let amount = unsafe { service::find_on_game_thread::<Stun>(STUN, STUN_TAG) }
            .map_or(0, |api| (api.0)(actor, hit, serial));
        if amount > 127 {
            amount
        } else if Self::finisher(actor, hit) {
            130
        } else {
            127
        }
    }
}

pub fn charge_bonus() -> f32 {
    [0.15, 0.25, 0.35]
        .into_iter()
        .enumerate()
        .find(|(i, _)| super::enabled(super::HAMMER_MOVE + *i as u32))
        .map_or(0., |(_, bonus)| bonus)
}

#[repr(C)]
pub struct Movement(pub extern "C" fn(actor: u32) -> f32);

#[repr(C)]
pub struct Stun(pub extern "C" fn(actor: u32, hit: u32, serial: u16) -> u8);

impl Stun {
    /// # Safety
    /// Publish once from the resident paired-weapons component on the GU thread.
    pub unsafe fn publish(&'static self) -> bool {
        unsafe { service::publish(STUN, STUN_TAG, self) }
    }
}

impl Movement {
    /// # Safety
    /// Publish once from the resident combat component on the GU thread.
    pub unsafe fn publish(&'static self) -> bool {
        unsafe { service::publish(MOVEMENT, MOVEMENT_TAG, self) }
    }
}

#[repr(C)]
pub struct Azure(pub extern "C" fn(actor: u32) -> u32);

impl Azure {
    /// # Safety
    /// Publish once from the resident paired-weapons component on the GU thread.
    pub unsafe fn publish(&'static self) -> bool {
        unsafe { service::publish(AZURE, AZURE_TAG, self) }
    }
}
