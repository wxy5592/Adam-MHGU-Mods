//! Read the stock 11a44ed2 poses for Adam's existing EEF1 part effects.
//! A nested update must neither take a controller lock nor create peer state.
use super::read;
use core::sync::atomic::{AtomicU32, Ordering};
use mhgu_sdk::weapon::style::{action, remote::Roster};
static BASE: AtomicU32 = AtomicU32::new(0);

#[derive(Default, Clone, Copy)]
pub(super) struct Pose {
    pub mode: u8,
    pub boosts: u8,
}

pub(super) fn register(base: u32) {
    BASE.store(base, Ordering::Release);
    super::twin_light::register();
    super::eclipse_light::register();
}

pub(super) fn local_pose(actor: u32) -> Option<Pose> {
    let base = BASE.load(Ordering::Acquire);
    let ptr = base + 0xd0f60;
    unsafe {
        if base == 0 || read::<u8>(ptr, 8) != 0 || read::<u32>(ptr, 0) != actor {
            return None;
        }
        let mode = read::<u8>(ptr, 4);
        (mode < 2).then_some(Pose { mode, boosts: 0 })
    }
}

pub(super) unsafe fn pose(actor: u32) -> Option<Pose> {
    let base = BASE.load(Ordering::Acquire);
    unsafe {
        let index = Roster::current()?.peer_index(actor)?;
        let ptr = base + 0xd06e0 + index as u32 * 0x2c;
        if base == 0
            || read::<u8>(ptr, 0x28) != 0
            || read::<u32>(ptr, 0) != actor
            || read::<u32>(ptr, 4) == u32::MAX
        {
            return None;
        }
        let mode = read::<u8>(ptr, 0x24);
        (mode < 2).then(|| Pose {
            mode,
            boosts: read(ptr, 0x27),
        })
    }
}

pub(super) unsafe fn active_mode(actor: u32, form: u8) -> u8 {
    if actor != 0 {
        let (group, slot) = unsafe { action::current(actor) };
        // All three bind actions use Slash in the matching FMSA mode table.
        if matches!(action::custom_id(group, slot), Some(94 | 98 | 99)) {
            return 0;
        }
    }
    form
}
