#![no_std]
extern crate alloc;
use adam_sdk::{
    Runtime,
    stats::{Limit, Original, Skill},
};
use core::ffi::c_void;
use mhgu_sdk::sync::Shared;

macro_rules! gu {
    ($offset:expr, $signature:ty) => {
        core::mem::transmute::<u32, $signature>(forge::mem::text_addr() + $offset)
    };
}
mod config;
mod menu;

unsafe fn read(base: u32, offset: u32) -> u32 {
    unsafe { ((base + offset) as *const u32).read() }
}

extern "C" fn slot() -> u32 {
    unsafe {
        let manager = read(forge::mem::text_addr(), 0x188c76c);
        if manager == 0 {
            u32::MAX
        } else {
            read(manager, 64)
        }
    }
}

#[derive(Default, Clone, Copy)]
struct Stats {
    original: Option<Original>,
    skill: Option<Skill>,
    limit: Option<Limit>,
}
static STATS: Shared<Stats> = Shared::new(Stats {
    original: None,
    skill: None,
    limit: None,
});

unsafe extern "C" fn stats(calc: u32, actor: u32) -> u32 {
    let callbacks = STATS.with(|s| *s);
    unsafe {
        let original = callbacks.original.unwrap();
        let ret = match callbacks.skill {
            Some(skill) => skill(calc, actor, original),
            None => original(calc, actor),
        };
        if calc != 0
            && actor != 0
            && let Some(limit) = callbacks.limit
        {
            limit(calc, actor);
        }
        ret
    }
}

fn install(s: &mut Stats) -> bool {
    if s.original.is_some() {
        return true;
    }
    unsafe {
        let pc = forge::mem::text_addr() + 0xe3ff8;
        if read(pc, 0) != 0xe92d41f0 || read(pc, 4) != 0xed2d8b04 {
            forge::log::prelude::warn!("Adam: E3FF8 signature mismatch");
            return false;
        }
        let mut resume: *const c_void = core::ptr::null();
        forge::sys::hook::forge_hook_create(pc as *const _, stats as *const _, &mut resume);
        if resume.is_null() {
            return false;
        }
        s.original = Some(core::mem::transmute::<*const c_void, Original>(resume));
    }
    true
}

extern "C" fn skill(cb: Skill) -> bool {
    STATS.with(|s| {
        if s.skill.is_some() || !install(s) {
            return false;
        }
        s.skill = Some(cb);
        true
    })
}
extern "C" fn limit(cb: Limit) -> bool {
    STATS.with(|s| {
        if s.limit.is_some() || !install(s) {
            return false;
        }
        s.limit = Some(cb);
        true
    })
}

#[forge::entry]
fn main() {
    static API: Runtime = Runtime {
        menu: menu::register,
        back: menu::back,
        skill,
        limit,
        slot,
        load: config::load,
        store: config::store,
    };
    if !unsafe { adam_sdk::publish(&API) } {
        forge::log::prelude::warn!("Adam SDK duplicate runtime ignored");
    }
}
