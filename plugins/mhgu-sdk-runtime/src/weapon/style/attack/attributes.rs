//! Independent melee contacts may opt into two attributes. GU keeps the
//! status value (or first element) in the original contact. Only the other
//! elemental term needs a different magnitude. See the pre-aa659e2 GU path.
use super::{Candidate, blade_hand, read, set};
use crate::weapon::{inventory, records, style::Entry};
use mhgu_sdk::service::on_game_thread;

const ELEMENTS: u32 = 0x2f0;
const STATUS: u32 = 0x20007;
const CHANNELS: u32 = ELEMENTS | STATUS;
const FLAGS: [u32; 10] = [0, 0x10, 0x20, 0x40, 0x80, 0x200, 2, 4, 1, 0x20000];

#[derive(Clone, Copy)]
pub(super) struct Pair {
    mask: u32,
    index: usize,
    pub(crate) extra: u16,
}

// The shared hitstop call is after all five hitzone lookups and before
// affinity. Do not combine the channels on a build with a different call.
pub(super) unsafe fn combine(actor: u32, hit: u32, entry: &Entry) -> Option<Pair> {
    unsafe {
        let base = forge::mem::text_addr();
        if read::<[u32; 3]>(base, 0x177094) != [0xe1a01006, 0xebffdab2, 0xe28d004c] {
            return None;
        }
        let def = records::display(inventory::actor_equipment(actor))?.definition;
        if !def.options.dual_attributes || def.kind.ranged || !core::ptr::eq(def.entry?, entry) {
            return None;
        }
        let table = read::<u32>(actor, 0);
        if table == 0 {
            return None;
        }
        let getter = read::<u32>(table, 348);
        if getter == 0 {
            return None;
        }
        let stat: unsafe extern "C" fn(u32, u32) -> i32 = core::mem::transmute(getter);
        let [a, b] = def.equipment.elements.map(|e| e.id());
        if stat(actor, 17) != i32::from(a) || stat(actor, 18) != i32::from(b) {
            return None;
        }
        let original = read::<u32>(hit, 72);
        let first = original & CHANNELS;
        let power = read::<u16>(hit, 80);
        if first == 0 {
            if a <= 5 {
                return None;
            }
        } else if first != FLAGS[a as usize] || power == 0 {
            return None;
        }

        // 2B76CC advanced the column once. Explicit lookup of the other
        // channel at that same position never advances the hunter's RNG.
        let query: unsafe extern "C" fn(u32, *mut u64, *mut u16, u32, u32, u32, u32) -> u32 =
            core::mem::transmute(base + 0x2acfb8);
        let mut bits = 0u64;
        let mut value = 0u16;
        query(
            actor,
            &mut bits,
            &mut value,
            1,
            1,
            u32::from(read::<u16>(actor, 9506)),
            u32::from(read::<u8>(actor, 9508).wrapping_sub(1)),
        );
        let second = bits as u32;
        if second != FLAGS[b as usize] || value == 0 {
            return None;
        }
        set(hit, 72, original | second);
        if first == 0 {
            // A primary ailment missed. The secondary element stands alone.
            set(hit, 80, value);
            set(hit, 88, 10u8);
            return None;
        }
        let (extra_flag, extra) = if second & STATUS != 0 {
            set(hit, 80, value);
            (first, power)
        } else {
            (second, value)
        };
        // Offsets in the saved d9..d14 block, in units of s-registers.
        let index = match extra_flag {
            0x80 => 0,  // dragon, s18
            0x10 => 2,  // fire, s20
            0x20 => 6,  // water, s24
            0x200 => 8, // ice, s26
            0x40 => 10, // thunder, s28
            _ => return None,
        };
        Some(Pair {
            mask: first | second,
            index,
            extra,
        })
    }
}

unsafe fn active(actor: u32, hit: u32, target: u32) -> Option<Pair> {
    blade_hand(actor, hit)?;
    let candidate = unsafe { Candidate::find(actor, hit, target) }?;
    let pair = candidate.record.strike?.attributes?;
    // A subscriber can replace the channels for a particular target.
    (unsafe { read::<u32>(hit, 72) } & CHANNELS == pair.mask).then_some(pair)
}

pub(crate) unsafe fn supplemental(actor: u32, hit: u32, target: u32) -> Option<u16> {
    unsafe { active(actor, hit, target) }.map(|p| p.extra)
}

// Called from the existing 16DB68 detour. R5, R6 and R9 belong to GU
// 176AD0 only for this return address. Preserve resisted and suppressed hits.
pub(super) unsafe extern "C" fn adjust(
    actor: u32,
    hit: u32,
    target: u32,
    lr: u32,
    terms: *mut f32,
) {
    if lr != forge::mem::text_addr() + 0x17709c || !on_game_thread() || hit == 0 || actor == 0 {
        return;
    }
    unsafe {
        let mask = read::<u32>(hit, 72) & CHANNELS;
        if let Some(input) = crate::monster::damage::element_terms(actor, hit, target) {
            let common = read::<u16>(hit, 80);
            if common != 0 {
                // GU already applied this hit's motion, sharpness and hitzones.
                // Replace just the magnitude in each of its five live terms.
                for (i, offset) in [2, 6, 10, 0, 8].into_iter().enumerate() {
                    let term = terms.add(offset);
                    *term = (*term / f32::from(common)) * f32::from(input.values[i]) * input.weights[i];
                }
            }
            return;
        }
        if mask.count_ones() != 2 || mask & ELEMENTS == 0 {
            return;
        }
        let Some(pair) = active(actor, hit, target) else {
            return;
        };
        let common = read::<u16>(hit, 80);
        if common == 0 {
            return;
        }
        let extra = crate::monster::damage::extra_element(hit, target).unwrap_or(pair.extra);
        let term = terms.add(pair.index);
        *term = (*term / f32::from(common)) * f32::from(extra);
    }
}
