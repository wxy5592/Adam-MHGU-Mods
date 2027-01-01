//! Consumer-side contact identities for the optional GU hit extension.
use super::damage::HunterDamage;
use crate::service;

pub mod extensions;

/// The same contact can visit several targets. Addresses are borrowed
/// identities, valid only inside this callback. A reused slot gets a new serial.
/// Direct damage has no contact address or serial (both zero).
#[repr(C)]
#[derive(Clone, Copy)]
pub struct HitContext {
    pub actor: u32,
    pub hit: u32,
    pub target: u32,
    pub serial: u16,
    pub tag: u16,
}

impl HitContext {
    pub fn is_direct(&self) -> bool {
        self.hit == 0
    }

    pub fn hand(&self) -> Option<usize> {
        crate::weapon::style::action::melee::BLADE_CONTACT_OFFSETS
            .iter()
            .position(|&offset| self.hit.wrapping_sub(self.actor) == offset)
    }
}
