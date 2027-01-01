//! T194 / E480. Snapshot the 0x8C0 action row on overlap, then commit after immunity.
use super::{
    MenuEntry, Skill,
    buildup::Owner,
    evasion::{self, Window},
    events::{Event, Source, Subscription},
    reflect::hit,
};
use mhgu_sdk::{
    combat::collision::attack::AttackScene,
    sync::Shared,
    weapon::style::{action, guard, hunter, movement, particle},
};

pub(super) const MENU: MenuEntry = MenuEntry {
    effect_id: 480,
    bit: 32,
    name: c"巧流",
    help: c"成功回避怪物攻击后恢复斩味。\r\n强化后短暂免耗并发动范围反击。\r\n满斩也能触发强化。",
    sections: sections!(
        "按武器和动作恢复斩味。强化后免耗\r\n2至5次，并反击最近部位，动作值30。",
        "在回避无敌时躲过怪物攻击。\r\n武士道回避有效，格挡和勇气纳刀无效。",
        "限带斩味的近战武器。满斩也能反击。\r\n保护次数只补足，不累加。"
    ),
};
pub(super) const SKILL: Skill = Skill {
    system_id: 194,
    effect_id: 480,
    children: &[],
    install: None,
    changed: Some(changed),
    events: Some(
        Subscription::new(
            &[
                Source::CollisionStart,
                Source::CollisionEnd,
                Source::Adept,
                Source::Guard,
                Source::Valor,
                Source::Sharpness,
            ],
            apply,
        )
        .with_synthetic(hit::intercept),
    ),
};

// PC 0x65C, stride 228, +216 or +217 with E505.
const WAIVERS: [[u8; 2]; 14] = [
    [2, 1],
    [0, 0],
    [2, 1],
    [3, 1],
    [4, 2],
    [0, 0],
    [5, 2],
    [3, 1],
    [2, 1],
    [2, 1],
    [0, 0],
    [4, 1],
    [3, 1],
    [3, 1],
];

// PC group 1 uses Frontier state IDs, not GU slots. Native B dodges map
// to group 0 action 28, or to a weapon's normal step if it has no row 28.
fn amount(w: usize, (group, slot): (u16, u16)) -> u16 {
    let id = action::custom_id(group, slot);
    match (w, id) {
        (1 | 5 | 10, _) => 0,
        (_, Some(241)) => 10, // Common group 1
        (4, Some(15 | 31 | 32 | 34 | 35)) => 10,
        (7, Some(32)) => 5,
        (11, Some(1)) => 6,
        (11, Some(11 | 12)) => 3,
        (11, Some(6 | 7 | 77 | 80 | 84 | 85 | 100..=111 | 136 | 145..=152)) => 10,
        (13, Some(11 | 12 | 38 | 39 | 51 | 53 | 58 | 59 | 61..=63 | 66..=69 | 71..=73
                | 106..=108 | 114..=117 | 135 | 136 | 138 | 146 | 158)) => 9,
        _ => [5, 0, 3, 5, 8, 0, 12, 7, 5, 10, 0, 4, 5, 10][w],
    }
}

struct Run {
    owner: Owner,
    window: Window,
    waivers: u8,
}
static RUN: Shared<Option<Run>> = Shared::new(None);
pub(super) fn running() -> bool {
    RUN.with(|s| s.is_some())
}

pub(crate) fn changed() {
    RUN.with(|r| *r = None);
    hit::cancel_evasion();
}

#[cfg(skill_fx)]
pub(super) unsafe fn protected(actor: u32) -> bool {
    if !SKILL.enabled() {
        return false;
    }
    let Some(owner) = (unsafe { Owner::current(actor) }) else {
        return false;
    };
    RUN.with(|r| {
        r.as_ref()
            .is_some_and(|s| s.owner == owner && s.waivers != 0)
    })
}

unsafe fn step(owner: Owner, scene: Option<&AttackScene<'_>>) {
    let a = owner.actor;
    if WAIVERS[owner.weapon][0] == 0 || unsafe { *((a + 10104) as *const i32) } <= 0 {
        changed();
        return;
    }
    let (first, motion) = RUN.with(|r| {
        let first = r.as_ref().is_none_or(|s| s.owner != owner);
        if first {
            *r = Some(Run {
                owner,
                window: Window::default(),
                waivers: 0,
            });
        }
        let w = &mut r.as_mut().unwrap().window;
        let motion = unsafe {
            match scene {
                Some(scene) => w.scan(scene, true),
                None => w.adept(a),
            }
        };
        (first, motion)
    });
    // Apply one standard recovery on activation. Keep real dodge tracking
    // independent so only a successful dodge can queue a counterattack.
    let points = match motion {
        Some(m) => amount(owner.weapon, m),
        None if first && super::direct::active(MENU.effect_id) => amount(owner.weapon, (0, 0)),
        None => return,
    };
    if points == 0 {
        return;
    }
    unsafe {
        let missing = *((a + 10100) as *const i32) < *((a + 10104) as *const i32);
        // Always pass through GU: paired::changed can still refill a worn offhand.
        hunter::restore_sharpness(a, points);
        #[cfg(skill_fx)]
        if missing {
            restore_fx(a, 0);
            super::events::party::visuals::pulse(a, 480, true, 0);
        }
        #[cfg(not(skill_fx))]
        let _ = missing;
        if crate::menu::boost(21) == 0 {
            return;
        }
        let extra = super::NODES
            .iter()
            .any(|s| s.effect_id == 505 && s.enabled());
        let n = WAIVERS[owner.weapon][extra as usize];
        RUN.with(|r| {
            if let Some(s) = r
                && s.owner == owner
            {
                s.waivers = s.waivers.max(n);
            }
        });
        if motion.is_none() {
            return;
        }
        // Vita node 2 -> GU root. Use the root position before the pose is available.
        let origin = particle::joint_position(a, 0).unwrap_or_else(|| movement::position(a));
        if !origin.iter().all(|v| v.is_finite()) {
            return;
        }
        #[cfg(skill_fx)]
        {
            burst(a, &origin);
            super::events::party::visuals::point(a, 480, 6, origin);
        }
        hit::evasion(owner, origin);
    }
}

unsafe fn apply(event: Event<'_>) {
    unsafe {
        match event {
            Event::CollisionEnd { manager } => hit::finish_evasion(manager),
            Event::CollisionStart { manager } => {
                let Some(owner) = evasion::local().filter(|_| SKILL.enabled()) else {
                    changed();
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
            Event::SharpnessLoss {
                actor,
                loss,
                fixed: false,
            } if loss.get() < 0 && SKILL.enabled() && !super::kenshin::polished(actor) => {
                if let Some(owner) = Owner::current(actor) {
                    let direct = super::direct::active(MENU.effect_id);
                    RUN.with(|r| {
                        if let Some(s) = r
                            && s.owner == owner
                            && s.waivers > 0
                        {
                            if !direct {
                                s.waivers -= 1;
                            }
                            loss.set(0);
                        }
                    });
                }
            }
            _ => {}
        }
    }
}

#[cfg(skill_fx)]
pub(super) static BANK: particle::Bank = particle::Bank::new_async(
    cr"effect\frontier_kouryu\particles",
    include_bytes!("../../../target/skills-fx/kouryu.bin"),
);

#[cfg(skill_fx)]
pub(super) unsafe fn restore_fx(actor: u32, _: u16) {
    unsafe {
        if hunter::in_displayed_area(actor)
            && let Some(parent) = particle::parent(actor)
        {
            BANK.emit(
                0,
                particle::Anchor::Joint {
                    parent,
                    joint: 8,
                    offset: None,
                },
            );
        }
    }
}

#[cfg(skill_fx)]
pub(super) unsafe fn burst(actor: u32, origin: &[f32; 3]) {
    unsafe {
        if hunter::in_displayed_area(actor) && origin.iter().all(|v| v.is_finite()) {
            BANK.emit(1, particle::Anchor::World(*origin, 0));
        }
    }
}
