//! Public ARM32 ABIs from mhgu-mods 32900a4. The local build crate predates HDM2.
extern crate alloc;
use alloc::vec::Vec;
use core::{
    ffi::c_char,
    sync::atomic::{AtomicBool, Ordering},
};
use mhgu_sdk::{service, sync::Shared};

const NS: u32 = u32::from_le_bytes(*b"FSK1");
const STYLES: &core::ffi::CStr = c"mhgu::DamageNumbersV1";
const STYLE_MAGIC: u32 = u32::from_le_bytes(*b"DMN1");
const STARTUP: &core::ffi::CStr = c"mhgu::DamageNumbersStartupV1";
const START_MAGIC: u32 = u32::from_le_bytes(*b"DNS1");
const KAIKI: [u32; 2] = [NS, 522];
const SWORD: [u32; 2] = [NS, 525];
const KOURYU: [u32; 2] = [NS, 480];
const REFLECT: [u32; 2] = [NS, 518];

#[repr(C)]
struct Style {
    size: u32,
    source: [u32; 2],
    flags: u32,
    color: [u8; 3],
    scale_pct: u8,
    label: *const c_char,
}

#[repr(C)]
struct Styles {
    register_style: unsafe extern "C" fn(*const Style) -> bool,
}

type Init = extern "C" fn();
#[repr(C)]
struct Startup {
    enqueue: extern "C" fn(Init),
    drain: Init,
}

static WAITING: Shared<Vec<Init>> = Shared::new(Vec::new());
static READY: AtomicBool = AtomicBool::new(false);

extern "C" fn enqueue(init: Init) {
    WAITING.with(|list| list.push(init));
}

extern "C" fn drain() {
    for init in WAITING.with(core::mem::take) {
        init();
    }
}

extern "C" fn register() {
    let Some(api) = (unsafe { service::find_on_game_thread::<Styles>(STYLES, STYLE_MAGIC) }) else {
        return;
    };
    const COLOR: u32 = 1;
    const HIDE_CRIT: u32 = 4;
    let mut ok = true;
    for (source, flags, color, label) in [
        (KAIKI, COLOR | HIDE_CRIT, [64, 159, 255], c"怪奇追伤"),
        (SWORD, 0, [0; 3], c"剑神 第二击"),
        (REFLECT, HIDE_CRIT, [0; 3], c"反射"),
        (KOURYU, HIDE_CRIT, [0; 3], c"巧流"),
    ] {
        ok &= unsafe {
            (api.register_style)(&Style {
                size: size_of::<Style>() as u32,
                source,
                flags,
                color,
                scale_pct: 0,
                label: label.as_ptr(),
            })
        };
    }
    READY.store(ok, Ordering::Release);
}

pub(super) fn install() {
    if !service::on_game_thread() {
        return;
    }
    static LOCAL: Startup = Startup { enqueue, drain };
    unsafe {
        if service::find::<Styles>(STYLES, STYLE_MAGIC).is_some() {
            register();
        } else if let Some(queue) = service::find::<Startup>(STARTUP, START_MAGIC) {
            (queue.enqueue)(register);
        } else if service::publish(STARTUP, START_MAGIC, &LOCAL) {
            enqueue(register);
        }
    }
}

#[repr(C)]
#[derive(Default, Clone, Copy)]
pub(super) struct Damage {
    position: [f32; 3],
    pub affinity: f32,
    pub amount: u32,
    kind: u16,
    pub part: u8,
    hunter_slot: u8,
    local: bool,
    pub(super) hitzone: u8,
    pub elemental_crit: bool,
    pub status_crit: bool,
    source: [u32; 2],
}

const _: () = assert!(size_of::<Damage>() == 36 && size_of::<Style>() == 24);

#[repr(C)]
struct Service {
    observe: extern "C" fn(extern "C" fn(&Damage)) -> bool,
    report: extern "C" fn(&Damage) -> bool,
}

fn service() -> Option<&'static Service> {
    if !READY.load(Ordering::Acquire) {
        return None;
    }
    unsafe { service::find_on_game_thread(c"mhgu::HunterDamageV2", u32::from_le_bytes(*b"HDM2")) }
}

pub(super) unsafe fn zones(target: u32, zone: u8) -> Option<[u8; 3]> {
    unsafe {
        let lookup: unsafe extern "C" fn(u32, u32) -> u32 =
            core::mem::transmute(forge::mem::text_addr() + 0xbab60);
        let row = lookup(target, zone.into());
        (row != 0).then(|| (row as *const [u8; 3]).read())
    }
}

impl Damage {
    unsafe fn local(actor: u32, target: u32, part: u8, position: [f32; 3], hitzone: u8) -> Self {
        Self {
            position,
            affinity: 1.,
            part,
            local: true,
            hitzone,
            kind: unsafe { *((target + 46576) as *const u16) },
            hunter_slot: unsafe { *((actor + 4177) as *const u8) },
            ..Default::default()
        }
    }

    pub(super) unsafe fn capture(
        actor: u32,
        hit: u32,
        target: u32,
        body: u32,
        bonus: u8,
        second: bool,
    ) -> Option<Self> {
        service()?;
        unsafe {
            if actor == 0 || mhgu_sdk::weapon::style::hunter::local() != Some(actor) {
                return None;
            }
            let flags = *((hit + 48) as *const u32);
            let hitzone = if flags & 0x21 == 0 {
                0
            } else {
                let [cut, blunt, shot] = zones(target, *((body + 6) as *const u8))?;
                let [a, b] = *((actor + 11120) as *const [u8; 2]);
                let value = if flags & 1 != 0 {
                    shot
                } else if cut as u32 * a as u32 > blunt as u32 * b as u32 {
                    cut
                } else {
                    blunt
                };
                value.saturating_add(bonus)
            };
            let mut event = Self::local(
                actor,
                target,
                *((body + 8) as *const u8),
                *((hit + 32) as *const [f32; 3]),
                hitzone,
            );
            if second {
                event.source = SWORD;
            }
            Some(event)
        }
    }

    fn publish(self) {
        if let Some(api) = service() {
            (api.report)(&self);
        }
    }
}

// One 176AD0 invocation, including its optional follow-up. The pending value
// lives on the caller's stack, so nested contacts cannot contribute to it.
pub(super) struct ContactNumbers {
    pub merge: bool,
    first: Option<Damage>,
}

impl ContactNumbers {
    pub(super) fn new(merge: bool) -> Self {
        Self { merge, first: None }
    }

    pub(super) fn record(&mut self, mut hit: Damage, extra: u32) {
        if hit.amount == 0 {
            return;
        }
        // Both inputs are post-defense amounts. Keep the full hit when the
        // pursuit is merged, including GU's rounding and minimum damage.
        let split = extra > 0 && extra < hit.amount && crate::menu::separate_numbers(522);
        if split {
            hit.amount -= extra;
        }
        if self.merge && hit.source == [0; 2] {
            self.first = Some(hit);
        } else if let Some(first) = &mut self.first
            && hit.source == SWORD
            && first.part == hit.part
            && first.hunter_slot == hit.hunter_slot
        {
            first.amount += hit.amount;
        } else {
            hit.publish();
        }
        if split {
            Damage {
                amount: extra,
                affinity: 1.,
                elemental_crit: false,
                status_crit: false,
                source: KAIKI,
                ..hit
            }
            .publish();
        }
    }

    pub(super) fn finish(self) {
        if let Some(first) = self.first {
            first.publish();
        }
    }
}

pub(in crate::skills) unsafe fn counter(
    kouryu: bool,
    actor: u32,
    target: u32,
    part: u8,
    zone: u8,
    position: [f32; 3],
    amount: i32,
) {
    let source = if kouryu { KOURYU } else { REFLECT };
    if amount <= 0 || !crate::menu::separate_numbers(source[1] as u16) || service().is_none() {
        return;
    }
    unsafe {
        let impact = zones(target, zone).map_or(0, |row| row[1]);
        let mut event = Damage::local(actor, target, part, position, impact);
        event.source = source;
        event.amount = amount as u32;
        event.publish();
    }
}
