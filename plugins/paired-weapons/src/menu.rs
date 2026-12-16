//! Per-character 07 preferences and GU 1.4 Options integration.
//! The savedata and native option window ABI follow forntier-skills.
use alloc::{ffi::CString, format};
use core::ffi::CStr;
use mhgu_sdk::sync::Shared;

const SAVE_WORDS: usize = 32;
// An old DB01 may remain on disk until the next successful game save.
// Toggling back on alone must never restore that record.
const UNPAIRED: usize = SAVE_WORDS * 32 - 1;
const NAME: &CStr = c"武器风味强化";
// The menu is also the allowlist for WFL1 and the test setter. Never expose
// reserved IDs or the DB01 invalidation words through either interface.
const ALLOWED: [bool; (SAVE_WORDS - 8) * 32] = list::allowed();

pub(super) fn registered(index: usize) -> bool {
    crate::components::available(index) && ALLOWED.get(index) == Some(&true)
}
static CHOICES: Shared<[Option<storage::Choices>; 3]> = Shared::new([None; 3]);

// 3E21B8 (load), 3E1308 -> 3E0980 (save).
pub(super) fn slot() -> Option<usize> {
    adam_sdk::slot()
}

fn load(index: usize) {
    match storage::load(index) {
        Ok(value) => CHOICES.with(|slots| slots[index] = Some(value)),
        Err(code) => forge::log::prelude::warn!("07: read slot={index} rc={code:#x}"),
    }
}

// The stored bits represent departures from defaults. A fresh record retains
// dual wield and short tonfa inversion. Reads during combat never touch disk.
pub(super) fn enabled(index: usize) -> bool {
    if !registered(index) {
        return false;
    }
    let Some(default) = crate::components::default_value(index) else {
        return false;
    };
    default ^ slot().is_some_and(|i| CHOICES.with(|s| s[i].is_some_and(|c| c.enabled(index))))
}

#[unsafe(export_name = "flavor_set")]
extern "C" fn set_for_export(index: usize, value: bool) -> bool {
    set(index, value)
}

pub(super) fn amount(first: u32) -> u32 {
    let bit = first as usize;
    if !registered(bit) {
        return 0;
    }
    let Some((width, max)) = list::numeric(bit) else {
        return 0;
    };
    let Some(i) = slot() else { return 0 };
    CHOICES.with(|s| {
        s[i].map_or(0, |record| {
            let n = (0..width).fold(0, |v, j| v | (u32::from(record.enabled(bit + j)) << j));
            if n <= max { n } else { 0 }
        })
    })
}

// Commit all bits of the edited sum in one FWP1 write.
fn save_amount(bit: usize, value: u32) -> bool {
    let (Some(i), Some((width, max))) = (slot(), list::numeric(bit)) else {
        return false;
    };
    if value > max || !registered(bit) {
        return false;
    }
    if CHOICES.with(|s| s[i].is_none()) {
        load(i)
    }
    let Some(mut record) = CHOICES.with(|s| s[i]) else {
        return false;
    };
    for j in 0..width {
        record.set(bit + j, value & (1 << j) != 0);
    }
    commit(i, record)
}

fn save_setsuna(bit: usize, rank: u32) -> bool {
    use mhfz_sdk::flavor;
    let Some(i) = slot() else { return false };
    let w = bit as u32 - flavor::SETSUNA;
    if rank > 3 || !flavor::setsuna_weapon(w) {
        return false;
    }
    if CHOICES.with(|s| s[i].is_none()) {
        load(i)
    }
    let Some(mut record) = CHOICES.with(|s| s[i]) else {
        return false;
    };
    record.set(bit, rank == 0);
    record.set((flavor::SETSUNA_SMALL + w) as usize, rank == 1);
    record.set((flavor::SETSUNA_MEDIUM + w) as usize, rank == 2);
    commit(i, record)
}

fn set(index: usize, value: bool) -> bool {
    if !registered(index) {
        return false;
    }
    if (736..=754).contains(&index) {
        return save_setsuna(index, if value { 3 } else { 0 });
    }
    let (Some(i), Some(default)) = (slot(), crate::components::default_value(index)) else {
        return false;
    };
    if CHOICES.with(|s| s[i].is_none()) {
        load(i);
    }
    let Some(mut record) = CHOICES.with(|s| s[i]) else {
        return false;
    };
    let bit = value ^ default;
    if record.enabled(index) == bit {
        return true;
    }
    if bit {
        list::exclude_others(&mut record, index);
    }
    record.set(index, bit);
    if index == mhfz_sdk::flavor::PAIR as usize && !value {
        record.expect_pair(&[0; 7]);
    }
    if !commit(i, record) {
        return false;
    }
    if index == mhfz_sdk::flavor::PAIR as usize {
        crate::pairing_changed();
    }
    true
}

pub(super) fn may_restore_pair(fields: &[u32; 7]) -> bool {
    enabled(mhfz_sdk::flavor::PAIR as usize)
        && slot().is_some_and(|i| CHOICES.with(|s| s[i].is_some_and(|r| r.accepts_pair(fields))))
}

pub(super) fn new_pair(fields: &[u32; 7]) {
    let Some(i) = slot() else { return };
    if let Some(mut record) = CHOICES.with(|s| s[i])
        && (!record.enabled(UNPAIRED) || !record.accepts_pair(fields))
    {
        record.expect_pair(fields);
        // A write failure keeps the new pairing session-local.
        commit(i, record);
    }
}

fn commit(i: usize, record: storage::Choices) -> bool {
    if let Err(code) = storage::store(i, &record) {
        forge::log::prelude::warn!("07: write slot={i} rc={code:#x}");
        return false;
    }
    CHOICES.with(|s| s[i] = Some(record));
    true
}

unsafe fn read(base: u32, offset: u32) -> u32 {
    unsafe { ((base + offset) as *const u32).read() }
}

macro_rules! gu {
    ($offset:expr, $signature:ty) => {
        core::mem::transmute::<u32, $signature>(forge::mem::text_addr() + $offset)
    };
}

mod hiden;
mod list;
mod storage;

unsafe fn help(message: &CStr) -> u32 {
    unsafe {
        gu!(
            0x65e5bc,
            extern "C" fn(u32, u32, u32, u32, u32, u32, *const u8) -> u32
        )(4, 0, 1, 14, 0, 1, message.as_ptr().cast())
    }
}

pub(super) fn install() {
    for i in 0..3 {
        load(i);
    }
    register_menu();
}

pub(super) extern "C" fn install_hiden() {
    if let Some(api) = mhfz_sdk::flavor::hiden::api() {
        super::modifier::install_travel();
        hiden::connect(api);
        register_menu();
    }
}

// The first WFL1 component and the optional combat provider can arrive in
// either order. Only the former needs the FWP1 records.
fn register_menu() {
    use core::sync::atomic::{AtomicBool, Ordering};
    static REGISTERED: AtomicBool = AtomicBool::new(false);
    if REGISTERED.load(Ordering::Relaxed) {
        return;
    }
    if !unsafe { list::init() }
        || !adam_sdk::menu::register(30, NAME, c"按武器设置已安装的强化项目。", list::attach)
    {
        forge::log::prelude::warn!("Adam weapon menu unavailable");
    } else {
        REGISTERED.store(true, Ordering::Relaxed);
    }
}
