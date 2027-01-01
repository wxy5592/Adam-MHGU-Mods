//! Modify only the common per-tick multiplier. Never persist a boosted base rate.
use super::{Event, emit};
use core::cell::Cell;

pub(in crate::skills) struct Rate(Cell<f32>);

impl Rate {
    pub(in crate::skills) fn request(&self, factor: f32) {
        self.0.set(self.0.get().max(factor));
    }
}

// A fraction of this step, independent of animation playback and hitstop.
pub(super) unsafe extern "C" fn drawn_travel(actor: u32) -> f32 {
    unsafe {
        if custom_charge(actor) {
            return 0.;
        }
        bonus(actor)
    }
}

pub(in crate::skills) unsafe fn custom_charge(actor: u32) -> bool {
    use mhgu_sdk::weapon::style::action;
    if actor == 0 {
        return false;
    }
    let (group, slot) = unsafe { action::current(actor) };
    action::custom_id(group, slot).is_some_and(|id| {
        matches!(id, 4 | 49) && mhfz_sdk::flavor::hammer::Snapshot::read(actor, id) & 512 != 0
    })
}

// States 4 and 49 have explicit displacement outside 281F00. Ask the same
// subscribers once without counting a second step at the native hook.
pub(super) extern "C" fn hammer_walk(actor: u32) -> f32 {
    unsafe {
        if !custom_charge(actor) {
            return 0.;
        }
        bonus(actor)
    }
}

unsafe fn bonus(actor: u32) -> f32 {
    use mhgu_sdk::weapon::style::{action, hunter};
    unsafe {
        if actor == 0 || hunter::local() != Some(actor) || !action::weapon_drawn(actor)
            || !matches!(action::current(actor), (2, 0 | 16 | 30) | (16, _))
        {
            return 0.;
        }
        let bonus = Rate(Cell::new(0.));
        emit(Event::DrawnTravel { actor, bonus: &bonus });
        bonus.0.get()
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn skills_rate_factor(actor: u32) -> u32 {
    let rate = Rate(Cell::new(1.));
    unsafe { emit(Event::MotionRate { actor, rate: &rate }) };
    rate.0.get().to_bits()
}

// 29BF34: r4 is the hunter, s16 includes hitstop. GU is about to overwrite
// r0 and s0, then BL 53A0F8. Keep the stack aligned and replay movw/add.
core::arch::global_asm!(
    r#"
    .syntax unified
    .arm
    .fpu vfpv3
    .text
    .align 2
    .global skills_rate
    .hidden skills_rate
    .hidden skills_rate_factor
skills_rate:
    push {r0-r3,ip,lr}
    mov r0,r4
    bl skills_rate_factor
    vmov s0,r0
    vmul.f32 s16,s16,s0
    pop {r0-r3,ip,lr}
    ldr ip,2f
1:  ldr pc,[pc,ip]
2:  .word skills_rate_resume - (1b + 8)
    .pushsection .data
    .align 2
    .global skills_rate_resume
    .hidden skills_rate_resume
skills_rate_resume: .word 0
    .popsection
"#,
    options(raw)
);
