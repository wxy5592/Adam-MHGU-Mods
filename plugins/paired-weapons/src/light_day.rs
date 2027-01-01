//! MHF-Z w05 day 9. Only modify the rolling GU primary shot while its
//! monster collision is being resolved. No edits to the shared shot rows.
use super::{
    combat::{get, put},
    enabled, flavor, sigil_shells, sigils,
};
use mhgu_sdk::{sync::Shared, weapon::style::registry};

#[derive(Clone, Copy)]
struct Band {
    shell: u32,
    serial: u16,
    ordinary: u16,
    precise: u16,
}
static CURRENT: Shared<Option<Band>> = Shared::new(None);

extern "C" fn precise(shell: u32, power: u16) -> u16 {
    // Never dereference a consumer's argument unless the provider has a
    // matching active primary. Reject a retired or repurposed contact.
    let Some(b) = CURRENT.with(|s| *s) else { return 0 };
    if b.shell == shell && b.ordinary == power
        && unsafe { get::<u16>(b.shell, 5032 + 52) } == b.serial
    {
        b.precise
    } else {
        0
    }
}

pub(super) unsafe fn publish() -> bool {
    use flavor::light::DayBand;
    static API: DayBand = DayBand(precise);
    unsafe { API.publish() }
}

// 81DC5E3A selects PC +A70 block +52. The visible GU rate can already
// include a native modifier. Preserve its ratio and its 700 motion cap.
unsafe fn band(shell: u32, serial: u16, base: u16) -> Band {
    let rate = if unsafe { get::<u8>(shell, 5613) } & 0x20 != 0 {
        1.75
    } else if unsafe { get::<u8>(shell, 5611) } & 0x40 != 0 {
        1.70
    } else {
        1.50
    };
    let raw = unsafe { get::<f32>(shell, 5556) };
    let scale = |day: f32| {
        let value = if (raw * rate) as u16 == base {
            raw * (day * (rate / 1.50))
        } else {
            // Already changed by a prior subscriber or pierce falloff.
            f32::from(base) * (day / 1.50)
        };
        (value as u16).min(700).max(base)
    };
    Band { shell, serial, ordinary: scale(1.70), precise: scale(2.14) }
}

unsafe fn primary(hit: u32) -> Option<(u32, u8)> {
    unsafe {
        let shell: u32 = get(hit, 12);
        if shell == 0 || hit.wrapping_sub(shell) != 5032
            || get::<u8>(hit, 109) != 1 || get::<u8>(hit, 110) != 0
            || matches!(get::<u8>(hit, 58), 29 | 66)
            || get::<u32>(hit, 48) & 0x18040 != 0
            || !enabled(flavor::LBG_DAY)
        {
            return None;
        }
        let actor = get(hit, 112);
        if sigils::kind(actor) != Some(6) || registry::selected(6) != Some(19) {
            return None;
        }
        let setup = get(shell, 4972);
        if setup == 0 || get::<u32>(setup, 4) != 42
            || get::<u32>(setup, 12) != actor || get::<u32>(setup, 16) != 0
        {
            return None;
        }
        Some((shell, get(setup, 8)))
    }
}

pub(super) unsafe fn with_shot(hit: u32, resolve: impl FnOnce() -> u32) -> u32 {
    unsafe {
        let Some((shell, id)) = primary(hit) else { return resolve() };
        let serial = get::<u16>(hit, 52);
        if CURRENT.with(|s| s.is_some_and(|b| (b.shell, b.serial) == (shell, serial))) {
            return resolve();
        }
        let power = get::<u16>(hit, 56);
        let amount = get::<u16>(hit, 80);
        let mask = get::<u32>(hit, 72) & 0x20007;
        // Same GU families as E523 and the combat provider's status_round.
        let distance = get::<u8>(hit, 82) == 12 && (1..=700).contains(&power)
            && match id {
                0..=5 | 9..=11 | 43 | 45 | 46 | 67 => true,
                6..=8 => sigil_shells::scatter(shell).is_some(),
                _ => false,
            };
        let status = amount > 0 && match id {
            22..=28 | 71 => matches!(mask, 1 | 2 | 4),
            38 | 44 => mask == 0x20000,
            _ => false,
        };
        if !distance && !status {
            return resolve();
        }
        let current = if distance {
            band(shell, serial, power)
        } else {
            Band { shell, serial, ordinary: power, precise: power }
        };
        let previous = CURRENT.with(|s| s.replace(current));
        if distance {
            put(hit, 56, current.ordinary);
        }
        if status {
            // Vita 816F9D22, feature 9. No scaling of element-only rounds.
            put(hit, 80, (f32::from(amount) * 1.2) as u16);
        }
        let result = resolve();
        CURRENT.with(|s| *s = previous);
        if get::<u32>(hit, 12) == shell && get::<u16>(hit, 52) == serial {
            if distance { put(hit, 56, power); }
            if status { put(hit, 80, amount); }
        }
        result
    }
}
