//! T223 / E529. Personal charge belongs to the local quest hunter.
//! No hit replication or damage submission of our own.
use super::{
    Skill,
    equipment::{self, ACCEL_AXE},
    events::{Event, Source, Subscription},
};
use mhgu_sdk::{
    combat::collision::{
        attack::AttackScene,
        hurt::{HurtScene, MonsterSpawn},
    },
    monster::MonsterKind,
    sync::Shared,
    weapon::style::{action, guard, hunter, movement},
};

pub(super) mod ammo;
#[cfg(skill_fx)]
pub(super) mod fx;
mod gauge;
mod resistance;
mod stats;

pub(super) const SKILL: Skill = Skill {
    system_id: 223,
    effect_id: 529,
    children: &[],
    install: None,
    events: Some(Subscription::new(
        &[
            Source::Guard,
            Source::Valor,
            Source::Contact,
            Source::CollisionStart,
            Source::Incoming,
            Source::Unguarded,
            Source::Adept,
            Source::Stats,
        ],
        on_event,
    )),
    changed: Some(changed),
};

pub(super) const MENU: super::MenuEntry = super::MenuEntry {
    effect_id: SKILL.effect_id,
    bit: 1,
    name: c"狮子奋迅",
    help: c"攻击命中并成功回避或精准防御，\r\n逐级提升攻击、会心、属性和异常值。\r\n抗性或金刚之躯免除硬直时不掉段。",
    sections: sections!(
        "逐段提高物攻、会心、属性和异常值。\r\n最高三段，物攻+180，会心率+40%。",
        "命中怪物积累攻击，回避或适时防御\r\n积累防御。两项都达标后升段。",
        "仅强化自己的猎人，切区保留进度。\r\n力尽、结束任务或关闭技能会清空进度。",
    ),
};

fn enabled() -> bool {
    SKILL.enabled()
}

unsafe fn read<T: Copy>(base: u32, offset: u32) -> T {
    unsafe { ((base + offset) as *const T).read() }
}

// Both style registries expose selected(weapon) immediately after register.
#[repr(C)]
struct StylePrefix {
    _register: usize,
    selected: extern "C" fn(u32) -> u32,
}

unsafe fn extreme_great_sword() -> bool {
    if let Some(api) = unsafe {
        mhgu_sdk::service::find_on_game_thread::<StylePrefix>(
            c"mhgu::StyleRegistryV4",
            u32::from_le_bytes(*b"SRG4"),
        )
    } {
        return (api.selected)(0) == 10;
    }
    mhgu_sdk::weapon::style::registry::selected(0) == Some(10)
}

use super::buildup::{Owner, Serials, attacker};

#[derive(Default)]
struct Window {
    guard_age: Option<f32>,
    timed: bool,
    point: bool,
    protected: bool,
    pending: Serials,
    credited: Serials,
    incoming: Option<(u8, i16, u16)>,
}

struct Run {
    owner: Owner,
    area: u8,
    gauge: gauge::Gauge,
    window: Window,
    frames: f32,
}

static RUN: Shared<Option<Run>> = Shared::new(None);

#[cfg(feature = "direct-test")]
pub(super) fn running() -> bool {
    RUN.with(|state| state.is_some())
}

#[cfg(feature = "direct-test")]
pub(super) fn reset() {
    RUN.with(Option::take);
}

fn changed() {
    let old = RUN.with(Option::take);
    if let Some(run) = old
        && run.gauge.stage != 0
    {
        unsafe {
            if Owner::current(run.owner.actor) == Some(run.owner) {
                equipment::refresh(run.owner.actor);
            }
        }
    }
}

pub(super) unsafe fn level(actor: u32) -> usize {
    if !enabled() {
        return 0;
    }
    // GU 29B65C enters 27B9C8 before the first initialization at 29B7D4.
    // Invalidate on that initial pass even if GU reused the old addresses.
    if unsafe { hunter::local() } != Some(actor) {
        return 0;
    }
    let owner = unsafe { Owner::current(actor) };
    RUN.with(|state| {
        if let Some(s) = state
            && Some(s.owner) == owner
        {
            s.gauge.stage
        } else {
            *state = None;
            0
        }
    })
}

// EST1 applies the same truncation and cap as Stats to newly created channels
// only. A read from another hunter must never reset the local gauge.
pub(super) unsafe extern "C" fn adjusted_element(actor: u32, kind: u16, amount: u16) -> u16 {
    if actor == 0
        || !(1..=5).contains(&kind)
        || !(1..127).contains(&amount)
        || !enabled()
        || unsafe { hunter::local() } != Some(actor)
    {
        return amount;
    }
    let owner = unsafe { Owner::current(actor) };
    let stage = RUN.with(|state| {
        state.as_ref().filter(|s| Some(s.owner) == owner).map_or(0, |s| s.gauge.stage)
    });
    ((f32::from(amount) * stats::multiplier(stage)) as u16).min(127)
}

unsafe fn update(actor: u32, f: impl FnOnce(&mut Run)) {
    if !enabled() {
        return;
    }
    let Some(owner) = (unsafe { Owner::current(actor) }) else {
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

// The local policy sees only a successful GU guard, never a probe. The GU
// guard flag is sampled before recoil. No retrigger by holding through a loop.
impl Window {
    fn suppress_evade(&mut self) {
        self.protected = true;
        self.pending.len = 0;
        self.incoming = None;
    }

    // Read before GU's +1424 recoil callback can replace the action or
    // clear the CB flag. This is only a qualifier for a confirmed Guard.
    unsafe fn guard_point(owner: Owner, group: u16, slot: u16) -> bool {
        if owner.raw == ACCEL_AXE {
            // MHXR Full Burst (1420), not Full Accel or the spinning finisher.
            // The SDK owns the time window and actual in-place settlement.
            return action::custom_id(group, slot) == Some(12);
        }
        match (owner.weapon, group, slot) {
            (0, _, _) if owner.raw == 14 => unsafe { read::<u8>(owner.actor, 13120) & 32 != 0 },
            // Guard windows in 11776CC, 11998B0 and 11AA8D0. Exclude
            // ordinary guard (SnS 14 / lance 10) and HBG auto-guard.
            (
                3,
                16,
                17 | 22 | 38 | 39 | 53..=55 | 59 | 75..=78 | 83 | 91..=93 | 100 | 120..=124,
            )
            | (3, 4, 38 | 63)
            | (7, 16, 58..=60 | 107 | 130..=133 | 148..=153)
            | (9, 16, 80..=85 | 95..=97 | 135..=145) => true,
            // Great sword's imported raised guard uses GU group 32 and
            // motion 5005. Its equipped style resolves the packed clip.
            (0, 32, 0 | 1 | 9) => unsafe {
                let motion: unsafe extern "C" fn(u32) -> u32 =
                    core::mem::transmute(forge::mem::text_addr() + 0x53a058);
                extreme_great_sword() && motion(owner.actor) == 5005
            },
            _ => matches!(
                (owner.weapon, action::custom_id(group, slot)),
                (7, Some(78))
                    | (9, Some(3 | 37 | 38 | 47 | 49))
                    | (12, Some(89 | 91))
                    | (11 | 13, Some(_))
            ),
        }
    }

    unsafe fn sample(&mut self, owner: Owner, dt: f32, scene: &AttackScene<'_>) -> u32 {
        let actor = owner.actor;
        let (group, slot) = unsafe { action::current(actor) };
        let guarding = unsafe { read::<u32>(actor, 9488) } & 16 != 0;
        // 81818AB2: three source ticks, then five locked ticks starting
        // at window expiry or early release. Re-arm only with guard released.
        if self.guard_age.is_none() && guarding {
            // 817C7B0C samples the press. Stamina recovery while holding
            // an unaffordable guard cannot start a new timed window.
            let stamina = unsafe { read::<f32>(actor, 5088) };
            self.guard_age = Some(if stamina >= 150. { 0. } else { 16. });
        }
        self.timed = guarding && self.guard_age.is_some_and(|age| age < 6.);
        self.guard_age = self.guard_age.and_then(|age| {
            let age = if guarding { age } else { age.max(6.) };
            (guarding || age < 16.).then_some((age + dt).min(16.))
        });
        self.point = unsafe { Self::guard_point(owner, group, slot) };
        self.incoming = None;
        if owner.raw == ACCEL_AXE {
            // A long-lived monster strike can cross the end of Full Burst's
            // immunity and enter the in-place guard in the very same pass.
            self.credited.retain(|serial| scene.strike_is_live(serial));
        }
        if unsafe { movement::evade_invulnerability_remaining(actor) } <= 0. {
            self.protected = false;
            if owner.raw == ACCEL_AXE {
                self.pending.retain(|serial| self.credited.insert(serial));
            }
            return core::mem::take(&mut self.pending.len) as u32;
        }
        // Guard/parry immunity, knockdown and loading are not dodges.
        if !self.protected && !guarding && !matches!(group, 64 | 256) {
            scene.visit_body_hits(|serial, _| {
                self.pending.insert(serial);
            });
        }
        0
    }
}

unsafe fn pass(manager: u32) {
    if !enabled() {
        RUN.with(|s| *s = None);
        return;
    }
    unsafe {
        let owner = hunter::local().and_then(|a| Owner::current(a));
        let Some(owner) = owner else {
            RUN.with(|s| *s = None);
            return;
        };
        let actor = owner.actor;
        let Some(scene) = AttackScene::from_raw(manager, actor) else {
            return;
        };
        let Some(hurt) = HurtScene::from_raw(actor) else {
            return;
        };
        let dt = scene.frames();
        if dt <= 0. || dt > 120. {
            return;
        }
        let direct = super::direct::active(SKILL.effect_id);
        let decay = !direct
            && hurt
                .monsters()
                .any(|m| MonsterKind(m.spawn().kind).is_valid_large());
        let area = hurt.area();
        let (old, stage, cue) = RUN.with(|state| {
            if state.as_ref().is_none_or(|s| s.owner != owner) {
                *state = Some(Run {
                    owner,
                    area,
                    gauge: Default::default(),
                    window: Default::default(),
                    frames: 0.,
                });
            }
            let s = state.as_mut().unwrap();
            if s.area != area {
                s.area = area;
                s.window = Window::default();
            }
            let old = s.gauge.stage;
            let mut cue = if direct {
                s.gauge.hold_max().then_some(true)
            } else {
                let count = s.window.sample(owner, dt, &scene);
                if count != 0 {
                    s.gauge.evade(owner.weapon, count);
                }
                None
            };
            s.frames += dt;
            while s.frames >= 2. {
                s.frames -= 2.;
                let next = s.gauge.tick(decay);
                cue = if direct { cue.or(next) } else { next.or(cue) };
            }
            (old, s.gauge.stage, cue)
        });
        if old != stage {
            equipment::refresh(actor);
            trace!("lion stage={stage} previous={old} weapon={}", owner.weapon);
        }
        #[cfg(skill_fx)]
        if let Some(rise) = cue
            && stage > 0
        {
            fx::emit(actor, stage, rise);
        }
        #[cfg(not(skill_fx))]
        let _ = cue;
    }
}

unsafe fn incoming(actor: u32, kind: u8, power: i16, serial: u16) {
    unsafe {
        update(actor, |s| {
            s.window.incoming = guard::is_monster_contact(actor).then_some((kind, power, serial));
        });
    }
}

unsafe fn unguarded(actor: u32, reaction: u8, protected: bool) {
    if !unsafe { guard::is_monster_contact(actor) } {
        return;
    }
    unsafe {
        // Consume exactly once, including resisted contacts. Run GU queries
        // outside RUN: the hearing check can re-enter the shared Roar hook.
        let mut eligible = false;
        update(actor, |s| {
            eligible = s.window.incoming.take().is_some_and(|(kind, power, _)| {
                kind == reaction && power > 0 && (kind != 1 || power > 20)
            });
        });
        if eligible && !protected && !resistance::immune(actor, reaction) {
            update(actor, |s| s.gauge.down = true);
        }
    }
}

unsafe fn dodged(actor: u32) {
    unsafe {
        if guard::is_monster_contact(actor) {
            update(actor, |s| {
                s.window.suppress_evade();
                s.gauge.evade(s.owner.weapon, 1);
            });
        }
    }
}

unsafe fn on_event(event: Event<'_>) {
    if let Event::CollisionStart { manager } = event {
        return unsafe { pass(manager) };
    }
    if !enabled() {
        return;
    }
    unsafe {
        match event {
            Event::Incoming {
                actor,
                kind,
                power,
                serial,
                ..
            } => incoming(actor, kind, power, serial),
            Event::Unguarded {
                damage: _damage, ..
            } => {}
            Event::DamageSettled {
                actor,
                kind,
                protected,
                ..
            } => unguarded(actor, kind, protected),
            Event::Adept { actor } => dodged(actor),
            Event::Stats { actor, modifiers } => stats::contribute(actor, modifiers),
            Event::StaminaLoss { .. }
            | Event::StaminaCapLoss { .. }
            | Event::StaminaHud { .. }
            | Event::SlashGauge { .. }
            | Event::GreatCharge { .. }
            | Event::BowCharge { .. }
            | Event::BowCoating { .. }
            | Event::MelodyThreshold { .. }
            | Event::Spirit { .. }
            | Event::GuardCost { .. }
            | Event::CollisionStart { .. }
            | Event::EquipmentSkill { .. }
            | Event::BladeSkill { .. }
            | Event::SharpnessLoss { .. }
            | Event::FollowUp { .. }
            | Event::PositiveCritical { .. }
            | Event::EvadeDistance { .. }
            | Event::EvasionOne { .. }
            | Event::RecoveryOne { .. }
            | Event::FocusOne { .. }
            | Event::Mitigate { .. }
            | Event::Evasion { .. }
            | Event::AmmoSave { .. }
            | Event::BowChargeTime { .. }
            | Event::ChargeSkill { .. }
            | Event::RecoverySkill { .. }
            | Event::EvadeThreshold { .. }
            | Event::StaminaSkill { .. }
            | Event::WeaponAttack { .. }
            | Event::PhialRoll { .. }
            | Event::HandAttack { .. }
            | Event::SendStats { .. }
            | Event::ReceiveStats { .. }
            | Event::CollisionEnd { .. }
            | Event::ItemSpeed { .. }
            | Event::MotionRate { .. }
            | Event::DrawnTravel { .. }
            | Event::HealthLoss { .. }
            | Event::ChipLost { .. }
            | Event::GuardChip { .. }
            | Event::LanceStep { .. }
            | Event::Lethal { .. }
            | Event::Roar { .. }
            | Event::AttributeRoll { .. }
            | Event::ElementRow { .. }
            | Event::PhysicalRow { .. }
            | Event::ShotValue { .. }
            | Event::Dealt { .. }
            | Event::DamageTotal { .. }
            | Event::StatusValue { .. }
            | Event::Defense { .. }
            | Event::Stun { .. }
            | Event::HunterSkill { .. }
            | Event::HunterRule { .. }
            | Event::CounterStrike { .. }
            | Event::BlastHit { .. }
            | Event::Resistance { .. } => {}
            Event::BeforeStrike {
                contact,
                factor,
                status_phial,
                ..
            } => {
                if let Some(actor) = attacker(contact) {
                    let stage = level(actor);
                    if stage != 0 && status_phial {
                        factor.set(factor.get() * stats::multiplier(stage));
                    } else if stage != 0 {
                        ammo::adjust(actor, contact, stage, factor);
                    }
                }
            }
            Event::Strike { contact, target } => {
                let Some(actor) = attacker(contact) else {
                    return;
                };
                if hunter::local() != Some(actor)
                    || MonsterSpawn::from_damage_target(actor, target).is_none()
                {
                    return;
                }
                let power = read::<i16>(contact, 56);
                if power <= 0 && !ammo::status_only(actor, contact) {
                    return;
                }
                update(actor, |s| {
                    let shell = if super::buildup::shell(actor, contact) {
                        let query: unsafe extern "C" fn(u32, u32) -> u32 =
                            core::mem::transmute(forge::mem::text_addr() + 0x27c708);
                        Some(query(actor, 28).clamp(1, 9) as usize - 1)
                    } else {
                        None
                    };
                    s.gauge.hit(
                        s.owner.weapon,
                        power as u16,
                        shell,
                        ammo::cluster3(actor, contact),
                    );
                });
            }
            Event::ValorSheathe { actor } => update(actor, |s| s.window.suppress_evade()),
            Event::Guard { actor, just, dual } => {
                update(actor, |s| {
                    let w = &mut s.window;
                    let point = dual || w.point;
                    if s.owner.raw == ACCEL_AXE {
                        if !point {
                            return;
                        }
                        // Unlike parries that grant immunity, this guard reduces
                        // damage. Keep unrelated evade candidates in the window.
                        if let Some((_, _, serial)) = w.incoming.take() {
                            w.pending.retain(|id| id != serial);
                            if !w.credited.insert(serial) {
                                return;
                            }
                        }
                    } else {
                        w.suppress_evade();
                    }
                    // An actual guard point always uses the special column.
                    // The raised GS stance also accepts the opening timed block.
                    let timed = super::setsuna::active(actor, dual)
                        || (just || w.timed) && (!point || s.owner.raw == 0 && s.owner.weapon == 0);
                    s.gauge.guard(s.owner.weapon, timed, point || just);
                });
            }
        }
    }
}
