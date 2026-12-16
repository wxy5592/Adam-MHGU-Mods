//! 74/3. FZ shape 0, the opposite grip 24 and the root-relative guard strike 39.
use super::{get, put};
use mhgu_sdk::weapon::style::{action, particle};

type Point = [f32; 3];

// GU 1696FC calls rHitShape's group getter. Borrow the same rows for this
// expansion only. The hit and resource stay owned by GU.
pub(super) unsafe fn rows(hit: u32, count: u32) -> Option<u32> {
    unsafe {
        let resource = get::<u32>(hit, 132);
        if resource == 0 {
            return None;
        }
        let vt = get::<u32>(resource, 0);
        let lookup: unsafe extern "C" fn(u32, u32) -> u32 =
            core::mem::transmute(get::<u32>(vt, 68));
        let group = lookup(resource, get(hit, 136));
        if group == 0 || get::<u32>(group, 4) != count {
            return None;
        }
        let rows = get::<u32>(group, 8);
        (rows != 0).then_some(rows)
    }
}

// PC mhfdat +D8 selects three capsules for both w00 and w07. Shape 32
// adds 200 only to the distal endpoint. Preserve the GU 0x10000 edge flag.
pub(super) fn straight(level: u32, extended: bool) -> [[Point; 2]; 3] {
    let extra = if extended { 200. } else { 0. };
    let [start, middle, tip, end] = if level == 1 {
        [60., 140., 320., 360. + extra]
    } else {
        [300., 300., 390., 390. + extra]
    };
    [[middle, tip], [start, middle], [tip, end]].map(|pair| pair.map(|z| [0., 0., z]))
}

pub(super) unsafe fn blade(
    actor: u32,
    slot: u32,
    level: u32,
    joint: u32,
    offsets: [[Point; 2]; 3],
) -> Option<Point> {
    unsafe {
        let matrix = get::<[f32; 16]>(particle::joint_matrix(actor, joint)?, 0);
        let world =
            offsets.map(|pair| pair.map(|point| particle::transform_offset(&matrix, point)));
        if !world.iter().flatten().flatten().all(|x| x.is_finite()) {
            return None;
        }
        for i in 0..3 {
            let row = slot + 32 * i;
            if get::<u8>(row, 0) != 2 || get::<f32>(row, 4) != 52. {
                return None;
            }
        }
        for (i, endpoints) in world.into_iter().enumerate() {
            let row = slot + 32 * i as u32;
            put(row, 4, if level == 1 { 52f32 } else { 80f32 });
            put(row, 8, endpoints);
        }
        Some(world[2][1])
    }
}

pub(super) unsafe fn apply(actor: u32, hit: u32, slot: u32, count: u32, level: u32) -> u32 {
    unsafe {
        if get::<u32>(hit, 136) != 0 {
            return count;
        }
        let (group, id) = action::current(actor);
        let action = action::custom_id(group, id);
        if count == 3 && get::<u32>(hit, 132) == get::<u32>(actor, 12700) {
            // Custom state 69 event 17 issues SDT 261. Its weapon grip goes
            // from FZ joint 18 to GU 12. The other slashes use 14 -> 8.
            let joint = if action == Some(69) { 12 } else { 8 };
            let _ = blade(actor, slot, level, joint, straight(level, false));
        } else if count == 1
            && action == Some(68)
            && get::<u8>(slot, 0) == 2
            && get::<f32>(slot, 4) == 200.
        {
            // Event 17 SDT 247. The private guard_counter HTS follows GU's
            // root and yaw. Radiance is a separate world-space effect bank.
            let Some(rows) = rows(hit, 1) else {
                return count;
            };
            let row = get::<u32>(rows, 0);
            if row == 0
                || get::<u16>(row, 0) != 255
                || get::<f32>(row, 24) != 200.
                || get::<f32>(row, 40) != 200.
            {
                return count;
            }
            let z = if level == 1 { 250. } else { 350. };
            let points = [250., 50.].map(|y| particle::world_offset(actor, [0., y, z]).0);
            if points.iter().flatten().all(|x| x.is_finite()) {
                put(slot, 8, points);
            }
        }
        count
    }
}
