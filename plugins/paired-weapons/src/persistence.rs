//! Optional game-thread service. Never persist pointers, derived stats or resources.
use super::*;
type Record = [u32; 7];
#[repr(C)]
struct PairSave {
    snapshot: extern "C" fn(&mut Record) -> bool,
    restore: extern "C" fn(&Record) -> bool,
}
pub fn publish() {
    for slot in 0..3 {
        let record = adam_sdk::config::load(CONFIG, slot);
        if record.is_err() {
            forge::log::prelude::warn!("dual-wield: cannot read character {slot}");
        }
        STORED.with(|records| records[slot] = record.ok());
    }
    static SERVICE: PairSave = PairSave { snapshot, restore };
    unsafe {
        mhgu_sdk::service::publish(c"paired::SaveV1", u32::from_le_bytes(*b"DB01"), &SERVICE);
    }
}
fn equipped(slot: u32) -> bool {
    let manager = unsafe { combat::get::<u32>(forge::mem::text_addr(), 0x1885b58) };
    manager != 0 && slot < 2000 && u32::from(unsafe { combat::get::<u16>(manager, 132) }) == slot
}
fn resolve(fields: &Record) -> Option<Pair> {
    let [hand, a, b, id1, id2, lv1, lv2] = *fields;
    if !matches!(hand, LEFT | RIGHT) || a == b || b >= 2000 || !equipped(a) {
        return None;
    }
    let read = |slot, id, lv| {
        let mut w = Item::default();
        (unsafe { equipment::read_native(slot, &mut w) }
            && w.kind == DB
            && w.instance == 0
            && w.catalogue == id
            && u32::from(w.upgrade) == lv)
            .then_some(w)
    };
    Some(Pair {
        character: menu::slot(),
        main_hand: hand,
        main: read(a, id1, lv1)?,
        other: read(b, id2, lv2)?,
    })
}
pub(super) fn fields(p: Pair) -> Record {
    [
        p.main_hand,
        p.main.slot,
        p.other.slot,
        p.main.catalogue,
        p.other.catalogue,
        u32::from(p.main.upgrade),
        u32::from(p.other.upgrade),
    ]
}
extern "C" fn snapshot(out: &mut Record) -> bool {
    let Some(p) = active_pair() else {
        return false;
    };
    *out = fields(p);
    resolve(out).is_some()
}
extern "C" fn restore(data: &Record) -> bool {
    reset();
    if !menu::may_restore_pair(data) {
        return false;
    }
    let Some(pair) = resolve(data) else {
        return false;
    };
    OWNER.with(|s| *s = identity());
    PAIR.with(|s| *s = Some(pair));
    equipment::prepare();
    true
}

// ACF1 sidecar for installs without extra-items. DB01 and FWP1 remain
// readable. Never activate an uncertain match or store game pointers.
const CONFIG: &str = "dual-wield";
const FORMAT: u32 = u32::from_le_bytes(*b"DWP1");
type Words = adam_sdk::config::Words;
static STORED: Shared<[Option<Words>; 3]> = Shared::new([None; 3]);
static OWNER: Shared<Option<(usize, [u8; 32])>> = Shared::new(None);

fn identity() -> Option<(usize, [u8; 32])> {
    let slot = menu::slot()?;
    let manager = unsafe { combat::get::<u32>(forge::mem::text_addr(), 0x1885b58) };
    if manager == 0 {
        return None;
    }
    // Same hunter name as GU 3E0EA4 and the IV01 NAME section.
    let mut name = unsafe { combat::get::<[u8; 32]>(manager, 124 + 1300) };
    if name[0] == 0 {
        return None;
    }
    if let Some(end) = name.iter().position(|&x| x == 0) {
        name[end..].fill(0);
    }
    Some((slot, name))
}
pub fn remember(fields: Record) {
    let Some((slot, name)) = identity() else {
        return;
    };
    let Some(old) = STORED.with(|all| all[slot]) else {
        return;
    };
    if old[0] != 0 && old[0] != FORMAT {
        return;
    }
    let mut words = [0; 32];
    words[0] = FORMAT;
    words[1..8].copy_from_slice(&fields);
    for (word, bytes) in words[8..16].iter_mut().zip(name.chunks_exact(4)) {
        *word = u32::from_le_bytes(bytes.try_into().unwrap());
    }
    OWNER.with(|key| *key = Some((slot, name)));
    if old == words {
        return;
    }
    if adam_sdk::config::store(CONFIG, slot, &words).is_ok() {
        STORED.with(|all| all[slot] = Some(words));
    } else {
        forge::log::prelude::warn!("dual-wield: character {slot} change is session-local");
    }
}

// Called on the GU frame thread. Never touch resources during startup or
// before equipment has a stable projection. No I/O on the per-frame path.
#[unsafe(no_mangle)]
pub extern "C" fn forge_onUpdate() {
    equipment::compound::connect();
    if !components::active(flavor::component::DUAL) {
        return;
    }
    let Some((slot, name)) = identity() else {
        if OWNER.with(|s| s.take().is_some()) {
            reset();
        }
        return;
    };
    let last = OWNER.with(|s| *s);
    if last == Some((slot, name)) {
        return;
    }
    if last.is_some() || PAIR.with(|s| s.is_some_and(|p| p.character != Some(slot))) {
        reset();
    }
    if PAIR.with(|s| s.is_some()) {
        OWNER.with(|s| *s = Some((slot, name)));
        return;
    }
    OWNER.with(|s| *s = Some((slot, name)));
    let Some(words) = STORED.with(|all| all[slot]) else {
        return;
    };
    if words[0] != FORMAT || !words[8..16].iter().flat_map(|v| v.to_le_bytes()).eq(name) {
        return;
    }
    let record: Record = words[1..8].try_into().unwrap();
    if !matches!(record[0], LEFT | RIGHT) || !menu::may_restore_pair(&record) {
        return;
    }
    if !equipped(record[1])
        || unsafe { combat::get::<u32>(forge::mem::text_addr(), 0x1856fe8) } == 0
    {
        OWNER.with(|s| *s = None);
        return;
    }
    if let Some(pair) = resolve(&record) {
        OWNER.with(|s| *s = Some((slot, name)));
        PAIR.with(|s| *s = Some(pair));
        equipment::prepare();
    }
}
