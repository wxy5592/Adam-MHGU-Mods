@ Forge jumps directly to one of the 16-byte veneers below. The continuation
@ is a trampoline containing the displaced instructions, never a link return.
.syntax unified
.arm
.fpu neon
.text
.balign 4
.global adam_weapon_veneers
.hidden adam_weapon_veneers
.hidden adam_weapon_dispatch
.type adam_weapon_veneers,%function
adam_weapon_veneers:
.set index,0
.rept 192
    sub sp,sp,#8
    push {r0-r12,lr}
    mov r0,#index
    b .Lenter
    .set index,index+1
.endr
.Lenter:
    vpush {d16-d31}
    vpush {d0-d15}
    mrs r1,apsr
    vmrs r2,fpscr
    push {r1,r2}
    mov r4,sp
    mov r1,sp
    bic sp,sp,#7
    bl adam_weapon_dispatch
    mov sp,r4
    pop {r1,r2}
    vmsr fpscr,r2
    msr APSR_nzcvqg,r1
    vpop {d0-d15}
    vpop {d16-d31}
    pop {r0-r12,lr}
    ldr pc,[sp],#8
.size adam_weapon_veneers,.-adam_weapon_veneers
