#![no_std]
use mhfz_sdk::flavor::{component, *};
mod inversion;

extern "C" fn default_value(id: u32) -> i32 {
    if matches!(id, INVERSION | TONFA_WEAR) {
        1
    } else {
        -1
    }
}

extern "C" fn ready() {
    static POLICY: component::Policy = component::Policy {
        default_value,
        invert: Some(inversion::blunt),
    };
    if !unsafe { component::register(component::TONFA, &POLICY) } {
        forge::log::prelude::warn!("duplicate weapon feature: tonfa-inversion");
    }
}
#[forge::entry]
fn main() {
    adam_sdk::when_ready(ready);
}
