//! Deferred effects of a single GU affinity query, including any nested rolls.
use crate::service::Endpoint;
pub type Completion = unsafe extern "C" fn(actor: u32, original_hit: u32, payload: u32);
#[doc(hidden)]
#[repr(C)]
pub struct Service {
    pub defer: extern "C" fn(u32, Completion, u32) -> bool,
}
const API: Endpoint<Service> = Endpoint::new(c"mhgu::AffinityScopeV1", *b"AFS1");

/// First payload per callback wins. Runs on the game thread after the merged
/// multiplier is available. False outside a query or if unavailable/full.
/// Keep the callback resident. Never store borrowed pointers in the payload.
pub fn defer_once(actor: u32, callback: Completion, payload: u32) -> bool {
    unsafe { API.find_on_game_thread() }.is_some_and(|s| (s.defer)(actor, callback, payload))
}

/// # Safety
/// Publish once on the game thread with process lifetime.
#[doc(hidden)]
pub unsafe fn publish(api: &'static Service) -> bool {
    unsafe { API.publish(api) }
}
