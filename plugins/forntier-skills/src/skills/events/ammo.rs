//! GU 1.4 separates chamber count (2AD4F4) from inventory (3016F0).
//! Link only the two debits of the same shot. Bow coatings lack a chamber.
use super::{Event, Protection, Source, emit, hunter::RESISTANCE};
use core::ffi::c_void;
use mhgu_sdk::{sync::Shared, weapon::style::hunter};

core::arch::global_asm!(
    r#"
    .syntax unified
    .arm
    .text
    .align 2
    .global skills_ammo_load
    .hidden skills_ammo_load
    .hidden skills_ammo_delta
skills_ammo_load:
    mov r2, lr
    b skills_ammo_delta
    .pushsection .data
    .align 2
    .global skills_ammo_load_resume
    .hidden skills_ammo_load_resume
skills_ammo_load_resume: .word 0
    .popsection
"#,
    options(raw)
);

unsafe extern "C" {
    static mut skills_ammo_load_resume: *const c_void;
}

#[derive(Clone, Copy, PartialEq, Eq)]
struct Debit {
    actor: u32,
    item: u32,
    seed: u32,
    caller: u32,
}

static SAVED: Shared<Option<Debit>> = Shared::new(None);

pub(in crate::skills) fn clear() {
    SAVED.with(Option::take);
}

// Return addresses after matching BLs. Reload, empty-pouch cleanup,
// gunlance and third-party style calls must always keep their own deltas.
const SIEGE: u32 = 0x1187b54;
fn paired_debit(site: u32) -> Option<u32> {
    Some(match site {
        0x1180830 => 0x1180884,
        0x11838f8 => 0x118394c,
        0x1183f88 => 0x1183fdc,
        0x1184154 => 0x11841a8,
        SIEGE => 0x1187bc0,
        0x119447c => 0x11944d0,
        _ => return None,
    })
}

// We use the caller's saved LR and its private r7. Require the GU stack
// layout, skill query and comparison before making either half free.
unsafe fn native_layout(base: u32) -> bool {
    let word = |offset: u32| unsafe { ((base + offset) as *const u32).read() };
    word(0x3016f0) == 0xe92d48f0
        && word(0x3016f4) == 0xe24dd008
        && word(0x301740) == 0xe19670b0
        && word(0x301748) == 0xebfe135d
        && word(0x301770) == 0xe3500014
}

unsafe fn spared(actor: u32, item: u32, seed: u32) -> bool {
    let grant = Protection::default();
    unsafe {
        emit(Event::AmmoSave {
            actor,
            item,
            roll: seed % 100,
            grant: &grant,
        })
    };
    grant.granted()
}

unsafe fn chamber(actor: u32, site: u32, caller: u32) -> bool {
    let base = forge::mem::text_addr();
    unsafe {
        if hunter::local() != Some(actor)
            || !Source::Resistance.ready()
            || !native_layout(base)
            || hunter::equipped_weapon(actor) != Some(if site == 0x119447c { 6 } else { 4 })
        {
            return false;
        }
        clear();
        let slot = *((actor + 11136) as *const u8);
        let remaining = (actor + 13094) as *mut i16;
        if slot >= 50
            || (if site == SIEGE {
                remaining.read() <= 0
            } else {
                *((actor + 11138) as *const u8) == 0
            })
        {
            return false;
        }
        let lookup: unsafe extern "C" fn(u32, u32) -> u32 = core::mem::transmute(base + 0x2fef48);
        let item = lookup(actor, u32::from(slot));
        let seed = u32::from(*((actor + 9506) as *const u16));
        if !spared(actor, item, seed) {
            return false;
        }
        if site == SIEGE {
            // 1187B64..1187B6C immediately subtract one before the HUD update.
            remaining.write(remaining.read().wrapping_add(1));
        }
        // GU skips 3016F0 for the unlimited LV1 normal shot (item 100).
        if item != 100 {
            SAVED.with(|s| {
                *s = Some(Debit {
                    actor,
                    item,
                    seed,
                    caller,
                })
            });
        }
        true
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn skills_ammo_delta(actor: u32, mut delta: i32, lr: u32) -> u32 {
    let site = lr.wrapping_sub(forge::mem::text_addr());
    if delta == -1
        && let Some(debit) = paired_debit(site)
        && unsafe { chamber(actor, site, debit) }
    {
        delta = 0;
    }
    let original: unsafe extern "C" fn(u32, i32) -> u32 =
        unsafe { core::mem::transmute(skills_ammo_load_resume) };
    unsafe { original(actor, delta) }
}

// skills_resistance pushes r2,r4,r5,r6,r7,lr only for skill 139. 3016F0
// already saved the enclosing r7 before loading its temporary RNG sample.
#[unsafe(no_mangle)]
unsafe extern "C" fn skills_ammo_139(actor: u32, frame: *mut u32) -> u32 {
    let original: unsafe extern "C" fn(u32, u32) -> u32 =
        unsafe { core::mem::transmute(RESISTANCE) };
    let native = unsafe { original(actor, 139) };
    let base = forge::mem::text_addr();
    unsafe {
        if frame.add(5).read() != base + 0x30174c
            || !Source::AmmoLoad.ready()
            || !native_layout(base)
            || frame.add(1).read() != u32::MAX
            || frame.add(3).read() != actor
            || hunter::local() != Some(actor)
        {
            return native;
        }
        let item = frame.add(2).read();
        let seed = frame.add(4).read();
        let success = match hunter::equipped_weapon(actor) {
            Some(10) if matches!(item, 208..=218 | 254) => spared(actor, item, seed),
            Some(4 | 6) => {
                // 24 bytes for this frame, then saved LR at 3016F0's sp+28.
                let caller = frame.add(13).read().wrapping_sub(base);
                SAVED.with(Option::take)
                    == Some(Debit {
                        actor,
                        item,
                        seed,
                        caller,
                    })
            }
            _ => false,
        };
        if success {
            // 301754..301774 now takes its normal <20 path. Keep the actor's
            // seed untouched and let the caller restore its own r7 on exit.
            frame.add(4).write(0);
            return 1;
        }
    }
    native
}
