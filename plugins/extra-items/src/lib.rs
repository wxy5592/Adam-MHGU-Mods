#![no_std]
extern crate alloc;

mod items;
mod vault;

#[forge::entry]
fn main() {
    adam_sdk::when_ready(register);
}

extern "C" fn register() {
    if vault::install() {
        items::install();
        forge::log::prelude::info!(concat!("extra-items v", env!("CARGO_PKG_VERSION")));
    }
}
