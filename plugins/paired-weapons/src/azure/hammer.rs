//! 74/6 (229). Only expand native hammer-head shapes in the current frame.
use super::{get, put};
use mhgu_sdk::weapon::style::particle;

type Point = [f32; 3];

pub(super) unsafe fn apply(actor: u32, hit: u32, slot: u32, count: u32, level: u32) -> u32 {
    unsafe {
        let stock = get::<u32>(actor, 12700);
        if !(1..=3).contains(&level) || stock == 0 || get::<u32>(hit, 132) != stock {
            return count;
        }
        let group = get::<u32>(hit, 136);
        if count != (if group == 4 { 2 } else { 1 })
            || get::<u8>(slot, 0) != (if group == 1 { 1 } else { 2 })
            || (group == 4 && get::<u8>(slot, 32) != 1)
        {
            return count;
        }
        let start = get::<Point>(slot, 8);
        let end = get::<Point>(slot, 20);
        let (a, b) = match group {
            0 | 2 | 3 | 4 | 11 | 15 => {
                // PC shape 3, FZ joint 14 = GU wrist 8. Preserve GU's
                // transverse offset, radius and any active size multiplier.
                let (z0, z1) = match group {
                    3 => (100., 150.),
                    11 => (90., 120.),
                    15 => (60., 150.),
                    _ => (90., 160.),
                };
                let at = |z: f32| -> Point {
                    core::array::from_fn(|i| {
                        start[i] + (end[i] - start[i]) * ((z - z0) / (z1 - z0))
                    })
                };
                if level == 1 {
                    (at(90.), at(220.))
                } else {
                    (at(240.), at(290.))
                }
            }
            1 | 5 => {
                // 81DBF138 places SDT 11's node 127 sphere 200 ahead of
                // the hunter. Longer rows of PC shape 4 switch to joint 14.
                // GU group 5 retains its short vertical companion segment.
                let Some(matrix) = particle::joint_matrix(actor, 8) else {
                    return count;
                };
                let pose = get::<[f32; 16]>(matrix, 0);
                let z = if level == 1 { 190. } else { 260. };
                let a = particle::transform_offset(&pose, [0., 0., z]);
                let b = if group == 1 {
                    a
                } else {
                    core::array::from_fn(|i| a[i] + (end[i] - start[i]))
                };
                (a, b)
            }
            _ => return count,
        };
        if a.iter().chain(&b).all(|x| x.is_finite()) && (group == 1 || a != b) {
            put(slot, 8, a);
            if group != 1 {
                put(slot, 20, b);
            }
            if group == 4 {
                // GU 16EDD4 expands the second type-5 row as a tip sphere.
                put(slot, 32 + 8, b);
            }
        }
        count
    }
}
