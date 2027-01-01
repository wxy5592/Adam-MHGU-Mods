//! Optional appearance service shared by the source-integrated controller
//! and cosmetic NROs. Only C ABI scalars and process-lifetime callbacks cross
//! module boundaries. Loading a second controller is unsupported.
#![allow(dead_code)]

use core::ffi::{CStr, c_char};
use mhgu_sdk::service;

const NAME: &CStr = c"frontier::MagnetVisualV1";
const TAG: u32 = u32::from_le_bytes(*b"MGV1");
pub const VALID: u32 = 1 << 16;
pub type Matches = unsafe extern "C" fn(actor: u32, handle: usize) -> bool;

#[repr(C)]
pub struct Service {
    pub state: unsafe extern "C" fn(u32) -> u32,
    pub register: unsafe extern "C" fn(u32, *const c_char, Matches) -> bool,
    pub preload: unsafe extern "C" fn(u32),
}

pub unsafe fn publish(api: &'static Service) -> bool {
    unsafe { service::publish(NAME, TAG, api) }
}

fn current() -> Option<&'static Service> {
    unsafe { service::find_on_game_thread(NAME, TAG) }
}

/// A copy of the current visual form and active boost bits, never a state pointer.
#[derive(Clone, Copy)]
pub struct State {
    pub mode: u8,
    pub boosts: u8,
}

impl State {
    pub fn boosted(self) -> bool {
        self.boosts & (1 << self.mode) != 0
    }
}

/// # Safety
/// Use a live hunter in the current roster, on the game thread.
pub unsafe fn state(actor: u32) -> Option<State> {
    let value = unsafe { (current()?.state)(actor) };
    (value & !0x103 == VALID).then_some(State {
        mode: (value >> 8) as u8,
        boosts: value as u8,
    })
}

/// Register an EEF1 template with a private 34-layer bank. The order is
/// startup, slash/impact pulses, slash/impact sparks (18/2/2/6/6).
/// # Safety
/// Keep the callback and path resident. The callback only borrows the actor
/// and the template's instance handle for the duration of the query.
pub unsafe fn register(template: u32, path: &'static CStr, matches: Matches) -> bool {
    current().is_some_and(|api| unsafe { (api.register)(template, path.as_ptr(), matches) })
}

/// # Safety
/// Call on the game thread from quest preparation, with a live resource manager.
pub unsafe fn preload(template: u32) {
    if let Some(api) = current() {
        unsafe { (api.preload)(template) };
    }
}
