use super::*;
use alloc::{ffi::CString, format, string::String};
use forge::fs::savedata;
use fs::Result;

pub const NAME: u32 = u32::from_le_bytes(*b"NAME");
// GU 3E0EA4 serializes the 32-byte hunter name from the main equipment.
// Use it as an extra guard against a replacement save in the same slot.
fn identity() -> Vec<u8> {
    let h = get::<u32>(base(), 0x1885b58);
    if h == 0 {
        return Vec::new();
    }
    let bytes = get::<[u8; 32]>(h, 124 + 1300);
    bytes[..bytes.iter().position(|&x| x == 0).unwrap_or(32)].to_vec()
}
pub fn same_hunter(r: &Record) -> bool {
    check_identity(r).is_ok()
}
fn check_identity(r: &Record) -> Result<()> {
    if let Some(name) = r.sections.get(&NAME)
        && *name != identity()
    {
        return Err("hunter name mismatch".into());
    }
    Ok(())
}
struct Mount;
impl Drop for Mount {
    fn drop(&mut self) {
        savedata::unmount();
    }
}
fn mount() -> Result<Mount> {
    if savedata::mount() {
        Ok(Mount)
    } else {
        Err("mount".into())
    }
}
fn path(slot: u32, suffix: &str) -> CString {
    CString::new(format!(
        "{}:/item-vault-{slot}.{suffix}",
        savedata::mount_point()
    ))
    .unwrap()
}
fn commit() -> Result<()> {
    fs::commit(&CString::new(savedata::mount_point()).unwrap())
}
fn read(slot: u32, suffix: &str) -> Result<Option<Record>> {
    let Some(b) = fs::read(&path(slot, suffix), LIMIT)? else {
        return Ok(None);
    };
    Record::decode(&b, slot)
        .map(Some)
        .ok_or_else(|| format!("invalid {suffix} slot={slot}"))
}
fn stage_inner(r: &Record) -> Result<()> {
    let bytes = r.encode();
    if Record::decode(&bytes, r.slot).is_none() {
        return Err("invalid snapshot".into());
    }
    let p = path(r.slot, "pending");
    fs::write_in_place(&p, &bytes)?;
    if fs::read(&p, LIMIT)?.as_deref() != Some(bytes.as_slice()) {
        return Err("verify pending".into());
    }
    commit()
}
fn promote_inner(slot: u32) -> Result<()> {
    let main = path(slot, "bin");
    let backup = path(slot, "bak");
    let temp = path(slot, "pending");
    if read(slot, "pending")?.is_none() {
        return Err("missing pending".into());
    }
    if read(slot, "bin")?.is_some() {
        fs::remove(&backup)?;
        fs::rename(&main, &backup)?;
    }
    fs::rename(&temp, &main)?;
    commit()
}
pub fn stage(r: &Record) -> Result<()> {
    let _m = mount()?;
    stage_inner(r)
}
pub fn finish(slot: u32, ok: bool) -> Result<()> {
    let _m = mount()?;
    if ok {
        promote_inner(slot)
    } else {
        fs::remove(&path(slot, "pending"))?;
        commit()
    }
}
pub fn load(slot: u32, live: &[Cell], new: bool) -> Result<Record> {
    let _m = mount()?;
    let mut found = read(slot, "bin")?;
    if !new && let Some(r) = found.as_ref() {
        check_identity(r)?
    }
    // Recover after a crash between the GU write and the rename. If both
    // projections are identical, keep the last acknowledged generation.
    if let Some(p) = read(slot, "pending")? {
        if !new && p.baseline == live && found.as_ref().is_none_or(|r| r.baseline != live) {
            check_identity(&p)?;
            promote_inner(slot)?;
            found = Some(p)
        } else if !new && found.as_ref().is_none_or(|r| r.baseline != live) {
            return Err("ambiguous interrupted save".into());
        }
    }
    if !new && found.is_none() {
        found = read(slot, "bak")?
    }
    if !new && let Some(mut r) = found {
        check_identity(&r)?;
        if !r.reconcile(live) {
            return Err("inventory delta".into());
        }
        return Ok(r);
    }
    // Only the optional 999-ItemBox source may fail open. All checks for
    // this slot's current, pending and backup IV01 records run above.
    let legacy = if new {
        None
    } else {
        read_legacy(slot).unwrap_or_else(|e| {
            forge::log::prelude::warn!("[vault] slot={slot} skipping IBX2: {e}");
            None
        })
    };
    let mut r = model::import(slot, live, legacy.as_deref())
        .ok_or_else(|| String::from("invalid current inventory"))?;
    if legacy.is_some() && !r.sections.contains_key(&LEGACY) {
        forge::log::prelude::info!(
            "[vault] slot={slot} no unique valid IBX2 match, using GU inventory"
        );
    }
    let name = identity();
    if !name.is_empty() {
        r.sections.insert(NAME, name);
    }
    stage_inner(&r)?;
    promote_inner(slot)?;
    Ok(r)
}

fn read_legacy(slot: u32) -> Result<Option<Vec<u8>>> {
    let name = CString::new(format!("{}:/itembox_999.bin", savedata::mount_point())).unwrap();
    let mut legacy = fs::read(&name, LEGACY_SIZE)?;
    if let Some(b) = legacy.as_mut() {
        if b.len() != LEGACY_SIZE {
            return Err("IBX2 length".into());
        }
        // After a positive match, no other slot may claim this IBX2 record.
        for other in 0..3 {
            if other == slot {
                continue;
            }
            if let Some(record) = read(other, "bin")?
                && let Some(key) = record.sections.get(&LEGACY)
            {
                for row in b[16..].chunks_exact_mut(4 + GU * 4) {
                    if &row[..4] == key.as_slice() {
                        row[..4].fill(0)
                    }
                }
            }
        }
    }
    Ok(legacy)
}
#[repr(C)]
struct PairApi {
    snapshot: extern "C" fn(&mut [u32; 7]) -> bool,
    restore: extern "C" fn(&[u32; 7]) -> bool,
}
fn pair() -> Option<&'static PairApi> {
    unsafe { mhgu_sdk::service::find_on_game_thread(c"paired::SaveV1", PAIR) }
}
pub fn restore(r: Option<&Record>) {
    let Some(api) = pair() else { return };
    let mut data = [0; 7];
    if let Some(bytes) = r
        .and_then(|r| r.sections.get(&PAIR))
        .filter(|b| b.len() == 28)
    {
        for (x, b) in data.iter_mut().zip(bytes.chunks_exact(4)) {
            *x = u32::from_le_bytes(b.try_into().unwrap());
        }
    }
    (api.restore)(&data);
}
pub fn capture(r: &mut Record) {
    let Some(api) = pair() else { return };
    let mut data = [0; 7];
    if (api.snapshot)(&mut data) {
        r.sections
            .insert(PAIR, data.into_iter().flat_map(u32::to_le_bytes).collect());
    } else {
        r.sections.remove(&PAIR);
    }
}
