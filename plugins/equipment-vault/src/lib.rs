//! Standalone GU 1.4 hunter loadouts. No SDK binary or private SDK data addresses.
#![no_std]
extern crate alloc;
use core::sync::atomic::{AtomicBool, Ordering::Relaxed};
use mhgu_sdk::sync::Shared;

fn base() -> u32 {
    forge::mem::text_addr()
}
fn read<T: Copy>(p: u32, off: u32) -> T {
    unsafe { ((p + off) as *const T).read_unaligned() }
}
fn set<T>(p: u32, off: u32, value: T) {
    unsafe { ((p + off) as *mut T).write_unaligned(value) }
}
macro_rules! gu {
    ($off:expr, $($arg:expr),+) => {{
        let f: extern "C" fn($(gu!(@word $arg)),+) -> u32 =
            unsafe{core::mem::transmute(crate::base() + $off)};
        f($($arg),+)
    }};
    (@word $arg:expr)=>{u32};
}
mod bridge;
#[path = "../../extra-items/src/vault/fs.rs"]
mod fs;
#[path = "weapon/pages.rs"]
mod pages;
mod save;
static READY: AtomicBool = AtomicBool::new(false);
fn owner() -> u32 {
    read(base(), 0x1856fe8)
}
extern "C" fn register() {
    if READY.load(Relaxed) {
        return;
    }
    if mhgu_sdk::weapon::registry::WeaponRegistry::current().is_none() {
        forge::log::prelude::error!("[equipment-vault] WPN9 unavailable");
        return;
    }
    let b = base();
    if !bridge::validate(b) {
        return;
    }
    if !bridge::install(b) {
        return;
    }
    pages::install(b);
    READY.store(true, Relaxed);
    forge::log::prelude::info!("[equipment-vault] GU 1.4 independent loadouts active");
}
extern "C" fn wait_weapon() {
    mhgu_sdk::weapon::registry::when_ready(register);
}
#[forge::entry]
fn main() {
    adam_sdk::when_ready(wait_weapon);
}
