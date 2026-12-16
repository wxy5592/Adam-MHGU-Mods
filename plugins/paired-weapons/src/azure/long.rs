//! 74/4. W07 hands and sheath, including GU's swept tip (HTS kind 5).
use super::{get, great, put};
use mhgu_sdk::{
    sync::Shared,
    weapon::style::{
        hunter,
        remote::{PLAYER_COUNT, Roster},
    },
};

type Point = [f32; 3];

// Shape 33 is authored off-axis. The inner endpoints coincide at extreme
// reach, so uniform scaling of a straight sword cannot describe this group.
fn diagonal(level: u32) -> [[Point; 2]; 3] {
    let [a, b, c, d] = if level == 1 {
        [
            [-30., 10., 60.],
            [-86., 46., 140.],
            [-212., 127., 320.],
            [-240., 145., 360.],
        ]
    } else {
        let base = [-120., 70., 200.];
        let tip = [-183., 110.5, 290.];
        [base, base, tip, tip]
    };
    [[b, c], [a, b], [c, d]]
}

#[derive(Clone, Copy, PartialEq)]
struct Key {
    actor: u32,
    equip: u32,
    area: u8,
    hit: u32,
    serial: u16,
    group: u32,
    level: u32,
}

#[derive(Clone, Copy)]
struct Sample {
    key: Key,
    raw: Point,
    tip: Point,
}

// GU 16DE70 owns actor+12720..12764. Match its previous world point
// without overwriting the native sweep history. Keep both samples since a
// second expansion in the same frame reuses the previous endpoint.
static TIPS: Shared<[[Option<Sample>; 2]; 1 + PLAYER_COUNT]> =
    Shared::new([[None; 2]; 1 + PLAYER_COUNT]);

pub(super) fn leave(actor: u32) {
    TIPS.with(|states| {
        for sample in states.iter_mut().flatten() {
            sample.take_if(|s| s.key.actor == actor);
        }
    });
}

unsafe fn sweep(actor: u32, hit: u32, slot: u32, level: u32, tip: Point) {
    unsafe {
        let kind = get::<u8>(slot, 0);
        let raw = get::<Point>(slot, 8);
        let prior = get::<Point>(slot, 20);
        let key = Key {
            actor,
            equip: get(actor, 5060),
            area: hunter::area(actor),
            hit,
            serial: get(hit, 52),
            group: get(hit, 136),
            level,
        };
        let previous = Roster::current().and_then(|roster| {
            let index = if actor == roster.local() {
                0
            } else {
                1 + roster.peer_index(actor)?
            };
            TIPS.with(|states| {
                let history = &mut states[index];
                let last = history
                    .iter()
                    .flatten()
                    .find(|s| kind == 2 && s.key == key && s.raw == prior)
                    .map(|s| s.tip);
                if history[0].is_none_or(|s| s.key != key || s.raw != raw || s.tip != tip) {
                    history[1] = history[0];
                    history[0] = Some(Sample { key, raw, tip });
                }
                last
            })
        });
        // With no matching prior sample, use a tip sphere for the first
        // frame. Connecting to an old unmodified tip would fill the gap.
        put(slot, 0, if previous.is_some() { 2u8 } else { 1u8 });
        put(slot, 4, if level == 1 { 52f32 } else { 80f32 });
        put(slot, 8, tip);
        put(slot, 20, previous.unwrap_or(tip));
    }
}

pub(super) unsafe fn apply(actor: u32, hit: u32, slot: u32, count: u32, level: u32) -> u32 {
    unsafe {
        let group = get::<u32>(hit, 136);
        let retail = get::<u32>(hit, 132) == get::<u32>(actor, 12700);
        if !matches!((retail, count, group), (true, 4, 0 | 2) | (false, 3, 0)) {
            return count;
        }
        let Some(rows) = great::rows(hit, count) else {
            return count;
        };
        let base = get::<u32>(rows, 0);
        let end = get::<u32>(rows, 8);
        if base == 0 || end == 0 {
            return count;
        }
        let joint = get::<u16>(base, 0);
        let z = get::<f32>(end, 40);
        let offsets = match (joint, retail, group) {
            (8, _, 0) if z == 260. || (!retail && z == 460.) => great::straight(level, z == 460.),
            (12, true, 2) if z == 180. => diagonal(level),
            (12, false, 0) if z == 260. => diagonal(level),
            _ => return count,
        };
        if retail {
            let edge = get::<u32>(rows, 12);
            if edge == 0 || get::<u16>(edge, 4) != 5 || !matches!(get::<u8>(slot, 96), 1 | 2) {
                return count;
            }
        }
        if let Some(tip) = great::blade(actor, slot, level, u32::from(joint), offsets)
            && retail
        {
            sweep(actor, hit, slot + 96, level, tip);
        }
        count
    }
}
