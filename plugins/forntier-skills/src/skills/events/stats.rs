//! One GU recalculation per panel. Apply the combined contributions once.
use super::{Event, emit};
use core::cell::Cell;

pub(in crate::skills) struct Modifiers {
    attack: Cell<i32>,
    flat: Cell<i16>,
    affinity: Cell<i32>,
    elements: Cell<f32>,
    cap_fire: Cell<bool>,
    status: Cell<f32>,
    process_status: Cell<bool>,
    hiden_factor: Cell<f32>,
    hiden_bonus: Cell<f32>,
    hiden_after: Cell<u16>,
    attack_factor: Cell<f32>,
    included_factor: Cell<f32>,
    defense: Cell<i16>,
}

impl Modifiers {
    // Unlike Heroics, untrained weapon skills can reduce physical attack.
    pub(in crate::skills) fn base_hiden(&self, factor: f32) {
        self.hiden_factor.set(factor);
    }

    // 818300E4 truncates the timed axe/magnet boost before the rank multiplier.
    pub(in crate::skills) fn scale_hiden(&self, factor: f32) {
        self.hiden_bonus.set(factor);
    }

    // 818300E4 and 818390B0 apply the hammer percentage after the rank.
    pub(in crate::skills) fn post_hiden(&self, percent: u16) {
        self.hiden_after.set(percent);
    }

    pub(in crate::skills) fn scale_attack(&self, factor: f32, included: f32) {
        self.attack_factor
            .set(self.attack_factor.get() * factor.max(included));
        self.included_factor.set(included);
    }

    pub(in crate::skills) fn after_multipliers(&self, value: i16) {
        self.flat.set(self.flat.get().saturating_add(value));
    }

    pub(in crate::skills) fn add_defense(&self, amount: i16) {
        self.defense.set(self.defense.get() + amount);
    }

    pub(in crate::skills) fn add_attack(&self, value: i16) {
        self.attack.set(self.attack.get() + i32::from(value));
    }

    pub(in crate::skills) fn add_affinity(&self, points: i16) {
        self.affinity.set(self.affinity.get() + i32::from(points));
    }

    pub(in crate::skills) fn scale_status(&self, factor: f32) {
        self.status.set(self.status.get() * factor);
        self.process_status.set(true);
    }

    pub(in crate::skills) fn scale_elements(&self, factor: f32) {
        self.elements.set(self.elements.get() * factor);
    }

    pub(in crate::skills) fn cap_fire(&self) {
        self.cap_fire.set(true);
    }
}

// E1FE4 recomputes raw (E23C8) and both attributes (E2DB4) before affinity
// (E3FF8). The SDK can independently wrap E1FE4 for equipment traits.
pub(super) unsafe extern "C" fn stats(
    calc: u32,
    actor: u32,
    original: adam_sdk::stats::Original,
) -> u32 {
    unsafe {
        if calc == 0 || actor == 0 {
            return original(calc, actor);
        }
        let modifiers = Modifiers {
            attack: Cell::new(0),
            flat: Cell::new(0),
            affinity: Cell::new(0),
            elements: Cell::new(1.0),
            cap_fire: Cell::new(false),
            status: Cell::new(1.0),
            process_status: Cell::new(false),
            hiden_factor: Cell::new(1.),
            hiden_bonus: Cell::new(1.),
            hiden_after: Cell::new(100),
            attack_factor: Cell::new(1.),
            included_factor: Cell::new(1.),
            defense: Cell::new(0),
        };
        emit(Event::Stats {
            actor,
            modifiers: &modifiers,
        });
        let attack = &modifiers.attack;
        let affinity = modifiers.affinity.get();
        let factor = modifiers.elements.get();
        if modifiers.hiden_factor.get() == 1.
            && modifiers.hiden_bonus.get() == 1.
            && modifiers.hiden_after.get() == 100
            && modifiers.attack_factor.get() == 1.
            && modifiers.defense.get() == 0
            && modifiers.flat.get() == 0
            && attack.get() == 0
            && affinity == 0
            && factor == 1.0
            && !modifiers.cap_fire.get()
            && !modifiers.process_status.get()
        {
            return original(calc, actor);
        }
        let add = |base: i16, delta: i32| {
            (i32::from(base) + delta).clamp(i16::MIN as i32, i16::MAX as i32) as i16
        };

        // Let GU apply its own affinity limit (100 minus the negative share
        // on Chaotic Gore weapons). E3FF8 returns the signed base affinity.
        let base = (calc + 334) as *mut i16;
        let saved = base.read();
        base.write(add(saved, affinity));
        original(calc, actor);
        base.write(saved);

        let value = |offset: u32| ((calc + offset) as *const i16).read();
        let set = |offset: u32, base_offset: u32, color_offset: u32, number: i16| {
            ((calc + offset) as *mut i16).write(number);
            let color = match number.cmp(&value(base_offset)) {
                core::cmp::Ordering::Equal => 0,
                core::cmp::Ordering::Greater => 1,
                core::cmp::Ordering::Less => 2,
            };
            ((calc + color_offset) as *mut u32).write(color);
        };
        if affinity != 0 {
            set(828, 334, 948, value(828));
        }
        // 674880 -> 57F468 -> 26FC24 recalculates a stack copy owned by the
        // same hunter. E2DB4 already supplied its GU values and colors. Exclude
        // the live equipment and paired combat copies even with the same owner.
        let detail = modifiers.process_status.get()
            && calc != *((actor + 5060) as *const u32) + 4
            && super::blade::pause_copy(calc, (&raw const modifiers) as u32)
            && *((calc + 1288) as *const u32) == actor;
        for (offset, base_offset, color_offset) in [(834, 342, 960), (836, 344, 964)] {
            let kind = value(offset - 4);
            // E2DB4 caps at 128, but 203ADC only transports seven bits.
            if modifiers.cap_fire.get() && kind == 1
                && value(offset) == 128 && value(base_offset) < 128
            {
                set(offset, base_offset, color_offset, 127);
            }
            let amount = value(offset);
            let status = (6..=9).contains(&kind) && modifiers.process_status.get();
            if (1..=9).contains(&kind) && amount > 0 && (amount < 127 || status) {
                // 203ADC encodes each amount in 7 bits. Never turn a bonus
                // into zero on the receiving client. Keep GU's larger baselines
                // unless a listener deliberately reduces the buildup.
                let multiplier = if status {
                    modifiers.status.get() * factor
                } else {
                    factor
                };
                let adjusted = Cell::new((f32::from(amount) * multiplier) as i16);
                if status {
                    emit(Event::StatusValue {
                        actor,
                        value: &adjusted,
                        attack,
                    });
                    // Still compute the attack bonus from the converted buildup.
                    if detail {
                        continue;
                    }
                }
                let boosted = adjusted.get().min(127.max(amount));
                if boosted != amount {
                    set(offset, base_offset, color_offset, boosted);
                }
            }
        }
        if modifiers.flat.get() != 0 || attack.get() != 0
            || modifiers.attack_factor.get() != 1.
            || modifiers.hiden_factor.get() != 1.
            || modifiers.hiden_bonus.get() != 1.
            || modifiers.hiden_after.get() != 100
        {
            // Native food may already be folded into the GU raw value,
            // but has never been applied to the E501/E529 contributions.
            let raw = value(826) as f32 / modifiers.included_factor.get() + attack.get() as f32;
            // 81211C9E uses single precision (60 × 1.05f truncates to 62).
            // The subsequent rank and hammer steps use integer percentages.
            let mut scaled = raw * modifiers.attack_factor.get();
            if modifiers.hiden_bonus.get() != 1. {
                scaled = (scaled * modifiers.hiden_bonus.get()) as i32 as f32;
            }
            let rank = modifiers.hiden_factor.get();
            let whole = scaled as i32;
            let result = if rank != 1. && whole as f32 == scaled {
                let percent = (rank * 100. + 0.5) as i32;
                (whole.saturating_mul(percent) / 100).clamp(i16::MIN as i32, i16::MAX as i32) as i16
            } else {
                (scaled * rank) as i16
            };
            let result = (i32::from(result) * i32::from(modifiers.hiden_after.get()) / 100)
                .clamp(i16::MIN as i32, i16::MAX as i32) as i16;
            set(
                826,
                332,
                944,
                result
                    .saturating_add(modifiers.flat.get())
                    .min(1600),
            );
        }
        // E2F50 has rebuilt defense on the main panel. Off-hand copies
        // can run just E23C8 / E2DB4 / E3FF8, so never add to a stale copy.
        if modifiers.defense.get() != 0
            && (calc == *((actor + 5060) as *const u32) + 4
                || super::blade::pause_copy(calc, (&raw const modifiers) as u32))
        {
            let get: unsafe extern "C" fn(u32, u32) -> i32 =
                core::mem::transmute(forge::mem::text_addr() + 0xe0b54);
            let next = value(838).saturating_add(modifiers.defense.get());
            ((calc + 838) as *mut i16).write(next);
            let base = get(calc, 7) as i16;
            ((calc + 968) as *mut u32).write(if next > base {
                1
            } else if next < base {
                2
            } else {
                0
            });
        }
        saved as u32
    }
}

// 178AF4: r8 is the hunter, r4 the contact, r6 the output. GU restores
// d8 on exit. Pass the f32 bits in core registers to avoid ABI ambiguity.
#[unsafe(no_mangle)]
unsafe extern "C" fn skills_critical_value(actor: u32, contact: u32, bits: u32) -> u32 {
    let native = f32::from_bits(bits);
    let multiplier = Cell::new(native);
    let flash = Cell::new(None);
    unsafe {
        emit(Event::PositiveCritical {
            actor,
            contact,
            native,
            flash: &flash,
            multiplier: &multiplier,
        })
    };
    #[cfg(skill_fx)]
    if let Some((effect, code)) = flash.get()
        && unsafe { mhgu_sdk::weapon::style::hunter::local() } == Some(actor)
    {
        // GU can roll again on a temporary copy of this contact. All rolls
        // keep their own multiplier, but only one sends and renders the flash.
        let payload = u32::from(effect) | (u32::from(code) << 16);
        if !mhgu_sdk::combat::affinity::defer_once(actor, critical_flash, payload) {
            unsafe { critical_flash(actor, contact, payload) }
        }
    }
    multiplier.get().to_bits()
}

#[cfg(skill_fx)]
unsafe extern "C" fn critical_flash(actor: u32, contact: u32, payload: u32) {
    // Use the original hit supplied by the SDK. A copied roll's stack frame
    // has already returned when the merged result is available.
    unsafe {
        let point = *((contact + 32) as *const [f32; 3]);
        super::party::visuals::point(actor, payload as u16, (payload >> 16) as u8, point);
        crate::skills::garou::impact(actor, &point);
    }
}

core::arch::global_asm!(
    r#"
    .syntax unified
    .arm
    .text
    .align 2
    .global skills_critical
    .hidden skills_critical
    .hidden skills_critical_value
skills_critical:
    // r6 is only live on a real roll. Early return before the roll
    // leaves r0 with flags lacking bit 1, or the comparison operand.
    cmp r0,#2
    bne 3f
    ldrb ip,[r4,#84]
    cmp ip,#2
    bne 3f
    ldr r2,[r6]
    cmp r2,#0x40000000
    beq 3f
    push {r0-r3,ip,lr}
    mov r0,r8
    mov r1,r4
    bl skills_critical_value
    str r0,[r6]
    pop {r0-r3,ip,lr}
3:  ldr ip,2f
1:  ldr pc,[pc,ip]
2:  .word skills_critical_resume - (1b + 8)
    .pushsection .data
    .align 2
    .global skills_critical_resume
    .hidden skills_critical_resume
skills_critical_resume: .word 0
    .popsection
"#,
    options(raw)
);
