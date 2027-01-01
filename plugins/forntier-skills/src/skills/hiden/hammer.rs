//! T133, E321. One instant strike per qualifying w02 release.
use super::{Event, Source, equipment};
use crate::skills::buildup::Owner;
use mhfz_sdk::flavor::hammer::Snapshot;
use mhgu_sdk::{
    sync::Shared,
    weapon::style::{action, hunter},
};

pub(super) const SOURCES: &[Source] = &[Source::CollisionStart];

#[derive(Clone, Copy)]
struct State {
    owner: Owner,
    area: u8,
    action: u16,
    step: i32,
    instant: bool,
}

static STATE: Shared<Option<State>> = Shared::new(None);

pub(super) fn changed() {
    if STATE.with(|s| s.take().is_some_and(|p| p.instant)) {
        equipment::request_refresh();
    }
}

// 1175164 includes the slope and aerial transitions in groups 1 and 4.
// Use the pre-release step: a Valor chain can change +13096 after release.
unsafe fn charge_step(actor: u32) -> i32 {
    unsafe {
        let base = forge::mem::text_addr();
        let charging: unsafe extern "C" fn(u32) -> u32 = core::mem::transmute(base + 0x1175164);
        if charging(actor) != 1 {
            return 0;
        }
        let interval: unsafe extern "C" fn(u32) -> i32 = core::mem::transmute(base + 0x1175564);
        interval(actor)
    }
}

// 1825640, 16AC964 and the optional 16AC70C remap, charge >= 2.
// Style 5 caps GU's move at stage one even as the raw timer advances.
fn release(slot: u16) -> bool {
    matches!(slot, 12 | 14 | 16 | 18 | 60..=62 | 74 | 75 | 92 | 93 | 95 |
        112 | 114 | 117 | 119 | 123..=125 | 138 | 141 | 143 | 145 | 147 | 149)
}

fn in_window(timer: f32, step: i32) -> bool {
    if step <= 0 || !(0.0..=999.0).contains(&timer) {
        return false;
    }
    let elapsed = timer as i32;
    // Frontier 811E1008 includes tick six. GU's 53AA70 counts scene
    // frames (two per source tick), independently of render frequency.
    matches!(elapsed / step, 2 | 3) && elapsed % step <= 12
}

#[cfg(skill_fx)]
pub(in crate::skills) unsafe fn play(actor: u32, variant: u16) {
    use mhgu_sdk::weapon::style::{
        movement,
        particle::{self, Anchor},
    };
    if variant != 0 || !unsafe { hunter::in_displayed_area(actor) } {
        return;
    }
    // 81F96C06 joint 2 -> GU 0. Snapshot the world point at release.
    if let Some(matrix) = unsafe { particle::joint_matrix(actor, 0) } {
        let matrix = unsafe { (matrix as *const [f32; 16]).read_unaligned() };
        let point = [matrix[12], matrix[13] + 30., matrix[14]];
        if point.iter().all(|v| v.is_finite()) {
            unsafe { super::BANK.emit(1, Anchor::RotatedWorld(point, [0, movement::yaw(actor), 0])) };
        }
    }
}

unsafe fn advance() {
    let Some(owner) = (unsafe { hunter::local().and_then(|a| Owner::current(a)) }) else {
        changed();
        return;
    };
    let a = owner.actor;
    let area = unsafe { hunter::area(a) };
    let (group, slot) = unsafe { action::current(a) };
    let custom = action::custom_id(group, slot);
    let view = custom.map_or(0, |id| Snapshot::for_slot(a, id));
    let step = if custom.is_some() { 0 } else { unsafe { charge_step(a) } };
    let elapsed = unsafe { *((a + 11124) as *const f32) };
    let (refresh, _flash) = STATE.with(|state| {
        let was = state.is_some_and(|old| old.instant);
        let old = state.filter(|s| s.owner == owner && s.area == area);
        if custom.is_some() {
            // The controller knows the exact 30 Hz charge clock and permitted
            // follow-ups. Accept a release once, only after observing charge
            // on this actor, equipment and area. Never reuse GU +11124.
            let charging = matches!((view & 255).wrapping_sub(1), 3 | 4 | 12..=14 | 29 | 30 | 33 | 42 | 49);
            let ready = old.is_some_and(|s| s.step == -1 || s.instant && s.action >= 0x8000);
            let instant = ready && view & 256 != 0;
            *state = (charging || instant).then_some(State {
                owner,
                area,
                action: slot,
                step: if charging { -1 } else { 0 },
                instant,
            });
            return (was != instant, instant && !was);
        }
        let start = group == 16 && release(slot) && old.is_some_and(|s| in_window(elapsed, s.step));
        let instant = start
            || group == 16
                && old.is_some_and(|s| {
                    // 811E2C3E: the spinning attack can branch into a finisher.
                    s.instant && (s.action == slot || (s.action == 18 && matches!(slot, 19..=21)))
                });
        *state = (instant || step > 0).then_some(State {
            owner,
            area,
            action: slot,
            step,
            instant,
        });
        (was != instant, start)
    });
    if refresh {
        unsafe { equipment::refresh(a) };
    }
    #[cfg(skill_fx)]
    if _flash {
        unsafe {
            play(a, 0);
            crate::skills::events::party::visuals::pulse(a, 321, true, 0);
        }
    }
}

pub(super) unsafe fn apply(event: Event<'_>) {
    match event {
        Event::CollisionStart { .. } => unsafe { advance() },
        Event::Stats { actor, modifiers } => {
            if let Some(s) = STATE.with(|s| *s)
                && s.instant
                && actor == s.owner.actor
                && unsafe { Owner::current(actor) } == Some(s.owner)
                && unsafe { hunter::area(actor) } == s.area
                && unsafe { action::current(actor) } == (16, s.action)
                && action::custom_id(16, s.action)
                    .is_none_or(|id| Snapshot::for_slot(actor, id) & 256 != 0)
            {
                modifiers.post_hiden(130);
            }
        }
        _ => {}
    }
}
