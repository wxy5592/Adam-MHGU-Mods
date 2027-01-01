//! Per-resolution, independent elemental amounts. Order follows GU weapon
//! types 1..5 (fire, water, thunder, dragon, ice). Status remains in GU.
use super::hit::extensions::{Resolution, Resolve};
use crate::service::Endpoint;

#[repr(C)]
#[derive(Clone, Copy, Default)]
pub struct Elements {
    pub values: [u16; 5],
    /// Relative coefficients (for example different weapon sharpness).
    pub weights: [f32; 5],
}

#[doc(hidden)]
#[repr(C)]
pub struct Service {
    pub submit: extern "C" fn(&Resolution, &Elements) -> bool,
    pub active: extern "C" fn(u32, u32, u32) -> bool,
    pub exchange: extern "C" fn(Resolve, u32, u32, u32, Option<&[u16; 5]>, &mut [u16; 5]) -> bool,
}
const API: Endpoint<Service> = Endpoint::new(c"mhgu::HunterElementsV1", *b"HEL1");

pub fn available() -> bool {
    unsafe { API.find_on_game_thread() }.is_some()
}

/// Submit once during HXE1 before, for this actor/target/part/serial.
/// Replaces the elemental channels only. No status roll or extra hit.
pub fn submit(resolution: &Resolution, elements: &Elements) -> bool {
    unsafe { API.find_on_game_thread() }.is_some_and(|s| (s.submit)(resolution, elements))
}

/// True only while this hit is being resolved with independent terms.
pub fn active(actor: u32, hit: u32, target: u32) -> bool {
    unsafe { API.find_on_game_thread() }.is_some_and(|s| (s.active)(actor, hit, target))
}

/// Read or temporarily replace amounts within the current HXR1 scope.
/// Restore the previous values when a follow-up returns. No new channels.
pub fn exchange(
    owner: Resolve,
    hit: u32,
    target: u32,
    part: u32,
    values: Option<&[u16; 5]>,
) -> Option<[u16; 5]> {
    let mut previous = [0; 5];
    let api = unsafe { API.find_on_game_thread()? };
    (api.exchange)(owner, hit, target, part, values, &mut previous).then_some(previous)
}

/// # Safety
/// Publish once on the game thread with process lifetime.
#[doc(hidden)]
pub unsafe fn publish(api: &'static Service) -> bool {
    unsafe { API.publish(api) }
}
