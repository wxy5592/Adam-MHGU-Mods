//! Sigil 54 changes the radius of the sound contact only.
//! Vita 81DDBD28: 13/99 and 85/100 use radius 1500, 107..110 use 2250.
//! 81DDB304 applies the same ratio to the separate barrel sound rows.
use super::{
    combat::{get, put},
    enabled, flavor, sigils,
};

pub(super) unsafe fn expand(hit: u32, count: u32) {
    unsafe {
        if count != 1
            || get::<u8>(hit, 16) != 2
            || !matches!(get::<u8>(hit, 58), 43 | 47)
            || get::<u8>(hit, 110) != 0
        {
            return;
        }
        // 4A2790 stores the shell at +12 and the credited hunter at +112.
        // Match both against the still-current setup before checking local gear.
        let shell = get::<u32>(hit, 12);
        let actor = get::<u32>(hit, 112);
        if shell == 0 || actor == 0 || !matches!(hit.wrapping_sub(shell), 5032 | 5216) {
            return;
        }
        let text = forge::mem::text_addr();
        let vt = get::<u32>(shell, 0).wrapping_sub(text);
        let row = get::<u32>(hit, 136);
        let kind = get::<u8>(hit, 58);
        match (vt, hit - shell, kind, row) {
            // 47D434, pl_com_000, HDS 14 (sonic bomb).
            (0x1761d04, 5032, 47, 6) => {}
            // 47E858, pl_w12_001, high-frequency song.
            (0x1762130, 5032, 47, 0 | 1) => {}
            // pl_com_001/004/005. Slot 0 is the damage, slot 1 the sound.
            (0x175ea60, 5216, 43, 1)
            | (0x175ee8c, 5216, 43, 1 | 5)
            | (0x175eff0, 5216, 43, 1 | 3) => {}
            _ => return,
        }
        let setup = get::<u32>(shell, 4972);
        if setup == 0 || get::<u32>(setup, 12) != actor {
            return;
        }
        let Some(weapon) = sigils::kind(actor) else {
            return;
        };
        if weapon > 18
            || (vt == 0x1762130 && weapon != 12)
            || !enabled(flavor::SONIC + u32::from(weapon))
        {
            return;
        }
        let manager = get::<u32>(text, 0x1857830);
        let i = get::<u32>(hit, 28);
        if manager == 0 || i >= 64 || get::<u32>(manager, 10288) != i + 1 {
            return;
        }
        // 1696FC has just expanded a fresh world sphere. Never modify the
        // shared HTS or accumulate the multiplier on later collision passes.
        let sphere = manager + 8240 + 32 * i;
        if get::<u8>(sphere, 0) == 1 {
            put(sphere, 4, get::<f32>(sphere, 4) * 1.5);
        }
    }
}
