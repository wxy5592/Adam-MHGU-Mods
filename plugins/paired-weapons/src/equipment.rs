//! Read only the GU box projection while the owning controller is active.
use super::*;
use combat::{get as read, put as set};
macro_rules! gu {
    ($offset:expr,$($a:expr),+) => {{
        let f:unsafe extern "C" fn($(gu!(@arg $a)),+)->u32=core::mem::transmute(forge::mem::text_addr()+$offset);
        f($($a),+)
    }};
    (@arg $a:expr)=>{u32}
}
// The unified box maps a display cell to a resident GU slot. A projected
// SDK weapon or missing-item icon is not a persistent GU equipment record.
fn native_slot(save: u32, record: u32) -> Option<u32> {
    let offset = record.checked_sub(save.checked_add(28)?)?;
    (offset < 2000 * 44 && offset % 44 == 0).then_some(offset / 44)
}

unsafe extern "C" fn lookup(slot: u32, out: *mut Item) -> bool {
    unsafe {
        let Some(out) = out.as_mut() else {
            return false;
        };
        let save = read::<u32>(forge::mem::text_addr(), 0x1856fe8);
        if save == 0 || slot >= 2000 {
            return false;
        }
        let record = gu!(0x14394c, save, 0, slot / 100, slot % 100);
        if record == 0 {
            return false;
        }
        let Some(physical) = native_slot(save, record) else {
            // Extended weapons use the normal SDK selection, never a pair.
            *out = Item {
                slot,
                ..Item::default()
            };
            return true;
        };
        read_native(physical, out)
    }
}

// Restore/snapshot already hold physical slot numbers. Do not map them again
// when the SDK happens to have an equipment menu open.
pub(super) unsafe fn read_native(slot: u32, out: &mut Item) -> bool {
    unsafe {
        let save = read::<u32>(forge::mem::text_addr(), 0x1856fe8);
        if save == 0 || slot >= 2000 {
            return false;
        }
        let record = save + 28 + slot * 44;
        let category = read::<u32>(record, 4) & 31;
        if !(7..=21).contains(&category) {
            return false;
        }
        let kind = gu!(0xdaea4, category);
        if kind != DB {
            *out = Item {
                slot,
                kind,
                ..Item::default()
            };
            return true;
        }
        *out = Item {
            slot,
            instance: 0,
            upgrade: (read::<u16>(record, 4) >> 5) & 31,
            kind,
            catalogue: read::<u16>(record, 6).into(),
            attack: gu!(0xdb7e0, record) as i32,
            affinity: gu!(0xdb88c, record) as i32,
            rank: gu!(0xdb900, record),
            curve: [0; 7],
            elements: [gu!(0xdb984, record, 0), gu!(0xdb984, record, 1)],
            values: [gu!(0xdba5c, record, 0), gu!(0xdba5c, record, 1)],
        };
        true
    }
}

// The stock selection calls 144768 only in phase 3. Keep the first
// instance pending while GU's own grid moves independently in phase 0.
unsafe fn cursor(owner: u32) -> Option<u32> {
    unsafe {
        let cols = u32::from(read::<u8>(owner, 394));
        let rows = u32::from(read::<u8>(owner, 395));
        let page = u32::from(read::<u16>(owner, 396));
        let col = u32::from(read::<u8>(owner, 392));
        let row = u32::from(read::<u8>(owner, 393));
        (col < cols && row < rows).then_some(page * cols * rows + ((col + row * cols) & 255))
    }
}
unsafe fn restore(owner: u32, slot: u32, phase: u32) {
    unsafe {
        let cols = u32::from(read::<u8>(owner, 394));
        let rows = u32::from(read::<u8>(owner, 395));
        if cols == 0 || rows == 0 {
            return;
        }
        set(owner, 392, (slot % cols) as u8);
        set(owner, 393, (slot / cols % rows) as u8);
        set(owner, 396, (slot / (cols * rows)) as u16);
        set(owner, 824, slot);
        set(owner, 136, phase);
        set(owner, 864, 1u8);
        for offset in [372, 408, 444] {
            gu!(0x54ecc0, owner + offset, u32::from(phase == 3));
        }
        if phase == 0 {
            gu!(0x72aa48, owner, slot);
            gu!(0x72ab38, owner, 0, 0);
        }
    }
}
fn message(choice: u32) -> &'static core::ffi::CStr {
    match choice {
        1=>c"双手更换　<COL FFD66AFF>【左手】</COL>　右手\r\n先选的手为主手，继承该武器的\r\n孔位、装饰品、技能和防御。\r\n<ICON PAD_A> 确认　<ICON PAD_B> 取消",
        2=>c"双手更换　左手　<COL FFD66AFF>【右手】</COL>\r\n先选的手为主手，继承该武器的\r\n孔位、装饰品、技能和防御。\r\n<ICON PAD_A> 确认　<ICON PAD_B> 取消",
        _=>c"<COL FFD66AFF>【双手更换】</COL>　左手　右手\r\n先选的手为主手，继承该武器的\r\n孔位、装饰品、技能和防御。\r\n<ICON PAD_A> 确认　<ICON PAD_B> 取消",
    }
}
// Slot 8 is the same resident information window as GU's weapon guide.
// Hold its built-in single-button dismissal while the box reads A/B.
unsafe fn panel() -> u32 {
    let get: unsafe extern "C" fn() -> u32 =
        unsafe { core::mem::transmute(forge::mem::text_addr() + 0x65efd0) };
    unsafe { get() }
}
unsafe fn hint(choice: u32) {
    unsafe {
        let get: unsafe extern "C" fn() -> u32 =
            core::mem::transmute(forge::mem::text_addr() + 0x65e580);
        let hint = get();
        if hint == 0 {
            return;
        }
        let vt = read::<u32>(hint, 0);
        let layout = read::<u32>(hint, 36);
        if vt == 0 || layout == 0 {
            return;
        }
        let label = read::<u32>(vt, 100);
        let (group, part) = match label.wrapping_sub(forge::mem::text_addr()) {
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
        let text = if choice == 1 {
            c"请选择右手武器　<ICON PAD_B> 取消换装"
        } else {
            c"请选择左手武器　<ICON PAD_B> 取消换装"
        };
        let select: unsafe extern "C" fn(u32, u32, u32) = core::mem::transmute(read::<u32>(vt, 96));
        let write: unsafe extern "C" fn(u32, u32, u32) = core::mem::transmute(label);
        select(hint, 4, 0);
        write(hint, text.as_ptr() as u32, 0);
        // Invalidate the native message cache so the next stock help line wins.
        set(hint, 84, 0xffu8);
    }
}
pub unsafe fn intercept(owner: u32) -> bool {
    unsafe {
        if owner == 0 || !enabled(flavor::PAIR) {
            return false;
        }
        let pending = BOX.with(|s| *s).filter(|d| d.owner == owner);
        let grid = pending.is_some_and(|d| d.grid);
        if read::<u32>(owner, 88) != 2
            || read::<u32>(owner, 132) != 0
            || read::<u32>(owner, 136) != if grid { 0 } else { 3 }
        {
            if pending.is_some() {
                if !grid {
                    let window = panel();
                    if window != 0 && read::<u32>(window, 80) == 0 && read::<u32>(window, 92) <= 3 {
                        gu!(0x64c600, window);
                    }
                }
                BOX.with(|s| *s = None)
            }
            return false;
        }
        let base = forge::mem::text_addr();
        let pad = read::<u32>(base, 0x188c670);
        let save = read::<u32>(base, 0x1856fe8);
        if pad == 0 || save == 0 {
            return false;
        }
        let Some(slot) = cursor(owner) else {
            return false;
        };
        let key = read::<u32>(pad, 27644);
        if grid && key & 0x6000 == 0 {
            // No native sort, sale or normal equip while picking hand two.
            let buttons = key | read::<u32>(pad, 27700);
            gu!(0x5530b8, owner + 372, buttons);
            if let Some(next) = cursor(owner)
                && next != slot
            {
                set(owner, 824, next);
                gu!(0x72aa48, owner, next);
                gu!(0x72ab38, owner, 0, 0);
            }
            return true;
        }
        let first = pending.map_or(slot, |d| d.display_slot);
        let mut item = Item::default();
        let capacity = gu!(0x1418e0, save, 0).min(2000);
        if grid && slot >= capacity && key & 0x4000 == 0 {
            gu!(0x54f260, 0, 3);
            return true;
        }
        let valid = first < capacity && lookup(first, &mut item);
        if pending.is_some_and(|d| !valid || d.first != item) {
            if !grid && panel() != 0 {
                gu!(0x64c600, panel());
            }
            BOX.with(|s| *s = None);
            restore(owner, first, 0);
            return true;
        }
        if !valid {
            return false;
        }
        if item.kind != DB {
            if active_pair().is_some(){
                menu::new_pair(&[0;7]);
                persistence::remember([0;7]);
            }
            reset();
            return false;
        }
        let window = if grid { 0 } else { panel() };
        if !grid {
            if window == 0 {
                return false;
            }
            if pending.is_none() {
                if read::<u8>(window, 24) != 0 {
                    return true;
                }
                if gu!(0x65f190, 0, message(0).as_ptr() as u32, 0, 0, 0) == 0 {
                    return false;
                }
            }
            set(window, 92, 3u32);
        }
        let result = menu(owner, &item, key, slot, lookup);
        match result {
            HOLD => {
                if let Some(d) = BOX.with(|s| *s)
                    && pending.is_some_and(|old| old.choice != d.choice)
                {
                    gu!(0x56e808, window, 7, 1, message(d.choice).as_ptr() as u32);
                    gu!(0x54f260, 0, 0);
                }
                true
            }
            REJECT => {
                gu!(0x54f260, 0, 3);
                true
            }
            _ => {
                if !grid {
                    gu!(0x64c600, window);
                }
                if result == PASS {
                    if grid {
                        restore(owner, first, 3)
                    }
                    return false;
                }
                restore(owner, first, 0);
                if result == GRID {
                    if let Some(d) = BOX.with(|s| *s) {
                        hint(d.choice);
                    }
                    gu!(0x54f260, 0, 1);
                } else {
                    gu!(0x54f260, 0, 2);
                }
                true
            }
        }
    }
}
// After native drawing and inside SDK's draw scope. Only repaint this
// box's sprites. Do not touch save flags or the SDK's projected records.
pub unsafe fn shade(panel: u32) {
    let Some(d) = BOX.with(|s| *s).filter(|d| d.grid) else {
        return;
    };
    unsafe {
        if panel == 0 || read::<u32>(panel, 88) != d.owner + 372 {
            return;
        }
        let save = read::<u32>(forge::mem::text_addr(), 0x1856fe8);
        if save == 0 {
            return;
        }
        let page = u32::from(read::<u16>(d.owner, 396));
        if page >= 20 {
            return;
        }
        for cell in 0..100u32 {
            let slot = page * 100 + cell;
            let record = gu!(0x14394c, save, 0, page, cell);
            if record == 0 {
                continue;
            }
            let cat = read::<u32>(record, 4) & 31;
            if cat == 0 {
                continue;
            }
            let eligible = native_slot(save, record).is_some_and(|i| i != d.first.slot)
                && (7..=21).contains(&cat)
                && gu!(0xdaea4, cat) == DB;
            if !eligible {
                gu!(0x56e6fc, panel, 12, cell + 2, 0xff303030);
                gu!(0x56e6fc, panel, 13, cell + 2, 0xff303030);
            } else if read::<u8>(save, 0x399fc + slot) == 0 {
                gu!(0x56ea38, panel, 12, cell + 2, record, 0, 1);
            }
        }
    }
}
// Keep each loaded GU resource once.
use alloc::{collections::BTreeMap, ffi::CString};
use core::ffi::CStr;
static CACHE: Shared<BTreeMap<(u32, CString), u32>> = Shared::new(BTreeMap::new());
#[derive(Clone, Copy)]
struct Binding {
    catalogue: u32,
    slot: u32,
    expected: u32,
    replacement: u32,
}
static MODELS: Shared<Option<Binding>> = Shared::new(None);
unsafe fn resource(kind: u32, path: &CStr) -> Option<u32> {
    unsafe {
        let base = forge::mem::text_addr();
        let manager = read::<u32>(base, 0x2126a64);
        if manager == 0 {
            return None;
        }
        let key = (kind, CString::from(path));
        if let Some(id) = CACHE.with(|m| m.get(&key).copied()) {
            return Some(id);
        }
        let method: unsafe extern "C" fn(u32, u32, *const core::ffi::c_char, u32) -> u32 =
            core::mem::transmute(read::<u32>(read(manager, 0), 48));
        let id = method(manager, base + kind, key.1.as_ptr(), 1);
        if id == 0 {
            return None;
        }
        CACHE.with(|m| m.insert(key, id));
        Some(id)
    }
}
pub fn prepare() {
    MODELS.with(|v| *v = None);
    let Some(p) = active_pair() else {
        return;
    };
    if p.main.kind == DB {
        // GU 286AC0 indexes sou_l first. Bind after both 2837FC and
        // 2875C0 have finished, leaving GU's part ID and tracks intact.
        let index = u32::from(p.main_hand == LEFT);
        let Some(id) = (unsafe { combat::model_id(p.main) }) else {
            return;
        };
        let alt = combat::native_model(DB, index, id);
        if alt == id || !(1..=199).contains(&alt) {
            return;
        }
        let side = if index == 0 { "l" } else { "r" };
        let arc = CString::new(alloc::format!(r"arc\weapon\w11\{alt:03}")).unwrap();
        let path =
            CString::new(alloc::format!(r"weapon\w11\sou{alt:03}\sou_{side}{alt:03}")).unwrap();
        unsafe {
            if resource(0x2124df0, &arc).is_some()
                && let Some(mesh) = resource(0x21251c8, &path)
            {
                MODELS.with(|v| {
                    *v = Some(Binding {
                        catalogue: p.main.catalogue,
                        slot: index,
                        expected: id,
                        replacement: mesh,
                    })
                });
            }
        }
    }
}
pub fn forget() {
    MODELS.with(|m| *m = None);
}
pub unsafe fn mesh(part: u32, index: u32, original: u32) -> Option<u32> {
    let Binding {
        catalogue: main,
        slot,
        expected,
        replacement,
    } = MODELS.with(|v| *v)?;
    let p = active_pair()?;
    if slot != index || main != p.main.catalogue || original == 0 {
        return None;
    }
    if unsafe { current_pair() }.is_none()
        || unsafe { read::<u32>(part, 4988) } != expected
        || unsafe { combat::model_id(p.main) } != Some(expected)
    {
        return None;
    }
    let flags = unsafe { core::sync::atomic::AtomicU32::from_ptr((replacement + 80) as *mut u32) }
        .load(core::sync::atomic::Ordering::Acquire);
    if flags & 0x51 != 1 {
        return None;
    }
    Some(replacement)
}

unsafe fn current_pair() -> Option<Pair> {
    let p = active_pair()?;
    unsafe {
        if p.main.kind != DB {
            return None;
        }
        let actor = mhgu_sdk::weapon::style::hunter::local()?;
        let eq = read::<u32>(actor, 5060);
        if eq == 0 || read::<u8>(eq, 1236) != 11 || gu!(0xe100c, eq + 4, 0) != p.main.slot {
            return None;
        }
        combat::native_row(p.main)?;
        combat::native_row(p.other)?;
    }
    Some(p)
}
pub(super) unsafe fn detail_pair(record: u32, other: u32, flags: u32) -> Option<Pair> {
    if record == 0 || other != 0 || !matches!(flags, 0x8000 | 0x18000) {
        return None;
    }
    unsafe {
        let p = current_pair()?;
        let actor = mhgu_sdk::weapon::style::hunter::local()?;
        let eq = read::<u32>(actor, 5060);
        if eq == 0 || record != eq + 24 {
            return None;
        }
        Some(p)
    }
}
pub(super) mod detail;
pub(super) mod compound;
