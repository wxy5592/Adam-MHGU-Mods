use adam_sdk::config::Words;
use alloc::{ffi::CString, format};
use core::ffi::CStr;
use forge::fs::savedata;

const SAVE_WORDS: usize = 32;

type Result<T> = core::result::Result<T, u32>;
const MAGIC: u32 = u32::from_le_bytes(*b"ACF1");
const SIZE: usize = size_of::<Choices>();
const _: () = assert!(SIZE == 140);
#[derive(Copy, Clone, PartialEq, Eq)]
#[repr(C)]
pub(super) struct Choices {
    magic: u32,
    slot: u32,
    words: [u32; SAVE_WORDS],
    checksum: u32,
}
impl Choices {
    fn sum(&self) -> u32 {
        self.words
            .iter()
            .fold(self.magic ^ self.slot, |a, w| a.rotate_left(5) ^ w)
    }
}
struct Mount;
impl Drop for Mount {
    fn drop(&mut self) {
        savedata::unmount();
    }
}
fn mount(name: &str, index: usize) -> Result<(Mount, CString)> {
    if !savedata::mount() {
        return Err(1);
    }
    let path = format!("{}:/adam-{name}-{index}.bin", savedata::mount_point());
    Ok((Mount, CString::new(path).unwrap()))
}
struct File(u32);
impl Drop for File {
    fn drop(&mut self) {
        unsafe { gu!(0x13f046c, extern "C" fn(u32))(self.0) };
    }
}
fn check(code: u32) -> Result<()> {
    if code == 0 { Ok(()) } else { Err(code) }
}
fn open(path: &CStr, mode: u32) -> Result<Option<File>> {
    let mut handle = 0;
    let f = unsafe { gu!(0x13f04b4, extern "C" fn(&mut u32, *const u8, u32) -> u32) };
    let rc = f(&mut handle, path.as_ptr().cast(), mode);
    if rc & 0x3fffff == 0x202 {
        return Ok(None);
    }
    check(rc)?;
    Ok(Some(File(handle)))
}
fn read_file(path: &CStr, index: usize) -> Result<Choices> {
    let mut value = Choices {
        magic: MAGIC,
        slot: index as u32,
        words: [0; SAVE_WORDS],
        checksum: 0,
    };
    let Some(file) = open(path, 1)? else {
        return Ok(value);
    };
    let mut len = 0i64;
    let mut count = 0;
    unsafe {
        check(gu!(0x13f043c, extern "C" fn(&mut i64, u32) -> u32)(
            &mut len, file.0,
        ))?;
        if len != SIZE as i64 {
            return Err(2);
        }
        let read = gu!(
            0x13f0448,
            extern "C" fn(&mut usize, u32, i64, &mut Choices, usize) -> u32
        );
        check(read(&mut count, file.0, 0, &mut value, SIZE))?;
    }
    // An interrupted first creation can leave a zero-filled record.
    if count == SIZE
        && value.magic == 0
        && value.slot == 0
        && value.words == [0; SAVE_WORDS]
        && value.checksum == 0
    {
        value.magic = MAGIC;
        value.slot = index as u32;
        return Ok(value);
    }
    if count != SIZE
        || value.magic != MAGIC
        || value.slot != index as u32
        || value.sum() != value.checksum
    {
        return Err(3);
    }
    Ok(value)
}

fn write_file(path: &CStr, index: usize, value: &Choices) -> Result<()> {
    unsafe {
        let file = match open(path, 2)? {
            Some(file) => file,
            None => {
                check(gu!(0x13f04a8, extern "C" fn(*const u8, i64) -> u32)(
                    path.as_ptr().cast(),
                    SIZE as i64,
                ))?;
                open(path, 2)?.ok_or(4u32)?
            }
        };
        let write = gu!(
            0x13f0454,
            extern "C" fn(u32, i64, &Choices, usize, &u32) -> u32
        );
        check(write(file.0, 0, value, SIZE, &1))?;
        drop(file);
        if read_file(path, index)? != *value {
            return Err(5);
        }
        let mount = CString::new(savedata::mount_point()).unwrap();
        let rc = gu!(0x13f0db4, extern "C" fn(*const u8) -> u32)(mount.as_ptr().cast());
        if rc & 0x1ff == 2 && matches!((rc >> 9) & 0x1fff, 6001 | 6300..=6399) {
            return Ok(());
        }
        check(rc)
    }
}

// Only expose value records, never cross-module file handles or allocations.
unsafe fn access<T>(
    ptr: *const u8,
    len: usize,
    index: usize,
    f: impl FnOnce(&CStr) -> Result<T>,
) -> Result<T> {
    if index >= 3 || ptr.is_null() || !(1..=48).contains(&len) {
        return Err(6);
    }
    let key = unsafe { core::slice::from_raw_parts(ptr, len) };
    if !key
        .iter()
        .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_'))
    {
        return Err(6);
    }
    let name = core::str::from_utf8(key).map_err(|_| 6u32)?;
    let (_guard, path) = mount(name, index)?;
    f(&path)
}

pub unsafe extern "C" fn load(ptr: *const u8, len: usize, index: usize, out: &mut Words) -> u32 {
    match unsafe { access(ptr, len, index, |path| read_file(path, index)) } {
        Ok(saved) => {
            *out = saved.words;
            0
        }
        Err(code) => code,
    }
}

pub unsafe extern "C" fn store(ptr: *const u8, len: usize, index: usize, words: &Words) -> u32 {
    let mut value = Choices {
        magic: MAGIC,
        slot: index as u32,
        words: *words,
        checksum: 0,
    };
    value.checksum = value.sum();
    unsafe {
        access(ptr, len, index, |path| {
            // A damaged record must not be silently overwritten.
            read_file(path, index)?;
            write_file(path, index, &value)
        })
    }
    .err()
    .unwrap_or(0)
}
