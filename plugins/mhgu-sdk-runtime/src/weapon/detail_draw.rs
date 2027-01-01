//! One optional notification at the end of the independent melee stat page.
use super::records::{self, DisplayEquipment};
use core::sync::atomic::{AtomicBool, Ordering};
use mhgu_sdk::{
    service::on_game_thread,
    sync::Shared,
    weapon::detail_draw::{self, Observer, ServiceV1},
};

static LIST: Shared<[Option<Observer>; 8]> = Shared::new([None; 8]);
static ENABLED: AtomicBool = AtomicBool::new(false);
static DRAWING: AtomicBool = AtomicBool::new(false);

unsafe extern "C" fn subscribe(callback: Option<Observer>) -> u32 {
    let Some(callback) = callback else { return 1 };
    if !on_game_thread() {
        return 1;
    }
    LIST.with(|list| {
        if list.iter().flatten().any(|f| core::ptr::fn_addr_eq(*f, callback)) {
            return 0;
        }
        let Some(slot) = list.iter_mut().find(|s| s.is_none()) else { return 2 };
        *slot = Some(callback);
        ENABLED.store(true, Ordering::Release);
        0
    })
}

pub(super) fn install() {
    static API: ServiceV1 = ServiceV1 { subscribe };
    if !unsafe { detail_draw::publish(&API) } {
        forge::log::prelude::warn!("WeaponDetailDrawV1 already occupied");
    }
}

/// # Safety
/// The caller lends the live panel, its scratch record and any comparison
/// record only until this synchronous dispatch returns.
pub(super) unsafe fn notify(panel: u32, record: u32, compared: u32, weapon: DisplayEquipment) {
    if !ENABLED.load(Ordering::Acquire) || !on_game_thread()
        || DRAWING.swap(true, Ordering::AcqRel)
    {
        return;
    }
    // Snapshot first: listeners may register another listener or trigger
    // a nested native redraw. No callback runs under a registry lock.
    let listeners = LIST.with(|list| *list);
    records::with_record(record, weapon, || {
        for callback in listeners.into_iter().flatten() {
            unsafe { callback(panel, record, compared, 1, 2) };
        }
    });
    DRAWING.store(false, Ordering::Release);
}
