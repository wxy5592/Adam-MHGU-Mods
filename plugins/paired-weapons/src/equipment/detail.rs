//! Local pause-menu weapon detail. The parent owns the second cUIOEquipDetail
//! through GU's child list, so closing the menu releases its layout as well.
use super::*;

const BELOW: u32 = 222; // group 1 in mode 9 starts at (468,56), height ~212 GU units

// Only detail_pair's validated local weapon pages may borrow the live
// hunter's skill grants. E1EEC and the 5859F4 widget both query the copy.
static DETAIL_CALC: Shared<u32> = Shared::new(0);

pub(crate) extern "C" fn is_detail(calc: u32) -> bool {
    calc != 0 && DETAIL_CALC.with(|active| *active == calc)
}

fn with_detail<T>(equipment: u32, draw: impl FnOnce() -> T) -> T {
    let old = DETAIL_CALC.with(|active| core::mem::replace(active, equipment + 4));
    let result = draw();
    DETAIL_CALC.with(|active| *active = old);
    result
}

unsafe fn find_child(parent: u32) -> u32 {
    unsafe {
        let mut child = read::<u32>(parent, 12);
        for _ in 0..32 {
            if child == 0 {
                break;
            }
            if read::<u32>(child, 0) == read::<u32>(parent, 0)
                && read::<u32>(child, 8) == parent
                && read::<u32>(child, 84) == 9
                && read::<u32>(child, 76) == 0
            {
                return child;
            }
            child = read(child, 16);
        }
        0
    }
}

unsafe fn create(parent: u32) -> u32 {
    unsafe {
        // Same constructor parameters as 66E6DC. Bit 2 requests a separate
        // layout (65C2E4), without which both sets of widgets would alias.
        let mut init = [0u64; 13];
        let args = init.as_mut_ptr() as u32;
        gu!(0x570688, args);
        set(args, 8, read::<u32>(parent, 36));
        set(args, 48, 0x4000u32);
        let child = gu!(
            0x56dd44,
            parent,
            forge::mem::text_addr() + 0x189a610,
            args,
            0x22
        );
        gu!(0x570710, args);
        if child != 0 {
            set(child, 84, 9u32);
            set(child, 176, read::<u32>(parent, 176));
            set(child, 180, read::<u32>(parent, 180).wrapping_add(BELOW));
        }
        child
    }
}

// menu_equipDetail group 2. 545CE8 exposes PosX/PosY and 545D60 sets
// absolute positions. Keep the label and value anchors on the same columns.
// The current layout itself owns the state (two comparison panels may coexist).
const ATTRIBUTE_DROP: f32 = 32.0; // y=26 -> y=58, below the level / phial line

unsafe fn has_rows(layout: u32) -> Option<bool> {
    unsafe {
        if layout == 0 { return None; }
        let count = read::<u32>(layout, 664);
        let (groups, index) = if count > 2 {
            (read::<u32>(layout, 248), 2)
        } else {
            (read::<u32>(layout, 660), 2 - count)
        };
        if groups == 0 { return None; }
        let group = read::<u32>(groups, index * 4);
        if group == 0 || read::<u32>(group, 216) == 0 { return None; }
        let pos = gu!(0x545ce8, layout, 2, 41);
        if pos <= 128 { return None; }
        match read::<f32>(pos, 4) {
            0.0 => Some(false),
            ATTRIBUTE_DROP => Some(true),
            _ => None,
        }
    }
}

pub(super) unsafe fn attribute_rows(panel: u32, dual: bool) {
    unsafe {
        let layout = read::<u32>(panel, 36);
        if has_rows(layout) != Some(!dual) { return; }
        let sign = if dual { 1.0 } else { -1.0 };
        // Move only when switching layouts. The sharpness marker's x may
        // change with handicraft; GU owns it even while the rows are shifted.
        for (first, last, dx, dy) in [
            (5, 6, 0.0, 28.0),      // second attribute shares y=86 with slots
            (8, 20, 0.0, 28.0),     // sharpness, bars and bonus -> y=114
            (21, 24, 0.0, -28.0),   // slots -> y=86
            (25, 29, -178.0, 28.0), // affinity left of defense at y=142
            (50, 50, 160.0, -112.0), // shelling Lv left of the type at y=30
        ] {
            for part in first..=last {
                let pos = gu!(0x545ce8, layout, 2, part);
                if pos <= 128 { continue; }
                let [x, y] = read::<[f32; 2]>(pos, 0);
                let to = [x + dx * sign, y + dy * sign];
                gu!(0x545d60, layout, 2, part, to.as_ptr() as u32);
            }
        }
        let to = [0.0f32, if dual { ATTRIBUTE_DROP } else { 0.0 }];
        gu!(0x545d60, layout, 2, 41, to.as_ptr() as u32);
    }
}

// A separated attribute row already leaves the level row free for the hand.
unsafe fn element_position(panel: u32, paired: bool) {
    unsafe {
        if has_rows(read::<u32>(panel, 36)) == Some(true) { return; }
        let offset = [if paired { -48.0f32 } else { 0.0 }, 0.0];
        gu!(
            0x545d60,
            read::<u32>(panel, 36),
            2,
            41,
            offset.as_ptr() as u32
        );
    }
}

unsafe fn hand_label(panel: u32, left: bool) {
    let label = if left { c"左手" } else { c"右手" };
    unsafe {
        element_position(panel, true);
        gu!(0x56ea08, panel, 2, 40, label.as_ptr() as u32);
        gu!(0x56e530, panel, 2, 39, 1);
    }
}

// 586574 uses E173C(19/20) when the parent supplied a calculated cEquip.
// Retain the primary skill set, but recalculate from the secondary weapon.
// GU only borrows this copy during 57F9BC. Never store it in the parent.
unsafe fn melee_page(parent: u32, child: u32, row: u32, other: Item) {
    unsafe {
        let aggregate = read::<u32>(parent, 184);
        if aggregate == 0 {
            set(child, 184, 0u32);
            gu!(0x57f9bc, child, row, 0);
            return;
        }
        let mut view = read::<[u32; 344]>(aggregate, 0);
        let copy = view.as_mut_ptr() as u32;
        set(copy, 24, read::<[u32; 11]>(row, 0));
        combat::project_base(copy, other);
        with_detail(copy, || {
            gu!(0xe1eec, copy + 4);
            gu!(0xe2db4, copy + 4, 0, 0);
            gu!(0xe3ff8, copy + 4, 0);
            set(child, 184, copy);
            gu!(0x57f9bc, child, row, 0);
            set(child, 184, 0u32);
        });
    }
}

unsafe fn render(parent: u32, child: u32, p: Pair) -> bool {
    unsafe {
        let layout = read::<u32>(child, 36);
        if layout == 0 || layout == read::<u32>(parent, 36) {
            return false;
        }
        let Some(row) = combat::native_row(p.other) else {
            return false;
        };
        let page = read::<u32>(parent, 248);
        gu!(0x57e698, child);
        set(child, 248, page);
        set(child, 80, read::<u32>(parent, 80) & 0x8000);
        if page == 5 {
            gu!(0x57ff24, child, row);
        } else {
            // GU's description hides the level number. Restore it on return.
            gu!(0x56e530, child, 17, 7, 1);
            melee_page(parent, child, row, p.other);
            super::compound::fallback(child, row, 0);
            hand_label(parent, p.main_hand == LEFT);
            hand_label(child, p.main_hand == RIGHT);
            // GU decoration atlas 7, frame 0 is the locked dash, even if the
            // actual instance has jewels. Never change the record or its slots.
            let color = gu!(0x560e5c, 0, 0, 1);
            for slot in 22..=24 {
                gu!(0x56e530, child, 2, slot, 1);
                gu!(0x56e6a8, child, 2, slot, 7, 0);
                gu!(0x56e6fc, child, 2, slot, color);
            }
        }
        if read::<u8>(child, 24) == 0 {
            gu!(0x56dc28, child);
            gu!(0x57e6f0, child);
        }
        let pager = read::<u32>(child, 164);
        if pager != 0 && read::<u8>(pager, 24) != 0 {
            gu!(0x56dfac, pager);
        }
        true
    }
}

type DrawPage = unsafe extern "C" fn(u32, u32, u32) -> u32;

// 57F468 has already populated +184 and the page table at +92. The parent
// normally displays the hunter's live buildup; the child uses GU equipment
// values. Recompute just the parent's status lanes under the same GU rules.
unsafe fn main_page(panel: u32, record: u32, next: DrawPage) -> u32 {
    unsafe {
        let aggregate = read::<u32>(panel, 184);
        if aggregate == 0 {
            return next(panel, record, 0);
        }
        if !(0..2).any(|i| matches!(read::<i16>(aggregate, 834 + 2 * i), 6..=9)) {
            return with_detail(aggregate, || next(panel, record, 0));
        }
        let mut view = read::<[u32; 344]>(aggregate, 0);
        let copy = view.as_mut_ptr() as u32;
        gu!(0xe2db4, copy + 4, 0, 0);
        // Keep combat bonuses to unrelated elements, attack and affinity.
        for i in 0..2 {
            let kind = read::<i16>(aggregate, 834 + 2 * i);
            if !matches!(kind, 6..=9) || read::<i16>(copy, 834 + 2 * i) != kind {
                for offset in [834 + 2 * i, 838 + 2 * i] {
                    set(copy, offset, read::<i16>(aggregate, offset));
                }
                set(copy, 964 + 4 * i, read::<u32>(aggregate, 964 + 4 * i));
            }
        }
        set(panel, 184, copy);
        let result = with_detail(copy, || next(panel, record, 0));
        set(panel, 184, aggregate);
        result
    }
}

// 586CE0 reads the inventory record, bypassing the battle cache. Repaint
// only the local weapon's two widgets after GU has restored its own colors.
unsafe fn gunlance(panel: u32, record: u32, other: u32) {
    unsafe {
        if record == 0 || other != 0 || read::<u32>(panel, 248) != 1
            || !matches!(read::<u32>(panel, 80), 0x8000 | 0x18000)
            || read::<u16>(record, 4) & 31 != 16
        {
            return;
        }
        let Some(actor) = mhgu_sdk::weapon::style::hunter::local() else { return };
        let eq = read::<u32>(actor, 5060);
        if eq == 0 || record != eq + 24 || read::<u8>(eq, 1236) != 9 {
            return;
        }
        let text = forge::mem::text_addr();
        if let Some(to) = sigil_loadout::gl_family() {
            let id = read::<u32>(text, 0x1630128 + 4 * to as u32);
            let label = gu!(0x55bc4c, read::<u32>(text, 0x1899220), 9, id);
            if label != 0 {
                gu!(0x56ea08, panel, 2, 40, label);
            }
        }
        if !(0..3).any(|i| enabled(flavor::GL_LEVEL + i)) {
            return;
        }
        let base = gu!(0xdc80c, record);
        if base > 8 {
            return;
        }
        let level = sigil_loadout::gl_level(base, mhgu_sdk::weapon::style::selected(9) == Some(15));
        if level > base {
            gu!(0x56fe88, panel, 2, 52, level + 1, 0, 0);
            // GU uses palette 10 for a higher shell level in comparisons.
            let tint = gu!(0x560e90, read::<u32>(text, 0x1899458), 10);
            gu!(0x56e6fc, panel, 2, 52, tint);
        }
    }
}

#[repr(C)]
struct ElementDetailV1 {
    light: extern "C" fn(class: u16, id: u16, level: u16) -> u16,
}

// 57F5AC stores the selected page type in +248. Page 1 uses the same
// 57F9BC layout across menu modes, regardless of the number of tabs.
unsafe fn light(panel: u32, record: u32) {
    unsafe {
        if panel == 0 || record == 0 || read::<u32>(panel, 36) == 0
            || read::<u32>(panel, 248) != 1
        {
            return;
        }
        let flags = read::<u16>(record, 4);
        if flags & 31 != 8 {
            return;
        }
        let Some(api) = mhgu_sdk::service::find_on_game_thread::<ElementDetailV1>(
            c"adam::ElementDetailV1",
            u32::from_le_bytes(*b"EDT1"),
        ) else {
            return;
        };
        let base = (api.light)(1, read::<u16>(record, 6), ((flags >> 5) & 31) + 1);
        if base == 0 || gu!(0xdb984, record, 0) != 7 || gu!(0xdb984, record, 1) != 0 {
            return;
        }
        additional(panel, c"光".as_ptr() as u32, base, 0);
    }
}

pub(super) unsafe fn additional(panel: u32, name: u32, base: u16, tint: u32) -> bool {
    unsafe {
        // 586574 has already drawn the single status in 5/6, including
        // skill and comparison colors. Reuse GU's vacant dual-element
        // widgets. GU itself resets both sets of widgets on the next draw.
        let text = forge::mem::text_addr();
        let label = gu!(0x55bc4c, read::<u32>(text, 0x1899220), 1, 55);
        if label == 0 {
            return false;
        }
        let aggregate = read::<u32>(panel, 184);
        let boosted = read::<u32>(panel, 80) & 0x8000 != 0 && aggregate != 0
            && gu!(0xe1bb0, aggregate + 4, 19) != 0;
        let palette = read::<u32>(text, 0x1899458);
        let title = gu!(0x560e90, palette, if boosted { 6 } else { 5 });
        let normal = gu!(0x560e90, palette, 0);
        gu!(0x56e530, panel, 2, 38, 0);
        gu!(0x56e530, panel, 2, 41, 1);
        gu!(0x56ea08, panel, 2, 42, label);
        gu!(0x56e6fc, panel, 2, 42, title);
        gu!(0x56e530, panel, 2, 43, 1);
        gu!(0x56e6fc, panel, 2, 43, normal);
        gu!(0x56e808, panel, 2, 43, name);
        gu!(0x56e530, panel, 2, 44, 1);
        gu!(0x56e6fc, panel, 2, 44, gu!(0x560e90, palette, tint));
        gu!(0x56fde0, panel, 2, 44, u32::from(base), 0, 0);
        true
    }
}

pub unsafe fn draw(panel: u32, record: u32, other: u32, next: DrawPage) -> u32 {
    unsafe {
        let out = draw_local(panel, record, other, next);
        // Keep the original provider compatible without drawing the light row twice.
        if !super::compound::fallback(panel, record, other) {
            light(panel, record);
        }
        out
    }
}

unsafe fn draw_local(panel: u32, record: u32, other: u32, next: DrawPage) -> u32 {
    unsafe {
        if panel == 0 || read::<u32>(panel, 84) != 9 || read::<u32>(panel, 36) == 0 {
            return next(panel, record, other);
        }
        let cursor = read::<u32>(panel, 76);
        let pair = detail_pair(record, other, read(panel, 80));
        let out = if pair.is_some()
            && cursor != 0
            && read::<u8>(cursor, 13) == 0
            && read::<u32>(panel, 92) == 1
        {
            main_page(panel, record, next)
        } else {
            next(panel, record, other)
        };
        gunlance(panel, record, other);
        let mut child = find_child(panel);
        if cursor != 0
            && matches!(
                (read::<u8>(cursor, 13), read::<u32>(panel, 248)),
                (0, 1) | (1, 5)
            )
            && let Some(p) = pair
        {
            if child == 0 {
                child = create(panel);
            }
            if child != 0 && render(panel, child, p) {
                return out;
            }
        }
        if child != 0 {
            element_position(panel, false);
        }
        if child != 0 && read::<u8>(child, 24) != 0 {
            gu!(0x56dfac, child);
        }
        out
    }
}
