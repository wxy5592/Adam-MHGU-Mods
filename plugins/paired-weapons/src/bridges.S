.syntax unified
.arm
.fpu vfpv3
.text
@ GU 1.4. Leave the first eight bytes available for the existing SDK.
@ Undo exactly the two executed instructions before calling the Rust wrapper.
@ Its original-call stub reconstructs them before entering Forge's trampoline.
.macro resume name
    ldr ip, 2f
1:  ldr pc, [pc, ip]
2:  .word saved_\name - (1b + 8)
    .pushsection .data
    .align 2
    .global saved_\name
    .hidden saved_\name
saved_\name: .word 0
    .popsection
.endm
.macro bridge name, undo, redo
    .align 2
    .global enter_\name
    .hidden enter_\name
    .hidden pair_\name
enter_\name:
    \undo
    b pair_\name
    .global next_\name
    .hidden next_\name
next_\name:
    \redo
    resume \name
.endm
@ Function-entry slots can be exhausted by other mods. Use interior hooks
@ for the equipment controller and collision path.
bridge grid, "add sp,sp,#68; pop {r4-r10,fp,lr}", "push {r4-r10,fp,lr}; sub sp,sp,#68"
bridge confirm, "pop {r4,r5,fp,lr}", "push {r4,r5,fp,lr}; mov r5,r0"
bridge debit, "pop {r4-r7,fp,lr}", "push {r4-r7,fp,lr}; mov r6,r2"
bridge collide, "pop {r4-r10,fp,lr}", "push {r4-r10,fp,lr}; add fp,sp,#28"
bridge critical, "vpop {d8}; pop {r4-r8,lr}", "push {r4-r8,lr}; vpush {d8}"
bridge primary, "add sp,sp,#4; pop {r4-r10,fp,lr}", "push {r4-r10,fp,lr}; sub sp,sp,#4"
bridge alternate, "add sp,sp,#4; pop {r4-r10,fp,lr}", "push {r4-r10,fp,lr}; sub sp,sp,#4"
@ 57F558 follows GU's page-table builder. Reconstruct only the live
@ registers of the tail, which draws the selected page and returns.
bridge details, "mov r0,r6; mov r1,r5; mov r2,r4; add sp,sp,#12; pop {r4-r10,fp,lr}", "push {r4-r10,fp,lr}; sub sp,sp,#12; mov r6,r0; mov r5,r1; mov r4,r2"
bridge mesh, "pop {r4-r8,lr}", "push {r4-r8,lr}; mov r4,r0"
.macro observe name
    .global enter_\name
    .hidden enter_\name
    .hidden pair_\name
enter_\name:
    push {r0-r3,ip,lr}
    mov r0,r4
    bl pair_\name
    pop {r0-r3,ip,lr}
    resume \name
.endm
observe start
observe leave

@ 38AAF8. Successful post-split calculation only. The next instructions
@ consume the local equipment pointer and set the flags again.
.global enter_reward
.hidden enter_reward
.hidden pair_reward
enter_reward:
    push {r0-r3,ip,lr}
    mov r1,r4
    bl pair_reward
    pop {r0-r3,ip,lr}
    resume reward

@ Local names for ELF replay without publishing a Forge service.
.hidden paired_menu
.hidden paired_model
.hidden paired_start
.hidden paired_wear
.hidden paired_changed
.hidden paired_contact
.hidden paired_factors
.hidden paired_native_model
.hidden paired_leave
.hidden paired_affinity

@ 2B76CC (05) and 281EF8 (SnS) retain their original entry slots.
bridge sigil, "add sp,sp,#28; pop {r4-r10,fp,lr}", "push {r4-r10,fp,lr}; sub sp,sp,#28"
@ The shared 281F00 bridge lives in mhfz_sdk::flavor::travel.

@ GU 2E0874. r7 is the carve flag, r1/r2 are the rolled item/count.
.global enter_carve
.hidden enter_carve
.hidden pair_carve
.hidden pair_gather
enter_carve:
    cmp r7,#0
    bne 4f
    push {r0-r3,ip,lr}
    mov r0,r5
    ldr r3,[sp,#36]       @ GU node at original sp+12
    bl pair_gather
    cmp r0,#0
    uxthne r1,r0
    lsrne r2,r0,#16
    strne r1,[sp,#4]
    strne r2,[sp,#8]
    pop {r0-r3,ip,lr}
    b 3f
4:
    cmp r7, #1
    cmpeq r1, #45
    bne 3f
    push {r0-r3,ip,lr}
    mov r0,r5
    bl pair_carve
    cmp r0,#0
    pop {r0-r3,ip,lr}
    movne r2,#2
3:  resume carve

@ 2B8F98 is reached only after the native local wave gesture gate.
@ Reproduce writeback on r5 but do not mutate the hunter's spent flag.
.global enter_balloon
.hidden enter_balloon
.hidden pair_balloon
enter_balloon:
    push {r0-r3,ip,lr}
    mov r0,r4
    bl pair_balloon
    str r0,[sp,#16]
    pop {r0-r3,ip,lr}
    cmp ip,#0
    beq 3f
    ldrb r0,[r5,r0]!
    bx ip
3:  resume balloon

@ 3015F0. The caller's return PC is at sp+28. Preserve GU's r0 literal
@ and fall through untouched on all other inventory calls.
.global enter_ballista
.hidden enter_ballista
.hidden pair_ballista
enter_ballista:
    cmn r2,#1
    cmpeq r3,#0
    bne 3f
    ldr ip,[sp,#32]
    cmp ip,#0
    bne 3f
    push {r0-r3,ip,lr}
    mov r0,r8
    ldr r2,[sp,#52]
    bl pair_ballista
    cmp r0,#0
    pop {r0-r3,ip,lr}
    beq 3f
    mov r0,#7
    add sp,sp,#8
    pop {r4-r8,pc}
3:  resume ballista

bridge azure, "pop {r4-r9,fp,lr}", "push {r4-r9,fp,lr}; add fp,sp,#24"
.hidden azure_level
.global enter_azure_send
.hidden enter_azure_send
.hidden pair_azure_send
enter_azure_send:
    push {r0-r3,ip,lr}
    mov r0,r5
    add r1,sp,#40
    bl pair_azure_send
    pop {r0-r3,ip,lr}
    resume azure_send
.global enter_azure_receive
.hidden enter_azure_receive
.hidden pair_azure_receive
enter_azure_receive:
    push {r0-r3,ip,lr}
    mov r0,r5
    bl pair_azure_receive
    pop {r0-r3,ip,lr}
    resume azure_receive
