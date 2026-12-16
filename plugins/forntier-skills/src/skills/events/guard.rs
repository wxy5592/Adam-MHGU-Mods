//! GU 1.4 selects one incoming hit per hunter. Observe its two mutually
//! exclusive success branches in 2EE508, after GU and the SDK have agreed.
use super::{Event, emit};
use mhgu_sdk::weapon::style::{action, hunter};

// r9 holds the quest hunter and sp is aligned at both call sites. The
// preceding calls leave VFP temporaries dead. Keep r0 for the Valor test.
// The trampoline replays both displaced ARM words at the original sp.
core::arch::global_asm!(
    r#"
    .syntax unified
    .arm
    .text
    .hidden skills_guarded
    .macro settled name, db
    .align 2
    .global skills_enter_\name
    .hidden skills_enter_\name
skills_enter_\name:
    push {r0-r3,ip,lr}
    .if \db
    cmp r0,#1
    moveq r1,#1
    movne r1,#2
    mov r2,#0
    .else
    mov r1,#0
    ldrb r2,[sp,#51]
    .endif
    mov r0,r9
    bl skills_guarded
    pop {r0-r3,ip,lr}
    ldr ip,2f
1:  ldr pc,[pc,ip]
2:  .word skills_resume_\name - (1b + 8)
    .pushsection .data
    .align 2
    .global skills_resume_\name
    .hidden skills_resume_\name
skills_resume_\name: .word 0
    .popsection
    .endm
    settled guard,0
    settled valor,1
    "#,
    options(raw)
);

#[unsafe(no_mangle)]
unsafe extern "C" fn skills_guarded(actor: u32, branch: u32, just: u32) {
    unsafe {
        if hunter::local() != Some(actor) || !hunter::is_quest(actor) {
            return;
        }
        if branch == 2 {
            // Command 71 also opens an immunity window for Valor sheathing.
            // Consumers may discard pending evades but must not award a block.
            emit(Event::ValorSheathe { actor });
        } else if branch == 0
            || (hunter::equipped_weapon(actor) == Some(11) && action::current(actor) == (16, 82))
        {
            // Original sp+27 is GU's out-parameter for command 77.
            emit(Event::Guard {
                actor,
                just: just != 0,
                dual: branch == 1,
            });
        }
    }
}

// 2F0670 saves r4-r9,r11,lr. At +0x218 the two displaced
// instructions set r0/r1, r4 holds the hunter and r5 the damage pointer.
// On a timed block return through the same epilogue as GU's success path.
// Don't set command 77: that would grant native Just Guard rewards.
core::arch::global_asm!(
    r#"
    .syntax unified
    .arm
    .text
    .align 2
    .global skills_guard_cost
    .hidden skills_guard_cost
    .hidden skills_waive_cost
skills_guard_cost:
    push {r0-r3,ip,lr}
    mov r0,r4
    bl skills_waive_cost
    cmp r0,#0
    pop {r0-r3,ip,lr}
    beq 1f
    mov r0,#0
    str r0,[r5]
    mov r0,#1
    pop {r4-r9,r11,pc}
1:  ldr ip,3f
2:  ldr pc,[pc,ip]
3:  .word skills_cost_resume - (2b + 8)
    .pushsection .data
    .align 2
    .global skills_cost_resume
    .hidden skills_cost_resume
skills_cost_resume: .word 0
    .popsection
    "#,
    options(raw)
);

#[unsafe(no_mangle)]
unsafe extern "C" fn skills_waive_cost(actor: u32) -> u32 {
    let waive = super::Protection::default();
    unsafe {
        emit(Event::GuardCost {
            actor,
            waive: &waive,
        })
    };
    u32::from(waive.granted())
}

use super::Source;
use mhfz_sdk::flavor;

pub(super) unsafe fn defense(actor: u32, source: Source) -> u8 {
    let rank = core::cell::Cell::new(0);
    unsafe {
        emit(Event::Defense {
            actor,
            source,
            rank: &rank,
        })
    };
    rank.get()
}

extern "C" fn boosted(actor: u32) -> bool {
    unsafe { defense(actor, Source::GuardAngle) == 3 }
}

pub(super) unsafe fn publish() {
    static API: flavor::GuardBoost = flavor::GuardBoost(boosted);
    if !unsafe { flavor::publish_guard_boost(&API) } {
        forge::log::prelude::warn!("skills: FGB1 unavailable");
    }
}

pub(super) static mut POWER: *const core::ffi::c_void = core::ptr::null();

pub(super) unsafe extern "C" fn power(actor: u32) -> u32 {
    let original: unsafe extern "C" fn(u32) -> u32 = unsafe { core::mem::transmute(POWER) };
    let value = unsafe { original(actor) };
    // Native 168/169 already reduced impact once. 81744DA0 applies the
    // extra ten only to lance/gunlance, before recoil and stamina selection.
    if value > 1
        && unsafe { defense(actor, Source::GuardPower) == 3 }
        && matches!(unsafe { hunter::equipped_weapon(actor) }, Some(3 | 9))
    {
        value.saturating_sub(10).max(1)
    } else {
        value
    }
}

// After the native hard exclusions, Guard Up and stamina checks. Only
// normalize the local input angle (r8) for an eligible wider cone. GU
// still checks its flag, guard stance and virtual +1428. No actor writes.
#[unsafe(no_mangle)]
unsafe extern "C" fn skills_angle(actor: u32, angle: u32) -> u32 {
    if !boosted(actor) {
        return angle;
    }
    let facing = unsafe { *((actor + 5280) as *const u16) };
    let half = match unsafe { super::super::equipment::local_kind(actor) } {
        Some(3 | 9) if matches!(unsafe { action::current(actor) }, (32, 0 | 1 | 9)) => 32768,
        Some(3 | 9 | 17) => 21845, // 120 degrees
        Some(0 | 1 | 7 | 8 | 14 | 16 | 18) => 18204,
        _ => return angle,
    };
    if (facing.wrapping_sub(angle as u16) as i16).unsigned_abs() <= half {
        u32::from(facing)
    } else {
        angle
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn skills_wyvern_timer(actor: u32) {
    // Native Wyvern Fire only, after the optional art scalar. Do not
    // change overheat, ignition, heat gain or an already-running timer.
    if unsafe { defense(actor, Source::Wyvern) == 3 && hunter::equipped_weapon(actor) == Some(9) } {
        let timer = (actor + 13096) as *mut f32;
        unsafe { timer.write(timer.read() * 0.8) };
    }
}

core::arch::global_asm!(
    r#"
    .syntax unified
    .arm
    .text
    .align 2
    .global skills_guard_angle
    .hidden skills_guard_angle
    .hidden skills_angle
skills_guard_angle:
    push {r0-r3,ip,lr}
    mov r0,r4
    mov r1,r8
    bl skills_angle
    mov r8,r0
    pop {r0-r3,ip,lr}
    ldr ip,2f
1:  ldr pc,[pc,ip]
2:  .word skills_angle_resume - (1b + 8)
    .global skills_wyvern
    .hidden skills_wyvern
    .hidden skills_wyvern_timer
skills_wyvern:
    push {r0-r3,ip,lr}
    vpush {d0-d7}
    mov r0,r4
    bl skills_wyvern_timer
    vpop {d0-d7}
    pop {r0-r3,ip,lr}
    ldr ip,4f
3:  ldr pc,[pc,ip]
4:  .word skills_wyvern_resume - (3b + 8)
    .pushsection .data
    .align 2
    .global skills_angle_resume
    .hidden skills_angle_resume
skills_angle_resume: .word 0
    .global skills_wyvern_resume
    .hidden skills_wyvern_resume
skills_wyvern_resume: .word 0
    .popsection
    "#,
    options(raw)
);
