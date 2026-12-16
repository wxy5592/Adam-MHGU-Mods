//! A single top-level GU start menu entry, with registered pages in window 31.
use super::*;
use adam_sdk::menu::Attach;
use alloc::vec::Vec;
use core::ffi::CStr;

const NAME: &CStr = c"Adam模组设置";
#[derive(Clone, Copy)]
struct Page {
    order: u32,
    label: &'static CStr,
    help: &'static CStr,
    attach: Attach,
}
#[derive(Default, Clone, Copy)]
struct Visit {
    owner: u32,
    panel: u32,
    slot: u32,
    selected: usize,
}
static VISIT: Shared<Visit> = Shared::new(Visit {
    owner: 0,
    panel: 0,
    slot: 0,
    selected: 0,
});
static PAGES: Shared<Vec<Page>> = Shared::new(Vec::new());

pub unsafe extern "C" fn register(
    order: u32,
    label: *const u8,
    hint: *const u8,
    attach: Attach,
) -> bool {
    if label.is_null() || hint.is_null() {
        return false;
    }
    let label = unsafe { CStr::from_ptr(label.cast()) };
    let help = unsafe { CStr::from_ptr(hint.cast()) };
    PAGES.with(|pages| {
        if label.is_empty() || pages.len() >= 256 || pages.iter().any(|p| p.label == label) {
            return false;
        }
        if pages.is_empty() && !unsafe { install() } {
            return false;
        }
        let i = pages.partition_point(|p| (p.order, p.label) < (order, label));
        pages.insert(
            i,
            Page {
                order,
                label,
                help,
                attach,
            },
        );
        true
    })
}

unsafe fn help(message: &CStr) {
    unsafe {
        gu!(
            0x65e5bc,
            extern "C" fn(u32, u32, u32, u32, u32, u32, *const u8) -> u32
        )(4, 0, 1, 14, 0, 1, message.as_ptr().cast());
    }
}

const GAME: u32 = 0x1772c88;
const BASE: u32 = 0x1772b0c;
const PER_PAGE: usize = 8;
// Two words of RTTI followed by 41 virtual methods. Only the instance pointer
// changes at runtime. Other screens and the game's vtable are never modified.
static mut TABLE: [u32; 43] = [0; 43];

fn methods() -> u32 {
    (&raw const TABLE) as u32 + 8
}

pub(super) unsafe fn init() -> bool {
    unsafe {
        let base = forge::mem::text_addr();
        let game = base + GAME;
        let common = base + BASE;
        if read(game, 24) != base + 0x5e6f98
            || read(game, 28) != base + 0x5e6fcc
            || read(common, 24) != base + 0x5e5664
            || read(common, 76) != base + 0x5e5840
            || read(common, 144) != base + 0x5e635c
        {
            return false;
        }
        let vt = methods();
        core::ptr::copy_nonoverlapping((game - 8) as *const u32, (vt - 8) as *mut u32, 43);
        // Retain the real object's type and destructor. Drop every setter and
        // confirmation callback for sound, camera, controls and other GU data.
        for offset in (24..=156).step_by(4) {
            *((vt + offset) as *mut u32) = read(common, offset);
        }
        for (offset, callback) in [
            (28, hide as *const ()),
            (76, update as *const ()),
            (96, count as *const ()),
            (100, title as *const ()),
            (104, describe as *const ()),
            (108, value as *const ()),
            (144, draw as *const ()),
        ] {
            *((vt + offset) as *mut u32) = callback as u32;
        }
        true
    }
}

// The 80-byte record consumed by GU 5E635C. Type 8 takes explicit strings,
// unlike type 0, which uses the game's inverted Yes/No indices.
#[repr(C)]
struct Item {
    name: u32,
    kind: u32,
    wrap: u8,
    reserved: u8,
    min: u16,
    max: u16,
    labels: u8,
    padding: u8,
    strings: [u32; 16],
}
const _: () = assert!(size_of::<Item>() == 80);

fn page(index: usize) -> Option<Page> {
    PAGES.with(|pages| pages.get(index).copied())
}
unsafe fn cursor(panel: u32) -> usize {
    unsafe {
        *((panel + 92) as *const u16) as usize * PER_PAGE + *((panel + 89) as *const u8) as usize
    }
}
extern "C" fn title(_: u32) -> u32 {
    NAME.as_ptr() as u32
}
extern "C" fn count(_: u32) -> u32 {
    PAGES.with(|pages| pages.len() as u32)
}
extern "C" fn value(_: u32, _: u32, _: u32) -> u32 {
    0
}
unsafe extern "C" fn describe(_: u32, out: *mut Item, p: u32, line: u32) {
    let label = page(p as usize * PER_PAGE + line as usize).map_or(c"", |row| row.label);
    let mut strings = [0; 16];
    strings[0] = c">".as_ptr() as u32;
    unsafe {
        out.write(Item {
            name: label.as_ptr() as u32,
            kind: 8,
            wrap: 0,
            reserved: 0,
            min: 0,
            max: 0,
            labels: 1,
            padding: 0,
            strings,
        })
    }
}
unsafe extern "C" fn draw(panel: u32) {
    unsafe {
        gu!(0x5e635c, extern "C" fn(u32))(panel);
        if let Some(row) = page(cursor(panel)) {
            help(row.help);
        }
    }
}
unsafe extern "C" fn hide(panel: u32) -> u32 {
    unsafe {
        let result = gu!(0x56dc88, extern "C" fn(u32) -> u32)(panel);
        if read(panel, 0) == methods() {
            *(panel as *mut u32) = forge::mem::text_addr() + GAME;
        }
        VISIT.with(|state| *state = Visit::default());
        result
    }
}

unsafe fn switch(panel: u32, index: usize, sound: u32) {
    unsafe {
        let vt = read(panel, 0);
        let size = core::mem::transmute::<u32, extern "C" fn(u32) -> u32>(read(vt, 96))(panel);
        gu!(0x54f260, extern "C" fn(u32, u32))(0, sound);
        gu!(0x54edec, extern "C" fn(u32, u32, u32, u32))(panel + 76, 8, 1, 0);
        gu!(0x54ee34, extern "C" fn(u32, u32, u32))(panel + 76, size, 3);
        *((panel + 92) as *mut u16) = (index / PER_PAGE) as u16;
        *((panel + 89) as *mut u8) = (index % PER_PAGE) as u8;
        core::mem::transmute::<u32, extern "C" fn(u32)>(read(vt, 144))(panel);
    }
}

pub unsafe extern "C" fn back(panel: u32) {
    let v = VISIT.with(|state| *state);
    if panel != 0 && v.panel == panel {
        unsafe {
            *(panel as *mut u32) = methods();
            switch(panel, v.selected, 2);
        }
    }
}

unsafe extern "C" fn update(panel: u32) {
    unsafe {
        if *((panel + 24) as *const u8) == 0 {
            return;
        }
        let v = VISIT.with(|state| *state);
        if v.panel != panel || slot() != v.slot {
            *((panel + 116) as *mut u32) = 8;
            *((panel + 128) as *mut u32) = 2;
            return;
        }
        let pad = read(forge::mem::text_addr(), 0x188c670);
        if pad == 0 {
            return;
        }
        if read(panel, 116) == 1 && read(pad, 27644) & 0x6000 == 0x2000 {
            let index = cursor(panel);
            if let Some(row) = page(index)
                && (row.attach)(v.owner, panel)
                && read(panel, 0) != methods()
            {
                VISIT.with(|state| state.selected = index);
                switch(panel, 0, 1);
            } else {
                *(panel as *mut u32) = methods();
                gu!(0x54f260, extern "C" fn(u32, u32))(0, 3);
            }
            return;
        }
        gu!(0x5e5840, extern "C" fn(u32))(panel);
    }
}

struct Main {
    table: u32,
    rows: u32,
    page: u8,
    methods: [u32; 5],
}
const LOBBY: Main = Main {
    table: 0x177e424,
    rows: 16,
    page: 8,
    methods: [0x78f784, 0x791408, 0x790414, 0x79119c, 0x79d3a4],
};
const QUEST: Main = Main {
    table: 0x177aeb8,
    rows: 13,
    page: 7,
    methods: [0x677d0c, 0x678e80, 0x677ee0, 0x6783bc, 0x678cf8],
};
const OFFSETS: [u32; 5] = [72, 148, 104, 120, 132];
unsafe fn main(owner: u32) -> &'static Main {
    if unsafe { read(owner, 0) } == forge::mem::text_addr() + LOBBY.table {
        &LOBBY
    } else {
        &QUEST
    }
}

unsafe fn install() -> bool {
    if !unsafe { init() } {
        return false;
    }
    let base = forge::mem::text_addr();
    let mut installed = false;
    for m in [&LOBBY, &QUEST] {
        let vt = base + m.table;
        if !OFFSETS
            .iter()
            .zip(m.methods)
            .all(|(&off, addr)| unsafe { read(vt, off) == base + addr })
        {
            forge::log::prelude::warn!("Adam: incompatible main menu {:#x}", m.table);
            continue;
        }
        let actions = [
            initialize as *const (),
            populate as *const (),
            dispatch as *const (),
            close as *const (),
            hint as *const (),
        ];
        for (offset, action) in OFFSETS.into_iter().zip(actions) {
            unsafe { *((vt + offset) as *mut u32) = action as u32 }
        }
        installed = true;
    }
    installed
}

unsafe fn valid(owner: u32, m: &Main) -> bool {
    unsafe {
        read(owner, 172) == m.rows + 1
            && read(owner, 196) == m.rows + 1
            && read(owner, 168) != 0
            && read(owner, 192) != 0
            && read(read(owner, 168), 8 * m.rows + 4) == NAME.as_ptr() as u32
    }
}

unsafe fn append(owner: u32, n: u32) {
    unsafe {
        let row = read(owner, 168) + 8 * n;
        *(row as *mut u32) = 1;
        *((row + 4) as *mut u32) = NAME.as_ptr() as u32;
        gu!(0x54f9c0, extern "C" fn(u32) -> u32)(read(owner, 192) + 12 * n);
    }
}

// 677B48 / village constructor and 625138 allocate from 191EB18, 16-byte
// alignment. The native destructor 66E3AC releases both vectors. Do not
// resize in place or commit either allocation until both have succeeded.
unsafe fn extend(owner: u32, m: &Main) -> bool {
    unsafe {
        let n = m.rows;
        let base = forge::mem::text_addr();
        let rows = read(owner, 168);
        let hints = read(owner, 192);
        if rows == 0
            || hints == 0
            || read(owner, 172) != n
            || read(owner, 196) != n
            || !(0..n).all(|i| read(hints, i * 12) == base + 0x176cb7c)
        {
            return false;
        }
        let heap = gu!(0x7aa47c, extern "C" fn(u32) -> u32)(base + 0x191eb18);
        if heap == 0 || read(heap, 0) == 0 {
            return false;
        }
        let vt = read(heap, 0);
        if read(vt, 28) == 0 || read(vt, 52) == 0 {
            return false;
        }
        let alloc = core::mem::transmute::<u32, extern "C" fn(u32, u32, u32) -> u32>(read(vt, 28));
        let free = core::mem::transmute::<u32, extern "C" fn(u32, u32)>(read(vt, 52));
        let new_rows = alloc(heap, 8 * (n + 1), 16);
        if new_rows == 0 {
            return false;
        }
        let new_hints = alloc(heap, 12 * (n + 1), 16);
        if new_hints == 0 {
            free(heap, new_rows);
            return false;
        }
        core::ptr::copy_nonoverlapping(rows as *const u8, new_rows as *mut u8, 8 * n as usize);
        core::ptr::copy_nonoverlapping(hints as *const u8, new_hints as *mut u8, 12 * n as usize);
        *((owner + 168) as *mut [u32; 2]) = [new_rows, n + 1];
        *((owner + 192) as *mut [u32; 2]) = [new_hints, n + 1];
        append(owner, n);
        free(heap, rows);
        // The 12-byte records contain scalar text IDs and a trivial destructor.
        for i in 0..n {
            core::mem::transmute::<u32, extern "C" fn(u32)>(read(base + 0x176cb7c, 0))(
                hints + 12 * i,
            );
        }
        free(heap, hints);
        true
    }
}

unsafe extern "C" fn initialize(owner: u32) -> u32 {
    unsafe {
        let m = main(owner);
        let result = gu!(m.methods[0], extern "C" fn(u32) -> u32)(owner);
        if *((owner + 230) as *const u8) == m.page
            && *((owner + 236) as *const u16) == m.rows as u16
            && (valid(owner, m) || extend(owner, m))
        {
            gu!(0x54ee34, extern "C" fn(u32, u32, u32))(owner + 216, m.rows + 1, 3);
        }
        result
    }
}

unsafe extern "C" fn populate(owner: u32) -> u32 {
    unsafe {
        let m = main(owner);
        let ours = valid(owner, m);
        let result = gu!(m.methods[1], extern "C" fn(u32) -> u32)(owner);
        if ours {
            append(owner, m.rows)
        }
        result
    }
}

unsafe extern "C" fn dispatch(owner: u32) -> u32 {
    unsafe {
        let m = main(owner);
        if read(owner, 76) != m.rows || !valid(owner, m) {
            return gu!(m.methods[2], extern "C" fn(u32) -> u32)(owner);
        }
        if read(owner, 88) == 0 {
            let panel = gu!(0x65cb3c, extern "C" fn(u32, u32) -> u32)(owner, 31);
            let slot = slot();
            if slot >= 3
                || panel == 0
                || read(panel, 0) != forge::mem::text_addr() + GAME
                || *((panel + 24) as *const u8) != 0
            {
                return 5;
            }
            VISIT.with(|v| {
                *v = Visit {
                    owner,
                    panel,
                    slot,
                    selected: 0,
                }
            });
            *(panel as *mut u32) = methods();
        }
        let result = gu!(0x674da0, extern "C" fn(u32) -> u32)(owner);
        if result == 2 {
            // A child may close itself after a slot switch, bypassing root hide.
            VISIT.with(|state| *state = Visit::default());
        }
        result
    }
}
unsafe extern "C" fn close(owner: u32) -> u32 {
    unsafe {
        let m = main(owner);
        if read(owner, 72) == 3 && read(owner, 76) == m.rows && valid(owner, m) {
            VISIT.with(|state| *state = Visit::default());
            return gu!(0x674e7c, extern "C" fn(u32) -> u32)(owner);
        }
        gu!(m.methods[3], extern "C" fn(u32) -> u32)(owner)
    }
}
unsafe extern "C" fn hint(owner: u32) -> u32 {
    unsafe {
        let m = main(owner);
        let line = *((owner + 229) as *const u8) as u32
            + *((owner + 232) as *const u16) as u32 * m.page as u32;
        if line == m.rows && valid(owner, m) {
            help(c"查看并调整当前角色的 Adam 模组设置。");
        }
        gu!(m.methods[4], extern "C" fn(u32) -> u32)(owner)
    }
}
