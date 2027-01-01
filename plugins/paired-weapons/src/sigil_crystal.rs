//! 52/53: independent, truncated physical contribution. Vita 816FB358..74.
//! This is neither a change to weapon raw nor a multiplier on final damage.
use super::{combat::get, enabled, flavor, sigils};
use mhgu_sdk::{sync::Shared, weapon::style::hunter};

// 177500 may rescale physical and element independently before converting
// their sum. Add the separate contribution at 177508, preserving both parts.
// The next VMRS consumes FPSCR even when the callback grants no bonus.
// r5 = hunter, r6 = contact, r9 = monster, fp = BDD. s18 is GU's physical
// ratio (178660 for arrows). sp+38h holds the original BAB60 row.
core::arch::global_asm!(
    r#"
.syntax unified
.arm
.fpu vfpv3
.text
.align 2
.global enter_crystal
.hidden enter_crystal
.hidden pair_crystal
enter_crystal:
    push {r0-r3,ip,lr}
    vpush {d0-d7}
    sub sp,sp,#16
    vmrs ip,fpscr
    str ip,[sp,#8]
    vstr s18,[sp]
    ldr ip,[sp,#160]
    str ip,[sp,#4]
    mov r0,r5
    mov r1,r6
    mov r2,r9
    mov r3,fp
    bl pair_crystal
    ldr ip,[sp,#8]
    vmsr fpscr,ip
    add sp,sp,#16
    vpop {d0-d7}
    cmp r0,#0
    beq 1f
    vmov s2,r0
    vcvt.f32.u32 s2,s2
    vadd.f32 s0,s0,s2
    vcvt.s32.f32 s2,s0
    vcmpe.f32 s0,s4
1:  pop {r0-r3,ip,lr}
    ldr ip,3f
2:  ldr pc,[pc,ip]
3:  .word saved_crystal - (2b + 8)
    .pushsection .data
    .align 2
    .global saved_crystal
    .hidden saved_crystal
saved_crystal: .word 0
    .popsection
"#,
    options(raw)
);

// GU 16DC6C. Equal 100% weights give the better of cut and impact,
// retaining the active monster's hardened state and virtual zone scale.
#[unsafe(naked)]
unsafe extern "C" fn melee_ratio(
    _manager: u32,
    _monster: u32,
    _row: u32,
    _zone: u32,
    _entry: u32,
) -> u32 {
    core::arch::naked_asm!(
        "ldr ip,[sp]",
        "push {{r4,lr}}",
        "sub sp,sp,#16",
        "mov r4,#0",
        "str r4,[sp]",
        "str r3,[sp,#4]",
        "add r3,sp,#8",
        "movt r4,#0x42c8",
        "vmov s0,r4",
        "vmov s1,r4",
        "blx ip",
        "vmov r0,s0",
        "add sp,sp,#16",
        "pop {{r4,pc}}",
    )
}

#[unsafe(naked)]
unsafe extern "C" fn attack(_hit: u32, _entry: u32) -> u32 {
    core::arch::naked_asm!("push {{r4,lr}}", "blx r1", "vmov r0,s0", "pop {{r4,pc}}",)
}

// 178030 may spend the last point of a sharpness color. Keep the color
// that actually struck, never reuse a snapshot for another contact.
#[derive(Clone, Copy)]
struct Edge {
    actor: u32,
    hit: u32,
    serial: u16,
    grade: u32,
}
static EDGE: Shared<Option<Edge>> = Shared::new(None);

pub(super) unsafe fn snapshot(actor: u32, hit: u32) {
    unsafe {
        if actor != 0
            && hit != 0
            && enabled(flavor::SNS_NEUTRAL)
            && sigils::kind(actor) == Some(1)
            && get::<u8>(hit, 16) == 0
            && get::<u32>(hit, 12) == actor
        {
            let edge = Edge {
                actor,
                hit,
                serial: get(hit, 52),
                grade: hunter::sharpness_grade(actor),
            };
            EDGE.with(|e| *e = Some(edge));
        }
    }
}

fn coating(id: u32) -> bool {
    // 11B7AF4. Exhaust (8) retains the ordinary branch.
    matches!(id, 5..=7 | 9)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn pair_crystal(
    actor: u32,
    hit: u32,
    target: u32,
    part: u32,
    ratio: u32,
    row: u32,
) -> u32 {
    unsafe {
        if actor == 0 || hit == 0 || row == 0 || part == 0 || target == 0 {
            return 0;
        }
        let sns = enabled(flavor::SNS_NEUTRAL);
        let bow = enabled(flavor::BOW_NEUTRAL);
        if !sns && !bow {
            return 0;
        }
        let Some(weapon) = sigils::kind(actor) else {
            return 0;
        };
        if !((sns && weapon == 1) || (bow && weapon == 10)) {
            return 0;
        }
        // 2ACFB8 -> 27C708 -> E173C: slot 17 is the intrinsic element/status
        // selector. Check the contact too, including temporary infusions.
        let eq = get::<u32>(actor, 5060);
        if get::<u16>(eq, 834) != 0
            || get::<u32>(hit, 72) & 0x202f7 != 0
            || get::<i16>(hit, 56) <= 0
            || get::<u8>(hit, 109) != 1
        {
            return 0;
        }
        let text = forge::mem::text_addr();
        let flags = get::<u32>(hit, 48);
        let owner = get::<u32>(hit, 12);
        let (scale, rate, raw) = match get::<u8>(hit, 16) {
            0 if owner == actor && weapon == 10 && flags & 1 != 0 => {
                // 86/6 cuts parts using shot hitzones. 816FDC88 forces charge 3.
                let Some((bottle, _)) = super::sigil_cut_arc::shot(actor, hit) else {
                    return 0;
                };
                if coating(bottle) {
                    return 0;
                }
                (
                    f32::from_bits(ratio) * 1.85,
                    1.5,
                    f32::from(get::<i16>(eq, 800)) / 100.,
                )
            }
            0 if owner == actor && flags & 0x20 != 0 => {
                let scale = if weapon == 1 {
                    // PC mhfdat +72C rows 145/146. GU has seven colors.
                    let serial = get::<u16>(hit, 52);
                    let Some(edge) = EDGE.with(|s| {
                        s.take_if(|e| (e.actor, e.hit, e.serial) == (actor, hit, serial))
                    }) else {
                        return 0;
                    };
                    let Some(&scale) =
                        [0.25, 0.5, 0.75, 1., 1.0625, 1.125, 1.15].get(edge.grade as usize)
                    else {
                        return 0;
                    };
                    scale
                } else {
                    // 816FD6EA and 816FDD10: the bow's melee attack.
                    if coating(get(actor, 11128)) {
                        return 0;
                    }
                    1.
                };
                let manager = get::<u32>(text, 0x1857830);
                if manager == 0 {
                    return 0;
                }
                let zone = get::<u8>(part, 6);
                let hz = f32::from_bits(melee_ratio(
                    manager,
                    target,
                    row,
                    zone.into(),
                    text + 0x16dc6c,
                ));
                let raw = f32::from_bits(attack(hit, text + 0x169548));
                (scale * hz, if weapon == 1 { 2.5 } else { 1.5 }, raw)
            }
            2 if weapon == 10
                && owner != 0
                && flags & 1 != 0
                && get::<u8>(hit, 110) == 0
                && get::<u32>(hit, 112) == actor =>
            {
                // The launcher's current coating/charge may already have changed.
                let setup = get::<u32>(owner, 4972);
                if setup == 0 || get::<u32>(setup, 12) != actor {
                    return 0;
                }
                let (bottle, charge) = match get::<u32>(setup, 4) {
                    52 => (28, 17), // 4792FC
                    53 => (44, 48), // 47BE2C
                    _ => return 0,
                };
                if coating(get(setup, bottle)) {
                    return 0;
                }
                let level = get::<u8>(setup, charge);
                // 816FDC8E, PC +660 +234 +40*level, ordinary charges only.
                let Some(&charge) = [0.4, 1., 1.5, 1.85].get(level as usize) else {
                    return 0;
                };
                // 4A2790 sets 02000000, 4788F8/47BECC set bit 0.
                // 169548 can return 1.0 for an arrow whose physical power
                // is already scaled. 816FDCAA always loads hunter raw/100.
                let raw = f32::from(get::<i16>(eq, 800)) / 100.;
                (f32::from_bits(ratio) * charge, 1.5, raw)
            }
            _ => return 0,
        };
        (scale * (raw * rate)) as u32
    }
}
