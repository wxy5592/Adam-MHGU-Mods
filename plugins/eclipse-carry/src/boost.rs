//! Select the private 34-layer bank only for an equipped seven-material M06.
use super::{MODEL, field, magnet_visual};
use core::sync::atomic::{AtomicBool, AtomicU32, Ordering};
use mhgu_sdk::{equipment_effect::InstanceHandle, weapon::style::hunter};

static TEMPLATE: AtomicU32 = AtomicU32::new(0);
static FIRST_UPDATE: AtomicBool = AtomicBool::new(true);
static REGISTERED: AtomicBool = AtomicBool::new(false);
static PENDING_PRELOAD: AtomicBool = AtomicBool::new(false);

pub(super) fn set_id(id: u32) {
    TEMPLATE.store(id, Ordering::Release);
}

// The controller resolves this template for the owner of the current emission.
unsafe extern "C" fn matches(actor: u32, handle: InstanceHandle) -> bool {
    if handle != 1 || actor == 0 || !unsafe { hunter::uses_primary_model(actor, MODEL) } {
        return false;
    }
    unsafe {
        let part = field::<u32>(actor, 9120);
        part != 0 && field::<u32>(part, 48) == actor && field::<u32>(part, 252) == 7
    }
}

pub(super) unsafe extern "C" fn preload(handle: InstanceHandle, _: u32) {
    if handle != 1 {
        return;
    }
    if REGISTERED.load(Ordering::Acquire) {
        unsafe { magnet_visual::preload(TEMPLATE.load(Ordering::Acquire)) }
    } else {
        // EEF1 may preload the instance before the first game update.
        PENDING_PRELOAD.store(true, Ordering::Release);
    }
}

pub(super) fn register_once() {
    if !FIRST_UPDATE.swap(false, Ordering::AcqRel) {
        return;
    }
    let template = TEMPLATE.load(Ordering::Acquire);
    if template == 0 {
        return;
    }
    if unsafe { magnet_visual::register(template, cr"effect\frontier_ms\ecl4198", matches) } {
        REGISTERED.store(true, Ordering::Release);
        if PENDING_PRELOAD.swap(false, Ordering::AcqRel) {
            unsafe { magnet_visual::preload(template) }
        }
        forge::log::prelude::info!("Eclipse 4198: private boost bank registered");
    } else {
        forge::log::prelude::warn!("Eclipse 4198: retaining standard boost particles");
    }
}
