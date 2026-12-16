//! Character saves, native box integration and shared extension sections.
use alloc::vec::Vec;
use core::sync::atomic::{AtomicBool, AtomicU32, Ordering::Relaxed};
use mhgu_sdk::sync::Shared;
use model::*;
mod extension;
mod fs;
mod hooks;
mod model;
mod storage;
mod ui;

fn base() -> u32 {
    forge::mem::text_addr()
}
fn get<T: Copy>(p: u32, off: u32) -> T {
    unsafe { ((p + off) as *const T).read_unaligned() }
}
fn set<T>(p: u32, off: u32, x: T) {
    unsafe { ((p + off) as *mut T).write_unaligned(x) }
}
fn owner() -> u32 {
    get(base(), 0x1858438)
}
fn data() -> u32 {
    get(base(), 0x18583a8)
}
fn row(id: u16) -> u32 {
    let f: extern "C" fn(u32, u32) -> u32 = unsafe { core::mem::transmute(base() + 0x194228) };
    f(data(), id.into())
}
fn native_capacity() -> usize {
    let f: extern "C" fn(u32) -> usize = unsafe { core::mem::transmute(base() + 0x525878) };
    let p = get(base(), 0x1897f78);
    let flags = get::<u32>(p, 2392);
    (1000 + 300 * f(p) + 200 * (flags & 0x600000).count_ones() as usize).min(GU)
}
fn physical(p: u32) -> &'static mut [Cell] {
    // Game thread only. No outstanding slice across a call back into GU.
    unsafe { core::slice::from_raw_parts_mut((p + 26) as *mut Cell, GU) }
}
static READY: AtomicBool = AtomicBool::new(false);
static ALERT: AtomicU32 = AtomicU32::new(0);
static LOAD: AtomicU32 = AtomicU32::new(0);
static STAGED: AtomicU32 = AtomicU32::new(0);
static STATE: Shared<Option<Session>> = Shared::new(None);
struct Session {
    record: Record,
    hidden: Vec<(usize, Cell)>,
    map: [usize; 23],
    grid: u32,
    panel: u32,
    preview: Vec<Cell>,
    mask: (u32, u32),
}
impl Session {
    fn reset_map(&mut self) {
        self.map = core::array::from_fn(|i| i)
    }
    fn sync(&mut self, p: u32) {
        let c = &mut self.record.cells;
        let src = physical(p);
        for (i, &page) in self.map.iter().enumerate() {
            let end = (page + 1) * 100;
            if c.len() < end {
                c.resize(end, EMPTY)
            }
            c[end - 100..end].copy_from_slice(&src[i * 100..(i + 1) * 100]);
        }
    }
    fn present(&self, p: u32) {
        let c = &self.record.cells;
        let dst = physical(p);
        for (i, &page) in self.map.iter().enumerate() {
            let start = page * 100;
            let slice = &mut dst[100 * i..100 * (i + 1)];
            let n = c.len().saturating_sub(start).min(100);
            if n > 0 {
                slice[..n].copy_from_slice(&c[start..start + n]);
            }
            slice[n..].fill(EMPTY)
        }
    }
    fn expose(&mut self, p: u32, page: usize, old: usize) -> usize {
        if let Some(i) = self.map.iter().position(|&v| v == page) {
            return i;
        }
        // Keep page zero resident. During a cross-page move, GU keeps
        // the physical source index until the second confirmation.
        let mut pinned = [usize::MAX; 2];
        if old < 23 && self.panel != 0 && get::<u32>(self.panel, 88) == self.grid {
            for (i, off) in [100, 104].into_iter().enumerate() {
                let ptr = get::<u32>(self.panel, off);
                if ptr != 0 {
                    pinned[i] = get::<u16>(ptr, 0) as usize / 100
                }
            }
        }
        let i = (1..23)
            .rev()
            .find(|i| *i != old && !pinned.contains(i))
            .unwrap();
        self.map[i] = page;
        self.present(p);
        ui::extend_flags(p, self, 100 * i);
        i
    }
    fn available(&self, id: u16) -> u64 {
        room(&self.record.cells, id).saturating_sub(self.hidden.len() as u64 * CAP as u64)
    }
    fn snapshot(&self) -> Record {
        let mut r = self.record.clone();
        for &(i, x) in &self.hidden {
            if r.cells.len() <= i {
                r.cells.resize(i + 1, EMPTY)
            }
            if r.cells[i] == EMPTY {
                r.cells[i] = x
            } else if let Some(dst) = r.cells.iter_mut().find(|v| **v == EMPTY) {
                *dst = x
            } else {
                r.cells.push(x)
            }
        }
        r
    }
    fn sort(&self) -> Vec<Cell> {
        sorted(&self.record.cells, |id| {
            let item = row(id);
            if item == 0 { id } else { get(item, 16) }
        })
    }
}
fn session<T>(p: u32, f: impl FnOnce(&mut Session) -> T) -> Option<T> {
    if !READY.load(Relaxed) || p == 0 || p != owner() {
        return None;
    }
    STATE.with(|s| s.as_mut().map(f))
}
fn fail(code: u32, reason: &str) {
    ALERT.store(code, Relaxed);
    forge::log::prelude::error!("[vault] error={code} {reason}");
}
// Defer until SDK 3E6434 has finished restoring registered items.
#[unsafe(no_mangle)]
pub extern "C" fn forge_onUpdate() {
    let load = LOAD.swap(0, Relaxed);
    if load == 0 {
        return;
    }
    let slot = (load - 1) % 3;
    let p = owner();
    if p == 0 {
        fail(1, "missing box");
        return;
    }
    if mhgu_sdk::item::ItemRegistry::current().is_none() {
        fail(3, "missing SDK item service");
        return;
    }
    let result = storage::load(slot, physical(p), load > 3);
    match result {
        Ok(mut r) => {
            let mut hidden = Vec::new();
            let api = mhgu_sdk::item::ItemRegistry::current();
            for (i, x) in r.cells.iter_mut().enumerate() {
                if x[0] > RETAIL && !api.as_ref().is_some_and(|a| a.is_registered(x[0])) {
                    hidden.push((i, *x));
                    *x = EMPTY;
                }
            }
            storage::restore(Some(&r));
            let mut s = Session {
                record: r,
                hidden,
                map: [0; 23],
                grid: 0,
                panel: 0,
                preview: Vec::new(),
                mask: (1, 0),
            };
            s.reset_map();
            s.present(p);
            forge::log::prelude::info!(
                "[vault] loaded slot={slot} pages={} hidden={}",
                pages(&s.record.cells),
                s.hidden.len()
            );
            STATE.with(|v| *v = Some(s));
            ALERT.store(0, Relaxed);
        }
        Err(e) => fail(1, &e),
    }
}
fn transition(m: u32, mode: u32, from: u32, to: u32) {
    if !READY.load(Relaxed) {
        return;
    }
    if matches!((mode, from), (0, 0..=6)) && STATE.with(|s| s.is_some()) {
        STATE.with(|s| *s = None);
        LOAD.store(0, Relaxed);
        storage::restore(None);
    }
    match (mode, from, to) {
        (1 | 4 | 5, 14, 17) | (0, 6, 9) if mode != 0 || get::<u8>(m, 108) == 1 => {
            let slot = get::<u32>(m, 64);
            STAGED.store(0, Relaxed);
            STATE.with(|s| *s = None);
            storage::restore(None);
            if slot < 3 {
                LOAD.store(1 + slot + if mode == 0 { 3 } else { 0 }, Relaxed);
            }
        }
        (2 | 3 | 6, 21, 24 | 22) | (8, 37, 40 | 38) | (10 | 11, 62, 65 | 63) => {
            let staged = STAGED.swap(0, Relaxed);
            if staged == 0 {
                return;
            }
            let buffer = get::<u32>(m, 40);
            if buffer == 0 || get::<u8>(buffer, 7) as u32 != staged - 1 {
                fail(2, "wrong save slot");
                return;
            }
            let success =
                matches!(to, 24 | 40 | 65) && (get::<u8>(m, 108) != 0 || get::<u8>(m, 112) != 0);
            if let Err(e) = storage::finish(staged - 1, success) {
                fail(2, &e)
            } else if success {
                ALERT.store(0, Relaxed);
                forge::log::prelude::info!("[vault] committed slot={}", staged - 1);
            }
        }
        _ => (),
    }
}
#[unsafe(no_mangle)]
extern "C" fn vault_serialize(p: u32, stream: u32) {
    let save: extern "C" fn(u32, u32) -> u32 = unsafe { core::mem::transmute(base() + 0x19a55c) };
    let Some(mut record) = session(p, |s| {
        s.sync(p);
        s.snapshot()
    }) else {
        save(p, stream);
        return;
    };
    let original = physical(p).to_vec();
    record.baseline = project(&record.cells, native_capacity());
    STAGED.store(0, Relaxed);
    if !storage::same_hunter(&record) {
        fail(1, "changed hunter at serialization");
    } else {
        storage::capture(&mut record);
        match storage::stage(&record) {
            Ok(()) => {
                STAGED.store(record.slot + 1, Relaxed);
            }
            Err(e) => fail(2, &e),
        }
    }
    physical(p).copy_from_slice(&record.baseline);
    save(p, stream);
    physical(p).copy_from_slice(&original);
}
#[forge::imgui_free_render]
fn notice() {
    use forge::{imgui::*, sys::imgui::ImGuiWindowFlags as Flags};
    let msg = match ALERT.load(Relaxed) {
        1 => "扩展道具箱读档失败。请勿保存，请核对角色和存档备份，查看日志中的 [vault]。",
        2 => "扩展道具箱保存未确认。请保留备份，检查存储空间并重试保存。",
        3 => "扩展道具箱未启用。请退出游戏并检查插件冲突。",
        _ => return,
    };
    if begin(
        c"##vaultWarning",
        None,
        Flags::AlwaysAutoResize | Flags::NoDecoration | Flags::NoInputs,
    ) {
        text(msg);
    }
    end()
}
pub(crate) fn install() -> bool {
    if hooks::install() && extension::publish() {
        READY.store(true, Relaxed);
        true
    } else {
        fail(3, "GU hook or section service unavailable");
        false
    }
}
