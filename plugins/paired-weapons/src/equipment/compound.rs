//! GU 1.4 melee attribute widgets. The SDK redraws extended weapons after
//! 57F558. Use its temporary record only inside 586574 or its WDD1 callback.
use super::*;
use core::{
    ffi::{c_char, c_void},
    mem::MaybeUninit,
    sync::atomic::{AtomicBool, Ordering},
};
use mhgu_sdk::service::find_on_game_thread;

// The local client predates the typed EquipmentManager::record binding.
// Same EQM1 prefix as combat::loadout, through the next (record) entry.
#[repr(C)]
struct Manager {
    catalogue: [usize; 4],
    armor: usize,
    amulets: usize,
    slot: usize,
    record: unsafe extern "C" fn(u32, *mut View) -> bool,
}

#[allow(dead_code)]
#[repr(u8)]
enum View {
    Weapon { class: u16, id: u16, model: u16, level: u16 },
    Armor { part: mhgu_sdk::armor::ArmorPart, series: u16, model: u16, level: u16 },
    Amulet { tier: u8 },
}

#[repr(C)]
struct ElementDetailV2 {
    query: unsafe extern "C" fn(u16, u16, u16, *mut Detail) -> bool,
}

// Keep the optional SDK extension out of the legacy EQM1 ABI.
type DetailDraw = unsafe extern "C" fn(u32, u32, u32, u32, u32);
#[repr(C)]
struct WeaponDetailDrawV1 {
    subscribe: unsafe extern "C" fn(Option<DetailDraw>) -> u32,
}

#[repr(C)]
struct Detail {
    name: *const c_char,
    base: u16,
    primary: u16,
    secondary: u16,
    compound: u16,
}

type Draw = unsafe extern "C" fn(u32, u32, u32, u32, u32) -> u32;
#[derive(Clone, Copy)]
struct Bindings {
    manager: &'static Manager,
    elements: Option<&'static ElementDetailV2>,
    original: Option<Draw>,
}

static BINDINGS: Shared<Option<Bindings>> = Shared::new(None);
static CHECKED: AtomicBool = AtomicBool::new(false);

// GU 1.4, hc_espinas_gear C82E731D and legacy bridge 008D8A28. Match
// installed Forge jumps, not a filename, module address or load order.
// Read only the four GU sites. Never dereference a third-party destination.
unsafe fn espinas_renderer() -> bool {
    let text = forge::mem::text_addr();
    let pair = |a, b, first: u32, second: u32| {
        let [op, entry] = unsafe { read::<[u32; 2]>(text, a) };
        let [op2, next] = unsafe { read::<[u32; 2]>(text, b) };
        op == 0xe51ff004 && op2 == op && entry > first
            && (entry - first) & 0xfff == 0
            && (entry - first).checked_add(second) == Some(next)
    };
    // The 3G bridge can be outside X on both attribute widgets. Only in
    // that case require the two additional X-specific callbacks as proof.
    pair(0x586574, 0x58801c, 0x3388, 0x36d0)
        || (pair(0x586574, 0x58801c, 0x3908, 0x3b74)
            && pair(0x62bb0c, 0xa4e7b4, 0x20a8, 0x18c8))
}

// First update follows all Forge initializers in either load order.
// A collision leaves the owner in place. Native and SDK fallbacks are
// independent; no SDK subscription when the original hook is available.
pub(crate) fn connect() {
    if CHECKED.load(Ordering::Relaxed) || !mhgu_sdk::service::on_game_thread() {
        return;
    }
    CHECKED.store(true, Ordering::Relaxed);
    unsafe {
        let elements = find_on_game_thread::<ElementDetailV2>(
            c"adam::ElementDetailV2", u32::from_le_bytes(*b"EDT2"),
        );
        if elements.is_none() && !espinas_renderer() { return; }
        let Some(manager) = find_on_game_thread::<Manager>(
            c"mhgu::EquipmentManagerV1", u32::from_le_bytes(*b"EQM1"),
        ) else { return };
        let target = forge::mem::text_addr() + 0x586574;
        // push {r4-r11,lr}; sub sp,sp,#68. No PC-relative instructions.
        let mut trampoline: *const c_void = core::ptr::null();
        if read::<[u32; 2]>(target, 0) == [0xe92d4ff0, 0xe24dd044] {
            forge::sys::hook::forge_hook_create(
                target as *const _, draw as *const _, &raw mut trampoline,
            );
        }
        let original = if trampoline.is_null() {
            let native = crate::modifier::install_details();
            let sdk = find_on_game_thread::<WeaponDetailDrawV1>(
                c"mhgu::WeaponDetailDrawV1", u32::from_le_bytes(*b"WDD1"),
            ).is_some_and(|service| (service.subscribe)(Some(extended)) == 0);
            forge::log::prelude::warn!(
                "paired-weapons: 586574 unavailable, native fallback={}, WDD1={}", native, sdk
            );
            if !native && !sdk { return; }
            None
        } else {
            Some(core::mem::transmute::<*const c_void, Draw>(trampoline))
        };
        BINDINGS.with(|state| *state = Some(Bindings { manager, elements, original }));
    }
}

// The SDK has finished its final redraw, including the no-element case.
// The record and comparison are borrowed only for this synchronous call.
unsafe extern "C" fn extended(panel: u32, record: u32, other: u32, page: u32, group: u32) {
    if page != 1 || group != 2 { return; }
    if let Some(api) = BINDINGS.with(|state| *state)
        && api.original.is_none()
    {
        unsafe { render(api, panel, record, other); }
    }
}

impl Bindings {
    unsafe fn weapon(&self, record: u32) -> Option<(u16, u16, u16)> {
        if record == 0 { return None; }
        unsafe {
            let mut view = MaybeUninit::uninit();
            if !(self.manager.record)(record, view.as_mut_ptr()) { return None; }
            let View::Weapon { class, id, level, .. } = view.assume_init() else { return None };
            Some((class, id, level))
        }
    }

    unsafe fn lookup(&self, record: u32) -> Option<Detail> {
        unsafe {
            let elements = self.elements?;
            let (class, id, level) = self.weapon(record)?;
            let mut info = MaybeUninit::uninit();
            if !(elements.query)(class, id, level, info.as_mut_ptr()) { return None; }
            let d = info.assume_init();
            // Also reject stale tables or a second channel occupied by another patch.
            if d.name.is_null() || d.base == 0 || d.primary == 0
                || gu!(0xdb984, record, 0) != u32::from(d.primary)
                || gu!(0xdb984, record, 1) != u32::from(d.secondary) {
                return None;
            }
            Some(d)
        }
    }
}

unsafe fn render(api: Bindings, panel: u32, record: u32, other: u32) {
    unsafe {
        if panel == 0 || record == 0 || read::<u32>(panel, 36) == 0
            || read::<u32>(panel, 248) != 1 { return; }
        let mut dual = gu!(0xdb984, record, 1) != 0 && gu!(0xdb984, record, 0) != 0;
        // The SDK runs 57F558 against a neutral great sword, then discards
        // GU's labels and draws its own real record. A provisional extra row
        // here could otherwise leave a single-status final weapon shifted.
        let neutral = read::<u16>(record, 4) & 31 == 7 && read::<u16>(record, 6) == 0xffff;
        if !neutral && let Some(d) = api.lookup(record) {
            let mut tint = 0;
            if other != 0 && read::<u32>(panel, 80) & 0x4000 != 0
                && let Some(peer) = api.lookup(other)
                && peer.compound == d.compound
            {
                tint = if d.base < peer.base { 3 } else if d.base > peer.base { 10 } else { 0 };
            }
            // 586660 maps GU primary to 43/44 when a secondary exists and
            // to 5/6 otherwise. Do not touch GU's other value or its skill tint.
            if (6..=9).contains(&d.primary) && d.secondary == 0 {
                dual = super::detail::additional(panel, d.name as u32, d.base, tint);
            } else if (1..=5).contains(&d.primary) {
                let part = if d.secondary == 0 { 5 } else { 43 };
                let palette = read::<u32>(forge::mem::text_addr(), 0x1899458);
                gu!(0x56e6fc, panel, 2, part, gu!(0x560e90, palette, 0));
                gu!(0x56e808, panel, 2, part, d.name as u32);
                gu!(0x56e6fc, panel, 2, part + 1, gu!(0x560e90, palette, tint));
                gu!(0x56fde0, panel, 2, part + 1, u32::from(d.base), 0, 0);
            }
        } else if !neutral && dual && espinas_renderer()
            && matches!(api.weapon(record), Some((11, 41542, 1..=3)))
            && gu!(0xdb984, record, 0) == 1 && gu!(0xdb984, record, 1) == 6
        {
            // X renames widget 5 after GU draws. With two elements this is
            // the poison blade. Move only the name, keeping GU's live values
            // and both skill/comparison colours. Use the current GU locale.
            let text = forge::mem::text_addr();
            let messages = read::<u32>(text, 0x1899220);
            if messages != 0 {
                let poison = gu!(0x55bc4c, messages, 9, read::<u32>(text, 0x16301b4 + 6 * 4));
                if poison != 0 {
                    gu!(0x56e808, panel, 2, 43, c"炎".as_ptr() as u32);
                    gu!(0x56e808, panel, 2, 5, poison);
                }
            }
        }
        super::detail::attribute_rows(panel, dual);
    }
}

// 57F558 encloses GU's native draw, but precedes the SDK's extra stat page.
// Return false only for an older provider that exposes EDT1 alone.
pub(super) unsafe fn fallback(panel: u32, record: u32, other: u32) -> bool {
    let Some(api) = BINDINGS.with(|state| *state) else { return false };
    if api.original.is_none() {
        unsafe { render(api, panel, record, other); }
    }
    api.elements.is_some()
}

unsafe extern "C" fn draw(panel: u32, record: u32, other: u32, first: u32, second: u32) -> u32 {
    let Some(api) = BINDINGS.with(|state| *state) else { return 0 };
    let Some(original) = api.original else { return 0 };
    unsafe {
        let result = original(panel, record, other, first, second);
        // 57FB50 and the SDK stat page pass the same two widget descriptors.
        // The ranged call at 57FD68 uses a different group and no second slot.
        if first != 0 && second != 0
            && read::<[u16; 5]>(first, 0) == [2, 0, 38, 5, 6]
            && read::<[u16; 5]>(second, 0) == [2, 0, 42, 43, 44]
        {
            render(api, panel, record, other);
        }
        result
    }
}
