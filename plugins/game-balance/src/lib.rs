//! GU 1.4 local hunter raw attack limit. No private code hooks.
#![no_std]
extern crate alloc;

use adam_sdk::{config, slot};
use mhgu_sdk::{service, sync::Shared, weapon::style::hunter};

macro_rules! gu {
    ($offset:expr, $signature:ty) => {
        core::mem::transmute::<u32, $signature>(forge::mem::text_addr() + $offset)
    };
}
mod menu;

const KEY: &str = "game-balance";
const VERSION: u32 = 1;
const FIXED: u32 = 1;
const RELATIVE: u32 = 2;

#[derive(Clone, Copy)]
struct Options {
    mode: u32,
    fixed: i32,
    percent: i32,
}

impl Options {
    const DEFAULT: Self = Self {
        mode: 0,
        fixed: 400,
        percent: 0,
    };

    fn load(index: usize) -> Option<Self> {
        let words = config::load(KEY, index).ok()?;
        if words == [0; 32] {
            return Some(Self::DEFAULT);
        }
        let value = Self {
            mode: words[1],
            fixed: words[2] as i32,
            percent: words[3] as i32,
        };
        (words[0] == VERSION
            && value.mode <= RELATIVE
            && (0..=1600).contains(&value.fixed)
            && (-100..=1000).contains(&value.percent))
        .then_some(value)
    }

    fn save(self, index: usize) -> bool {
        let mut words = [0; 32];
        words[..4].copy_from_slice(&[VERSION, self.mode, self.fixed as u32, self.percent as u32]);
        if config::store(KEY, index, &words).is_err() {
            return false;
        }
        CACHE.with(|s| s[index] = Some(self));
        unsafe {
            refresh();
        }
        true
    }

    fn limit(self, base: i16) -> Option<i32> {
        match self.mode {
            FIXED => Some(self.fixed),
            RELATIVE if base > 0 => Some(i32::from(base) * (100 + self.percent) / 100),
            _ => None,
        }
    }
}

static CACHE: Shared<[Option<Options>; 3]> = Shared::new([None; 3]);
fn settings(index: usize) -> Option<Options> {
    CACHE.with(|s| s[index])
}

unsafe fn read<T: Copy>(base: u32, offset: u32) -> T {
    unsafe { ((base + offset) as *const T).read() }
}

// Only a genuine offhand calculation is eligible. Equipment preview windows
// also use temporary cEquip copies associated with the local hunter.
#[repr(C)]
struct Offhand {
    active: extern "C" fn(actor: u32, calc: u32) -> bool,
}
unsafe extern "C" fn apply(calc: u32, actor: u32) {
    if actor == 0 || calc == 0 {
        return;
    }
    let Some(opts) = slot().and_then(settings).filter(|v| v.mode != 0) else {
        return;
    };
    unsafe {
        if hunter::local() != Some(actor) {
            return;
        }
        let eq: u32 = read(actor, 5060);
        if eq == 0 {
            return;
        }
        if calc != eq + 4
            && !service::find::<Offhand>(c"paired::OffhandV1", u32::from_le_bytes(*b"OFF1"))
                .is_some_and(|api| (api.active)(actor, calc))
        {
            return;
        }
        let base: i16 = read(calc, 332);
        let Some(ceiling) = opts.limit(base) else {
            return;
        };
        let raw: i16 = read(calc, 826);
        if i32::from(raw) > ceiling {
            let value = ceiling as i16; // only reached below an existing i16
            ((calc + 826) as *mut i16).write(value);
            ((calc + 944) as *mut u32).write(if value == base {
                0
            } else if value > base {
                1
            } else {
                2
            });
        }
    }
}

unsafe fn base_attack() -> Option<i16> {
    unsafe {
        let eq: u32 = read(hunter::local()?, 5060);
        if eq == 0 {
            return None;
        }
        let base: i16 = read(eq, 336);
        (base > 0).then_some(base)
    }
}

// Follow 27B9C8 and 283090. Recompute from original stats on every accepted
// change (including Off) without resetting the active skill's progression.
unsafe fn refresh() {
    unsafe {
        let Some(actor) = hunter::local() else { return };
        let eq: u32 = read(actor, 5060);
        if eq == 0
            || !hunter::is_quest(actor)
            || !hunter::is_alive(actor)
            || read::<u8>(actor, 5068) & 13 != 1
            || read::<u8>(actor, 4) == 0
        {
            return;
        }
        let style: unsafe extern "C" fn(u32) -> u32 = read(read(actor, 0), 360);
        let recalc = gu!(
            0xe1fe4,
            unsafe extern "C" fn(u32, u32, u32, u32, u32) -> u32
        );
        let snapshot = gu!(0xe6890, unsafe extern "C" fn(u32, u32) -> u32);
        recalc(eq + 4, actor, read(eq, 1296), 0, style(actor) & 7);
        snapshot(eq + 4, actor);
    }
}

extern "C" fn register() {
    if !unsafe { menu::init() }
        || !adam_sdk::stats::register_limit(apply)
        || !adam_sdk::menu::register(
            40,
            menu::NAME,
            c"按固定值或武器原始攻击力限制本机面板物攻。",
            menu::attach,
        )
    {
        forge::log::prelude::warn!("game-balance: menu or stats unavailable");
        return;
    }
    for index in 0..3 {
        let value = Options::load(index);
        if value.is_none() {
            forge::log::prelude::warn!("game-balance: invalid slot={index}");
        }
        CACHE.with(|s| s[index] = value);
    }
}

#[forge::entry]
fn main() {
    adam_sdk::when_ready(register);
}
