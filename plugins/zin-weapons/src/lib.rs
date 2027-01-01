//! GU 1.4. Retry a missed local lobby mesh change for the Guardian Magnet Spike.
#![no_std]

use core::sync::atomic::{AtomicU32, Ordering};
use mhgu_sdk::{
    service::on_game_thread,
    sync::Shared,
    weapon::{registry::WeaponRegistry, style::hunter},
};

const GUARDIAN: u16 = 4099;
const PATH: &core::ffi::CStr = cr"weapon\adam\zin_ms\wk401";

#[forge::entry]
fn main() {}

#[derive(Clone, Copy, PartialEq, Eq)]
struct Display {
    instance: u32,
    hunter: u32,
    part: u32,
    mesh: u32,
}

static FRAME: AtomicU32 = AtomicU32::new(0);
static RETRIED: AtomicU32 = AtomicU32::new(0);
static WATCH: Shared<Option<(Display, u8)>> = Shared::new(None);

#[unsafe(no_mangle)]
pub extern "C" fn forge_onUpdate() {
    if FRAME.fetch_add(1, Ordering::Relaxed) % 10 != 0 || !on_game_thread() {
        return;
    }
    // Never write equipment or model pointers. The native change queue owns
    // the actual request and the SDK resolves the current instance again.
    let Some(registry) = WeaponRegistry::current() else {
        return;
    };
    let Some(item) = registry
        .equipped_instance()
        .filter(|w| w.equipment.get() == GUARDIAN)
    else {
        WATCH.with(|watch| *watch = None);
        RETRIED.store(0, Ordering::Relaxed);
        return;
    };
    // A failed load may leave the previous mesh attached. Do not keep
    // scheduling a new request on every return to idle.
    if RETRIED.load(Ordering::Relaxed) == item.id {
        return;
    }
    if !registry
        .model(item.equipment)
        .is_some_and(|model| model.model == PATH)
    {
        return;
    }
    let Some((display, record)) = (unsafe { stale(item.id) }) else {
        WATCH.with(|watch| *watch = None);
        return;
    };
    let retry = WATCH.with(|watch| match watch {
        Some((previous, count)) if *previous == display => {
            if *count >= 4 {
                return false;
            }
            *count += 1;
            *count == 4
        }
        _ => {
            *watch = Some((display, 1));
            false
        }
    });
    if retry {
        // GU 2861C4 queues a weapon refresh, handled by 2861F0 on hunter update.
        let queue: unsafe extern "C" fn(u32, u32) -> u32 =
            unsafe { core::mem::transmute(forge::mem::text_addr() + 0x2861c4) };
        RETRIED.store(item.id, Ordering::Relaxed);
        unsafe { queue(display.hunter, record) };
        forge::log::prelude::warn!(
            "zin-refresh: queued local weapon part for Guardian instance {}",
            display.instance
        );
    }
}

unsafe fn word(base: u32, offset: u32) -> u32 {
    unsafe { ((base + offset) as *const u32).read_unaligned() }
}

/// Only the local hunter in town with an idle, previously bound weapon.
/// Don't inspect preview actors, Prowlers, quests or other players.
unsafe fn stale(instance: u32) -> Option<(Display, u32)> {
    unsafe {
        let base = forge::mem::text_addr() as u32;
        let manager = word(base, 0x1885b58);
        let session = word(base, 0x188ca48);
        if manager == 0 || session == 0 {
            return None;
        }
        let local_slot: unsafe extern "C" fn(u32) -> u32 =
            core::mem::transmute((base + 0x3f8398) as usize);
        let slot = local_slot(session);
        if slot >= 4 {
            return None;
        }
        let actor = word(manager, 28 + slot * 4);
        if actor == 0
            || word(actor, 5064) != 1
            || word(actor, 5068) & 8 != 0
            || word(actor, 9344) != 0
        {
            return None;
        }
        let eq = word(actor, 5060);
        if (eq != manager + 124 && eq != manager + 7004 + 1376 * slot)
            || word(eq, 1292) != actor
            || !(7..=21).contains(&(word(eq, 28) & 31))
        {
            return None;
        }
        let part = word(actor, 9120);
        let offhand = word(actor, 9124);
        if part == 0
            || word(part, 48) != actor
            || word(part, 4984) != 1
            || word(part, 4996) != 0
            || (offhand != 0 && word(offhand, 4984) > 1)
        {
            return None;
        }
        let mesh = word(part, 240);
        if mesh == 0 || hunter::uses_primary_model(actor, PATH) {
            return None;
        }
        Some((
            Display {
                instance,
                hunter: actor,
                part,
                mesh,
            },
            eq + 24,
        ))
    }
}
