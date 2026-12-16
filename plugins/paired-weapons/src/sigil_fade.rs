//! 58/3. Native w07 two-stage fade slashes only.
use super::{combat::get, enabled, flavor, sigils};
use mhfz_sdk::combat::evade_bonus_frames;
use mhgu_sdk::{
    sync::Shared,
    weapon::style::{action, movement},
};

// 119AA60 pushes r4..r6,lr then subtracts 8. Undo and replay that
// prologue around our wrapper. The 119AA68 trampoline restores
// E1A04000, E1A05001 (mov r4,r0 / mov r5,r1).
core::arch::global_asm!(
    r#"
.syntax unified
.arm
.text
.align 2
.global enter_fade
.hidden enter_fade
.hidden pair_fade
enter_fade:
    add sp,sp,#8
    pop {r4-r6,lr}
    b pair_fade
.global next_fade
.hidden next_fade
next_fade:
    push {r4-r6,lr}
    sub sp,sp,#8
    ldr ip,2f
1:  ldr pc,[pc,ip]
2:  .word saved_fade - (1b + 8)
    .pushsection .data
    .align 2
    .global saved_fade
    .hidden saved_fade
saved_fade: .word 0
    .popsection
"#,
    options(raw)
);

unsafe extern "C" {
    fn next_fade(actor: u32, variant: u32) -> u32;
}

#[derive(Clone, Copy)]
struct Fade {
    actor: u32,
    slot: u16,
    issuing: bool,
}
static PAID: Shared<Option<Fade>> = Shared::new(None);

pub(super) fn leave(actor: u32) {
    PAID.with(|s| {
        s.take_if(|f| f.actor == actor);
    });
}

// Called only for a verified native w07 HDP 7 by the 2B76D4 contact hook.
pub(super) unsafe fn consume(actor: u32) -> bool {
    unsafe {
        let current = action::current(actor);
        PAID.with(|s| {
            s.take_if(|f| {
                f.issuing && f.actor == actor && current == (16, f.slot) && get::<u8>(actor, 5) == 2
            })
            .is_some()
        })
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn pair_fade(actor: u32, variant: u32) -> u32 {
    unsafe {
        let (group, slot) = action::current(actor);
        // 11998B0 -> 119AA60. Match both the lead clip and the follow-up
        // frame in 182624C/1826444. Never infer the action from HDP 7 alone.
        let matched = group == 16
            && match variant {
                1..=6 => u32::from(slot) == 8 + variant,
                15..=19 => u32::from(slot) == 127 + variant,
                _ => false,
            };
        if !matched || sigils::kind(actor) != Some(7) || !enabled(flavor::LS_FADE) {
            leave(actor);
            return next_fade(actor, variant);
        }
        match get::<u8>(actor, 5) {
            0 => {
                leave(actor);
                // 811F7126 calls 817C426E *before* requesting the lead
                // animation. Waiting for the contact would miss the step.
                if movement::has_evade_stamina(actor, 150f32.next_up()) {
                    movement::grant_evade_invulnerability(actor, 14. + evade_bonus_frames(actor));
                    movement::spend_stamina(actor, 150., 300.);
                    PAID.with(|s| {
                        *s = Some(Fade {
                            actor,
                            slot,
                            issuing: false,
                        })
                    });
                }
            }
            1 => {
                PAID.with(|s| {
                    if let Some(f) = s.as_mut().filter(|f| f.actor == actor && f.slot == slot) {
                        f.issuing = true;
                    }
                });
            }
            _ => leave(actor),
        }
        let result = next_fade(actor, variant);
        if get::<u8>(actor, 5) == 1 && action::current(actor) == (group, slot) {
            PAID.with(|s| {
                if let Some(f) = s.as_mut().filter(|f| f.actor == actor) {
                    f.issuing = false;
                }
            });
        } else {
            leave(actor);
        }
        result
    }
}
