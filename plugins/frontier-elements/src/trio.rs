//! GU 1.4, 00-legacy-monster-bridge 008D8A28. Its +2C54 skips normal
//! hunters and only accepts a state in which GU clears elemental damage.
//! Stay in the existing HXE1 scope and never edit the bridge or a hit.
use super::{AttackInput, ELEMENTS, Elements, Resolution, elements, loadout, service};
use core::sync::atomic::{AtomicU32, Ordering};

unsafe fn read<T: Copy>(base: u32, offset: u32) -> T {
    unsafe { ((base + offset) as *const T).read_unaligned() }
}

// 307C8C is unique to this bridge even if X wraps all the damage and
// panel callbacks. QueryMemory must confirm its RX mapping before reads.
unsafe fn affected_bridge() -> bool {
    let text = forge::mem::text_addr();
    let [op, dest] = unsafe { read::<[u32; 2]>(text, 0x307c8c) };
    let Some(base) = dest.checked_sub(0x34bc) else {
        return false;
    };
    if op != 0xe51ff004 || base == 0 || base & 0xfff != 0 || base.checked_add(0x5000).is_none() {
        return false;
    }
    // Forge images remain resident. Cache only a verified base, and require
    // the same GU detour on every subsequent matching weapon contact.
    static FOUND: AtomicU32 = AtomicU32::new(0);
    if FOUND.load(Ordering::Relaxed) == base {
        return true;
    }
    let mut region = [0u64; 5];
    let result: u32;
    unsafe {
        core::arch::asm!(
            "svc #6",
            inout("r0") region.as_mut_ptr() => result,
            out("r1") _,
            in("r2") base,
            in("r3") 0u32,
            options(nostack),
        );
    }
    if result != 0
        || region[0] != u64::from(base)
        || region[1] != 0x5000
        || region[2] as u32 != 3
        || region[3] as u32 != 5
    {
        return false;
    }
    unsafe {
        if read::<u32>(base, 16) != u32::from_le_bytes(*b"NRO0")
            || read::<[u32; 5]>(base, 0x40)
                != [0x234f276d, 0xf9ce6826, 0x297ff720, 0xb0e681f7, 0xd8dbc1af]
            || read::<[u32; 6]>(base, 0x2c40)
                != [
                    0xe3a01c03, 0xe12fff32, 0xe3500001, 0xe3a01000, 0xe3a00000, 0x1a00001f,
                ]
            || read::<u32>(base, 0x3d78) != 0xebfffb7a
        {
            return false;
        }
    }
    FOUND.store(base, Ordering::Relaxed);
    true
}

unsafe fn rates(actor: u32, hit: u32, class: u16, id: u16, level: u16) -> Option<[u16; 5]> {
    // +5A68: exact EQM1 pairs. +2D00: rates in GU hitzone order
    // (fire, water, ice, thunder, dragon), converted below to HEL1 order.
    let rates = match (class, id) {
        (3, 25100) | (7, 25101) | (9, 25102) | (10, 25103) | (12, 25104) | (17, 25105) => {
            [80u16, 0, 0, 40, 80]
        }
        (2, 25240) | (7, 25242) | (8, 25243) | (9, 25244) | (10, 25245) | (11, 25246) => {
            [70u16, 0, 0, 70, 0]
        }
        _ => return None,
    };
    if level != 1 || !unsafe { affected_bridge() } {
        return None;
    }
    unsafe {
        let eq = read::<u32>(actor, 5060);
        if eq == 0
            || read::<u16>(eq, 834) != 1
            || read::<u8>(hit, 109) != 1
            || read::<u32>(hit, 72) & 0x208000 != 0
            || read::<u32>(actor, 10320) & 0x300 != 0
        {
            return None;
        }
    }
    Some(rates)
}

// HXE1 excludes forwarded hits. HXR1's optional Adam owner borrows this
// read-only query for the two bows, only inside its existing shot scope.
#[repr(C)]
struct TrioArrowV1 {
    rates: unsafe extern "C" fn(contact: u32) -> u32,
}

pub(super) unsafe fn publish() {
    static API: TrioArrowV1 = TrioArrowV1 { rates: arrow };
    unsafe { service::publish(c"adam::TrioArrowV1", u32::from_le_bytes(*b"TAR1"), &API) };
}

unsafe extern "C" fn arrow(hit: u32) -> u32 {
    unsafe {
        if hit == 0
            || read::<u8>(hit, 16) != 2
            || read::<u8>(hit, 110) != 0
            || read::<u8>(hit, 58) == 66
            || read::<u16>(hit, 80) == 0
            || read::<u32>(hit, 72) & (ELEMENTS | 0x20007) != 16
        {
            return 0;
        }
        let actor = read::<u32>(hit, 112);
        if actor == 0 {
            return 0;
        }
        let Some((10, id, level)) = loadout::weapon(actor) else {
            return 0;
        };
        let Some([fire, _, _, dragon, ice]) = rates(actor, hit, 10, id, level) else {
            return 0;
        };
        u32::from_le_bytes([fire as u8, ice as u8, dragon as u8, 0])
    }
}

pub(super) unsafe fn submit(
    r: &Resolution,
    input: &AttackInput,
    class: u16,
    id: u16,
    level: u16,
) -> bool {
    let (actor, hit) = (r.context.actor, r.context.hit);
    if input.amount == 0 || input.elements & ELEMENTS != 16 || r.context.target == 0 {
        return false;
    }
    let Some(rates) = (unsafe { rates(actor, hit, class, id, level) }) else {
        return false;
    };
    unsafe {
        let lookup: unsafe extern "C" fn(u32, u32) -> u32 =
            core::mem::transmute(forge::mem::text_addr() + 0xbab60);
        let row = lookup(r.context.target, u32::from(read::<u8>(r.part, 6)));
        if row == 0 {
            return false;
        }
        let mut out = Elements::default();
        // The bridge rounds the *hitzone* at +3AD0, before GU applies the
        // rolled amount and sharpness. Keep the original live amount once.
        for (i, offset) in [3, 4, 6, 7, 5].into_iter().enumerate() {
            let rate = rates[i];
            if rate == 0 {
                continue;
            }
            let zone = u16::from(read::<u8>(row, offset));
            let rounded = (zone * rate + 50) / 100;
            if zone == 0 || rounded != 0 {
                out.values[i] = input.amount;
                out.weights[i] = if zone == 0 {
                    f32::from(rate) / 100.0
                } else {
                    f32::from(rounded) / f32::from(zone)
                };
            }
        }
        elements::submit(r, &out)
    }
}
