//! Rust bindings for the process-wide Adam services. Call on the GU thread.
#![no_std]
extern crate alloc;
use alloc::vec::Vec;
use core::ffi::CStr;
use mhgu_sdk::{service, sync::Shared};

type Init = extern "C" fn();

#[repr(C)]
struct Startup {
    enqueue: extern "C" fn(Init),
    drain: extern "C" fn(),
}

static PENDING: Shared<Vec<Init>> = Shared::new(Vec::new());
extern "C" fn enqueue(init: Init) {
    PENDING.with(|q| q.push(init));
}
extern "C" fn drain() {
    // The first plugin to enqueue owns and drops the Vec. No lock during callbacks.
    for init in PENDING.with(core::mem::take) {
        init();
    }
}
static START: Startup = Startup { enqueue, drain };
const START_NAME: &CStr = c"adam::StartupV1";
const START_ID: u32 = u32::from_le_bytes(*b"ADS1");

#[repr(C)]
pub struct Runtime {
    pub menu: unsafe extern "C" fn(u32, *const u8, *const u8, menu::Attach) -> bool,
    pub back: unsafe extern "C" fn(u32),
    pub skill: extern "C" fn(stats::Skill) -> bool,
    pub limit: extern "C" fn(stats::Limit) -> bool,
    pub slot: extern "C" fn() -> u32,
    pub load: unsafe extern "C" fn(*const u8, usize, usize, &mut config::Words) -> u32,
    pub store: unsafe extern "C" fn(*const u8, usize, usize, &config::Words) -> u32,
}
const NAME: &CStr = c"adam::RuntimeV1";
const ID: u32 = u32::from_le_bytes(*b"ADR1");

fn runtime() -> Option<&'static Runtime> {
    unsafe { service::find(NAME, ID) }
}

/// Run once from the plugin entry. Missing or incompatible providers leave
/// clients dormant. Each NRO and its callbacks must live for the whole process.
pub fn when_ready(init: Init) {
    if runtime().is_some() {
        init();
    } else if let Some(start) = unsafe { service::find::<Startup>(START_NAME, START_ID) } {
        (start.enqueue)(init);
    } else if unsafe { service::publish(START_NAME, START_ID, &START) } {
        enqueue(init);
    }
}

/// # Safety
/// Only the runtime may publish its static API, on the Forge initialization thread.
pub unsafe fn publish(api: &'static Runtime) -> bool {
    if !unsafe { service::publish(NAME, ID, api) } {
        return false;
    }
    if let Some(start) = unsafe { service::find::<Startup>(START_NAME, START_ID) } {
        (start.drain)();
    }
    true
}

pub fn slot() -> Option<usize> {
    let n = (runtime()?.slot)();
    (n < 3).then_some(n as usize)
}

pub mod menu {
    use super::*;
    /// Initialize the child's view and replace the already-open panel's vptr.
    /// Return false without changing the vptr to reject entry.
    pub type Attach = unsafe extern "C" fn(owner: u32, panel: u32) -> bool;
    pub fn register(order: u32, label: &'static CStr, help: &'static CStr, attach: Attach) -> bool {
        runtime().is_some_and(|api| unsafe {
            (api.menu)(order, label.as_ptr().cast(), help.as_ptr().cast(), attach)
        })
    }
    /// # Safety
    /// Only during a registered child's browse callback. Undo tints first.
    pub unsafe fn back(panel: u32) {
        if let Some(api) = runtime() {
            unsafe { (api.back)(panel) }
        }
    }
}
pub mod stats {
    use super::*;
    pub type Original = unsafe extern "C" fn(u32, u32) -> u32;
    pub type Skill = unsafe extern "C" fn(u32, u32, Original) -> u32;
    pub type Limit = unsafe extern "C" fn(u32, u32);
    /// One skill dispatcher. It must call its supplied original exactly once.
    pub fn register_skill(cb: Skill) -> bool {
        runtime().is_some_and(|api| (api.skill)(cb))
    }
    /// One final physical limit, after GU and the skill dispatcher.
    pub fn register_limit(cb: Limit) -> bool {
        runtime().is_some_and(|api| (api.limit)(cb))
    }
}
pub mod config {
    use super::*;
    pub type Words = [u32; 32];
    pub fn load(name: &str, slot: usize) -> Result<Words, u32> {
        let api = runtime().ok_or(u32::MAX)?;
        let mut result = [0; 32];
        match unsafe { (api.load)(name.as_ptr(), name.len(), slot, &mut result) } {
            0 => Ok(result),
            code => Err(code),
        }
    }
    pub fn store(name: &str, slot: usize, words: &Words) -> Result<(), u32> {
        let api = runtime().ok_or(u32::MAX)?;
        match unsafe { (api.store)(name.as_ptr(), name.len(), slot, words) } {
            0 => Ok(()),
            code => Err(code),
        }
    }
}
pub mod input {
    /// Native GU pressed and repeat masks. No wraparound at either endpoint.
    pub fn adjust(value: i32, min: i32, max: i32, pressed: u32, repeat: u32) -> i32 {
        if min > max {
            return value;
        }
        let delta = match (pressed | repeat) & 0xa0 {
            0x80 => -1,
            0x20 => 1,
            _ => 0,
        };
        value.saturating_add(delta).clamp(min, max)
    }
}
