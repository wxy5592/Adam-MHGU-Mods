//! Small versioned plugin records, copied across the ABI on the GU thread.
use super::*;
const EXTRA: usize = 1024 * 1024;
#[repr(C)]
struct Api {
    slot: extern "C" fn() -> u32,
    read: unsafe extern "C" fn(u32, *mut u8, u32) -> u32,
    write: unsafe extern "C" fn(u32, *const u8, u32) -> bool,
}
pub fn publish() -> bool {
    static API: Api = Api { slot, read, write };
    unsafe {
        mhgu_sdk::service::publish(
            c"item_vault::SectionsV1",
            u32::from_le_bytes(*b"IVS1"),
            &API,
        )
    }
}
extern "C" fn slot() -> u32 {
    session(owner(), |s| s.record.slot).unwrap_or(u32::MAX)
}
unsafe extern "C" fn read(tag: u32, dst: *mut u8, len: u32) -> u32 {
    session(owner(), |s| {
        let Some(b) = s.record.sections.get(&tag) else {
            return 0;
        };
        if !dst.is_null() && b.len() <= len as usize {
            unsafe { core::ptr::copy_nonoverlapping(b.as_ptr(), dst, b.len()) }
        }
        b.len() as u32
    })
    .unwrap_or(u32::MAX)
}
unsafe extern "C" fn write(tag: u32, src: *const u8, len: u32) -> bool {
    if matches!(tag, 0 | PAIR | storage::NAME | LEGACY)
        || len > 65536
        || src.is_null() && len != 0
    {
        return false;
    }
    session(owner(), |s| {
        let sections = &mut s.record.sections;
        if len == 0 {
            sections.remove(&tag);
            return true;
        }
        if !sections.contains_key(&tag) && sections.len() >= 1020 {
            return false;
        }
        let used: usize = sections
            .iter()
            .filter(|(key, _)| **key != tag)
            .map(|(_, v)| v.len())
            .sum();
        if used + len as usize > EXTRA {
            return false;
        }
        let bytes = unsafe { core::slice::from_raw_parts(src, len as usize) };
        sections.insert(tag, bytes.to_vec());
        true
    })
    .unwrap_or(false)
}
