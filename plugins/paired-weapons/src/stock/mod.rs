//! Optional ARM events for the unmodified Frontier weapon plugins. This NRO
//! keeps the stock controllers and subscribes to existing public SDK services.
#![no_std]
extern crate alloc;

mod axe;
mod dual;
mod great;
mod gunlance;
mod locate;
mod long;
mod magnet;
mod sns;
mod tonfa;
mod zin;

use core::{
    ffi::c_void,
    sync::atomic::{AtomicBool, AtomicU32, Ordering},
};
core::arch::global_asm!(include_str!("bridge.S"), options(raw));

#[repr(C)]
struct Frame {
    flags: u32,
    fpscr: u32,
    s: [u32; 32],
    high: [u32; 32],
    r: [u32; 13],
    lr: u32,
    pc: u32,
    base: u32,
}
const _: () = assert!(size_of::<Frame>() == 328 && core::mem::offset_of!(Frame, pc) == 320);
impl Frame {
    fn sp(&self) -> u32 {
        self as *const Self as u32 + size_of::<Self>() as u32
    }
}
type Handler = unsafe fn(&mut Frame);
struct Site {
    offset: u32,
    words: [u32; 2],
    run: Handler,
}
impl Site {
    const fn new(offset: u32, words: [u32; 2], run: Handler) -> Self {
        assert!(offset & 3 == 0);
        Self { offset, words, run }
    }
}
#[derive(Clone, Copy)]
struct Bound {
    base: u32,
    resume: u32,
    bit: u32,
    run: Handler,
}
const LIMIT: usize = 192;
static mut ROUTES: [Option<Bound>; LIMIT] = [None; LIMIT];
// Forge returns the continuation after writing the jump. A concurrent first
// invocation must not inspect an uninitialized route. Published rows are immutable.
static PUBLISHED: AtomicU32 = AtomicU32::new(0);
static ACTIVE: AtomicU32 = AtomicU32::new(0);
// Watch only after receiving state. Retire cached effects across roster
// changes even if a new hunter reuses the old actor and equipment addresses.
static TRACKING: AtomicBool = AtomicBool::new(false);
fn watch_peers() {
    TRACKING.store(true, Ordering::Relaxed);
}

unsafe fn retire_peers() {
    use mhgu_sdk::weapon::style::remote::Roster;
    if !TRACKING.swap(false, Ordering::Relaxed) {
        return;
    }
    let roster = unsafe { Roster::current() };
    let mut present = false;
    for index in 0..mhgu_sdk::weapon::style::remote::PLAYER_COUNT {
        let actor = roster.as_ref().and_then(|r| r.peer(index));
        present |= actor.is_some();
        unsafe {
            great::retire(index, actor);
            sns::retire(index, actor);
            magnet::retire(index, actor);
        }
    }
    unsafe {
        axe::retire();
    }
    if present {
        watch_peers();
    }
}

static STARTED: AtomicBool = AtomicBool::new(false);
unsafe extern "C" {
    static adam_weapon_veneers: u8;
}

#[unsafe(no_mangle)]
unsafe extern "C" fn adam_weapon_dispatch(index: usize, frame: &mut Frame) {
    // The complete row is copied before running any potentially nested event.
    while PUBLISHED.load(Ordering::Acquire) <= index as u32 {
        core::hint::spin_loop();
    }
    let active = ACTIVE.load(Ordering::Acquire);
    let row = unsafe { ROUTES[index].unwrap() };
    frame.base = row.base;
    frame.pc = row.resume;
    if active & row.bit != 0 {
        unsafe { (row.run)(frame) };
    }
}

// All signatures for one weapon are checked before installing its first hook.
// If Forge refuses a later site the installed veneers just replay the originals.
unsafe fn bind(id: u32, base: u32, sites: &[Site], next: &mut usize) -> bool {
    if sites.is_empty() || *next + sites.len() > LIMIT {
        return false;
    }
    let end = unsafe { *((base + 0x24) as *const u32) };
    for (i, s) in sites.iter().enumerate() {
        if s.offset < 0x80
            || s.offset + 8 > end
            || sites[..i].iter().any(|p| p.offset.abs_diff(s.offset) < 8)
            || unsafe { ((base + s.offset) as *const [u32; 2]).read() } != s.words
        {
            forge::log::prelude::warn!(
                "weapon hooks: style {id} signature mismatch +{:x}",
                s.offset
            );
            return false;
        }
    }
    let bit = 1 << id;
    for s in sites {
        let entry = &raw const adam_weapon_veneers as u32 + (*next as u32) * 16;
        let mut resume: *const c_void = core::ptr::null();
        unsafe {
            forge::sys::hook::forge_hook_create(
                (base + s.offset) as *const _,
                entry as *const _,
                &mut resume,
            );
            if resume.is_null() {
                forge::log::prelude::warn!("weapon hooks: style {id} failed +{:x}", s.offset);
                return false;
            }
            ROUTES[*next] = Some(Bound {
                base,
                resume: resume as u32,
                bit,
                run: s.run,
            });
        }
        *next += 1;
        PUBLISHED.store(*next as u32, Ordering::Release);
    }
    true
}

#[forge::entry]
fn main() {
    forge::log::prelude::info!("Adam weapon hooks v{}", env!("CARGO_PKG_VERSION"));
}

#[unsafe(no_mangle)]
pub extern "C" fn forge_onUpdate() {
    if STARTED.swap(true, Ordering::Relaxed) {
        unsafe {
            long::observe();
            retire_peers();
        }
        return;
    }
    let mut next = 0;
    unsafe {
        locate::visit(|id, base| {
            let (sites, ready): (&[Site], unsafe fn(u32)) = match id {
                10 => (great::SITES, great::ready),
                11 => (dual::SITES, dual::ready),
                12 => (long::SITES, long::ready),
                13 => (axe::SITES, axe::ready),
                14 => (sns::SITES, sns::ready),
                15 => (gunlance::SITES, gunlance::ready),
                16 => (magnet::SITES, magnet::ready),
                17 => (tonfa::SITES, tonfa::ready),
                _ => return,
            };
            if bind(id, base, sites, &mut next) {
                ready(base);
                if id == 16 || id == 17 {
                    zin::register(id);
                }
                if id == 16 {
                    motion::register(base);
                }
                ACTIVE.fetch_or(1 << id, Ordering::Release);
                forge::log::prelude::info!("Adam weapon hooks: style {id}, {} sites", sites.len());
            }
        });
    }
    if ACTIVE.load(Ordering::Acquire) == 0 {
        forge::log::prelude::warn!("Adam weapon hooks: no supported stock controller found");
    }
}

unsafe fn read<T: Copy>(ptr: u32, off: u32) -> T {
    unsafe { ((ptr + off) as *const T).read_unaligned() }
}
unsafe fn write<T>(ptr: u32, off: u32, v: T) {
    unsafe { ((ptr + off) as *mut T).write_unaligned(v) }
}

// Reuse the Adam SnS data and wave implementation in this NRO. No battle
// controller or style registration from sword-shield-extreme is linked.
const WEAPON: u8 = 1;
use sns as battle;
macro_rules! native {
    ($offset:expr, $actor:expr, $kind:expr) => {{
        let f: unsafe extern "C" fn(u32, u32) -> u32 =
            core::mem::transmute(forge::mem::text_addr() + $offset);
        f($actor, $kind)
    }};
}
use native;
#[allow(dead_code, unused_imports)]
#[path = "../../../sword-shield-extreme/src/collision.rs"]
mod collision;
#[allow(dead_code, unused_imports)]
#[path = "../../../sword-shield-extreme/src/fx.rs"]
mod fx;
#[path = "../../../sword-shield-extreme/src/native_wave.rs"]
mod native_wave;
#[allow(dead_code, unused_imports)]
#[path = "../../../sword-shield-extreme/src/program.rs"]
mod program;
#[allow(dead_code, unused_imports)]
#[path = "../../../sword-shield-extreme/src/sound.rs"]
mod sound;

mod motion;
use motion as peer;
#[path = "../../../magnet-spike/src/eclipse_light.rs"]
mod eclipse_light;
#[path = "../../../magnet-spike/src/twin_light.rs"]
mod twin_light;
