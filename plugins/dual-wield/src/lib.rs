#![no_std]
use mhfz_sdk::flavor::{component, *};

extern "C" fn default_value(id: u32) -> i32 {
    if matches!(id, PAIR | DUAL_WEAR) {
        1
    } else {
        -1
    }
}

extern "C" fn ready() {
    static POLICY: component::Policy = component::Policy {
        default_value,
        invert: None,
    };
    if !unsafe { component::register(component::DUAL, &POLICY) } {
        forge::log::prelude::warn!("duplicate weapon feature: dual-wield");
    }
}
#[forge::entry]
fn main() {
    adam_sdk::when_ready(ready);
}
