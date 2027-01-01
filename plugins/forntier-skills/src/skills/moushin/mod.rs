//! T216 / E516. One personal gauge. No separate attack or monster-side bonus.
use super::{
    Skill,
    buildup::{Owner, attacker},
    equipment,
    events::{Event, Source, Subscription},
};
use mhgu_sdk::{
    combat::collision::{hurt::MonsterSpawn, scene_frames},
    sync::Shared,
    weapon::style::{action, guard, hunter},
};

#[cfg(skill_fx)]
pub(super) mod fx;

pub(super) const SKILL: Skill = Skill {
    system_id: 216,
    effect_id: 516,
    children: &[],
    install: None,
    changed: Some(changed),
    events: Some(
        Subscription::new(
            &[
                Source::Contact,
                Source::Guard,
                Source::Valor,
                Source::CollisionStart,
                Source::Stats,
                Source::Resistance,
                Source::EvadeThreshold,
                Source::StaminaLoss,
            ],
            apply,
        )
        .with_optional(Source::StaminaCap)
        .with_optional(Source::Hunger)
        .with_optional(Source::StaminaHud),
    ),
};
pub(super) const MENU: super::MenuEntry = super::MenuEntry {
    bit: 14,
    effect_id: 516,
    name: c"猛进",
    help: c"持刀命中或防御可蓄积，收刀清空。\r\n物攻提升50、130，二段起减少耗耐。\r\n强化三段耐力高于25时显示强走色。",
    sections: sections!(
        "物攻共+50、130、200。二段减耗，\r\n强化三段约30秒免耗，耐力上限不降。",
        "持刀蓄积达2000、10万、20万升段。\r\n勇气双刀GP成功每次增加1万。",
        "仅对自己生效，换区保留。\r\n收刀、力尽、换武器或关闭时清空。",
    ),
};

// PC 65C -> E57C20, 228-byte rows +204/+208. CB uses GS, IG uses DB.
const HIT: [u32; 14] = [60, 6, 125, 75, 125, 5, 120, 90, 125, 80, 8, 75, 90, 90];
const GUARD: [u32; 14] = [
    10000, 10000, 0, 10000, 10000, 0, 0, 10000, 0, 10000, 0, 10000, 10000, 10000,
];
const BONUS: [i16; 4] = [0, 50, 130, 200];
const SECOND: u32 = 100_000;
const THIRD: u32 = 200_000;

#[derive(Default)]
#[repr(C)]
struct Gauge {
    points: u32,
    stage: usize,
    time: f32,
    pulse: u32,
}
impl Gauge {
    fn add(&mut self, delta: u32, boost: bool) {
        self.points = self
            .points
            .saturating_add(delta)
            .min(if boost { THIRD } else { SECOND });
        if self.points == THIRD && self.time <= 0. {
            self.time = 30.;
        }
    }
    fn cap(&mut self) {
        self.points = self.points.min(SECOND);
        self.time = 0.;
    }
}

core::arch::global_asm!(".hidden moushin_tick");
#[inline(never)]
#[unsafe(export_name = "moushin_tick")]
extern "C" fn tick(g: &mut Gauge) -> bool {
    // 81812160 uses single precision and a strict negative exit.
    if g.stage == 3 {
        g.time -= 1. / 30.;
        if g.time < 0. {
            g.cap();
        }
    }
    let stage = match g.points {
        THIRD.. => 3,
        SECOND.. => 2,
        2000.. => 1,
        _ => 0,
    };
    if stage != g.stage {
        g.stage = stage;
        g.pulse = 0;
    }
    if stage == 0 {
        return false;
    }
    let emit = g.pulse == 0;
    g.pulse = (g.pulse + 1) % if stage == 1 { 30 } else { 20 };
    emit
}

struct Run {
    owner: Owner,
    gauge: Gauge,
    frames: f32,
}
static RUN: Shared<Option<Run>> = Shared::new(None);

pub(super) fn running() -> bool {
    RUN.with(|s| s.is_some())
}

pub(super) fn reset() {
    if RUN.with(Option::take).is_some() {
        trace!("moushin quest exit");
    }
}

fn changed() {
    if RUN.with(Option::take).is_some_and(|s| s.gauge.stage > 0) {
        equipment::request_refresh();
    }
}

pub(crate) fn boost_changed() {
    if crate::menu::boost(26) != 0 {
        return;
    }
    let drop = RUN.with(|state| {
        let Some(s) = state else { return false };
        s.gauge.cap();
        if s.gauge.stage != 3 {
            return false;
        }
        s.gauge.stage = 2;
        s.gauge.pulse = 0;
        true
    });
    if drop {
        equipment::request_refresh();
    }
}

unsafe fn current(actor: u32) -> Option<Owner> {
    let o = unsafe { Owner::current(actor) }?;
    unsafe { action::weapon_drawn(actor) }.then_some(o)
}

pub(super) unsafe fn level(actor: u32) -> usize {
    if !SKILL.enabled() {
        return 0;
    }
    let Some(owner) = (unsafe { current(actor) }) else {
        return 0;
    };
    RUN.with(|state| {
        state
            .as_ref()
            .filter(|s| s.owner == owner)
            .map_or(0, |s| s.gauge.stage)
    })
}

fn add(owner: Owner, delta: u32) {
    if delta == 0 {
        return;
    }
    let boost = crate::menu::boost(26) != 0;
    RUN.with(|state| {
        if state.as_ref().is_none_or(|s| s.owner != owner) {
            *state = Some(Run {
                owner,
                gauge: Gauge::default(),
                frames: 0.,
            });
        }
        state.as_mut().unwrap().gauge.add(delta, boost);
    });
}

unsafe fn advance(direct: bool) {
    let Some(actor) = (unsafe { hunter::local() }) else {
        RUN.with(Option::take);
        return;
    };
    let owner = unsafe { Owner::current(actor) };
    if !SKILL.enabled() || owner.is_none() || !unsafe { action::weapon_drawn(actor) } {
        if RUN.with(Option::take).is_some_and(|s| s.gauge.stage > 0) && owner.is_some() {
            unsafe { equipment::refresh(actor) };
        }
        return;
    }
    let dt = scene_frames();
    if direct
        && dt > 0.
        && dt <= 120.
        && let Some(owner) = owner
    {
        // Use the same Z026 cap as a regular hit. Only draw starts the effect.
        add(owner, THIRD);
    }
    let (old, stage, _pulse) = RUN.with(|state| {
        let Some(s) = state else { return (0, 0, false) };
        let old = s.gauge.stage;
        if Some(s.owner) != owner {
            *state = None;
            return (old, 0, false);
        }
        let mut pulse = false;
        if dt > 0. && dt <= 120. {
            s.frames += dt;
            if direct {
                let target = if s.gauge.points == THIRD { 3 } else { 2 };
                if target == 3 {
                    s.gauge.time = 30.;
                }
                if old != target {
                    s.frames = s.frames.max(2.);
                }
            }
            while s.frames >= 2. {
                s.frames -= 2.;
                pulse |= tick(&mut s.gauge);
            }
        }
        (old, s.gauge.stage, pulse)
    });
    if old != stage {
        unsafe { equipment::refresh(actor) };
        trace!("moushin stage={stage} previous={old}");
    }
    #[cfg(skill_fx)]
    if _pulse {
        unsafe { fx::emit(actor, stage, stage > old) };
    }
}

unsafe fn strike(contact: u32, target: u32) {
    unsafe {
        let Some(actor) = attacker(contact) else {
            return;
        };
        let Some(owner) = current(actor) else { return };
        if MonsterSpawn::from_damage_target(actor, target).is_none() {
            return;
        }
        // 816FB05E -> 818151E4 truncates the corrected input before multiplying.
        let power = super::buildup::hit_power(actor, contact);
        add(owner, power * HIT[owner.weapon]);
    }
}

unsafe fn apply(event: Event<'_>) {
    if matches!(event, Event::CollisionStart { .. }) {
        let direct = super::direct::active(SKILL.effect_id);
        if direct || running() {
            unsafe { advance(direct) };
        }
        return;
    }
    if !SKILL.enabled() {
        return;
    }
    unsafe {
        match event {
            Event::Strike { contact, target } => strike(contact, target),
            Event::Guard { actor, dual, .. } if guard::is_monster_contact(actor) => {
                if let Some(owner) = current(actor) {
                    // GU 2EE9C4 distinguishes the Valor DB GP from Valor sheathing.
                    let points = if dual && owner.raw == 11 {
                        10000
                    } else {
                        GUARD[owner.weapon]
                    };
                    add(owner, points);
                }
            }
            Event::Stats { actor, modifiers } => modifiers.add_attack(BONUS[level(actor)]),
            Event::StaminaHud { actor, dash } if level(actor) == 3 => dash.grant(),
            Event::StaminaCapLoss { actor, waive, .. } if level(actor) == 3 => waive.grant(),
            Event::StaminaLoss {
                actor,
                running,
                waive,
                ..
            } => {
                let stage = level(actor);
                if stage == 3 || (stage == 2 && running) {
                    waive.grant();
                }
            }
            Event::StaminaSkill {
                actor,
                skill: 156,
                evade_cost,
                grant,
            } if level(actor) == 3 => {
                // Also waive the SDK's validated standard evade preview.
                grant.grant();
                evade_cost.set(Some(0));
            }
            Event::StaminaSkill {
                actor,
                skill: 154 | 157,
                grant,
                ..
            } if level(actor) >= 2 => grant.grant(),
            Event::EvadeThreshold { actor, cost } => match level(actor) {
                3 => cost.set(0),
                2 => cost.set(cost.get().min(113)),
                _ => {}
            },
            _ => {}
        }
    }
}
