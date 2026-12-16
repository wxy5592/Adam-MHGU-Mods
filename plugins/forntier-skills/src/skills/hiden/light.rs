//! T138 and the shared arrow deflection check. See light.md.
use super::{Event, Source, equipment, events};
use mhgu_sdk::weapon::style::hunter;

pub(super) const SOURCES: &[Source] = &[Source::CollisionStart, Source::CollisionEnd];

pub(super) fn changed() {}

unsafe fn projectiles(manager: u32, family: u32) {
    unsafe {
        let Some(actor) = hunter::local() else { return };
        if manager == 0 {
            return;
        }
        // 16B15C list. Clear bit 2 before 16C0C0 filters shield-only
        // volumes, not just before the 178660 -> 16DD90 monster check.
        let mut hit = *((manager + 8224) as *const u32);
        while hit != 0 {
            if *((hit + 48) as *const u8) & 0x44 == 4
                && *((hit + 5) as *const u8) != 0
                && *((hit + 8) as *const u8) & 2 != 0
                && equipment::setup(actor, hit, family).is_some()
            {
                let shot = *((hit + 12) as *const u32);
                // Only the primary hit feeds 46C880 / 479AF4.
                if shot + 5032 == hit && (family == 52 || protected(shot)) {
                    events::bypass_deflection(manager, hit);
                }
            }
            hit = *((hit + 44) as *const u32);
        }
    }
}

unsafe fn protected(shot: u32) -> bool {
    // 81DC6DE8 rolls once. Derive the next 818FE0BE / GU 3F8358
    // value from the round's seed without advancing GU's own stream.
    let seed = unsafe { *((shot + 5548) as *const u16) };
    (176 * u32::from(seed.max(1)) % 65363) & 1 != 0
}

pub(super) unsafe fn arrows(manager: u32) {
    unsafe { projectiles(manager, 52) }
}

pub(super) unsafe fn apply(event: Event<'_>) {
    if let Event::CollisionStart { manager } = event {
        unsafe { projectiles(manager, 42) };
    }
}
