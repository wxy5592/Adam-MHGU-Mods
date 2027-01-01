#![no_std]
extern crate alloc;

// MHGURecomp's local Forge threshold is Error. Keep the host configuration
// intact and compile every diagnostic out of the ordinary package.
macro_rules! trace {
    ($($arg:tt)*) => {{
        #[cfg(damage_trace)]
        forge::log::prelude::error!("[FS4] {}", format_args!($($arg)*));
    }};
}

mod menu;
mod skills;

use core::sync::atomic::{AtomicU8, Ordering};
use mhfz_sdk::flavor;
use mhgu_sdk::service;

#[repr(C)]
struct Combat(extern "C" fn());

const DORMANT: u8 = 0;
const WAITING: u8 = 1;
const JEWEL: u8 = 2;
const FULL: u8 = 3;
const PENDING: u8 = 4;
const ID: u32 = u32::from_le_bytes(*b"ACB1");
static MODE: AtomicU8 = AtomicU8::new(DORMANT);

fn jewel_only() -> bool {
    MODE.load(Ordering::Acquire) == JEWEL
}

extern "C" fn activate_skills() {
    if MODE
        .compare_exchange(WAITING, PENDING, Ordering::AcqRel, Ordering::Acquire)
        .is_ok()
    {
        unsafe { menu::install() };
        // The scene queue drains after the SDK publishes the damage services.
        // Never mistake content-first initialization for an older SDK.
        mhgu_sdk::scene::when_ready(install_full);
    }
}

extern "C" fn install_full() {
    if MODE
        .compare_exchange(PENDING, FULL, Ordering::AcqRel, Ordering::Acquire)
        .is_ok()
    {
        unsafe { skills::install() };
    }
}

extern "C" fn register() {
    static API: Combat = Combat(activate_skills);
    unsafe {
        if !service::publish(c"adam::CombatV1", ID, &API) {
            forge::log::prelude::warn!("frontier-combat: duplicate provider");
            return;
        }
        MODE.store(WAITING, Ordering::Release);
        if service::find::<u32>(c"adam::FrontierSkillsV1", u32::from_le_bytes(*b"FSR1")) == Some(&1)
        {
            activate_skills();
        }
    }
}

// A single decision after Forge initializes all resident plugins. In jewel-only
// mode no FSK1 is read, and only the shared guard pipeline may subscribe.
#[unsafe(no_mangle)]
pub extern "C" fn forge_onUpdate() {
    // All resident NROs have initialized. Older providers may lack SceneV1.
    if MODE.load(Ordering::Acquire) == PENDING {
        install_full();
    }
    if MODE.load(Ordering::Acquire) == FULL {
        skills::finish_queries();
    }
    #[cfg(skill_fx)]
    if matches!(MODE.load(Ordering::Acquire), FULL | JEWEL) {
        unsafe { skills::preload::update() };
    }
    if MODE.load(Ordering::Acquire) == FULL {
        skills::encourage::expire();
        #[cfg(skill_fx)]
        skills::hud::expire();
        skills::observe_quest();
        skills::hiden::observe();
    }
    if MODE.load(Ordering::Acquire) != WAITING {
        return;
    }
    unsafe {
        // The shared WFL1 provider may exist for dual wield or weapon day
        // alone. Query the sigil capability, independently of its saved toggle.
        let enabled = service::find::<flavor::Settings>(
            c"frontier::WeaponFlavorV1",
            u32::from_le_bytes(*b"WFL1"),
        )
        .is_some_and(|provider| (provider.enabled)(flavor::HAS_SNS_VACUUM_FX));
        if MODE
            .compare_exchange(
                WAITING,
                if enabled { JEWEL } else { DORMANT },
                Ordering::AcqRel,
                Ordering::Acquire,
            )
            .is_ok()
        {
            if enabled {
                skills::install();
            }
            if flavor::hammer::Snapshot::available() {
                skills::hammer_contact();
            }
        }
    }
}

#[forge::entry]
fn main() {
    forge::log::prelude::info!(concat!("frontier-combat v", env!("CARGO_PKG_VERSION")));
    trace!("damage trace v{} enabled", env!("CARGO_PKG_VERSION"));
    adam_sdk::when_ready(register);
}
