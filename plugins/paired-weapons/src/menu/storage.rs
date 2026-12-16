use super::*;
use forge::fs::savedata;

type Result<T> = core::result::Result<T, u32>;
const MAGIC: u32 = u32::from_le_bytes(*b"FWP1");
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
    // Last eight words gate both the legacy IV01 DB01 and the Adam sidecar.
    pub(super) fn expect_pair(&mut self, fields: &[u32; 7]) {
        self.words[SAVE_WORDS - 8..SAVE_WORDS - 1].copy_from_slice(fields);
        self.set(UNPAIRED, true);
    }

    pub(super) fn accepts_pair(&self, fields: &[u32; 7]) -> bool {
        !self.enabled(UNPAIRED) || self.words[SAVE_WORDS - 8..SAVE_WORDS - 1] == *fields
    }

    fn sum(&self) -> u32 {
        self.words
            .iter()
            .fold(self.magic ^ self.slot, |a, w| a.rotate_left(5) ^ w)
    }
    pub(super) fn enabled(&self, bit: usize) -> bool {
        self.words[bit / 32] & (1 << (bit % 32)) != 0
    }
    pub(super) fn set(&mut self, bit: usize, on: bool) {
        let word = &mut self.words[bit / 32];
        let mask = 1 << (bit % 32);
        *word = (*word & !mask) | (u32::from(on) << (bit % 32));
        self.checksum = self.sum();
    }
}

struct Mount;
impl Drop for Mount {
    fn drop(&mut self) {
        savedata::unmount();
    }
}
fn mount(index: usize) -> Result<(Mount, CString)> {
    if !savedata::mount() {
        return Err(1);
    }
    let path = format!(
        "{}:/07-forntier-weapons-{index}.bin",
        savedata::mount_point()
    );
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
pub(super) fn load(index: usize) -> Result<Choices> {
    let (_mount, path) = mount(index)?;
    read_file(&path, index)
}
pub(super) fn store(index: usize, value: &Choices) -> Result<()> {
    let (_mount, path) = mount(index)?;
    unsafe {
        let file = match open(&path, 2)? {
            Some(file) => file,
            None => {
                check(gu!(0x13f04a8, extern "C" fn(*const u8, i64) -> u32)(
                    path.as_ptr().cast(),
                    SIZE as i64,
                ))?;
                open(&path, 2)?.ok_or(4u32)?
            }
        };
        let write = gu!(
            0x13f0454,
            extern "C" fn(u32, i64, &Choices, usize, &u32) -> u32
        );
        check(write(file.0, 0, value, SIZE, &1))?;
        drop(file);
        if read_file(&path, index)? != *value {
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
