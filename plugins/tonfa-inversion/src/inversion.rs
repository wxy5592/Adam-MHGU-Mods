//! Short Tonfa physical rule ported from the supplied tonfa_inversion source.
//! The submitted HTS group is the form at emission, independent of hand or
//! the plugin's load address. Tail burst buildup never enters a blade slot.
const TONFA: u32 = 0x10011;
unsafe fn get<T: Copy>(base: u32, offset: u32) -> T {
    unsafe { ((base + offset) as *const T).read() }
}

pub unsafe extern "C" fn blunt(
    kind: u32,
    scene: u32,
    hit: u32,
    monster: u32,
    part: u32,
    actor: u32,
) -> u32 {
    if kind != TONFA || !matches!(hit.wrapping_sub(actor), 12320 | 12504) {
        return u32::MAX;
    }
    unsafe {
        if get::<u8>(hit, 109) != 1
            || get::<u32>(hit, 48) & 0x20 == 0
            || get::<u32>(hit, 136) != 0
            || get::<u32>(hit, 12) != actor
            || get::<u8>(hit, 16) != 0
        {
            return u32::MAX;
        }
        inverted(scene, hit, monster, get(part, 6)).unwrap_or(u32::MAX)
    }
}

unsafe fn inverted(scene: u32, hit: u32, monster: u32, group: u8) -> Option<u32> {
    unsafe {
        let base = forge::mem::text_addr();
        let call = |offset: u32| {
            let f: unsafe extern "C" fn(u32) -> u32 = core::mem::transmute(base + offset);
            f(monster)
        };
        if call(0x7e11c) != 0 {
            return None;
        }
        let boxes = call(0x710b0);
        let state = get::<u32>(monster, 0x1428);
        let table = get::<u32>(monster, 0);
        if boxes == 0 || state == 0 || table == 0 {
            return None;
        }
        let start = get::<u32>(state, 0x500);
        let disabled: unsafe extern "C" fn(u32, u32) -> u32 =
            core::mem::transmute(get::<u32>(table, 880));
        let attack = get::<u8>(hit, 58);
        let flags = get::<u32>(hit, 48);
        let mut current = None;
        let (mut lo, mut hi) = (255, 0);
        for index in start..256 {
            let row = boxes + 44 * (index - start);
            if get::<u16>(row, 0) == u16::MAX {
                break;
            }
            if !(1..=3).contains(&get::<u8>(scene, 28 + 32 * index))
                || disabled(monster, get::<u16>(row, 12).into()) != 0
            {
                continue;
            }
            let f = get::<u16>(row, 10);
            let allowed = match attack {
                8 | 0x45 => f & 3 != 0,
                9 => f & 0x18 != 0,
                0x25..=0x2f => f & 4 != 0,
                _ => f & 0x152 == 0 && (f & 0x8000 == 0 || (flags & 4 != 0 && call(0xc03b8) != 0)),
            };
            if !allowed {
                continue;
            }
            let id = get::<u8>(row, 6);
            let values = if id < 8 {
                get::<u32>(state, 0x418 + 4 * u32::from(id))
            } else {
                let fallback: unsafe extern "C" fn(u32) -> u32 =
                    core::mem::transmute(get::<u32>(table, 788));
                fallback(monster)
            };
            if values == 0 {
                return None;
            }
            let value = u32::from(get::<u8>(values, 1));
            lo = lo.min(value);
            hi = hi.max(value);
            if id == group {
                current = Some(value)
            }
        }
        Some(hi - current? + lo)
    }
}
