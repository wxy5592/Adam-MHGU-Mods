//! GU 1.4 equipment lookup and negative blade debits.
use super::{Event, Protection, emit};
use core::{cell::Cell, ffi::c_void};

pub(super) static mut EQUIPMENT: *const c_void = core::ptr::null();

// GU 1.4 pause menu borrows a separate cEquip. Match the original weapon
// record in both calls. Read each frame only after checking its return site.
unsafe fn detail_record(lr: u32, sp: u32) -> Option<u32> {
    let base = forge::mem::text_addr();
    let saved = |offset: u32| unsafe { ((sp + offset) as *const u32).read() };
    match lr.wrapping_sub(base) {
        // E1EEC saves 16 bytes, 26FC24 saves 32. Its saved r5 is the
        // record passed to 57F468, before 57F558 or the paired hook.
        0xe1f10 if saved(12) == base + 0x26fc6c && saved(44) == base + 0x57f4e0 => Some(saved(28)),
        // 5859F4 saves 64 bytes including 57F9BC's r4. 26FE08 tail-calls.
        0x585b0c if saved(60) == base + 0x57fa10 => Some(saved(28)),
        _ => None,
    }
}

// 674880 constructs cEquip at sp+16 and passes (0, 0x8000, 0, 0)
// as the last four arguments to 57F468. The SDK can replace the record
// and draw the bar itself, so neither original return site is sufficient.
pub(super) unsafe fn pause_copy(calc: u32, sp: u32) -> bool {
    (20..=0x10000).contains(&calc.wrapping_sub(sp))
        && calc & 3 == 0
        && unsafe { ((calc - 4) as *const u32).read() == forge::mem::text_addr() + 0x1747bb4 }
        && unsafe { ((calc - 20) as *const [u32; 4]).read() == [0, 0x8000, 0, 0] }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn skills_equipment_lookup(calc: u32, skill: u32, lr: u32, sp: u32) -> u32 {
    let caller = lr.wrapping_sub(forge::mem::text_addr());
    if skill == 83
        || matches!(caller, 0xe2400..=0xe2464 | 0xe2c70 | 0xe2c84 | 0xe2d18 |
        0xe2af0..=0xe2b2c | 0xe3270..=0xe32d4 | 0xe4068..=0xe40b8 | 0xe4474 | 0xe4488 | 0xe44e0)
    {
        let suppress = Protection::default();
        let grant = Protection::default();
        unsafe {
            emit(Event::EquipmentSkill {
                calc,
                skill,
                caller,
                suppress: &suppress,
                detail_record: detail_record(lr, sp),
                pause_copy: pause_copy(calc, sp),
                grant: &grant,
            })
        };
        if suppress.granted() {
            return 0;
        }
        if grant.granted() {
            return 1;
        }
    }
    let original: unsafe extern "C" fn(u32, u32) -> u32 =
        unsafe { core::mem::transmute(EQUIPMENT) };
    unsafe { original(calc, skill) }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn skills_adjust_loss(actor: u32, amount: i32, fixed: u32) -> i32 {
    let loss = Cell::new(amount);
    unsafe {
        emit(Event::SharpnessLoss {
            actor,
            loss: &loss,
            fixed: fixed != 0,
        })
    };
    loss.get().clamp(amount, 0)
}

unsafe extern "C" {
    pub(super) fn skills_equipment();
    pub(super) fn skills_wear();
    pub(super) static mut skills_wear_resume: *const c_void;
}

// 2AD2D8: after all actor checks and the SDK/paired hooks, negative r5 only.
// Native 89 (polish) remains first. A waived debit bypasses the minimum loss
// via r6, GU's existing fixed-cost flag. The trampoline restores r0/r1.
core::arch::global_asm!(
    r#"
    .syntax unified
    .arm
    .text
    .align 2
    .global skills_equipment
    .hidden skills_equipment
    .hidden skills_equipment_lookup
skills_equipment:
    mov r2,lr
    mov r3,sp
    b skills_equipment_lookup
    .global skills_wear
    .hidden skills_wear
    .hidden skills_adjust_loss
skills_wear:
    push {r2,r3,ip,lr}
    mov r0,r4
    mov r1,r5
    mov r2,r6
    bl skills_adjust_loss
    movs r5,r0
    moveq r6,#1
    pop {r2,r3,ip,lr}
    ldr ip,2f
1:  ldr pc,[pc,ip]
2:  .word skills_wear_resume - (1b + 8)
    .pushsection .data
    .align 2
    .global skills_wear_resume
    .hidden skills_wear_resume
skills_wear_resume: .word 0
    .popsection
"#,
    options(raw)
);
