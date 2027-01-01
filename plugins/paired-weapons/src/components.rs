//! A single WFL1 provider for four optional NROs. Feature registration
//! is monotonic, so late subscribers never reinstall an existing detour.
use super::*;
use core::sync::atomic::{AtomicU32, Ordering};
use flavor::component::{self, DUAL, SIGILS, TONFA};
static ACTIVE: AtomicU32 = AtomicU32::new(0);
static OPTIONS: Shared<[u8; 768]> = Shared::new([0; 768]);
static INVERT: Shared<Option<component::Invert>> = Shared::new(None);

pub fn active(index: usize) -> bool {
    ACTIVE.load(Ordering::Relaxed) & (1 << index) != 0
}
pub fn any_active() -> bool {
    ACTIVE.load(Ordering::Relaxed) != 0
}
pub fn available(index: usize) -> bool {
    OPTIONS.with(|ids| ids.get(index).is_some_and(|v| *v != 0))
}
pub fn default_value(index: usize) -> Option<bool> {
    OPTIONS.with(|o| match o.get(index) {
        Some(1) => Some(false),
        Some(2) => Some(true),
        _ => None,
    })
}
pub fn inversion() -> Option<component::Invert> {
    INVERT.with(|v| *v)
}

extern "C" fn register(index: u32) {
    let index = index as usize;
    let Some(policy) = (unsafe { component::get(index) }) else {
        return;
    };
    if active(index) || (index == TONFA && policy.invert.is_none()) {
        return;
    }
    let mut owners = OPTIONS.with(|o| *o);
    for (id, owner) in owners.iter_mut().enumerate() {
        match (policy.default_value)(id as u32) {
            -1 => (),
            v @ 0..=1 if *owner == 0 => *owner = v as u8 + 1,
            _ => return,
        }
    }
    let first = !any_active();
    static HOST_READY: core::sync::atomic::AtomicBool = core::sync::atomic::AtomicBool::new(false);
    if !HOST_READY.load(Ordering::Relaxed) {
        static API: flavor::Settings = flavor::Settings { enabled };
        if !unsafe { flavor::publish(&API) } {
            forge::log::prelude::warn!("duplicate WeaponFlavorV1 provider");
            return;
        }
        HOST_READY.store(true, Ordering::Relaxed);
    }
    if !modifier::install(index) {
        forge::log::prelude::warn!("weapon component {} unavailable", index);
        return;
    }
    if index == component::DAY
        && (owners[flavor::LBG_DAY as usize] != 0 || owners[flavor::HAMMER_DAY as usize] != 0)
        && !modifier::install_light_day()
    {
        // Keep the eight previously registered weapon families usable.
        owners[flavor::LBG_DAY as usize] = 0;
        owners[flavor::HAMMER_DAY as usize] = 0;
        forge::log::prelude::warn!("weapon-day: LBG collision scope unavailable");
    }
    if index == TONFA {
        INVERT.with(|v| *v = policy.invert);
    }
    OPTIONS.with(|o| *o = owners);
    ACTIVE.fetch_or(1 << index, Ordering::Relaxed);
    if first {
        menu::install();
    }
    if index == SIGILS {
        sigils::publish();
    }
    if index == DUAL {
        combat::publish_services();
        persistence::publish();
    }
}

pub extern "C" fn initialize() {
    if !unsafe { sigils::STUN.publish() } {
        forge::log::prelude::warn!("07: duplicate HammerStunV1");
    }
    static HOST: component::Host = component::Host(register);
    if !unsafe { component::provide(&HOST) } {
        forge::log::prelude::warn!("duplicate Adam weapon host");
        return;
    }
    static MENU: flavor::hiden::Menu = flavor::hiden::Menu(menu::install_hiden);
    if !unsafe { flavor::hiden::when_ready(&MENU) } {
        forge::log::prelude::warn!("duplicate Adam hiden menu");
    }
}
