//! Ranged skill media. Only points, pulses and the active level go over F51D.
use super::events::party::visuals;
use core::sync::atomic::{AtomicU32, Ordering::Relaxed};
use mhgu_sdk::{
    combat::collision::scene_frames,
    service,
    sync::Shared,
    weapon::style::{
        hunter, movement,
        particle::{self, Anchor, Bank},
        sound,
    },
};

pub(super) static AMMO: Bank = Bank::new_async(
    cr"effect\frontier_ammo_save\particles",
    include_bytes!("../../target/skills-fx/ammo_save.bin"),
);
pub(super) static GAP: Bank = Bank::new_async(
    cr"effect\frontier_gap\particles",
    include_bytes!("../../target/skills-fx/gap.bin"),
);
static HEAVY: sound::Bank = sound::Bank::new_async(cr"sound\se\pl\frontier_gap\heavy");
static LIGHT: sound::Bank = sound::Bank::new_async(cr"sound\se\pl\frontier_gap\light");
static BOW: sound::Bank = sound::Bank::new_async(cr"sound\se\pl\frontier_gap\bow");
static HIT: sound::Bank = sound::Bank::new_async(cr"sound\se\pl\frontier_gap\hit");

fn rise_sound(raw: u8) -> Option<&'static sound::Bank> {
    match raw {
        4 => Some(&HEAVY),
        6 => Some(&LIGHT),
        10 => Some(&BOW),
        _ => None,
    }
}

pub(super) unsafe fn preload(raw: u8) {
    unsafe {
        GAP.preload();
        HIT.preload();
        if let Some(s) = rise_sound(raw) {
            s.preload();
        }
    }
}

core::arch::global_asm!(".hidden skills_gap_fx, skills_gap_impact, skills_ammo_fx");

#[inline(never)]
#[unsafe(export_name = "skills_gap_fx")]
pub(super) unsafe extern "C" fn gap(actor: u32, rise: bool) {
    unsafe {
        if !hunter::in_displayed_area(actor) {
            return;
        }
        let Some(parent) = particle::parent(actor) else {
            return;
        };
        let anchor = || Anchor::Joint {
            parent,
            joint: 2,
            offset: Some([0., 10., 0.]),
        };
        if rise {
            GAP.emit(3, anchor());
            if hunter::local() == Some(actor)
                && let Some(sound) = hunter::equipped_weapon(actor).and_then(rise_sound)
            {
                let pos = movement::position(actor);
                if pos.iter().all(|x| x.is_finite()) {
                    sound.play_at(actor, 47, pos);
                }
            }
        }
        GAP.emit(2, anchor());
    }
}

#[inline(never)]
#[unsafe(export_name = "skills_gap_impact")]
pub(super) unsafe extern "C" fn impact(actor: u32, contact: u32) {
    unsafe {
        let point = *((contact + 32) as *const [f32; 3]);
        if point.iter().all(|x| x.is_finite()) {
            if hunter::in_displayed_area(actor) {
                GAP.emit(1, Anchor::World(point, 0));
                HIT.play_at(actor, 101, point);
            }
            visuals::point(actor, 523, 10, point);
        }
    }
}

// 816EFCC4 only selects the alternate precise spark for another heavy bowgun.
// The common ranged hit already plays on the receiving GU client.
pub(super) unsafe fn peer_impact(actor: u32, point: &[f32; 3]) {
    unsafe {
        if hunter::equipped_weapon(actor) == Some(4)
            && hunter::in_displayed_area(actor)
            && point.iter().all(|v| v.is_finite())
        {
            GAP.emit(0, Anchor::World(*point, 0));
        }
    }
}

pub(super) unsafe fn blue(actor: u32, _: u16) {
    unsafe {
        if hunter::in_displayed_area(actor)
            && let Some(parent) = particle::parent(actor)
        {
            AMMO.emit(
                0,
                Anchor::Joint {
                    parent,
                    joint: 2,
                    offset: None,
                },
            );
        }
    }
}

// AMH1 contains no actor pointer. The renderer can be absent or on an older build.
struct Flash {
    output: Option<&'static AtomicU32>,
    seq: u8,
    frames: f32,
    count: u8,
}
static FLASH: Shared<Flash> = Shared::new(Flash {
    output: None,
    seq: 0,
    frames: 0.,
    count: 0,
});

impl Flash {
    fn publish(&self) {
        if let Some(out) = self.output {
            let word = if self.seq == 0 {
                0
            } else {
                u32::from_le_bytes([self.seq, self.frames as u8, self.count, 0])
            };
            out.store(word, Relaxed);
        }
    }
}

pub(super) unsafe fn bind() {
    let output = unsafe { service::find(c"adam::AmmoHudV1", u32::from_le_bytes(*b"AMH1")) };
    FLASH.with(|f| f.output = output);
}

pub(super) fn clear_hud() {
    FLASH.with(|f| {
        f.seq = 0;
        f.publish();
    });
}

pub(super) fn tick() {
    FLASH.with(|f| {
        if f.seq != 0 {
            f.frames += scene_frames();
            if f.frames >= 33. {
                f.seq = 0;
            }
            f.publish();
        }
    });
}

#[inline(never)]
#[unsafe(export_name = "skills_ammo_fx")]
pub(super) unsafe extern "C" fn saved(actor: u32, item: u32) {
    unsafe {
        blue(actor, 0);
        visuals::pulse(actor, 454, true, 0);
        if !FLASH.with(|f| f.output.is_some()) {
            return;
        }
        let (seq, count) = if hunter::equipped_weapon(actor) == Some(10) {
            // 11B3018 and all three bow variants read the active pouch slot.
            let slot = *((actor + 11136) as *const u8);
            let lookup: unsafe extern "C" fn(u32, u32, u32) -> *const u16 =
                core::mem::transmute(forge::mem::text_addr() + 0x287fec);
            let entry = lookup(actor, u32::from(slot), 0);
            if entry.is_null() || u32::from(*entry) != item || *entry.add(1) == 0 {
                return clear_hud();
            }
            let n = *entry.add(1);
            (if n % 10 == 0 { 28 } else { 27 }, n as u8)
        } else {
            (29, *((actor + 11138) as *const u8))
        };
        FLASH.with(|f| {
            f.seq = seq;
            f.frames = 0.;
            f.count = count;
            f.publish();
        });
    }
}
