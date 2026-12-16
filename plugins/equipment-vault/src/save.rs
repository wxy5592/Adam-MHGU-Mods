//! Per-character EV01, original 40 slots stay exclusively in GU.
use super::*;
use alloc::{collections::BTreeMap, ffi::CString, format, vec::Vec};
use forge::fs::savedata;
pub const SETS: u32 = 40;
pub const END: u32 = 8191 * 8;
const LIMIT: usize = 16 * 1024 * 1024;

#[derive(Clone)]
pub struct Entry {
    pub words: [u16; 68],
    pub instance: u32,
    pub equipment: u16,
    pub style: u32,
}
impl Entry {
    pub fn blank() -> Self {
        let mut words = [0; 68];
        words[21..28].fill(u16::MAX);
        Self {
            words,
            instance: 0,
            equipment: 0,
            style: 0,
        }
    }
    pub fn occupied(&self) -> bool {
        self.words[21..28].iter().any(|i| *i != 0xffff)
    }
    pub fn nonempty(&self) -> bool {
        self.occupied() || self.words[0] != 0
    }
}
pub struct CharacterData {
    pub slot: u32,
    pub sets: BTreeMap<u32, alloc::boxed::Box<Entry>>,
    pub name: [u8; 32],
}
pub static CHARACTER: Shared<CharacterData> = Shared::new(CharacterData {
    slot: 3,
    sets: BTreeMap::new(),
    name: [0; 32],
});
fn hunter() -> [u8; 32] {
    let p = read::<u32>(base(), 0x1885b58);
    if p == 0 {
        return [0; 32];
    }
    let mut bytes = read::<[u8; 32]>(p, 1424);
    if let Some(end) = bytes.iter().position(|v| *v == 0) {
        bytes[end..].fill(0)
    }
    bytes
}
pub fn character_loaded() -> bool {
    READY.load(Relaxed) && adam_sdk::slot().is_some_and(|k| CHARACTER.with(|s| s.slot == k as u32))
}
fn checksum(b: &[u8]) -> u32 {
    b.iter()
        .fold(2166136261, |n, c| (n ^ *c as u32).wrapping_mul(16777619))
}
impl CharacterData {
    fn empty(slot: u32) -> Self {
        Self {
            slot,
            sets: BTreeMap::new(),
            name: hunter(),
        }
    }
    // Only hash referenced stock slots. A downgrade followed by stock sorting
    // must not silently redirect a saved set to unrelated equipment.
    fn equipment_stamp(&self) -> u32 {
        let save = owner();
        if save == 0 {
            return 0;
        }
        let mut seen = [0u32; 63];
        let mut stamp = 2166136261u32;
        for e in self.sets.values() {
            for &slot in &e.words[21..28] {
                if slot >= 2000 {
                    continue;
                }
                let bit = 1u32 << (slot % 32);
                let word = &mut seen[slot as usize / 32];
                if *word & bit != 0 {
                    continue;
                }
                *word |= bit;
                let raw = read::<u32>(save, 32 + 44 * u32::from(slot));
                // category and catalogue number, excluding level, colour and gems
                stamp = (stamp ^ u32::from(slot)).wrapping_mul(16777619);
                stamp = (stamp ^ (raw & 0xffff001f)).wrapping_mul(16777619);
            }
        }
        stamp
    }
    fn encode(&self) -> Vec<u8> {
        let mut out = b"EV01".to_vec();
        out.extend(self.slot.to_le_bytes());
        out.extend(self.name);
        out.extend(self.equipment_stamp().to_le_bytes());
        for (&i, e) in self.sets.iter().filter(|(_, e)| e.nonempty()) {
            out.extend(i.to_le_bytes());
            out.extend(e.instance.to_le_bytes());
            out.extend(e.equipment.to_le_bytes());
            out.extend(e.style.to_le_bytes());
            for v in e.words {
                out.extend(v.to_le_bytes())
            }
        }
        out.extend(checksum(&out).to_le_bytes());
        out
    }
    fn decode(slot: u32, b: &[u8]) -> Option<Self> {
        if b.len() < 48 || b.len() > LIMIT || &b[..4] != b"EV01" || (b.len() - 48) % 150 != 0 {
            return None;
        }
        let end = b.len() - 4;
        if b[4..8] != slot.to_le_bytes()
            || b[8..40] != hunter()
            || checksum(&b[..end]).to_le_bytes() != b[end..]
        {
            return None;
        }
        let mut out = Self::empty(slot);
        for r in b[44..end].chunks_exact(150) {
            let num = |k: usize| u32::from_le_bytes(r[k..k + 4].try_into().unwrap());
            let i = num(0);
            let mut e = Entry::blank();
            e.instance = num(4);
            e.equipment = u16::from_le_bytes([r[8], r[9]]);
            e.style = num(10);
            for (w, pair) in e.words.iter_mut().zip(r[14..].chunks_exact(2)) {
                *w = u16::from_le_bytes([pair[0], pair[1]])
            }
            if !(SETS..END).contains(&i)
                || e.words[20] > 255
                || e.words[21..28].iter().any(|i| *i != 65535 && *i >= 2000)
                || out.sets.insert(i, alloc::boxed::Box::new(e)).is_some()
            {
                return None;
            }
        }
        (out.equipment_stamp().to_le_bytes() == b[40..44]).then_some(out)
    }
}

struct Mount;
impl Drop for Mount {
    fn drop(&mut self) {
        savedata::unmount()
    }
}
fn mount() -> fs::Result<Mount> {
    if savedata::mount() {
        Ok(Mount)
    } else {
        Err("mount".into())
    }
}
fn path(slot: u32, suffix: &str) -> CString {
    CString::new(format!(
        "{}:/equipment-vault-{slot}.{suffix}",
        savedata::mount_point()
    ))
    .unwrap()
}
fn commit() -> fs::Result<()> {
    fs::commit(&CString::new(savedata::mount_point()).unwrap())
}
fn load(slot: u32, new: bool) -> fs::Result<CharacterData> {
    if new {
        return Ok(CharacterData::empty(slot));
    }
    let _m = mount()?;
    for suffix in ["pending", "bin", "bak"] {
        if let Some(b) = fs::read(&path(slot, suffix), LIMIT)? {
            if let Some(data) = CharacterData::decode(slot, &b) {
                return Ok(data);
            }
            if suffix != "pending" || fs::read(&path(slot, "bin"), LIMIT)?.is_none() {
                return Err(format!(
                    "invalid {suffix}, wrong hunter or equipment changed"
                ));
            }
        }
    }
    Ok(CharacterData::empty(slot))
}
fn persist(slot: u32, b: &[u8]) -> fs::Result<()> {
    if CharacterData::decode(slot, b).is_none() {
        return Err("invalid snapshot".into());
    }
    let _m = mount()?;
    let main = path(slot, "bin");
    let tmp = path(slot, "pending");
    let bak = path(slot, "bak");
    if b.len() == 48
        && fs::read(&main, LIMIT)?.is_none()
        && fs::read(&tmp, LIMIT)?.is_none()
        && fs::read(&bak, LIMIT)?.is_none()
    {
        return Ok(());
    }
    fs::write_in_place(&tmp, b)?;
    if fs::read(&tmp, LIMIT)?.as_deref() != Some(b) {
        return Err("pending verify".into());
    }
    commit()?;
    if fs::read(&main, LIMIT)?.is_some() {
        fs::remove(&bak)?;
        fs::rename(&main, &bak)?;
    }
    fs::rename(&tmp, &main)?;
    commit()
}
static PENDING: Shared<Option<(u32, Vec<u8>)>> = Shared::new(None);
static LOAD: core::sync::atomic::AtomicU32 = core::sync::atomic::AtomicU32::new(0);
#[unsafe(no_mangle)]
pub extern "C" fn forge_onUpdate() {
    let req = LOAD.swap(0, Relaxed);
    if req == 0 {
        return;
    }
    let slot = (req - 1) % 3;
    if adam_sdk::slot() != Some(slot as usize) {
        return;
    }
    if owner() == 0 || read::<u32>(base(), 0x1885b58) == 0 {
        LOAD.store(req, Relaxed);
        return;
    }
    match load(slot, req > 3) {
        Ok(data) => CHARACTER.with(|p| *p = data),
        Err(e) => forge::log::prelude::error!("[equipment-vault] read slot={slot} {e}"),
    }
}
pub fn transition(m: u32, mode: u32, from: u32, to: u32) {
    let buffer = if matches!(mode, 2 | 3 | 6 | 8 | 10 | 11) {
        read::<u32>(m, 40)
    } else {
        0
    };
    let slot = if buffer != 0 {
        read::<u8>(buffer, 7) as u32
    } else {
        3
    };
    match (mode, from, to) {
        (1 | 4 | 5, 14, 17) | (0, 6, 9) if mode != 0 || read::<u8>(m, 108) != 0 => {
            PENDING.with(|p| *p = None);
            CHARACTER.with(|s| *s = CharacterData::empty(3));
            let k = read::<u32>(m, 64);
            LOAD.store(
                if k < 3 {
                    k + 1 + if mode == 0 { 3 } else { 0 }
                } else {
                    0
                },
                Relaxed,
            )
        }
        (2 | 6, 18 | 20, 21) | (3, 19, 21) | (8, 36, 37) | (10 | 11, 61, 62) => {
            let data = CHARACTER.with(|s| {
                (slot < 3 && s.slot == slot && s.name == hunter()).then(|| (slot, s.encode()))
            });
            PENDING.with(|p| *p = data);
        }
        (2 | 3 | 6, 21, 22 | 24) | (8, 37, 38 | 40) | (10 | 11, 62, 63 | 65) => {
            if let Some((k, b)) = PENDING.with(Option::take)
                && slot == k
                && matches!(to, 24 | 40 | 65)
                && (read::<u8>(m, 108) != 0 || read::<u8>(m, 112) != 0)
                && let Err(e) = persist(slot, &b)
            {
                forge::log::prelude::error!("[equipment-vault] save slot={slot} {e}")
            }
        }
        _ => {}
    }
}
