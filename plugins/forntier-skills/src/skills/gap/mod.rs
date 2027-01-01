//! T221 / E523. The first distance band applies even while the gauge is empty.
use super::{
    Skill,
    buildup::Owner,
    events::{Event, Source, Subscription},
};
use mhgu_sdk::{
    combat::collision::{attack::AttackScene, hurt::MonsterSpawn},
    sync::Shared,
    weapon::style::hunter,
};

mod projectile;

pub(super) const MENU: super::MenuEntry = super::MenuEntry {
    effect_id: 523,
    bit: 40,
    name: c"空隙",
    help: c"适正距离前段命中时威力提升并积蓄。\r\n蓄满后持刀步行加快、回避距离延长，\r\n弓蓄力加快。重弩40秒、轻弩35秒、弓30秒。",
    sections: sections!(
        "适正距离前段提升威力并积蓄。\r\n蓄满后持刀步行+50%，回避距离延长。",
        "蓄满32000点后生效，期间不能续时。\r\n重弩40秒、轻弩35秒、弓30秒。",
        "仅本人弓弩。生效期间弓蓄力时间缩短。\r\n力尽、换武器或关闭后清空。",
    ),
};

pub(super) const SKILL: Skill = Skill {
    system_id: 221,
    effect_id: 523,
    children: &[457],
    install: None,
    changed: Some(reset),
    events: Some(
        Subscription::new(
            &[Source::Contact, Source::CollisionStart, Source::Resistance],
            apply,
        )
        .with_optional(Source::DrawnTravel),
    ),
};

const LIMIT: u32 = 32_000;
const WINDOW: u32 = 60;

#[repr(C)]
struct Gauge {
    points: u32,
    prior: u32,
    window: u32,
    seconds: f32,
    pulse: u32,
}

impl Gauge {
    // 8114A5B8 snapshots the previous total on the first hit after a window.
    // A valid hit outside the precise band starts the same window with zero gain.
    fn hit(&mut self, amount: u32) {
        if self.window == 0 {
            self.prior = self.points;
            self.window = WINDOW;
        }
        self.points = (self.points + amount).min(self.prior + 6000);
    }
}

// A stable observation point for the offline ARM replay. 81149F1E subtracts
// 0x3D088889 on the activation tick too. A frame countdown would expire early.
core::arch::global_asm!(".hidden gap_tick");
#[inline(never)]
#[unsafe(export_name = "gap_tick")]
extern "C" fn tick(g: &mut Gauge, weapon: u8, direct: bool) -> bool {
    if direct {
        g.points = LIMIT;
    }
    g.window = g.window.saturating_sub(1);
    let rise = g.seconds == 0. && g.points >= LIMIT;
    if rise {
        g.seconds = match weapon {
            4 => 40.,
            6 => 35.,
            _ => 30.,
        };
    } else if g.seconds > 0. {
        g.points = LIMIT;
    }
    if g.seconds > 0. {
        if !direct {
            g.seconds -= f32::from_bits(0x3d08_8889);
        }
        if g.seconds <= 0. {
            g.seconds = 0.;
            g.points = 0;
            g.prior = 0;
            g.pulse = 0;
        } else {
            g.pulse = (g.pulse + 1) % 30;
        }
    }
    rise
}

struct Run {
    owner: Owner,
    frames: f32,
    gauge: Gauge,
}

static RUN: Shared<Option<Run>> = Shared::new(None);

pub(super) fn running() -> bool {
    RUN.with(|state| state.is_some())
}

pub(super) fn reset() {
    RUN.with(|state| *state = None);
}

fn owner(actor: u32) -> Option<Owner> {
    if !SKILL.enabled() {
        return None;
    }
    unsafe { Owner::current(actor) }.filter(|o| matches!(o.raw, 4 | 6 | 10))
}

pub(super) fn active_for(actor: u32) -> bool {
    RUN.with(|state| {
        state
            .as_ref()
            .filter(|s| s.gauge.seconds > 0. && s.owner.actor == actor)
            .map(|s| s.owner)
    })
    .is_some_and(|old| owner(actor) == Some(old))
}

pub(super) fn charged() -> bool {
    unsafe { hunter::local() }.is_some_and(active_for)
}

unsafe fn pass(manager: u32) {
    let Some(owner) = unsafe { hunter::local() }.and_then(owner) else {
        reset();
        return;
    };
    let Some(scene) = (unsafe { AttackScene::from_raw(manager, owner.actor) }) else {
        return;
    };
    let dt = scene.frames();
    if !(dt > 0. && dt <= 120.) {
        return;
    }
    RUN.with(|state| {
        if state.as_ref().is_none_or(|s| s.owner != owner) {
            *state = Some(Run {
                owner,
                frames: 0.,
                gauge: Gauge {
                    points: 0,
                    prior: 0,
                    window: WINDOW,
                    seconds: 0.,
                    pulse: 0,
                },
            });
        }
        state.as_mut().unwrap().frames += dt;
    });
    let direct = super::direct::active(MENU.effect_id);
    // No effect or GU callback while holding the shared state. Large frame
    // advances may legitimately contain two separate one-second emissions.
    while let Some((rise, pulse)) = RUN.with(|state| {
        let s = state.as_mut()?;
        if s.frames < 2. {
            return None;
        }
        s.frames -= 2.;
        let rise = tick(&mut s.gauge, owner.raw, direct);
        Some((rise, s.gauge.seconds > 0. && s.gauge.pulse == 0))
    }) {
        #[cfg(skill_fx)]
        if rise || pulse {
            unsafe { super::ranged_fx::gap(owner.actor, rise) };
        }
        #[cfg(not(skill_fx))]
        let _ = (rise, pulse);
    }
}

unsafe fn apply(event: Event<'_>) {
    match event {
        Event::CollisionStart { manager } => unsafe { pass(manager) },
        Event::DrawnTravel { actor, bonus } if active_for(actor) => bonus.request(0.5),
        Event::BowChargeTime { actor, shorten } if active_for(actor) => shorten.grant(),
        Event::BeforeStrike {
            contact,
            motion_add,
            ..
        } => {
            if let Some(shot) = unsafe { projectile::shot(contact) }
                && shot.precise
            {
                motion_add.set(motion_add.get().saturating_add(unsafe { shot.extra() }));
            }
        }
        Event::Strike { contact, target } => {
            let Some(shot) = (unsafe { projectile::shot(contact) }) else {
                return;
            };
            let actor = shot.owner.actor;
            if unsafe { MonsterSpawn::from_damage_target(actor, target) }.is_none() {
                return;
            }
            if !super::direct::active(MENU.effect_id) {
                RUN.with(|state| {
                    if let Some(s) = state
                        && s.owner == shot.owner
                    {
                        s.gauge.hit(shot.points());
                    }
                });
            }
            #[cfg(skill_fx)]
            if shot.precise {
                unsafe { super::ranged_fx::impact(actor, contact) };
            }
        }
        _ => {}
    }
}
