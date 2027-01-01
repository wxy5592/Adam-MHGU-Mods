//! GU w10. Keep the native charge calculation and the coating/status split.
use super::{Event, emit};
use core::cell::Cell;

core::arch::global_asm!(
    r#"
    .syntax unified
    .arm
    .text
    .align 2
    .hidden skills_bow_level
    @ The virtual call has completed. Both ordinary arc sites hold the
    @ hunter in r4 and the computed level in r0. Keep the native spill
    @ slots and feed only the new level to the two displaced instructions.
    .macro arc_level name, offset
    .global \name
    .hidden \name
\name:
    push {r0-r3,ip,lr}
    mov r1, r0
    mov r0, r4
    movw r2, #\offset
    movt r2, #0x11b
    bl skills_bow_level
    str r0, [sp]
    pop {r0-r3,ip,lr}
    ldr ip, 2f
1:  ldr pc, [pc,ip]
2:  .word \name\()_resume - (1b + 8)
    .pushsection .data
    .align 2
    .global \name\()_resume
    .hidden \name\()_resume
\name\()_resume: .word 0
    .popsection
    .endm
    arc_level skills_bow_charge, 0x4e48
    arc_level skills_bow_snapshot, 0x4ec4

    @ 11B7C24 joins all coating cases. r7 is the effective bottle until
    @ the displaced mov replaces it. s22 is raw power, s18 and [sp+28]
    @ are status. The next comparison replaces the incoming flags.
    .global skills_bow_coating
    .hidden skills_bow_coating
    .hidden skills_bow_power
skills_bow_coating:
    cmp r10, #0
    bne 3f
    cmp r9, #4
    beq 3f
    push {r0-r3,ip,lr}
    mov r0,r5
    mov r1,r7
    vmov r2,s22
    bl skills_bow_power
    vmov s22,r0
    pop {r0-r3,ip,lr}
3:  ldr ip,2f
1:  ldr pc,[pc,ip]
2:  .word skills_bow_coating_resume - (1b + 8)
    .pushsection .data
    .align 2
    .global skills_bow_coating_resume
    .hidden skills_bow_coating_resume
skills_bow_coating_resume: .word 0
    .popsection
"#,
    options(raw)
);

#[unsafe(no_mangle)]
unsafe extern "C" fn skills_bow_level(actor: u32, native: u32, caller: u32) -> u32 {
    let level = Cell::new(native);
    unsafe { emit(Event::BowCharge { actor, caller, level: &level }) };
    level.get()
}

#[unsafe(no_mangle)]
unsafe extern "C" fn skills_bow_power(actor: u32, bottle: u32, bits: u32) -> u32 {
    let physical = Cell::new(f32::from_bits(bits));
    unsafe { emit(Event::BowCoating { actor, bottle, physical: &physical }) };
    physical.get().to_bits()
}
