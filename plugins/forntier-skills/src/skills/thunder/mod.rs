//! T201 / E494. PC 9B0 -> C7A120 -> C7A204, Vita 8181510A..818158F4.
use super::{
    Skill,
    buildup::{Owner, Serials, attacker},
    events::{Event, Source, Subscription, party::THUNDER},
};
use mhgu_sdk::{
    combat::collision::{attack::AttackScene, hurt::MonsterSpawn},
    sync::Shared,
    weapon::style::{action, guard, hunter, movement, remote::Roster},
};

#[cfg(skill_fx)]
pub(super) mod fx;

pub(super) const MENU: super::MenuEntry = super::MenuEntry {
    effect_id: 494,
    bit: 13,
    name: c"缠雷",
    help: c"移动、命中或成功回避可蓄积雷能。\r\n基础60秒，强化后80或120秒，物理肉质+5。\r\n蓄积中被击飞会清空进度。",
    sections: sections!(
        "持刀行走+50%，肉质+5，免疫毒麻眠。\r\n收刀移动和收拔刀加快，回避距离延长。",
        "移动、命中或成功回避可蓄积。\r\n蓄满后持续60、80或120秒，不可续时。",
        "仅对自己生效。蓄积时被击飞清空。\r\n换区保留，力尽或关闭技能时清空。",
    ),
};

pub(super) const SKILL: Skill = Skill {
    system_id: 201,
    effect_id: 494,
    children: &[452, 457, 353, 370],
    install: None,
    changed: Some(changed),
    events: Some(
        Subscription::new(
            &[
                Source::Contact,
                Source::PhysicalRow,
                Source::ShotRow,
                Source::CollisionStart,
                Source::Adept,
                Source::Guard,
                Source::Valor,
                Source::SendStats,
                Source::ReceiveStats,
            ],
            apply,
        )
        .with_optional(Source::DrawnTravel),
    ),
};

pub(super) const DISTANCE: Skill = Skill::passive(178, 457, &[Source::Resistance], |event| {
    if let Event::EvadeDistance { actor, grant } = event
        && unsafe { super::components::local(actor) }
    {
        grant.grant();
    }
});

const LIMIT: u32 = 250_000;
const ATTACK: [u32; 14] = [
    75, 6, 125, 125, 125, 5, 90, 125, 125, 125, 12, 100, 125, 125,
];
#[derive(Default)]
struct Window {
    pending: Serials,
    suppressed: bool,
}

impl Window {
    fn suppress(&mut self) {
        self.pending.len = 0;
        self.suppressed = true;
    }
    unsafe fn dodges(&mut self, scene: &AttackScene<'_>, group: u16) -> u32 {
        let actor = scene.owner();
        if unsafe { movement::evade_invulnerability_remaining(actor) } <= 0. {
            self.suppressed = false;
            return core::mem::take(&mut self.pending.len) as u32;
        }
        let guarding = unsafe { *((actor + 9488) as *const u32) } & 16 != 0;
        if !self.suppressed && !guarding && !matches!(group, 64 | 256) {
            scene.visit_body_hits(|serial, _| {
                self.pending.insert(serial);
            });
        }
        0
    }
}

#[repr(C)]
#[derive(Default)]
struct Gauge {
    points: u32,
    left: u32,
}

impl Gauge {
    fn add(&mut self, delta: u32) {
        if self.left == 0 {
            self.points = self.points.saturating_add(delta).min(LIMIT);
        }
    }

    fn evade(&mut self, weapon: usize, count: u32) {
        self.add(
            count
                * if matches!(weapon, 1 | 5) {
                    62_500
                } else {
                    50_000
                },
        );
    }
}

// Also the stable observation point for the offline ARM replay.
core::arch::global_asm!(".hidden thunder_tick");
#[inline(never)]
#[unsafe(export_name = "thunder_tick")]
extern "C" fn tick(g: &mut Gauge) -> bool {
    if g.left != 0 {
        g.left -= 1;
        if g.left == 0 {
            g.points = 0;
        }
    } else if g.points == LIMIT {
        g.left = match crate::menu::boost(5) {
            1 => 2400,
            2 => 3600,
            _ => 1800,
        };
        return true;
    }
    false
}

struct Run {
    owner: Owner,
    area: u8,
    gauge: Gauge,
    window: Window,
    frames: f32,
    position: Option<[f32; 3]>,
    #[cfg(damage_trace)]
    travel_requests: u32,
    #[cfg(damage_trace)]
    distance_xz: f32,
}
static RUN: Shared<Option<Run>> = Shared::new(None);

#[cfg(feature = "direct-test")]
pub(super) fn running() -> bool {
    RUN.with(|s| s.is_some())
}

#[cfg(feature = "direct-test")]
pub(super) fn reset() {
    changed();
}

fn changed() {
    RUN.with(|s| *s = None);
    THUNDER.changed();
}

unsafe fn current(actor: u32) -> Option<Owner> {
    if !SKILL.enabled() {
        return None;
    }
    unsafe { Owner::current(actor) }
}

unsafe fn active_owner(actor: u32) -> Option<Owner> {
    let owner = unsafe { current(actor)? };
    RUN.with(|state| {
        state
            .as_ref()
            .filter(|s| s.owner == owner && s.gauge.left != 0)
            .map(|s| s.owner)
    })
}

pub(super) unsafe fn level(actor: u32) -> usize {
    usize::from(unsafe { active_owner(actor) }.is_some())
}

pub(super) fn charged() -> bool {
    unsafe { hunter::local().is_some_and(|a| level(a) != 0) }
}

unsafe fn update(actor: u32, f: impl FnOnce(&mut Run)) {
    let Some(owner) = (unsafe { current(actor) }) else {
        return;
    };
    let area = unsafe { hunter::area(actor) };
    RUN.with(|state| {
        if let Some(s) = state
            && s.owner == owner
            && s.area == area
        {
            f(s);
        }
    });
}

unsafe fn pass(manager: u32) -> bool {
    unsafe {
        let Some(owner) = hunter::local().and_then(|a| current(a)) else {
            if RUN.with(Option::take).is_some_and(|s| s.gauge.left > 0) {
                THUNDER.changed();
            }
            return false;
        };
        let actor = owner.actor;
        let Some(scene) = AttackScene::from_raw(manager, actor) else {
            return level(actor) != 0;
        };
        let dt = scene.frames();
        if !(dt > 0. && dt <= 120.) {
            return level(actor) != 0;
        }
        let area = hunter::area(actor);
        let pos = movement::position(actor);
        let (group, slot) = action::current(actor);
        let direct = super::direct::active(MENU.effect_id);
        let (before, active, rise, pulse) = RUN.with(|state| {
            let before = state.as_ref().is_some_and(|s| s.gauge.left > 0);
            if state.as_ref().is_none_or(|s| s.owner != owner) {
                *state = Some(Run {
                    owner,
                    area,
                    gauge: Default::default(),
                    window: Default::default(),
                    frames: 0.,
                    position: None,
                    #[cfg(damage_trace)]
                    travel_requests: 0,
                    #[cfg(damage_trace)]
                    distance_xz: 0.,
                });
            }
            let s = state.as_mut().unwrap();
            if area != s.area {
                s.area = area;
                s.window = Window::default();
                s.position = None;
            }
            let launch = matches!((group, slot), (64, 6 | 7));
            if launch || group == 256 || s.gauge.left > 0 {
                s.window = Window::default();
                if launch && s.gauge.left == 0 {
                    s.gauge.points = 0;
                }
            } else {
                s.gauge.evade(owner.weapon, s.window.dodges(&scene, group));
            }
            // 81815662 uses 3D displacement, floored once per 30 Hz tick.
            // Never bridge a warp, a damage animation or a transition.
            if matches!(group, 64 | 256) || !pos.iter().all(|x| x.is_finite()) {
                s.position = None;
            }
            s.frames += dt;
            let mut rise = false;
            let mut pulse = false;
            while s.frames >= 2. {
                s.frames -= 2.;
                if !matches!(group, 64 | 256)
                    && pos.iter().all(|x| x.is_finite())
                    && let Some(prev) = s.position.replace(pos)
                {
                    let [x, y, z] = [pos[0] - prev[0], pos[1] - prev[1], pos[2] - prev[2]];
                    let d = libm::sqrtf(x * x + y * y + z * z);
                    if d <= 1000. * (dt * 0.5).max(1.) {
                        #[cfg(damage_trace)]
                        if s.gauge.left != 0 {
                            s.distance_xz += libm::sqrtf(x * x + z * z);
                        }
                        s.gauge.add(d as u32);
                    }
                }
                #[cfg(damage_trace)]
                if s.gauge.left % 30 == 1 {
                    // Query count and real travel are separate: a later game
                    // pass can constrain the extra step, e.g. at a wall.
                    trace!(
                        "thunder move w={} action={group}:{slot} drawn={} trv={} requests={} xz={} ticks={}",
                        owner.raw, action::weapon_drawn(actor), Source::DrawnTravel.ready(),
                        s.travel_requests, s.distance_xz as u32, s.gauge.left
                    );
                    s.travel_requests = 0;
                    s.distance_xz = 0.;
                }
                if direct {
                    s.gauge.points = LIMIT;
                    // Preserve the four-tick pulse across expiry without a second rise.
                    if s.gauge.left == 1 {
                        s.gauge.left += 4;
                    }
                }
                rise |= tick(&mut s.gauge);
                pulse |= s.gauge.left != 0 && s.gauge.left % 4 == 0;
            }
            (before, s.gauge.left > 0, rise, pulse)
        });
        if before != active {
            THUNDER.changed();
            trace!("thunder active={active} weapon={}", owner.weapon);
        }
        #[cfg(skill_fx)]
        if active && (rise || pulse) {
            fx::emit(actor, 1, rise);
        }
        #[cfg(not(skill_fx))]
        let _ = (rise, pulse);
        active
    }
}

unsafe fn strike(contact: u32, target: u32) {
    unsafe {
        let Some(actor) = attacker(contact) else {
            return;
        };
        if hunter::local() != Some(actor)
            || MonsterSpawn::from_damage_target(actor, target).is_none()
        {
            return;
        }
        let input = super::buildup::hit_power(actor, contact);
        update(actor, |s| s.gauge.add(input * ATTACK[s.owner.weapon]));
    }
}

unsafe fn apply(event: Event<'_>) {
    unsafe {
        match event {
            // Vita 81814D5C -> 817CC7F2, PC C7A204 +0. No E452 rate change.
            Event::DrawnTravel { actor, bonus } => {
                if let Some(owner) = active_owner(actor)
                    && (mhfz_sdk::flavor::travel::motion(actor, owner.raw).is_some()
                        || owner.raw == 2 && super::events::rates::custom_charge(actor))
                {
                    bonus.request(0.5);
                    #[cfg(damage_trace)]
                    RUN.with(|state| {
                        if let Some(s) = state {
                            s.travel_requests += 1;
                        }
                    });
                }
            }
            Event::CollisionStart { manager } => {
                let active = pass(manager);
                THUNDER.tick(Roster::current().as_ref(), active);
            }
            Event::Strike { contact, target } if SKILL.enabled() => strike(contact, target),
            Event::Guard { actor, .. } | Event::ValorSheathe { actor } => {
                update(actor, |s| s.window.suppress())
            }
            Event::Adept { actor } if guard::is_monster_contact(actor) => update(actor, |s| {
                s.window.suppress();
                s.gauge.evade(s.owner.weapon, 1);
            }),
            Event::PhysicalRow { hit, bonus, .. } => {
                let c = hit.contact;
                if !matches!(*((c + 16) as *const u8), 0 | 2) || *((c + 58) as *const u8) == 29 {
                    return;
                }
                if let Some(a) = attacker(c)
                    && a != 0
                    && (level(a) != 0 || THUNDER.enabled(a))
                {
                    bonus.set(bonus.get().saturating_add(5));
                }
            }
            Event::SendStats { actor, packet } => THUNDER.send(actor, packet, level(actor) != 0),
            Event::ReceiveStats { slot, packet } => THUNDER.receive(slot as usize, packet),
            _ => {}
        }
    }
}
