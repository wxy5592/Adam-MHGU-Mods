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

// E690C keeps the current element multiplier in s16 and the input in
// [r8]. E3750 holds the fire resistance subtotal in s26. Adjust before
// GU caps, colors, mealtime effects and special fixed-value overrides.
#[repr(C)]
struct ElementFrame {
    factor: f32,
    s17: u32,
    resist: f32,
    s27: u32,
    r4: u32,
    r7: u32,
    input: *const f32,
    lr: u32,
}

#[unsafe(no_mangle)]
unsafe extern "C" fn skills_equipment_lookup(calc: u32, skill: u32, lr: u32, sp: u32) -> u32 {
    let caller = lr.wrapping_sub(forge::mem::text_addr());
    let original: unsafe extern "C" fn(u32, u32) -> u32 =
        unsafe { core::mem::transmute(EQUIPMENT) };
    let element = matches!(
        (skill, caller),
        (45, 0xe3a90) | (62, 0xe6b48) | (61, 0xe6b7c) | (63, 0xe6bbc)
    );
    let recoil = matches!((skill, caller), (102, 0xe7324) | (103, 0xe7340));
    let load = skill == 137 && matches!(caller, 0xe2310 | 0xe6064 | 0xe743c);
    if skill == 83 || recoil || load
        || element
        || matches!(caller, 0xe2400..=0xe2464 | 0xe2c70 | 0xe2c84 | 0xe2d18 |
        0xe2af0..=0xe2b2c | 0xe3270..=0xe32d4 | 0xe4068..=0xe40b8 | 0xe4474 | 0xe4488 | 0xe44e0)
    {
        let actor = if element {
            let frame = unsafe { &*(sp as *const ElementFrame) };
            if skill == 45 { frame.r7 } else { frame.r4 }
        } else {
            0
        };
        let suppress = Protection::default();
        let grant = Protection::default();
        let rank = Cell::new(0);
        unsafe {
            emit(Event::EquipmentSkill {
                actor,
                rank: &rank,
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
        if recoil && skill == 102 && matches!(rank.get(), 4 | 6) {
            // E7314 saves the raw recoil in r6. Let GU's own -3 branch
            // run once with the excess deducted, before barrel effects
            // and the native 0..11 clamp. Never adjust another caller.
            let base = forge::mem::text_addr();
            if unsafe { ((base + 0xe7314) as *const u32).read() } == 0xe1a06000
                && unsafe { ((base + 0xe732c) as *const u32).read() } == 0xe30f0ffd
            {
                let saved = sp as *mut u32;
                unsafe { saved.write(saved.read().wrapping_sub(rank.get() - 3)) };
                return 1;
            }
        }
        if element && rank.get() > 0 {
            let frame = unsafe { &mut *(sp as *mut ElementFrame) };
            if skill == 45 {
                if rank.get() == 2 {
                    frame.resist += 10.;
                }
                return 1;
            }
            let factor = if rank.get() == 2 { 1.2 } else { 1.1 };
            if skill == 63 {
                // Both positive checks declined. GU will still multiply
                // song and equipment effects, then apply its 1.20 cap.
                frame.factor *= factor;
                return 0;
            }
            if unsafe { original(calc, skill) } == 0 {
                return 0;
            }
            let (native, flat) = if skill == 62 { (1.05, 4.) } else { (1.1, 6.) };
            let value = unsafe { frame.input.read() };
            return u32::from(
                value * (frame.factor * native).min(1.2) + flat
                    >= value * (frame.factor * factor).min(1.2),
            );
        }
        if grant.granted() {
            return 1;
        }
    }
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
    cmp r1,#102
    beq 3f
    cmp r1,#45
    beq 4f
    cmp r1,#61
    blo skills_equipment_lookup
    cmp r1,#63
    bhi skills_equipment_lookup
4:  push {r4,r7,r8,lr}
    vpush {d13}
    vpush {d8}
    mov r3,sp
    bl skills_equipment_lookup
    vpop {d8}
    vpop {d13}
    pop {r4,r7,r8,pc}
3:  push {r6,lr}
    mov r3,sp
    bl skills_equipment_lookup
    pop {r6,pc}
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
