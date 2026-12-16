//! T137 E337. Stats and the E457 distance grant live in hiden.
use super::{Event, Source, equipment};
use mhgu_sdk::weapon::style::{action::melee::BLADE_CONTACT_OFFSETS, hunter};

pub(super) const SOURCES: &[Source] = &[Source::HandAttack, Source::Contact];

pub(super) fn changed() {}

// 470E70 and wbc.arc pl_w04_000_hitNNN. Match the projectile's setup ID
// against the HDS element, including both levels of piercing elemental ammo.
fn elemental(ammo: u8, flags: u32) -> bool {
    matches!(
        (ammo, flags),
        (15 | 50 | 55 | 56, 16)
            | (16 | 51 | 57 | 58, 32)
            | (17 | 52 | 59 | 60, 64)
            | (18 | 53 | 61 | 62, 512)
            | (19 | 54, 128)
    )
}

pub(super) unsafe fn apply(event: Event<'_>) {
    unsafe {
        let Some(local) = hunter::local() else { return };
        if !hunter::is_quest(local) || !hunter::is_alive(local) {
            return;
        }
        match event {
            Event::WeaponAttack {
                actor,
                contact,
                row,
            } if actor == local
                && BLADE_CONTACT_OFFSETS.contains(&contact.wrapping_sub(actor))
                && *((contact + 109) as *const u8) == 1 =>
            {
                // 81DBED4A assigns 15, it does not add 15. The two GU w04
                // strikes already have 15 before native skills. Keep higher KO.
                let hdp = *((actor + 12696) as *const u32);
                if hdp != 0 {
                    let base = *((hdp + 104) as *const u32);
                    if base != 0 && matches!(row.wrapping_sub(base), 56 | 112) {
                        let stun = (contact + 86) as *mut u8;
                        stun.write(stun.read().max(15));
                    }
                }
            }
            Event::BeforeStrike {
                contact,
                stun_add,
                factor,
                ..
            } if *((contact + 109) as *const u8) == 1
                && *((contact + 110) as *const u8) == 0
                && *((contact + 112) as *const u32) == local =>
            {
                let Some(setup) = equipment::setup(local, contact, 42) else {
                    return;
                };
                let ammo = *((setup + 8) as *const u8);
                let flags = *((contact + 72) as *const u32);
                match *((contact + 58) as *const u8) {
                    1 if elemental(ammo, flags) => {
                        // 81DC5FAE: combine with E529 before truncation.
                        factor.set(factor.get() * 1.3);
                    }
                    // 4718CC also treats 68's child projectile 79 as Crag.
                    // Only the explosion carries HDS type 2 and fire.
                    2 if matches!(ammo, 9..=11 | 79) && flags == 16 => {
                        stun_add.set(stun_add.get().saturating_add(5));
                    }
                    _ => {}
                }
            }
            _ => {}
        }
    }
}
