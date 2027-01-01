//! One immutable snapshot per collision frame. The renderer never dereferences a hunter.
use super::{components, futai, garou, katsu};
use core::sync::atomic::{AtomicU8, AtomicU32, Ordering::Relaxed};
use mhgu_sdk::{combat::collision::scene_frames, service, sync::Shared, weapon::style::hunter};

#[derive(Clone, Copy)]
struct Slots {
    icons: Option<&'static AtomicU32>,
    legacy: Option<&'static AtomicU32>,
}

static SLOTS: Shared<Option<Slots>> = Shared::new(None);
static DRUM: AtomicU8 = AtomicU8::new(0);
static AGE: AtomicU8 = AtomicU8::new(3);
static CLOCK: Shared<Clock> = Shared::new(Clock::EMPTY);

pub(super) unsafe fn bind() {
    unsafe { super::ranged_fx::bind() };
    let slots = unsafe {
        Slots {
            icons: service::find(c"adam::SkillHudV1", u32::from_le_bytes(*b"SHD1")),
            legacy: service::find(c"adam::DrumV1", u32::from_le_bytes(*b"DRM1")),
        }
    };
    if slots.icons.is_some() || slots.legacy.is_some() {
        SLOTS.with(|s| *s = Some(slots));
    }
}

// Consumed once, after all skill subscriptions (including party grants) have run.
pub(super) fn drum(rank: u8) {
    DRUM.store(rank, Relaxed);
}

impl Slots {
    fn publish(self, name: u8, status: u8, frame: u8, shield: bool) {
        if let Some(p) = self.legacy {
            p.store(frame as u32, Relaxed);
        }
        if let Some(p) = self.icons {
            p.store(u32::from_le_bytes([name, status, frame, shield as u8]), Relaxed);
        }
    }

    fn clear(self) {
        CLOCK.with(|c| *c = Clock::EMPTY);
        self.publish(0, 0, 0, false);
    }
}

pub(crate) fn expire() {
    let age = AGE.load(Relaxed);
    if age < 3 {
        AGE.store(age + 1, Relaxed);
        if age == 2 {
            super::ranged_fx::clear_hud();
            if let Some(slots) = SLOTS.with(|s| *s) {
                slots.clear();
            }
        }
    }
}

#[derive(Clone, Copy, PartialEq)]
struct Owner {
    actor: u32,
    quest: u32,
    slot: usize,
}

unsafe fn owner() -> Option<Owner> {
    unsafe {
        let actor = hunter::local()?;
        if !components::local(actor)
            || !hunter::is_alive(actor)
            || *((actor + 4) as *const u8) == 0
            || *((actor + 5060) as *const u32) == 0
        {
            return None;
        }
        let world = *((forge::mem::text_addr() + 0x188ad90) as *const u32);
        if world == 0 {
            return None;
        }
        let quest = *((world + 164) as *const u32);
        if quest == 0 {
            return None;
        }
        Some(Owner {
            actor,
            quest,
            slot: crate::menu::slot()?,
        })
    }
}

struct Clock {
    owner: Option<Owner>,
    frames: f32,
    status: u8,
    remaining: f32,
}

impl Clock {
    const EMPTY: Self = Self {
        owner: None,
        frames: 0.,
        status: 0,
        remaining: 0.,
    };

    // 817886C2 has a cursor and its own 20-tick countdown. Only timed gifts
    // enter this list. Upgrading one replaces its original ID in the sort order.
    fn gift(&mut self, dt: f32, [red, blue]: [u8; 2]) -> u8 {
        let active = [blue == 1, red == 1, blue == 2, red == 2];
        let ids = [22, 23, 82, 83];
        let mut list = [0u8; 2];
        let mut n = 0;
        for (id, on) in ids.into_iter().zip(active) {
            if on {
                list[n] = id;
                n += 1;
            }
        }
        let list = &list[..n];
        if list.is_empty() {
            self.status = 0;
            self.remaining = 0.;
        } else if !list.contains(&self.status) {
            self.status = list
                .iter()
                .copied()
                .find(|&id| id > self.status)
                .unwrap_or(list[0]);
            self.remaining = 40.;
        } else {
            self.remaining -= dt % (40. * n as f32);
            while self.remaining <= 0. {
                self.status = if self.status == list[0] {
                    list[n - 1]
                } else {
                    list[0]
                };
                self.remaining += 40.;
            }
        }
        self.status
    }
}

pub(super) unsafe fn tick() {
    let Some(slots) = SLOTS.with(|s| *s) else {
        return;
    };
    let rank = DRUM.swap(0, Relaxed);
    let Some(id) = (unsafe { owner() }) else {
        slots.clear();
        return;
    };
    AGE.store(0, Relaxed);
    let a = id.actor;
    let dt = scene_frames();
    let heroics = unsafe { futai::heroics_icon(a) };
    let wolf = unsafe { garou::icon(a) };
    let gifts = unsafe { katsu::gifts(a) };
    CLOCK.with(|c| {
        if c.owner != Some(id) {
            *c = Clock {
                owner: Some(id),
                ..Clock::EMPTY
            };
        }
        // Vita uses a global u16 30 Hz clock. GU's weapon icon is already
        // present, so it need not occupy a blank interval in the skill cycle.
        c.frames = (c.frames + dt) % 131072.;
        let t = (c.frames as u32) / 2;
        let (drum, frame) = match rank {
            0 => (0, 0),
            1 => (6, 1),
            _ => (7, 2 + (2 * t % 81) as u8),
        };
        let mut list = [0u8; 3];
        let mut n = 0;
        for icon in [if heroics { 1 } else { 0 }, if wolf { 3 } else { 0 }, drum] {
            if icon != 0 {
                list[n] = icon;
                n += 1;
            }
        }
        let name = if n == 0 {
            0
        } else {
            list[(t / 30) as usize % n]
        };
        slots.publish(name, c.gift(dt, gifts), frame, unsafe { super::kouryu::protected(a) });
    });
}
