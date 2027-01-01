//! Optional weapon content, dispatched on the serialized GU game thread.
//! Both registration orders are supported. No allocator crosses an NRO boundary.
use core::ffi::CStr;
use mhgu_sdk::service;
pub const DUAL: usize = 0;
pub const TONFA: usize = 1;
pub const DAY: usize = 2;
pub const SIGILS: usize = 3;
const KEYS: [&CStr; 4] = [
    c"adam::DualV1",
    c"adam::TonfaV1",
    c"adam::DayV1",
    c"adam::SigilsV1",
];
const HOST: &CStr = c"adam::WeaponHostV1";
const TAG: u32 = u32::from_le_bytes(*b"AWP1");
const ABI: u32 = u32::from_le_bytes(*b"AWH1");
pub type Invert = unsafe extern "C" fn(u32, u32, u32, u32, u32, u32) -> u32;
#[repr(C)]
pub struct Policy {
    /// -1 = unrelated option, 0 = enabled on demand, 1 = enabled by default.
    pub default_value: extern "C" fn(u32) -> i32,
    pub invert: Option<Invert>,
}
#[repr(C)]
pub struct Host(pub extern "C" fn(u32));

/// # Safety
/// Call exactly once from a resident content NRO's game-thread initializer.
pub unsafe fn register(index: usize, policy: &'static Policy) -> bool {
    let Some(&key) = KEYS.get(index) else {
        return false;
    };
    if !unsafe { service::publish(key, TAG, policy) } {
        return false;
    }
    if let Some(api) = unsafe { service::find::<Host>(HOST, ABI) } {
        (api.0)(index as u32);
    }
    true
}
/// # Safety
/// Called from the resident host's game-thread initializer only.
pub unsafe fn provide(host: &'static Host) -> bool {
    if !unsafe { service::publish(HOST, ABI, host) } {
        return false;
    }
    for i in 0..KEYS.len() {
        (host.0)(i as u32);
    }
    true
}
/// # Safety
/// Only during registration on the serialized game thread.
pub unsafe fn get(index: usize) -> Option<&'static Policy> {
    unsafe { service::find::<Policy>(KEYS.get(index)?, TAG) }
}
