//! HXR1 scope around 176AD0, or its legacy entry on an older SDK.
//! Only the producer can consume a private contact.
use super::{Event, emit};
use core::ffi::c_void;
use mhgu_sdk::combat::{collision::Contact, elements, hit::extensions};

pub(in crate::skills) type Dispatch = mhgu_sdk::combat::hit::extensions::Resolve;
pub(super) static mut RESUME: *const c_void = core::ptr::null();

// In the absence of the skill registration NRO, enable only w02 recovery.
// Do not subscribe to any skill events or compete with another HXR1 owner.
pub(crate) unsafe fn hammer_contact() {
    unsafe {
        if RESUME.is_null() && extensions::resolver_available() {
            if let Some(original) = extensions::claim_resolver(hammer_only) {
                RESUME = original as *const c_void;
            } else {
                forge::log::prelude::warn!("frontier-combat: Hammer HXR1 unavailable");
            }
        }
    }
}

unsafe fn hammer_stun(contact: u32, base: u8) -> u8 {
    use mhgu_sdk::weapon::style::hunter;
    unsafe {
        if base == 127 && *((contact + 16) as *const u8) == 0 {
            let actor = *((contact + 12) as *const u32);
            if matches!(contact.wrapping_sub(actor), 12320 | 12504)
                && hunter::local() == Some(actor) && hunter::equipped_weapon(actor) == Some(2)
            {
                return mhfz_sdk::flavor::hammer::Snapshot::resolved_stun(
                    actor, contact, *((contact + 52) as *const u16),
                );
            }
        }
    }
    base
}

unsafe extern "C" fn hammer_only(
    manager: u32, contact: u32, target: u32, point: u32,
    source: u32, center: u32, body: u32, shape: u32,
) -> u32 {
    unsafe {
        let original: Dispatch = core::mem::transmute(RESUME);
        let stun = (contact + 86) as *mut u8;
        let before = stun.read();
        let during = hammer_stun(contact, before);
        if during != before {
            stun.write(during);
        }
        let result = original(manager, contact, target, point, source, center, body, shape);
        if during != before {
            stun.write(before);
        }
        result
    }
}

pub(super) unsafe extern "C" fn hunter_hit(
    manager: u32,
    contact: u32,
    target: u32,
    point: u32,
    source: u32,
    center: u32,
    body: u32,
    shape: u32,
) -> u32 {
    unsafe {
        if super::consume_synthetic(manager, contact, target) {
            return 2;
        }
        // HXE1 has applied all weapon edits to the real contact. Read the
        // resulting mask and amount here, then emit BeforeStrike only once.
        // Both the first strike and its follow-up bypass this owner.
        let original: Dispatch = core::mem::transmute(RESUME);
        let amount = (contact + 80) as *mut u16;
        let saved = amount.read();
        let power = (contact + 56) as *mut u16;
        let base_power = power.read();
        let motion_add = core::cell::Cell::new(0);
        let element_factor = core::cell::Cell::new(1.);
        let factor = core::cell::Cell::new(1.);
        let merge_followup = core::cell::Cell::new(false);
        let phial = if (1..=400).contains(&saved) {
            super::player::status_phial(contact)
        } else {
            None
        };
        let stun_add = core::cell::Cell::new(0);
        let channels = |next: Option<&[u16; 5]>| {
            elements::exchange(hunter_hit, contact, target, body, next)
        };
        let original_terms = channels(None);
        emit(Event::BeforeStrike {
            stun_add: &stun_add,
            contact,
            independent_elements: original_terms.is_some(),
            merge_followup: &merge_followup,
            status_phial: phial.is_some(),
            factor: &factor,
            motion_add: &motion_add,
            element_factor: &element_factor,
        });
        let stun = (contact + 86) as *mut u8;
        let base_stun = stun.read();
        // 168A64, 17AF94 and HXE1 expect signed values. Only GU 177528
        // inside 176AD0 reads unsigned. Restore before any subsequent event.
        let mut during = hammer_stun(contact, base_stun);
        if base_stun < 127 {
            during = base_stun.saturating_add(stun_add.get()).min(127);
        }
        if during != base_stun {
            stun.write(during);
        }
        if motion_add.get() != 0 {
            power.write(
                base_power
                    .saturating_add(motion_add.get())
                    .min(i16::MAX as u16),
            );
        }
        // The extra elemental magnitude is scoped to this HXR1 invocation.
        // A status bonus affects the native slot only. An elemental bonus on
        // a two-element hit applies to both values before independent rounding.
        let dual = original_terms.is_none()
            && (*((contact + 72) as *const u32) & 0x202f7).count_ones() == 2;
        if let Some(values) = original_terms {
            // GU's common amount can hold a successful status roll. Neither
            // that value nor a status bonus is the elemental base.
            if element_factor.get() != 1. {
                channels(Some(&values.map(|v| (f32::from(v) * element_factor.get()) as u16)));
            }
            if factor.get() != 1. && *((contact + 72) as *const u32) & 0x20007 != 0 {
                amount.write(((saved as f32 * factor.get()) as u16).min(400).max(saved));
            }
        } else if element_factor.get() != 1. {
            amount.write((saved as f32 * element_factor.get()) as u16);
            if dual && let Some(extra) = extensions::extra_element(hunter_hit, contact, target, body) {
                extensions::set_extra_element(
                    hunter_hit, contact, target, body, (extra as f32 * element_factor.get()) as u16,
                );
            }
        } else if factor.get() != 1. {
            amount.write(((saved as f32 * factor.get()) as u16).min(400).max(saved));
        }
        // Phials bypass the two stat slots. Convert after the combined
        // multiplier, before the secondary strike scales the same buildup.
        let raw = phial.and_then(|actor| {
            let value = core::cell::Cell::new(amount.read() as i16);
            let attack = core::cell::Cell::new(0);
            emit(Event::StatusValue {
                actor,
                value: &value,
                attack: &attack,
            });
            amount.write(value.get() as u16);
            (attack.get() > 0).then(|| {
                // 176DA8 -> 169548 uses the local action snapshot, not the
                // panel. Expose the bonus only inside GU's damage dispatch.
                let eq = *((actor + 5060) as *const u32);
                let slot = (eq + 800) as *mut i16;
                let base = slot.read();
                (
                    slot,
                    base,
                    (i32::from(base) + attack.get()).min(1600) as i16,
                )
            })
        });
        let adjusted = amount.read() != saved;
        let mut numbers = super::utilities::ContactNumbers::new(merge_followup.get());
        let mut dispatch = |percent| {
            super::ailment::during(contact, target, body, percent, &mut numbers, || {
                if let Some((slot, _, boosted)) = raw {
                    slot.write(boosted);
                }
                let result = original(manager, contact, target, point, source, center, body, shape);
                if let Some((slot, base, _)) = raw {
                    slot.write(base);
                }
                result
            })
        };
        let result = dispatch(100);
        if during != base_stun {
            stun.write(base_stun);
        }
        let through_followup = phial.is_some()
            || (original_terms.is_none() && element_factor.get() != 1.);
        if adjusted && !through_followup {
            amount.write(saved);
        }
        // 169D44 records the accepted monster. Kind 66 only records a touch.
        if Contact::from_raw(contact).is_some_and(|c| c.struck_monster())
            && *((contact + 176) as *const u32) == target
            && *((contact + 58) as *const u8) != 66
        {
            emit(Event::Strike { contact, target });
            // Remain inside the original 170968 report. Use the same contact
            // address for paired blades and the same body and hit position.
            // Call only the GU continuation so this request cannot recurse.
            let scale = core::cell::Cell::new(None);
            emit(Event::FollowUp {
                contact,
                target,
                scale: &scale,
            });
            if let Some(percent @ 1..=100) = scale.get() {
                let record = contact as *mut [u8; 184];
                // Preserve opaque padding as well as GU's first-hit result.
                let saved = record.cast::<core::mem::MaybeUninit<[u8; 184]>>().read();
                let scaled = |v: u16| (u32::from(v) * u32::from(percent) / 100) as u16;
                power.write(scaled(power.read()).max(1));
                if amount.read() != 0 {
                    amount.write(scaled(amount.read()).max(1));
                }
                let restore_extra = if dual {
                    extensions::extra_element(hunter_hit, contact, target, body)
                        .filter(|&extra| extra != 0)
                        .and_then(|extra| extensions::set_extra_element(
                            hunter_hit, contact, target, body, scaled(extra).max(1),
                        ))
                } else {
                    None
                };
                for offset in [86, 89] {
                    let value = (contact + offset) as *mut u8;
                    value.write(scaled(u16::from(value.read())) as u8);
                }
                // 178030 checks bit 27 after the normal cost calculation.
                let flags = (contact + 48) as *mut u32;
                flags.write((flags.read() & !0x1000) | 0x0800_0000);
                ((contact + 176) as *mut u32).write(0);
                ((contact + 180) as *mut u8).write(0);
                let restore_terms = original_terms.and_then(|_| channels(None)).and_then(|values| {
                    channels(Some(&values.map(|v| if v == 0 { 0 } else { scaled(v).max(1) })))
                });
                dispatch(percent);
                if let Some(values) = restore_terms {
                    channels(Some(&values));
                }
                if let Some(extra) = restore_extra {
                    extensions::set_extra_element(hunter_hit, contact, target, body, extra);
                }
                if Contact::from_raw(contact).is_some_and(|c| c.struck_monster())
                    && *((contact + 176) as *const u32) == target
                {
                    emit(Event::Strike { contact, target });
                    trace!("follow-up target={:x} power={}", target, power.read());
                }
                record
                    .cast::<core::mem::MaybeUninit<[u8; 184]>>()
                    .write(saved);
            }
        }
        // Keep the adjusted motion through Strike and scale it once for FollowUp.
        if motion_add.get() != 0 {
            power.write(base_power);
        }
        if adjusted && through_followup {
            amount.write(saved);
        }
        if element_factor.get() != 1. && let Some(values) = original_terms {
            channels(Some(&values));
        }
        numbers.finish();
        result
    }
}
