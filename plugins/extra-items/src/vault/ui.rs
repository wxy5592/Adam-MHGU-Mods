//! Retain the native 10×10 control. Only physical indices 0..2299 reach GU's
//! directly indexed slot, preview and availability arrays.
use super::*;
pub fn preview(p: u32, s: &mut Session) {
    s.preview = s.sort();
    let dst = unsafe { core::slice::from_raw_parts_mut((p + 9226) as *mut Cell, GU) };
    let len = s.preview.len().min(GU);
    dst[..len].copy_from_slice(&s.preview[..len]);
    dst[len..].fill(EMPTY);
    unsafe { core::ptr::write_bytes((p + 18426) as *mut u8, 255, GU * 2) }
}
pub fn extend_flags(p: u32, s: &Session, from: usize) {
    if from >= GU {
        return;
    }
    let (mode, arg) = s.mask;
    let mut partners = alloc::collections::BTreeSet::new();
    if mode == 2 && arg != 0 {
        let count: extern "C" fn(u32) -> u32 = unsafe { core::mem::transmute(base() + 0x194c80) };
        let recipe: extern "C" fn(u32, u32) -> u32 =
            unsafe { core::mem::transmute(base() + 0x1938bc) };
        for n in 0..count(data()) {
            let entry = recipe(data(), n);
            if entry == 0 {
                continue;
            }
            let (a, b) = (get::<u32>(entry, 8), get::<u32>(entry, 12));
            if a == arg {
                partners.insert(b as u16);
            }
            if b == arg {
                partners.insert(a as u16);
            }
        }
    }
    let c = physical(p);
    let pouch: extern "C" fn(u32, u32) -> i32 = unsafe { core::mem::transmute(base() + 0x19c58c) };
    for (i, &[id, n]) in c.iter().enumerate().skip(from) {
        let ok = match mode {
            1 => true,
            2 => {
                let r = row(id);
                r != 0 && get::<u8>(r, 4) != 0 && (arg == 0 || partners.contains(&id))
            }
            3 => i == arg as usize,
            4 => n > 0,
            5 => pouch(get(base(), 0x18584b8), id.into()) > 0,
            6 => i != arg as usize && (id != 0 || c.get(arg as usize).is_some_and(|x| x[0] != 0)),
            _ => false,
        };
        set(p, 23026 + i as u32, ok as u8)
    }
}
fn grid(g: u32) -> bool {
    g != 0 && get::<u16>(g, 22) == 0x0a0a
}
fn resize(g: u32, p: u32, s: &mut Session) -> usize {
    s.sync(p);
    let count = pages(&s.record.cells);
    let visible = count.min(23);
    set(g, 26, visible as u16);
    set(g, 28, (visible * 100) as u16);
    let pos = get::<u16>(g, 24) as usize;
    let current = s.map.get(pos).copied().unwrap_or(0).min(count - 1);
    if count <= 23 && s.map.iter().enumerate().any(|(i, &v)| v != i) {
        s.reset_map();
        s.present(p);
        extend_flags(p, s, 0);
    }
    let physical = s.expose(p, current, pos);
    set(g, 24, physical as u16);
    count
}
pub fn bind(panel: u32, g: u32) {
    let p = owner();
    session(p, |s| {
        s.panel = panel;
        if !grid(g) {
            s.grid = 0;
            return;
        }
        if s.grid != g {
            s.sync(p);
            s.reset_map();
            s.present(p);
            s.grid = g;
        }
        resize(g, p, s);
    });
}
// Let GU interpret its own key mapping and timing. Map the virtual page back
// before the caller computes any inventory addresses.
pub fn before(g: u32) -> Option<usize> {
    let p = owner();
    if !grid(g) {
        return None;
    }
    session(p, |s| {
        if s.grid != g {
            return None;
        }
        let pages = resize(g, p, s);
        if pages <= 23 {
            return None;
        }
        let physical = get::<u16>(g, 24) as usize;
        let logical = s.map[physical];
        set(g, 26, pages as u16);
        set(g, 24, logical as u16);
        Some(physical)
    })
    .flatten()
}
pub fn after(g: u32, old: usize) {
    let p = owner();
    session(p, |s| {
        let page = get::<u16>(g, 24) as usize;
        let slot = s.expose(p, page, old);
        set(g, 26, 23u16);
        set(g, 24, slot as u16);
    });
}
// GU's read-only page label has a separate cursor pointer (+92 → +124).
// A stable mirror keeps its page number logical, including past page 23.
static LABEL: Shared<[u32; 10]> = Shared::new([0; 10]);
pub fn refresh(panel: u32, sorting: bool) {
    let g = get(panel, 88);
    if !grid(g) {
        return;
    }
    let p = owner();
    session(p, |s| {
        s.grid = g;
        s.panel = panel;
        let count = resize(g, p, s);
        if sorting && s.preview.is_empty() {
            preview(p, s)
        }
        if !sorting {
            s.preview.clear()
        }
        let view = get::<u32>(panel, 92);
        if view != 0 {
            if count > 23 {
                let logical = s.map[get::<u16>(g, 24) as usize];
                LABEL.with(|copy| {
                    *copy = get(g, 0);
                    copy[6] = logical as u32 | ((count as u32) << 16);
                    set(view, 124, copy.as_ptr() as u32);
                })
            } else {
                set(view, 124, g)
            }
        }
    });
}
fn color(panel: u32, group: u32, part: u32, red: bool) {
    let pick: extern "C" fn(u32, u32) -> u32 = unsafe { core::mem::transmute(base() + 0x560e90) };
    let tint: extern "C" fn(u32, u32, u32, u32) =
        unsafe { core::mem::transmute(base() + 0x56e6fc) };
    tint(
        panel,
        group,
        part,
        pick(get(base(), 0x1899458), if red { 3 } else { 0 }),
    )
}
fn counts_at(index: usize) -> Option<(u32, u64)> {
    if index >= GU {
        return None;
    }
    let p = owner();
    session(p, |s| {
        let [id, n] = physical(p)[index];
        if id == 0 || n == 0 {
            return None;
        }
        s.sync(p);
        Some((n as u32, total(&s.record.cells, id)))
    })
    .flatten()
}
fn number(panel: u32, group: u32, part: u32, value: u32) {
    let draw: extern "C" fn(u32, u32, u32, u32, u32, u32) =
        unsafe { core::mem::transmute(base() + 0x56fde0) };
    draw(panel, group, part, value, 0, 0);
}
fn draw_total(panel: u32, group: u32, part: u32, all: u64) {
    // Both panels reuse the same text parts when the cursor changes.
    let limit = u64::from(CAP);
    number(panel, group, part, all.min(limit) as u32);
    color(panel, group, part, all > limit);
}

// i_box.gui uses a right-aligned number and a separate left-anchored Tex_x.
// font_festa digits advance 12 at size 24. Both number fields use width 22.
fn align_times(panel: u32, group: u32, count: u32, mark: u32, width: f32, n: u32) {
    let layout = get::<u32>(panel, 36);
    if layout == 0 {
        return;
    }
    let position: extern "C" fn(u32, u32, u32) -> u32 =
        unsafe { core::mem::transmute(base() + 0x545ce8) };
    let anchor = position(layout, group, count);
    let sprite = position(layout, group, mark);
    // GU returns node + 128 even when the node is missing.
    if anchor <= 128 || sprite <= 128 {
        return;
    }
    let digits = match n {
        0..=9 => 1.0,
        10..=99 => 2.0,
        100..=999 => 3.0,
        _ => 4.0,
    };
    let x = get::<f32>(anchor, 0) - 11.0 * digits - 2.0 - width;
    if x != get::<f32>(sprite, 0) {
        let xy = [x, get::<f32>(sprite, 4)];
        let place: extern "C" fn(u32, u32, u32, *const f32) -> u32 =
            unsafe { core::mem::transmute(base() + 0x545d60) };
        place(layout, group, mark, xy.as_ptr());
    }
}
pub fn detail(panel: u32, index: u32) {
    let Some((n, all)) = counts_at(index as usize) else {
        return;
    };
    number(panel, 11, 11, n);
    align_times(panel, 11, 11, 15, 24.0, n);
    draw_total(panel, 11, 12, all);
    color(panel, 11, 11, n == u32::from(CAP))
}

pub fn grid_counts(panel: u32) {
    let g = get(panel, 88);
    if !grid(g) {
        return;
    }
    let i = get::<u16>(g, 24) as usize * 100
        + get::<u8>(g, 21) as usize * 10
        + get::<u8>(g, 20) as usize;
    if let Some((n, all)) = counts_at(i) {
        align_times(panel, 6, 2, 4, 16.0, n);
        // GU 5B8014 uses the shop's capped 19974C result for group 6.
        // Correct only this panel, even when a small remainder is selected.
        draw_total(panel, 6, 3, all);
        if n >= 99 {
            color(panel, 6, 2, n == u32::from(CAP))
        }
    }
}
