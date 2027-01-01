//! Frontier Extreme Light Bowgun on GU 1.4.
#![cfg_attr(target_arch = "arm", no_std)]

#[cfg(target_arch = "arm")]
extern crate alloc;

#[cfg(target_arch = "arm")]
mod adam;
#[cfg(target_arch = "arm")]
mod battle;
#[cfg(target_arch = "arm")]
mod fire;
#[cfg(target_arch = "arm")]
mod hud;
#[cfg(target_arch = "arm")]
mod media;
#[cfg(target_arch = "arm")]
mod motion;
#[cfg(target_arch = "arm")]
mod peer;
#[cfg(any(target_arch = "arm", test))]
mod pierce;
#[cfg(any(target_arch = "arm", test))]
mod program;

#[cfg(target_arch = "arm")]
const WEAPON: u8 = 6;
#[cfg(target_arch = "arm")]
const STYLE_ID: u32 = 19;

#[cfg(target_arch = "arm")]
macro_rules! native {
    ($offset:expr) => {{
        let f: unsafe extern "C" fn() -> u32 =
            core::mem::transmute((forge::mem::text_addr() + $offset) as usize);
        f()
    }};
    ($offset:expr, $($arg:expr),+ $(,)?) => {{
        let f: unsafe extern "C" fn($(native!(@type $arg)),+) -> u32 =
            core::mem::transmute((forge::mem::text_addr() + $offset) as usize);
        f($($arg),+)
    }};
    (@type $arg:expr) => {u32};
}
#[cfg(target_arch = "arm")]
use native;

#[cfg(target_arch = "arm")]
unsafe fn read<T: Copy>(address: u32, offset: u32) -> T {
    unsafe { ((address + offset) as *const T).read_unaligned() }
}
#[cfg(target_arch = "arm")]
unsafe fn write<T>(address: u32, offset: u32, value: T) {
    unsafe { ((address + offset) as *mut T).write_unaligned(value) }
}

// Forge 1.5's entry macro supplies the ABI bridge.
#[cfg(target_arch = "arm")]
#[allow(clippy::not_unsafe_ptr_arg_deref)]
mod entry {
    use super::{STYLE_ID, WEAPON, battle, motion};
    use mhgu_sdk::weapon::controller::HunterController;
    use mhgu_sdk::weapon::style::{Style, StyleRegistry, rules::Rules};

    static RULES: Rules = Rules {
        ground_motion: Some(motion::finish_sheathe),
        ..mhfz_sdk::weapon::RULES
    };

    static CONTROLS: HunterController =
        mhfz_sdk::weapon::controller(STYLE_ID, battle::update, battle::suspend, battle::exit);

    static EXTREME: Style = Style {
        id: STYLE_ID,
        weapon: WEAPON as u32,
        encode: Some(motion::encode),
        decode: Some(motion::decode),
        independent: true,
        art_slots: 3,
        controls: Some(&CONTROLS),
        request: Some(battle::request),
        actions: super::program::ACTIONS,
        guard: None,
        commands: Some(battle::bind_commands),
    };

    #[forge::entry]
    fn main() {
        mhgu_sdk::weapon::style::registry::when_ready(install_style);
    }

    extern "C" fn install_style() {
        let Some(registry) = StyleRegistry::current() else {
            forge::log::prelude::warn!("Extreme LBG disabled: style registry unavailable at init");
            return;
        };
        if let Err(err)=registry.register(&EXTREME,c"极之型轻弩",
            c"持弩时同向双推进入冲刺。\r\n非速射弹发射后，看准J槽追射、\r\n回避、装填或使用终结射击。\r\n详见猎人笔记的武器操作指南。") {
            forge::log::prelude::warn!("LBG registration failed: {err:?}");
            return
        }
        let components = mhfz_sdk::weapon::Components {
            rules: &RULES,
            preload: motion::preload,
            playback: &super::peer::PLAYBACK,
            sheathe: Some(&motion::SHEATHE_MOTIONS),
            manual: include_str!("manual.txt"),
        };
        if !unsafe { components.bind(&EXTREME) } {
            forge::log::prelude::warn!("LBG component registration failed");
        }
        if !mhgu_sdk::weapon::style::remote::bind_position_state(STYLE_ID, &super::peer::POSITION) {
            forge::log::prelude::warn!("LBG peer pitch unavailable, retaining GU aim");
        }
        mhfz_sdk::resource::bind_weapon_archive(c"frontier_lbg", cr"arc\frontier\lbg");
    }
}
