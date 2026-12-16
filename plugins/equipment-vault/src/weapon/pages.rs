//! Hunter sets only. Never pass an extended index to GU's inline array arithmetic.
use super::{read, set};
use crate::save::{CHARACTER, END, Entry, SETS, character_loaded};
const BASE: u32 = 254028;
const SCRATCH: u32 = 39;

pub(super) fn pointer(slot: u32) -> Option<u32> {
    if !(SETS..END).contains(&slot) || !character_loaded() {
        return None;
    }
    CHARACTER.with(|p| {
        let e = p
            .sets
            .entry(slot)
            .or_insert_with(|| alloc::boxed::Box::new(Entry::blank()));
        Some(e.words.as_mut_ptr() as u32)
    })
}

pub(super) fn resize(ui: u32) {
    if ui == 0 || !character_loaded() {
        return;
    }
    let save = read::<u32>(forge::mem::text_addr(), 0x1856fe8);
    if save == 0 || read::<u8>(ui, 742) as u32 * read::<u8>(ui, 743) as u32 != 8 {
        return;
    }
    let last = CHARACTER.with(|p| {
        p.sets
            .iter()
            .rev()
            .find(|(_, s)| s.nonempty())
            .map(|(k, _)| *k)
    });
    let full = (0..7).any(|i| read::<u16>(save, BASE + 136 * 39 + 42 + 2 * i) != 0xffff);
    let pages = last.map_or(if full { 6 } else { 5 }, |k| (k + 1) / 8 + 1);
    let current = read::<u16>(ui, 744) as u32;
    let pages = pages.max(current + 1).min(END / 8);
    set(ui, 746, pages as u16);
    set(ui, 748, (pages * 8) as u16);
}

// GU 146424, 1474FC and 146560 use the stock set number when looking up
// decorations. Swap the bytes only for one synchronous call. No lock held over GU.
pub(super) fn native(save: u32, slot: u32, write: bool, call: impl FnOnce(u32) -> u32) -> u32 {
    if slot < SETS {
        return call(slot);
    }
    let Some(ptr) = pointer(slot) else { return 0 };
    if save == 0 || save != crate::owner() {
        return 0;
    }
    unsafe {
        let tmp = (save + BASE + 136 * SCRATCH) as *mut [u16; 68];
        let old = tmp.read();
        let src = ptr as *mut [u16; 68];
        tmp.write(src.read());
        let result = call(SCRATCH);
        if write && result == 1 {
            if (*tmp)[0] == 0 {
                let title = alloc::format!("\u{5957}\u{88c5} {:02}", slot + 1);
                core::ptr::copy_nonoverlapping(title.as_ptr(), tmp as *mut u8, title.len());
            }
            src.write(tmp.read());
        }
        tmp.write(old);
        result
    }
}

pub(super) fn exchange(save: u32, first: u32, second: u32) -> u32 {
    if first == second || save == 0 || first.max(second) >= END || !character_loaded() {
        return 0;
    }
    // Retail links belong to the SDK. Don't silently discard them by moving a
    // set across the boundary without the author's import/export service.
    if first.min(second) < SETS {
        forge::log::prelude::warn!("[equipment-vault] swap across SDK boundary unavailable");
        return 0;
    }
    CHARACTER.with(|p| {
        let a = p.sets.remove(&first);
        let b = p.sets.remove(&second);
        if let Some(v) = a {
            p.sets.insert(second, v);
        }
        if let Some(v) = b {
            p.sets.insert(first, v);
        }
    });
    1
}

pub fn remap(map: impl Fn(u32) -> u32) {
    CHARACTER.with(|p| {
        for e in p.sets.values_mut() {
            for i in &mut e.words[21..28] {
                if *i < 2000 {
                    *i = map(*i as u32) as u16
                }
            }
        }
    })
}

fn identity() -> (u32, u16, u32) {
    use mhgu_sdk::weapon::{EquippedWeapon, registry::WeaponRegistry, style::registry::selected};
    let Some(api) = WeaponRegistry::current() else {
        return (0, 0, 0);
    };
    if let Some(w) = api.equipped_instance() {
        return (w.id, w.equipment.get(), 0);
    }
    let (weapon, style) = match api.equipped() {
        Some(EquippedWeapon::Native(kind)) => {
            (kind.gu_id() as u16 + 1, selected(kind.gu_id()).unwrap_or(0))
        }
        _ => (0, 0),
    };
    (0, weapon, style)
}
pub fn capture(k: u32) {
    let link = identity();
    CHARACTER.with(|p| {
        if let Some(e) = p.sets.get_mut(&k) {
            (e.instance, e.equipment, e.style) = link;
        }
    });
}
pub fn can_apply(k: u32) -> bool {
    if !character_loaded() {
        return false;
    }
    let Some(link) = CHARACTER.with(|p| {
        p.sets
            .get(&k)
            .filter(|e| e.occupied())
            .map(|e| (e.instance, e.equipment, e.style))
    }) else {
        return false;
    };
    let current = identity();
    // WPN9/SRG4 are read-only here. Never substitute the fallback weapon.
    // For GU weapons, equipment stores 1 + the GU kind. Check the saved
    // kind's preference, even when the currently held weapon is different.
    let ok = if link.0 == 0 && current.0 == 0 && (1..=15).contains(&link.1) {
        mhgu_sdk::weapon::style::registry::selected((link.1 - 1) as u8).unwrap_or(0) == link.2
    } else {
        link == current
    };
    if !ok {
        forge::log::prelude::warn!(
            "[equipment-vault] select the matching weapon/style before applying {}",
            k + 1
        )
    }
    ok
}
#[forge::hook(offset = 0x1436c0)]
unsafe fn erase_references(save: u32, kind: u32, slot: u32) -> u32 {
    let r = original!(save, kind, slot);
    if kind == 0 && character_loaded() && save == crate::owner() && slot < 2000 {
        CHARACTER.with(|p| {
            p.sets
                .retain(|_, e| !e.words[21..28].contains(&(slot as u16)))
        });
    }
    r
}

#[forge::hook(offset = 0x146408)]
unsafe fn lookup(save: u32, slot: u32) -> u32 {
    if slot < SETS {
        return original!(save, slot);
    }
    pointer(slot).unwrap_or(0)
}
#[forge::hook(offset = 0x146ba0)]
unsafe fn exists(save: u32, kind: u32, slot: u32) -> u32 {
    if kind != 0 || slot < SETS {
        return original!(save, kind, slot);
    }
    CHARACTER.with(|p| p.sets.get(&slot).is_some_and(|e| e.occupied()) as u32)
}
#[forge::hook(offset = 0x147f94)]
unsafe fn named(save: u32, kind: u32, slot: u32) -> u32 {
    if kind != 0 || slot < SETS {
        return original!(save, kind, slot);
    }
    CHARACTER.with(|p| p.sets.get(&slot).is_some_and(|e| e.words[0] != 0) as u32)
}
#[forge::hook(offset = 0x148044)]
unsafe fn rename(save: u32, kind: u32, slot: u32, name: u32) -> u32 {
    if kind != 0 || slot < SETS {
        return original!(save, kind, slot, name);
    }
    if let Some(ptr) = pointer(slot)
        && name != 0
    {
        for i in 0..41 {
            let c = read::<u8>(name, i);
            set(ptr, i, c);
            if c == 0 {
                break;
            }
        }
        set(ptr, 41, 0u8);
    }
    0
}
#[forge::hook(offset = 0x147e10)]
unsafe fn any(save: u32, kind: u32) -> u32 {
    let r = original!(save, kind);
    if kind != 0 || r != 0 {
        return r;
    }
    CHARACTER.with(|p| p.sets.values().any(|e| e.occupied()) as u32)
}
#[forge::hook(offset = 0x147ed8)]
unsafe fn any_name(save: u32, kind: u32) -> u32 {
    let r = original!(save, kind);
    if kind != 0 || r != 0 {
        return r;
    }
    CHARACTER.with(|p| p.sets.values().any(|e| e.words[0] != 0) as u32)
}
#[forge::hook(offset = 0x146424)]
unsafe fn check(save: u32, slot: u32) -> u32 {
    if slot >= SETS && !can_apply(slot) {
        return 0;
    }
    native(save, slot, false, |k| original!(save, k))
}
#[forge::hook(offset = 0x1474fc)]
unsafe fn gems(save: u32, slot: u32) -> u32 {
    native(save, slot, false, |k| original!(save, k))
}
// Both item and equipment My Set controllers reuse the cursor at +720.
// Restrict the expanded count to the hunter submenu and restore on B.
#[forge::hook(offset = 0x7182f4)]
unsafe fn sets_ui(ui: u32) -> u32 {
    if ui == 0 || !character_loaded() {
        return original!(ui);
    }
    let editing = read::<u32>(ui, 92) == 2;
    if editing {
        resize(ui);
        let pad = read::<u32>(crate::base(), 0x188c670);
        if pad != 0 && read::<u32>(pad, 27644) & 0x6000 == 0x2000 {
            let slot = read::<u16>(ui, 744) as u32 * 8
                + read::<u8>(ui, 740) as u32 * read::<u8>(ui, 743) as u32
                + read::<u8>(ui, 741) as u32;
            let mode = read::<u32>(ui, 140);
            let stage = read::<u32>(ui, 144);
            let outside = slot >= SETS;
            let blocked = match (mode, stage) {
                (0, 0)
                    if outside
                        && CHARACTER.with(|p| p.sets.get(&slot).is_some_and(|e| e.occupied()))
                        && !can_apply(slot) =>
                {
                    Some(c"请先换回登记时的扩展武器和风格")
                }
                (2, 1) if outside != (read::<u32>(ui, 844) >= SETS) => {
                    Some(c"原版页与扩展页之间暂时不能交换")
                }
                _ => None,
            };
            if let Some(text) = blocked {
                gu!(0x54f260, 0, 3);
                hint(text);
                return 1;
            }
        }
    }
    let out = original!(ui);
    if read::<u32>(ui, 92) == 2 {
        resize(ui)
    } else if editing {
        set(ui, 744, 0u16);
        set(ui, 746, 5u16);
        set(ui, 748, 40u16);
    }
    out
}

// Only use the two verified GU message layouts. Refresh the stock hint next frame.
fn hint(text: &'static core::ffi::CStr) {
    let get: extern "C" fn() -> u32 = unsafe { core::mem::transmute(crate::base() + 0x65e580) };
    let h = get();
    if h == 0 {
        return;
    }
    let vt = read::<u32>(h, 0);
    let layout = read::<u32>(h, 36);
    if vt == 0 || layout == 0 {
        return;
    }
    let f = read::<u32>(vt, 100);
    let (group, part) = match f.wrapping_sub(crate::base()) {
        0x642b6c => (1, 13),
        0x6431bc => (9, 1),
        _ => return,
    };
    let table = read::<u32>(layout, 248);
    if table == 0 || group >= read::<u32>(layout, 664) {
        return;
    }
    let node = read::<u32>(table, 4 * group);
    if node == 0 || gu!(0xa38ffc, node) <= part {
        return;
    }
    let children = read::<u32>(node, 216);
    if children == 0 || read::<u32>(children, 4 * part) == 0 {
        return;
    }
    let select: extern "C" fn(u32, u32, u32) = unsafe { core::mem::transmute(read::<u32>(vt, 96)) };
    let write: extern "C" fn(u32, u32, u32) = unsafe { core::mem::transmute(f) };
    select(h, 4, 0);
    write(h, text.as_ptr() as u32, 0);
    set(h, 84, 0xffu8);
}
pub(super) fn install(base: u32) {
    forge::install_hook!(base, erase_references);
    forge::install_hook!(base, sets_ui);
    forge::install_hook!(base, lookup);
    forge::install_hook!(base, exists);
    forge::install_hook!(base, named);
    forge::install_hook!(base, rename);
    forge::install_hook!(base, any);
    forge::install_hook!(base, any_name);
    forge::install_hook!(base, check);
    forge::install_hook!(base, gems);
}
