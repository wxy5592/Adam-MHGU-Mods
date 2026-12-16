//! T135 / E329. Keep all costs and input decisions on GU's own path.
use super::{Event, Source};
use mhgu_sdk::{
    sync::Shared,
    weapon::style::{action, hunter},
};

pub(super) const SOURCES: &[Source] = &[
    Source::LanceStep,
    Source::Health,
    Source::HandAttack,
    Source::Contact,
];

// Only the second hop may grant one extra transition. Starting a fresh
// chain, a long hop or reaching the fourth always consumes that permission.
static SECOND: Shared<Option<u32>> = Shared::new(None);
static FINISH: Shared<Option<(u32, u16)>> = Shared::new(None);

pub(super) fn changed() {
    SECOND.with(|s| *s = None);
    FINISH.with(|s| *s = None);
}

#[cfg(skill_fx)]
pub(in crate::skills) unsafe fn play(actor: u32, variant: u16) {
    use mhgu_sdk::weapon::style::particle::{self, Anchor, Bank};
    const ROUTES: &[u8] = include_bytes!(concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/target/skills-fx/hiden.bin"
    ));
    static BANK: Bank = Bank::new(cr"effect\frontier_hiden\particles", ROUTES);
    if variant != 0 || !unsafe { hunter::in_displayed_area(actor) } {
        return;
    }
    // 811E72A8 takes shape 5's end + radius along its axis. GU w03
    // 16E9E4 rotates the thrust capsule relative to wrist 8.
    let Some(matrix) = (unsafe { particle::joint_matrix(actor, 8) }) else {
        return;
    };
    let matrix = unsafe { (matrix as *const [f32; 16]).read_unaligned() };
    let tip = particle::transform_offset(
        &matrix,
        [0.5058174, 0.11075161, 0.8555015].map(|v| v * 280.),
    );
    let [x, y, z] = core::array::from_fn(|i| tip[i] - matrix[12 + i]);
    if !tip.iter().all(|v| v.is_finite()) || x * x + y * y + z * z < 1. {
        return;
    }
    let angle = |a: f32| (a * (65536. / core::f32::consts::TAU)) as i32 as u16;
    let pitch = angle(libm::atan2f(-y, libm::sqrtf(x * x + z * z)));
    let yaw = angle(libm::atan2f(x, z));
    unsafe { BANK.emit(2, Anchor::RotatedWorld(tip, [pitch, yaw, 0])) };
}

unsafe fn finisher(actor: u32, row: u32) -> bool {
    unsafe {
        let hdp = *((actor + 12696) as *const u32);
        if hdp == 0 {
            return false;
        }
        let base = *((hdp + 104) as *const u32);
        let index = match action::current(actor) {
            (16, 6) => 8,
            (16, 51) => 19,
            (16, 102 | 103) => 33,
            _ => return false,
        };
        base != 0 && row.wrapping_sub(base) == 56 * index
    }
}

pub(super) unsafe fn apply(event: Event<'_>) {
    unsafe {
        let Some(local) = hunter::local() else { return };
        if !hunter::is_quest(local) || !hunter::is_alive(local) {
            return;
        }
        match event {
            Event::LanceStep {
                actor,
                stage,
                special,
                direction,
            } if actor == local => {
                SECOND.with(|s| {
                    let armed = s.take() == Some(actor);
                    if special == 0 && direction <= 2 {
                        match stage.get() {
                            1 => *s = Some(actor),
                            2 if armed => stage.set(1),
                            _ => {}
                        }
                    }
                });
            }
            Event::GuardChip { actor, cancel } if actor == local => cancel.grant(),
            Event::WeaponAttack {
                actor,
                contact,
                row,
            } if actor == local && contact == actor + 12320 => {
                let id = (actor, *((contact + 52) as *const u16));
                let valid = finisher(actor, row);
                FINISH.with(|s| *s = valid.then_some(id));
                #[cfg(skill_fx)]
                if valid {
                    play(actor, 0);
                    crate::skills::events::party::visuals::pulse(actor, 329, true, 0);
                }
            }
            Event::BeforeStrike {
                contact,
                motion_add,
                ..
            } if contact == local + 12320
                && *((contact + 12) as *const u32) == local
                && *((contact + 16) as *const u8) == 0
                && *((contact + 109) as *const u8) == 1
                && *((contact + 58) as *const u8) != 66
                && *((contact + 56) as *const i16) > 0 =>
            {
                let id = (local, *((contact + 52) as *const u16));
                if FINISH.with(|s| *s == Some(id)) {
                    motion_add.set(motion_add.get().saturating_add(10));
                }
            }
            _ => {}
        }
    }
}
