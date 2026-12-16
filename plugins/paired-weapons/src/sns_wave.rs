//! Bridge only the existing 07 hooks. The paired style owns native wave data.
use super::{combat::get, enabled, flavor};
use mhgu_sdk::{service, weapon::style::hunter};

#[repr(C)]
struct Host {
    enabled: extern "C" fn() -> bool,
}
#[repr(C)]
struct Wave {
    arm: unsafe extern "C" fn(u32, u32),
    expand: unsafe extern "C" fn(u32, u32) -> u32,
    receive: unsafe extern "C" fn(u32, u32),
    leave: unsafe extern "C" fn(u32),
    native: unsafe extern "C" fn(u32) -> bool,
}

extern "C" fn switched() -> bool {
    enabled(flavor::SNS_VACUUM)
}
static HOST: Host = Host { enabled: switched };
static ACTIVE: core::sync::atomic::AtomicBool = core::sync::atomic::AtomicBool::new(false);
pub(super) fn publish() {
    if unsafe { service::publish(c"frontier::SnsHostV1", u32::from_le_bytes(*b"SNH1"), &HOST) } {
        ACTIVE.store(true, core::sync::atomic::Ordering::Release);
    }
}
fn wave() -> Option<&'static Wave> {
    if !ACTIVE.load(core::sync::atomic::Ordering::Acquire) {
        return None;
    }
    unsafe { service::find_on_game_thread(c"frontier::SnsWaveV1", u32::from_le_bytes(*b"SNW1")) }
}
pub(super) unsafe fn arm(actor: u32, hit: u32, row: u32) {
    unsafe {
        if actor == 0
            || !matches!(hit.wrapping_sub(actor), 12320 | 12504)
            || get::<u8>(hit, 16) != 0
            || get::<u32>(hit, 12) != actor
            || hunter::equipped_weapon(actor) != Some(1)
        {
            return;
        }
        let hdp = get::<u32>(actor, 12696);
        if hdp == 0 {
            return;
        }
        let base = get::<u32>(hdp, 104);
        if base != 0
            && row == base + 13 * 56
            && let Some(api) = wave()
            && (hunter::local() != Some(actor) || (api.native)(actor))
        {
            (api.arm)(actor, hit);
        }
    }
}
pub(super) unsafe fn expand(hit: u32) -> u32 {
    unsafe {
        if hit == 0 || get::<u8>(hit, 16) != 0 {
            return 0;
        }
        let actor = get::<u32>(hit, 12);
        if actor == 0 || matches!(hit.wrapping_sub(actor), 12320 | 12504) {
            return 0;
        }
        wave().map_or(0, |api| (api.expand)(actor, hit))
    }
}
pub(super) unsafe fn send(actor: u32) -> bool {
    unsafe {
        hunter::equipped_weapon(actor) == Some(1)
            && switched()
            && wave().is_some_and(|api| (api.native)(actor))
    }
}
pub(super) unsafe fn receive(actor: u32, on: bool) {
    if let Some(api) = wave() {
        unsafe { (api.receive)(actor, u32::from(on)) }
    }
}
pub(super) fn leave(actor: u32) {
    if actor != 0
        && let Some(api) = wave()
    {
        unsafe { (api.leave)(actor) }
    }
}
