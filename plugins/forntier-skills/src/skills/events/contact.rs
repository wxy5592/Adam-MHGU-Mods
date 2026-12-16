//! Native 176AD0 dispatch. Only the producer can consume a private contact.
use super::{Event, emit};
use core::ffi::c_void;
use mhgu_sdk::combat::collision::Contact;

pub(in crate::skills) type Dispatch =
    unsafe extern "C" fn(u32, u32, u32, u32, u32, u32, u32, u32) -> u32;
pub(super) static mut RESUME: *const c_void = core::ptr::null();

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
        emit(Event::BeforeStrike {
            stun_add: &stun_add,
            contact,
            merge_followup: &merge_followup,
            status_phial: phial.is_some(),
            factor: &factor,
            motion_add: &motion_add,
            element_factor: &element_factor,
        });
        let stun = (contact + 86) as *mut u8;
        let base_stun = stun.read();
        if stun_add.get() != 0 && base_stun < 127 {
            stun.write(base_stun.saturating_add(stun_add.get()).min(127));
        }
        if motion_add.get() != 0 {
            power.write(
                base_power
                    .saturating_add(motion_add.get())
                    .min(i16::MAX as u16),
            );
        }
        if element_factor.get() != 1. {
            amount.write((saved as f32 * element_factor.get()) as u16);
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
            super::ailment::during(contact, target, percent, &mut numbers, || {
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
        if stun_add.get() != 0 && base_stun < 127 {
            stun.write(base_stun);
        }
        let through_followup = phial.is_some() || element_factor.get() != 1.;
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
                for offset in [86, 89] {
                    let value = (contact + offset) as *mut u8;
                    value.write(scaled(u16::from(value.read())) as u8);
                }
                // 178030 checks bit 27 after the normal cost calculation.
                let flags = (contact + 48) as *mut u32;
                flags.write((flags.read() & !0x1000) | 0x0800_0000);
                ((contact + 176) as *mut u32).write(0);
                ((contact + 180) as *mut u8).write(0);
                dispatch(percent);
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
        numbers.finish();
        result
    }
}
