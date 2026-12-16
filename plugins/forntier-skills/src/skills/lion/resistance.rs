//! GU 1.4. Only decide whether this contact can demote E529. Never grant
//! immunity, alter HP, clear an earlier demotion or manufacture a guard.
use super::{hunter, read};

pub(super) unsafe fn immune(actor: u32, kind: u8) -> bool {
    unsafe {
        let base = forge::mem::text_addr();
        let fortress = read::<u32>(actor, 10308) & 0x80 != 0;
        // Keep non-reactive contact types (25..29 etc.) out of this exception.
        // They also pass 2F147C with no art active.
        if fortress
            && matches!(kind, 1..=6 | 15 | 16 | 21 | 22 | 31 | 34..=36 | 48 | 49 | 56 | 60..=62 | 72 | 73)
        {
            // 29EDF4 mirrors art 9's active timer (+10196) to this flag.
            // 2EE508 checks for a forced reaction even after 2F147C succeeds.
            let ignores: unsafe extern "C" fn(u32, u32) -> u32 =
                core::mem::transmute(base + 0x2f147c);
            if ignores(actor, u32::from(kind)) == 1 {
                return read::<u32>(actor, 10392) < 50
                    && read::<i32>(actor, 10532) <= 0
                    && read::<i32>(actor, 10540) <= 0
                    && read::<i32>(actor, 10560) <= 0;
            }
        }
        match kind {
            4..=7 => {
                // 2F2874 resolves both standalone and compound wind skills.
                // Wind 7 can become 6, which still staggers without armour.
                let resolve: unsafe extern "C" fn(u32, u32) -> u32 =
                    core::mem::transmute(base + 0x2f2874);
                let remaining = resolve(actor, u32::from(kind));
                remaining == 0 || (fortress && matches!(remaining, 4..=6))
            }
            18 | 19 => hunter::has_skill(actor, 14),
            37..=47 => {
                // Standard roar mode, consume=0. Use the same native query
                // as 2EE508, including E401, without spending item 249.
                let hearing: unsafe extern "C" fn(u32, u32, u32, u32) -> u32 =
                    core::mem::transmute(base + 0x2f1918);
                hearing(actor, u32::from(kind), 0, 0) != 0
            }
            _ => false,
        }
    }
}
