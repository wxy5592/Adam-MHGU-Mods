//! Local FSK1 settings and Adam menu registration.
use alloc::{ffi::CString, format};
use core::ffi::CStr;
use mhgu_sdk::sync::Shared;

use crate::skills::{MENU, MenuEntry, SAVE_WORDS};

pub(crate) use adam_sdk::slot;

static CHOICES: Shared<[Option<storage::Choices>; 3]> = Shared::new([None; 3]);

fn level(index: usize, row: &MenuEntry) -> u32 {
    CHOICES.with(|slots| {
        let Some(c) = &slots[index] else { return 0 };
        if !c.enabled(row.bit) {
            return 0;
        }
        let max = row.max();
        if max == 1 {
            return 1;
        }
        let b = crate::skills::levels::field(row);
        let offset = u32::from(c.enabled(b)) + 2 * u32::from(row.effect_id != 517 && c.enabled(b + 1));
        if offset < max { max - offset } else { 0 }
    })
}

#[cfg(damage_trace)]
fn enabled(index: usize, skill: &MenuEntry) -> bool {
    CHOICES.with(|slots| slots[index].as_ref().is_some_and(|c| c.enabled(skill.bit)))
}

/// Read on the game thread. No file access in the combat callback.
pub(crate) fn current_enabled(skill: &MenuEntry) -> bool {
    let Some(i) = slot() else { return false };
    let Some(row) = MENU.iter().find(|r| r.bit == skill.bit) else {
        return false;
    };
    row.effective(level(i, row)) == skill.effect_id && row.restriction().is_none()
}

// FSK1 18..31 are independent enable bits. The 42 bits immediately below
// levels::START hold 14 rank offsets. The third bit per row is retired.
pub(crate) const HIDEN_FIELDS: usize = crate::skills::levels::START - 14 * 3;

pub(crate) fn any_hiden() -> bool {
    slot().is_some_and(|i| CHOICES.with(|slots| {
        slots[i].as_ref().is_some_and(|value| (18..32).any(|b| value.enabled(b)))
    }))
}

pub(crate) fn hiden(row: usize) -> Option<u32> {
    let i = slot()?;
    CHOICES.with(|slots| {
        let value = slots[i].as_ref()?;
        let field = HIDEN_FIELDS + 3 * row;
        let rank = if value.enabled(18 + row) {
            4 - u32::from(value.enabled(field)) - 2 * u32::from(value.enabled(field + 1))
        } else {
            0
        };
        Some(rank)
    })
}

pub(crate) fn set_hiden(row: usize, raw: u32) -> bool {
    let Some(i) = slot() else { return false };
    if CHOICES.with(|slots| slots[i].is_none()) {
        load(i);
    }
    let Some(mut value) = CHOICES.with(|slots| slots[i]) else { return false };
    if hiden(row) == Some(raw) {
        return true;
    }
    let rank = raw;
    let field = HIDEN_FIELDS + 3 * row;
    value.set(18 + row, rank != 0);
    value.set(field, (4 - rank) & 1 != 0);
    value.set(field + 1, (4 - rank) & 2 != 0);
    if let Err(code) = storage::store(i, &value) {
        forge::log::prelude::warn!("skills: write slot={i} rc={code:#x}");
        return false;
    }
    let before = crate::skills::active_states();
    CHOICES.with(|slots| slots[i] = Some(value));
    crate::skills::changed(before);
    true
}

fn load(index: usize) {
    match storage::load(index) {
        Ok(value) => CHOICES.with(|slots| slots[index] = Some(value)),
        Err(code) => forge::log::prelude::warn!("skills: read slot={index} rc={code:#x}"),
    }
    #[cfg(damage_trace)]
    for skill in MENU {
        trace!(
            "load slot={} bit={} enabled={}",
            index,
            skill.bit,
            enabled(index, skill)
        );
    }
}

// Freeze v1.12 slots 0..2. Further two-bit preferences grow downwards.
// Reserve 402..405 below the original hiden fields. No old offsets move.
pub(crate) const VAMPIRE_FIELDS: usize = HIDEN_FIELDS - 4;
pub(crate) const AMMO_FIELDS: usize = VAMPIRE_FIELDS - 4;
pub(crate) const STEADY_FIELDS: usize = AMMO_FIELDS - 2;
const MODE: usize = SAVE_WORDS * 32 - 11;
pub(crate) const PREF_START: usize = MODE - (256 - 3) * 2;
const _: () = assert!(507 <= PREF_START);
const NUMBERS: [u16; 4] = [518, 525, 522, 480];

#[derive(Clone, Copy)]
enum Setting {
    Skill(&'static MenuEntry),
    #[cfg(feature = "direct-test")]
    Direct(&'static MenuEntry),
    Boost(u8),
    Mode,
    Peer(usize),
    Numbers(usize),
}

pub(crate) fn selected_rank(row: &MenuEntry) -> u32 {
    slot().map_or(0, |i| level(i, row))
}

pub(crate) fn boost(z: u8) -> u32 {
    slot().map_or(0, |i| Setting::Boost(z).read(i))
}
fn boost_labels(z: u8) -> &'static [&'static CStr] {
    match z {
        3 => &[c"关", c"巧击强化+1", c"巧击强化+2"],
        21 => &[c"关", c"巧流强化"],
        5 => &[c"关", c"缠雷强化+1", c"缠雷强化+2"],
        7 => &[c"关", c"耳栓强化+1", c"耳栓强化+2", c"耳栓强化+3"],
        8 => &[
            c"关",
            c"风压强化+1",
            c"风压强化+2",
            c"风压强化+3",
            c"风压强化+4",
        ],
        9 => &[c"关", c"耐震强化+1", c"耐震强化+2"],
        10 => &[c"关", c"耐毒强化+1", c"耐毒强化+2"],
        11 => &[c"关", c"耐麻痹强化+1", c"耐麻痹强化+2"],
        12 => &[c"关", c"耐睡眠强化+1", c"耐睡眠强化+2"],
        23 => &[c"关", c"雌伏强化"],
        24 => &[c"关", c"喝强化"],
        25 => &[c"关", c"幕无强化"],
        26 => &[c"关", c"猛进强化"],
        16 => &[c"关", c"弹丸节约术强化+1", c"弹丸节约术强化+2"],
        13 => &[c"关", c"吸血强化+1", c"吸血强化+2"],
        14 => &[c"关", c"剧物强化"],
        18 => &[c"关", c"适应击强化+1", c"适应击强化+2"],
        19 => &[c"关", c"鼓舞强化+1", c"鼓舞强化+2"],
        17 => &[c"关", c"防御性能强化+1", c"防御性能强化+2"],
        20 => &[c"关", c"反射强化+1", c"反射强化+2", c"反射强化+3"],
        _ => unreachable!(),
    }
}
impl Setting {
    fn field(self) -> (usize, u32) {
        match self {
            #[cfg(feature = "direct-test")]
            Self::Direct(_) => unreachable!("test switches have no FSK1 field"),
            Self::Skill(row) => (row.bit, 1),
            Self::Mode => (MODE, 2),
            Self::Boost(z) => (
                match z {
                    3 => 450,
                    21 => 458,
                    5 => 480,
                    7 => 482,
                    8 => 484,
                    9 => 487,
                    10 => 489,
                    11 => 491,
                    12 => 493,
                    16 => AMMO_FIELDS + 2,
                    13 => VAMPIRE_FIELDS + 2,
                    14 => 495,
                    20 => 496,
                    26 => 498,
                    23 => 476,
                    24 => 499,
                    25 => 477,
                    17 => 502,
                    18 => 474,
                    19 => 505,
                    _ => unreachable!(),
                },
                match z {
                    8 => 3,
                    14 | 21 | 23..=26 => 1,
                    _ => 2,
                },
            ),
            Self::Peer(i) => (
                if i < 3 {
                    MODE + 2 + i * 2
                } else {
                    MODE - (i - 2) * 2
                },
                2,
            ),
            Self::Numbers(3) => (459, 1),
            Self::Numbers(i) => (MODE + 8 + i, 1),
        }
    }
    fn read(self, slot: usize) -> u32 {
        #[cfg(feature = "direct-test")]
        if let Self::Direct(row) = self {
            return u32::from(crate::skills::direct::selected(slot, row));
        }
        if let Self::Skill(row) = self {
            return level(slot, row);
        }
        let (bit, width) = self.field();
        let raw = CHOICES.with(|slots| {
            slots[slot].map_or(0, |c| {
                (0..width).fold(0, |v, i| v | ((c.enabled(bit + i as usize) as u32) << i))
            })
        });
        match self {
            Self::Boost(z) => {
                if (raw ^ 1) >= boost_labels(z).len() as u32 {
                    0
                } else {
                    raw ^ 1
                }
            }
            Self::Numbers(_) => 1 - raw, // bit 0 keeps the original separate display
            Self::Peer(_) if raw == 3 => 0,
            _ => raw,
        }
    }
}

pub(crate) fn separate_numbers(effect: u16) -> bool {
    let Some(i) = NUMBERS.iter().position(|&e| e == effect) else {
        return true;
    };
    slot().is_none_or(|s| Setting::Numbers(i).read(s) != 0)
}

#[cfg(skill_fx)]
pub(crate) fn show_peer(effect: u16) -> bool {
    if crate::jewel_only() {return effect == 518;}
    let Some(i) = crate::skills::peer_slot(effect) else {
        return false;
    };
    let Some(s) = slot() else { return false };
    match Setting::Mode.read(s) {
        2 => true,
        3 => false,
        mode => match Setting::Peer(i).read(s) {
            1 => true,
            2 => false,
            _ => mode == 0,
        },
    }
}

fn confirm(index: usize, setting: Setting, selected: u32) -> bool {
    #[cfg(feature = "direct-test")]
    if let Setting::Direct(row) = setting {
        return crate::skills::direct::set(index, row, selected);
    }
    if CHOICES.with(|slots| slots[index].is_none()) {
        load(index);
    }
    let Some(mut value) = CHOICES.with(|slots| slots[index]) else {
        return false;
    };
    if setting.read(index) == selected {
        return true;
    }
    let (bit, width) = setting.field();
    let raw = if let Setting::Skill(row) = setting {
        if selected > row.max() {
            return false;
        }
        if row.max() > 1 {
            let b = crate::skills::levels::field(row);
            let offset = if selected == 0 {
                0
            } else {
                row.max() - selected
            };
            value.set(b, offset & 1 != 0);
            if row.effect_id != 517 {
                value.set(b + 1, offset & 2 != 0);
            }
        }
        u32::from(selected != 0)
    } else if let Setting::Boost(z) = setting {
        if selected as usize >= boost_labels(z).len() {
            return false;
        }
        selected ^ 1
    } else if matches!(setting, Setting::Numbers(_)) {
        1 - selected
    } else {
        selected
    };
    for i in 0..width {
        value.set(bit + i as usize, raw & (1 << i) != 0);
    }
    if let Err(code) = storage::store(index, &value) {
        forge::log::prelude::warn!("skills: write slot={index} rc={code:#x}");
        return false;
    }
    let before =
        matches!(setting, Setting::Skill(_) | Setting::Boost(_)).then(crate::skills::active_states);
    CHOICES.with(|slots| slots[index] = Some(value));
    #[cfg(skill_fx)]
    if matches!(setting, Setting::Mode | Setting::Peer(_)) {
        crate::skills::preload::invalidate();
    }
    if let Some(before) = before {
        if matches!(setting, Setting::Boost(3)) {
            crate::skills::kougeki::changed();
        }
        if matches!(setting, Setting::Boost(21)) {
            crate::skills::kouryu::changed();
        }
        if matches!(setting, Setting::Boost(16) | Setting::Skill(MenuEntry { effect_id: 454, .. })) {
            crate::skills::ammo_save::reset();
        }
        if matches!(setting, Setting::Boost(13) | Setting::Skill(MenuEntry { effect_id: 461, .. })) {
            crate::skills::vampire::changed();
        }
        if matches!(setting, Setting::Boost(14)) {
            crate::skills::refresh_status();
        }
        if matches!(setting, Setting::Boost(23)) {
            crate::skills::shifuku::changed();
        }
        if matches!(setting, Setting::Boost(25)) {
            crate::skills::makunashi::changed();
        }
        if matches!(setting, Setting::Boost(24)) {
            crate::skills::katsu::changed();
        }
        if matches!(setting, Setting::Boost(26)) {
            crate::skills::moushin::boost_changed();
        }
        crate::skills::changed(before);
    }
    trace!("saved slot={} bit={} value={}", index, bit, selected);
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

mod list;
static PARTY: &CStr = c"队友技能特效开关";

static NAME: &CStr = c"边境技能";

unsafe fn help(message: &CStr) -> u32 {
    // CommonMsg[14] formats the supplied string in GU's lower-left help bar.
    unsafe {
        gu!(
            0x65e5bc,
            extern "C" fn(u32, u32, u32, u32, u32, u32, *const u8) -> u32
        )(4, 0, 1, 14, 0, 1, message.as_ptr().cast())
    }
}

unsafe extern "C" fn skills(_: u32, panel: u32) -> bool {
    unsafe { list::attach(panel, false) }
}

unsafe extern "C" fn party(_: u32, panel: u32) -> bool {
    unsafe { list::attach(panel, true) }
}

pub unsafe fn install() {
    for i in 0..3 {
        load(i);
    }
    if !unsafe { list::init() }
        || !adam_sdk::menu::register(10, NAME, c"为当前角色开启或关闭边境技能。", skills)
        || !adam_sdk::menu::register(20, PARTY, c"设置队友技能特效的默认值或统一显示方式。", party)
    {
        forge::log::prelude::warn!("skills: incompatible Adam menu");
    }
}

// Keep the original FSK1 filename, fixed layout, checksum and slot semantics.
mod storage {
    use super::*;
    use forge::fs::savedata;

    type Result<T> = core::result::Result<T, u32>;
    const MAGIC: u32 = u32::from_le_bytes(*b"FSK1");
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
            "{}:/05-forntier-skills-{index}.bin",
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
        // Validate the old checksum before clearing retired per-weapon flags.
        // Persist the normalized record on the next explicit settings change.
        let mut value = read_file(&path, index)?;
        for row in 0..14 {
            let bit = HIDEN_FIELDS + 3 * row + 2;
            if value.enabled(bit) {
                value.set(bit, false);
            }
        }
        Ok(value)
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
}
