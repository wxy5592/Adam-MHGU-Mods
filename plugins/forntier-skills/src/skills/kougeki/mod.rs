//! T207 / E502, Vita 81147438 and 811476E8. Durations below are GU scene frames.
use super::{
    MenuEntry, Skill,
    buildup::Owner,
    equipment,
    evasion::{self, Window},
    events::{Event, Source, Subscription},
};
use mhgu_sdk::{combat::collision::attack::AttackScene, sync::Shared, weapon::style::guard};

pub(super) const MENU: MenuEntry = MenuEntry {
    effect_id: 502,
    bit: 33,
    name: c"巧击",
    help: c"成功回避怪物攻击后物攻+100。\r\n再次成功回避可刷新持续时间。\r\n辿异强化后最高提升至+220。",
    sections: sections!(
        "物攻+100，强化后每层再加20或40。\r\n每秒最多叠一层，上限+220。",
        "在回避无敌时躲过怪物攻击。\r\n武士道回避有效，空翻滚无效。",
        "片手、双刀、操虫棍及穿龙棍15秒。\r\n重弩25秒，其他武器20秒。"
    ),
};
pub(super) const SKILL: Skill = Skill {
    system_id: 207,
    effect_id: 502,
    children: &[],
    install: None,
    changed: Some(changed),
    events: Some(Subscription::new(
        &[
            Source::CollisionStart,
            Source::Adept,
            Source::Guard,
            Source::Valor,
            Source::Stats,
        ],
        apply,
    )),
};

struct Run {
    owner: Owner,
    window: Window,
    left: f32,
    lock: f32,
    pulse: f32,
    bonus: i16,
}
static RUN: Shared<Option<Run>> = Shared::new(None);

pub(super) fn running() -> bool {
    RUN.with(|s| s.is_some())
}

pub(super) fn reset() {
    RUN.with(Option::take);
}

pub(crate) fn changed() {
    if let Some(old) = RUN.with(Option::take)
        && old.bonus != 0
        && unsafe { evasion::local() } == Some(old.owner)
    {
        unsafe { equipment::refresh(old.owner.actor) };
    }
}

#[cfg(skill_fx)]
pub(super) unsafe fn level(actor: u32) -> usize {
    RUN.with(|r| {
        r.as_ref()
            .filter(|s| s.owner.actor == actor && s.bonus > 0)
            .map_or(0, |s| if s.bonus == 220 { 2 } else { 1 })
    })
}

unsafe fn step(owner: Owner, scene: Option<&AttackScene<'_>>) {
    let actor = owner.actor;
    let boost = crate::menu::boost(3);
    let direct = super::direct::active(SKILL.effect_id);
    let (refresh, rise, pulse, capped) = RUN.with(|r| {
        let before = r.as_ref().map_or(0, |s| s.bonus);
        if r.as_ref().is_none_or(|s| s.owner != owner) {
            *r = Some(Run {
                owner,
                window: Window::default(),
                left: 0.,
                lock: 0.,
                pulse: 0.,
                bonus: 0,
            });
        }
        let s = r.as_mut().unwrap();
        let mut pulse = false;
        if let Some(scene) = scene {
            let dt = scene.frames();
            s.lock = (s.lock - dt).max(0.);
            if s.left > 0. {
                if !direct {
                    s.left -= dt;
                }
                s.pulse -= dt;
                if s.pulse <= 0. {
                    pulse = true;
                    s.pulse = 10. - (-s.pulse % 10.);
                }
                if s.left <= 0. {
                    s.bonus = 0;
                    s.lock = 0.;
                    pulse = false;
                }
            }
        }
        let rise = if direct {
            s.bonus == 0
        } else if let Some(scene) = scene {
            unsafe { s.window.scan(scene, false) }.is_some()
        } else {
            unsafe { s.window.adept(actor) }.is_some()
        };
        if rise {
            if s.bonus == 0 {
                s.pulse = 2.;
            }
            s.left = match owner.weapon {
                1 => 1500.,
                4 | 6 | 11 => 900.,
                _ => 1200.,
            };
            if s.lock <= 0. {
                s.bonus = if direct && boost != 0 {
                    220
                } else if s.bonus == 0 {
                    100
                } else {
                    (s.bonus + 20 * boost as i16).min(220)
                };
                s.lock = 60.;
            }
        }
        (before != s.bonus, rise, pulse, s.bonus == 220)
    });
    if refresh {
        unsafe { equipment::refresh(actor) };
    }
    #[cfg(skill_fx)]
    unsafe {
        if pulse {
            play(actor, if capped { 3 } else { 1 });
        }
        if rise {
            let variant = if capped { 2 } else { 0 };
            play(actor, variant);
            super::events::party::visuals::pulse(actor, 502, true, variant);
        }
    }
    #[cfg(not(skill_fx))]
    let _ = (rise, pulse, capped);
}

unsafe fn apply(event: Event<'_>) {
    unsafe {
        match event {
            Event::CollisionStart { manager } => {
                if !SKILL.enabled() {
                    changed();
                    return;
                }
                let Some(owner) = evasion::local() else {
                    RUN.with(|r| *r = None);
                    return;
                };
                if let Some(scene) = AttackScene::from_raw(manager, owner.actor)
                    && scene.frames() > 0.
                    && scene.frames() <= 120.
                {
                    step(owner, Some(&scene));
                }
            }
            Event::Adept { actor } if SKILL.enabled() && guard::is_monster_contact(actor) => {
                if let Some(owner) = Owner::current(actor) {
                    step(owner, None);
                }
            }
            Event::Guard { actor, .. } | Event::ValorSheathe { actor } => RUN.with(|r| {
                if let Some(s) = r
                    && s.owner.actor == actor
                {
                    s.window.cancel();
                }
            }),
            Event::Stats { actor, modifiers } if SKILL.enabled() => {
                if let Some(owner) = Owner::current(actor) {
                    RUN.with(|r| {
                        if let Some(s) = r
                            && s.owner == owner
                        {
                            modifiers.add_attack(s.bonus);
                        }
                    });
                }
            }
            _ => {}
        }
    }
}

#[cfg(skill_fx)]
pub(super) static BANK: mhgu_sdk::weapon::style::particle::Bank =
    mhgu_sdk::weapon::style::particle::Bank::new_async(
        cr"effect\frontier_kougeki\particles",
        include_bytes!("../../../target/skills-fx/kougeki.bin"),
    );

#[cfg(skill_fx)]
pub(super) unsafe fn play(actor: u32, variant: u16) {
    use mhgu_sdk::weapon::style::{
        hunter,
        particle::{self, Anchor},
    };
    unsafe {
        if variant < 4
            && hunter::in_displayed_area(actor)
            && let Some(parent) = particle::parent(actor)
        {
            BANK.emit(
                variant as usize,
                Anchor::Joint {
                    parent,
                    joint: 2,
                    offset: None,
                },
            );
        }
    }
}
