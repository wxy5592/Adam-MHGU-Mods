//! 74/5, 228. w11 and the Extreme strike templates share GU's wrist groups.
use super::{get, put};

#[derive(Clone, Copy, Default)]
struct Blade {
    start: [f32; 3],
    end: [f32; 3],
}

pub(super) unsafe fn apply(actor: u32, hit: u32, slot: u32, count: u32, level: u32) -> u32 {
    unsafe {
        let group = get::<u32>(hit, 136);
        let hands = match (group, count) {
            (0 | 1 | 3 | 4, 2) => 1,
            (2, 4) => 2,
            _ => return count, // Separate art and world volumes.
        };
        if level == 0 || get::<u32>(hit, 132) != get::<u32>(actor, 12700) {
            return count;
        }
        // PC selectors 9/10/11 and 34/35, length codes 3 and 4. GU
        // 2B7240 picks 0/1 via HDP 1/2 and 3/4 via HDP 62/61.
        let start = if level == 1 { 30. } else { 180. };
        let end = match (group, level) {
            (3 | 4, _) => 210.,
            (_, 1) => 140.,
            _ => 200.,
        };
        let mut blades = [Blade::default(); 2];
        for i in 0..hands {
            let capsule = slot + i * 32;
            let tip = capsule + hands * 32;
            // Both GU blades are asymmetric. Normalize against each original
            // local interval before projecting FZ's endpoints into world space.
            let (radius, offset, length) = match (group, i) {
                (0 | 2, 0) => (49., 30., 50.),
                (1 | 2, _) => (53., 0., 40.),
                (3, _) => (60., 30., 80.),
                _ => (60., 0., 70.),
            };
            if get::<u8>(capsule, 0) != 2
                || !matches!(get::<u8>(tip, 0), 1 | 2)
                || get::<f32>(capsule, 4) != radius
                || get::<f32>(tip, 4) != radius
            {
                return count;
            }
            let a = get::<[f32; 3]>(capsule, 8);
            let b = get::<[f32; 3]>(capsule, 20);
            let at = |z: f32| -> [f32; 3] {
                core::array::from_fn(|j| a[j] + (b[j] - a[j]) * ((z - offset) / length))
            };
            let blade = Blade {
                start: at(start),
                end: at(end),
            };
            if a == b || !blade.start.iter().chain(&blade.end).all(|v| v.is_finite()) {
                return count;
            }
            blades[i as usize] = blade;
        }
        // GU 16DE70 type 5 can sweep back to a cached stock tip (actor
        // +12736/+12752). Keep its slot inside the new capsule instead, so
        // the cached point cannot fill the gap at extreme reach. Do not touch
        // GU's history or the shared HTS, even across a mid-action toggle.
        for i in 0..hands {
            let capsule = slot + i * 32;
            let tip = capsule + hands * 32;
            let blade = blades[i as usize];
            put(capsule, 4, 49f32);
            put(capsule, 8, blade.start);
            put(capsule, 20, blade.end);
            put(tip, 0, 1u8);
            put(tip, 4, 49f32);
            put(tip, 8, blade.end);
            put(tip, 20, blade.end);
        }
        count
    }
}
