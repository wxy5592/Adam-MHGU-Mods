//! Register the skill menu with the resident combat provider in either order.
#![no_std]
use mhgu_sdk::service;
#[cfg(skill_fx)]
mod ammo;
#[cfg(skill_fx)]
mod drum;

#[repr(C)]
struct Combat(extern "C" fn());

extern "C" fn register() {
    static VERSION: u32 = 1;
    unsafe {
        if !service::publish(
            c"adam::FrontierSkillsV1",
            u32::from_le_bytes(*b"FSR1"),
            &VERSION,
        ) {
            forge::log::prelude::warn!("frontier-skills: duplicate registration");
            return;
        }
        #[cfg(skill_fx)]
        {
            service::publish(c"adam::DrumV1", u32::from_le_bytes(*b"DRM1"), &drum::FRAME);
            service::publish(c"adam::SkillHudV1", u32::from_le_bytes(*b"SHD1"), &drum::ICONS);
            service::publish(c"adam::AmmoHudV1", u32::from_le_bytes(*b"AMH1"), &ammo::FLASH);
        }
        if let Some(api) = service::find::<Combat>(c"adam::CombatV1", u32::from_le_bytes(*b"ACB1"))
        {
            (api.0)();
        }
    }
}

#[forge::entry]
fn main() {
    adam_sdk::when_ready(register);
}
