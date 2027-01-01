#![no_std]

mod items;

#[forge::entry]
fn main() {
    adam_sdk::when_ready(register);
}

extern "C" fn register() {
    items::install();
    forge::log::prelude::info!(concat!("extra-items v", env!("CARGO_PKG_VERSION")));
}
