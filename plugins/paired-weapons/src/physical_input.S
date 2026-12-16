.syntax unified
.arm
.fpu vfpv3
.text
.align 2
.hidden mhgu_prepare_physical
.hidden mhgu_resume_physical
.global mhgu_modifier_physical
.hidden mhgu_modifier_physical
.type mhgu_modifier_physical,%function
mhgu_modifier_physical:
    push {r0-r3,r12,lr}
    vpush {d0-d7}
    sub sp, sp, #24
    str r5, [sp]                @ owner
    str r6, [sp, #4]            @ original physical row
    add r0, sp, #12
    str r0, [sp, #8]            @ local PhysicalInput
    mov r0, r9                  @ collision context
    mov r1, r4                  @ attack
    mov r2, r11                 @ monster
    mov r3, r8                  @ contact record
    bl mhgu_prepare_physical
    cmp r0, #0
    beq 1f
    ldrh r1, [sp, #12]
    add r2, sp, #112            @ incoming stack pointer
    strh r1, [r2, #28]          @ unused bytes before the flag at +31
    add r2, r2, #28
    str r2, [sp, #96]           @ saved r2, the row argument
    cmp r0, #2                  @ magnet: replace row only, keep slash weight
    beq 1f
    @ Route this strike's existing weight to blunt. The game compares
    @ weighted products, so retain the larger weight if both are present.
    ldr r0, [sp, #24]
    ldr r1, [sp, #28]
    cmp r0, r1                  @ both are nonnegative float encodings
    movhi r1, r0
    mov r0, #0
    str r0, [sp, #24]           @ saved s0 and s1
    str r1, [sp, #28]
1:
    bl mhgu_resume_physical
    str r0, [sp, #104]          @ saved r12
    add sp, sp, #24
    vpop {d0-d7}
    pop {r0-r3,r12,lr}
    bx r12                      @ replays both displaced instructions
.size mhgu_modifier_physical, .-mhgu_modifier_physical
