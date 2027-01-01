//! Optional observers of independent melee weapon details, after the SDK redraw.
use crate::service;

/// Borrowed panel, displayed record, comparison record (zero when absent),
/// page and layout group. Only the panel widgets are writable. Neither the
/// temporary 44-byte record nor the panel may be retained across callbacks.
pub type Observer = unsafe extern "C" fn(u32, u32, u32, u32, u32);

const ENDPOINT: service::Endpoint<ServiceV1> =
    service::Endpoint::new(c"mhgu::WeaponDetailDrawV1", *b"WDD1");

#[repr(C)]
pub struct ServiceV1 {
    pub subscribe: unsafe extern "C" fn(Option<Observer>) -> u32,
}

/// # Safety
/// Register a process-lifetime callback on the initialized game thread.
/// None means the provider is absent. Results are 0 (accepted, idempotent),
/// 1 (invalid argument/thread) and 2 (full).
pub unsafe fn subscribe(callback: Observer) -> Option<u32> {
    let api = unsafe { ENDPOINT.find_on_game_thread()? };
    Some(unsafe { (api.subscribe)(Some(callback)) })
}

/// # Safety
/// Provider only. Publish once during Forge initialization.
#[doc(hidden)]
pub unsafe fn publish(api: &'static ServiceV1) -> bool {
    unsafe { ENDPOINT.publish(api) }
}
