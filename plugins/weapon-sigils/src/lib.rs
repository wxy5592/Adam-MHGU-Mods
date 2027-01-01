#![no_std]
use mhfz_sdk::flavor::{component, *};

extern "C" fn default_value(id: u32) -> i32 {
    if matches!(id, BLADE_POLISH | SNS_VACUUM..=754 | LBG_JUST | HAMMER_SWING) {
        i32::from(id == SNS_VACUUM || (id >= SETSUNA && setsuna_weapon(id - SETSUNA)))
    } else {
        -1
    }
}

extern "C" fn ready() {
    static POLICY: component::Policy = component::Policy {
        default_value,
        invert: None,
    };
    if !unsafe { component::register(component::SIGILS, &POLICY) } {
        forge::log::prelude::warn!("duplicate weapon feature: weapon-sigils");
    }
}
#[forge::entry]
fn main() {
    adam_sdk::when_ready(ready);
}
