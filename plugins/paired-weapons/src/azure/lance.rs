//! 74/2 (184). Only the stock w03 thrust capsules use the tilted type-3
//! axis. The shield (1) and world-space Hunter Art (3) have separate groups.
use super::{get, put};

pub(super) unsafe fn apply(actor: u32, hit: u32, slot: u32, count: u32, level: u32) -> u32 {
    unsafe {
        let stock = get::<u32>(actor, 12700);
        if count != 1
            || !(1..=3).contains(&level)
            || stock == 0
            || get::<u32>(hit, 132) != stock
            || !matches!(get::<u32>(hit, 136), 0 | 2)
            || get::<u8>(slot, 0) != 2
        {
            return count;
        }
        let start = get::<[f32; 3]>(slot, 8);
        let end = get::<[f32; 3]>(slot, 20);
        let radius = get::<f32>(slot, 4);
        // GU 16E9E4 applies (-3.6, 31, 5.4) degrees before the wrist
        // transform. Use the resulting 40..240 segment, not wrist +Z.
        // Vita 81DBE87E resolves node 126. PC shapes 5 and 30 use the
        // same reach changes and the same extreme-long radius ratio.
        let at = |distance: f32| -> [f32; 3] {
            core::array::from_fn(|i| start[i] + (end[i] - start[i]) * ((distance - 40.) / 200.))
        };
        let (a, b, r) = if level == 1 {
            (at(60.), at(300.), radius)
        } else {
            (at(380.), at(440.), radius * (45. / 40.))
        };
        if r.is_finite() && r > 0. && a != b && a.iter().chain(&b).all(|x| x.is_finite()) {
            // Keep GU's own group 2 width and any skill scaling.
            put(slot, 4, r);
            put(slot, 8, a);
            put(slot, 20, b);
        }
        count
    }
}
