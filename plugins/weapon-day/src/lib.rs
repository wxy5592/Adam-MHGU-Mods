#![no_std]
use mhfz_sdk::flavor::{component, *};

extern "C" fn default_value(id: u32) -> i32 {
    if matches!(id, AXE_DAY | BLADE_DAY..=MAGNET_DAY | LBG_DAY | HAMMER_DAY) {
        0
    } else {
        -1
    }
}

extern "C" fn ready() {
    static POLICY: component::Policy = component::Policy {
        default_value,
        invert: None,
    };
    if !unsafe { component::register(component::DAY, &POLICY) } {
        forge::log::prelude::warn!("duplicate weapon feature: weapon-day");
    }
}
#[forge::entry]
fn main() {
    adam_sdk::when_ready(ready);
}
