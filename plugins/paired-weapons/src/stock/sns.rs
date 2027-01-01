//! Stock SnS keeps its cursor and action selection. Route wave events and
//! eligible sigil strikes into the existing Adam collision implementation.
use super::{Frame, Site, collision, native_wave, read};
use core::sync::atomic::{AtomicU32, Ordering};
use mhfz_sdk::flavor;
use mhgu_sdk::{
    sync::Shared,
    weapon::style::{
        action, hunter,
        remote::{PLAYER_COUNT, Roster},
    },
};

pub(super) static SITES: &[Site] = &[
    Site::new(0x234, [0xe6ef3071, 0xe3530002], spin),
    Site::new(0x16c, [0xe7e222d5, 0xe7911102], evade),
    Site::new(0x30b4, [0xe20120e0, 0xe79001a2], follow),
    Site::new(0x3334, [0xe5970168, 0xe1a01006], special),
    Site::new(0x224c, [0xe92d4800, 0xe1a0b00d], encode),
    Site::new(0x2168, [0xe92d4c70, 0xe28db010], decode),
    Site::new(0x25ac, [0xe92d48f0, 0xe28db010], peer),
    Site::new(0x79d8, [0xe7941008, 0xe3510000], art),
    Site::new(0x8a4, [0xe5d40130, 0xe3500002], launch),
    Site::new(0x4a74, [0xe92d4ff0, 0xe28db01c], submit),
    Site::new(0x5160, [0xe92d4c70, 0xe28db010], expand),
    Site::new(0x55e8, [0xe92d4ff0, 0xe28db01c], strike),
    Site::new(0x2284, [0xe92d4830, 0xe28db008], exit),
    Site::new(0x35cc, [0xe92d4830, 0xe28db008], exit),
];
static BASE: AtomicU32 = AtomicU32::new(0);
#[derive(Default, Clone, Copy)]
struct Mark {
    actor: u32,
    equipment: u32,
    art: bool,
    sigil: Option<u8>,
}
static MARKS: Shared<[Option<Mark>; PLAYER_COUNT]> = Shared::new([None; PLAYER_COUNT]);

pub(super) unsafe fn ready(base: u32) {
    if unsafe { read::<[u32; 2]>(base, 0x2424) } == [0xe92d4c70, 0xe28db010] {
        BASE.store(base, Ordering::Release);
        unsafe {
            native_wave::publish();
        }
    }
}
pub(crate) unsafe fn live(index: usize, p: u32) -> bool {
    let base = BASE.load(Ordering::Acquire);
    if base == 0 {
        return false;
    }
    let check: unsafe extern "C" fn(usize, u32) -> bool =
        unsafe { core::mem::transmute(base + 0x2424) };
    unsafe { check(index, p) }
}

unsafe fn spin(f: &mut Frame) {
    // The stock MOVWEQ maps spin (2) to vacuum (55). Keep 2 when disabled.
    if f.r[1] as u8 == 2 && !flavor::sns_vacuum() {
        f.r[3] = 2;
        f.pc = f.base + 0x240;
    }
}
// The compiler inlined begin() into these three additional input routes.
fn select(state: &mut u32) {
    if *state == 55 && !flavor::sns_vacuum() {
        *state = 2;
    }
}
unsafe fn evade(f: &mut Frame) {
    select(&mut f.r[5]);
}
unsafe fn follow(f: &mut Frame) {
    select(&mut f.r[1]);
}
unsafe fn special(f: &mut Frame) {
    select(&mut f.r[6]);
}
unsafe fn encode(f: &mut Frame) {
    let (group, slot) = unsafe { action::current(f.r[0]) };
    f.r[0] = if matches!((group, slot), (action::GROUP, 43..=45)) && flavor::sns_vacuum() {
        1
    } else if action::custom_id(group, slot)
        .and_then(collision::sigil)
        .is_some_and(flavor::enabled)
    {
        2
    } else {
        255
    };
    f.pc = f.lr;
}
unsafe fn receive(p: u32, bits: Option<u32>) {
    unsafe {
        let Some(i) = Roster::current().and_then(|r| r.peer_index(p)) else {
            return;
        };
        let equipment = read(p, 5060);
        let (group, slot) = action::current(p);
        let art = bits == Some(1) && matches!((group, slot), (action::GROUP, 43..=45));
        if art || bits.is_none() {
            native_wave::leave(p);
        }
        super::watch_peers();
        let changed = MARKS.with(|marks| {
            let slot_entry = &mut marks[i];
            let old = slot_entry.filter(|m| m.actor == p && m.equipment == equipment);
            let sigil = if bits.is_none() {
                old.and_then(|m| m.sigil)
            } else {
                action::custom_id(group, slot)
                    .filter(|&id| bits == Some(2) && collision::sigil(id).is_some())
            };
            *slot_entry = Some(Mark {
                actor: p,
                equipment,
                art,
                sigil,
            });
            old.is_none()
        });
        if changed {
            collision::reset(i + 1);
        }
    }
}
unsafe fn decode(f: &mut Frame) {
    unsafe {
        receive(f.r[0], Some(f.r[1]));
    }
}
unsafe fn peer(f: &mut Frame) {
    unsafe {
        receive(f.r[0], None);
    }
}
unsafe fn marker(p: u32) -> Option<(usize, Mark)> {
    unsafe {
        let i = Roster::current()?.peer_index(p)?;
        let mark = MARKS.with(|marks| marks[i])?;
        (mark.actor == p && mark.equipment == read(p, 5060)).then_some((i + 1, mark))
    }
}
unsafe fn strike(f: &mut Frame) {
    let [p, state, id, frame, ..] = f.r;
    if !matches!(id as u16,131..=133|180..=182) {
        return;
    }
    let state = state as u8;
    let Some(bit) = collision::sigil(state) else {
        return;
    };
    unsafe {
        let received = marker(p).and_then(|(_, m)| m.sigil);
        if received != Some(state) && !(live(0, p) && flavor::enabled(bit)) {
            return;
        }
        collision::strike(
            p,
            state,
            id as u16,
            f32::from_bits(frame),
            read(f.sp(), 0),
            read::<u8>(f.sp(), 4) != 0,
            received,
        );
        f.pc = f.lr;
    }
}
unsafe fn art(f: &mut Frame) {
    // Here the native PMA cursor was zero before the original call.
    let p = f.r[4];
    let tier = f.r[5];
    unsafe {
        if read::<u32>(p, 12716) != 0 {
            if let Some(i) = native_wave::eligible(p) {
                collision::launch_art(p, i, tier, true);
            } else if hunter::local() == Some(p) {
                if live(0, p) && flavor::sns_vacuum() {
                    collision::launch_art(p, 0, tier, false);
                }
            } else if let Some((i, m)) = marker(p)
                && m.art
                && live(i, p)
            {
                collision::launch_art(p, i, tier, false);
            }
        }
    }
    f.pc = f.base + 0x79b8;
}
unsafe fn launch(f: &mut Frame) {
    // Event 13. Both branches return to the stock event iterator.
    if unsafe { read::<u8>(f.r[4], 0x130) } == 55 && f.r[1] as usize <= PLAYER_COUNT {
        unsafe {
            collision::launch(f.r[10], f.r[1] as usize, super::program::WAVE_POWER);
        }
    }
    f.pc = f.base + 0x75c;
}
unsafe fn submit(f: &mut Frame) {
    unsafe {
        collision::submit_waves(f.r[0]);
    }
    f.pc = f.lr;
}
unsafe fn expand(f: &mut Frame) {
    f.r[0] = unsafe { collision::expand(f.r[0], f.r[1]) };
    f.pc = f.lr;
}
unsafe fn exit(_: &mut Frame) {
    collision::reset(0);
}

pub(super) unsafe fn retire(i: usize, actor: Option<u32>) {
    let departed = MARKS.with(|slots| {
        let Some(m) = slots[i] else {
            return false;
        };
        if actor == Some(m.actor)
            && unsafe {
                hunter::is_quest(m.actor)
                    && hunter::equipped_weapon(m.actor) == Some(1)
                    && read::<u32>(m.actor, 5060) == m.equipment
            }
        {
            return false;
        }
        slots[i] = None;
        true
    });
    if departed {
        collision::reset(i + 1);
    }
}
