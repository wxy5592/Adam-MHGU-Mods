//! T214 / E514. 81745C1E, 81146E1A and 81149AFE share a 30-tick guard lock.
use super::{
    MenuEntry, Skill,
    buildup::Owner,
    equipment,
    events::{Event, Source, Subscription},
    setsuna,
};
use mhgu_sdk::{
    combat::collision::scene_frames,
    sync::Shared,
    weapon::style::{action, guard, hunter},
};

#[cfg(skill_fx)]
pub(super) mod fx;

pub(super) const SKILL: Skill = Skill {
    system_id: 214,
    effect_id: 514,
    children: &[],
    install: None,
    changed: Some(changed),
    events: Some(Subscription::new(
        &[
            Source::Guard,
            Source::Valor,
            Source::CollisionStart,
            Source::Unguarded,
            Source::Stats,
        ],
        apply,
    )),
};

pub(super) const MENU: MenuEntry = MenuEntry {
    effect_id: 514,
    bit: 36,
    name: c"雌伏",
    help: c"成功防御提升物攻，每秒最多一次。\r\n强化后适时防御可叠三层，\r\n满层后再次防御可恢复斩味。",
    sections: sections!(
        "普通十层，强化六层，物攻上限相同。\r\n按武器最多提升150、225或300。",
        "防住怪物攻击，勇气双刀GP也有效。\r\n强化后抓准时机一次叠三层。",
        "只强化本人，收刀或换区可保留。\r\n被怪物击飞、力尽或关闭时清空。",
    ),
};

fn supported(raw: u8) -> bool {
    matches!(raw, 0 | 1 | 3 | 7..=9 | 11 | 14 | 16..=18)
}

fn stack_cap(boost: bool) -> u8 {
    if boost { 6 } else { 10 }
}

pub(crate) fn eligible() -> bool {
    equipment::local_blade()
        && unsafe {
            hunter::local()
                .and_then(|a| equipment::local_kind(a))
                .is_some_and(supported)
        }
}

// PC AA0 +0/+4, B78 +0/+4. Only the base curve doubles its first half.
// GU Valor DB shares the LS curve, CB maps to GS and Accel Axe to Switch Axe F.
fn attack(row: usize, stacks: u8, boost: bool) -> i16 {
    let (base, first, last) = match row {
        0 | 12 | 13 => (15, 50, 25),
        3 | 4 | 9 | 11 => (20, 70, 30),
        6 | 7 => (10, 30, 20),
        _ => return 0,
    };
    let n = i16::from(stacks);
    if boost {
        first * n.min(3) + last * (n - 3).max(0)
    } else {
        base * (n + n.min(5))
    }
}

// B78 +8/+12. Only guards that started at the cap can restore sharpness.
fn recovery(row: usize, timed: bool) -> u16 {
    let pair = match row {
        0 => [5, 15],
        3 => [2, 10],
        4 => [4, 12],
        6 | 7 => [5, 11],
        9 => [5, 20],
        11 => [5, 13],
        12 | 13 => [4, 10],
        _ => return 0,
    };
    pair[usize::from(timed)]
}

// 8181894E / 81818AB2. Q025 alone arms slot 87 but never grants the jewel's
// guard-cost waiver or counter. An equipped jewel can also extend the window.
#[derive(Default)]
struct Window {
    age: Option<f32>,
    timed: bool,
}
impl Window {
    fn sample(&mut self, up: bool, stamina: f32, dt: f32) {
        if self.age.is_none() && up {
            self.age = Some(if stamina >= 150. { 0. } else { 16. });
        }
        self.timed = up && self.age.is_some_and(|age| age < 6.);
        self.age = self.age.and_then(|age| {
            let age = if up { age } else { age.max(6.) };
            (up || age < 16.).then_some((age + dt).min(16.))
        });
    }
}

struct Run {
    owner: Owner,
    area: u8,
    window: Window,
    stacks: u8,
    lock: f32,
    pulse: f32,
    hit: bool,
    // Gunlance ignition temporarily replaces the current sharpness bar.
    deferred: u16,
}

impl Run {
    fn bind(state: &mut Option<Self>, owner: Owner, area: u8) -> &mut Self {
        if state.as_ref().is_none_or(|s| s.owner != owner) {
            *state = Some(Self {
                owner,
                area,
                window: Window::default(),
                stacks: 0,
                lock: 0.,
                pulse: 0.,
                hit: false,
                deferred: 0,
            });
        }
        let s = state.as_mut().unwrap();
        if s.area != area {
            s.area = area;
            s.window = Window::default();
            s.hit = false;
        }
        s
    }
}

static RUN: Shared<Option<Run>> = Shared::new(None);

pub(super) fn running() -> bool {
    RUN.with(|r| r.is_some())
}

pub(super) fn reset() {
    RUN.with(Option::take);
}

pub(crate) fn changed() {
    if RUN.with(Option::take).is_some_and(|s| s.stacks > 0) {
        equipment::request_refresh();
    }
}

unsafe fn stacks(actor: u32) -> Option<(usize, u8)> {
    let owner = unsafe { Owner::current(actor) }?;
    RUN.with(|r| {
        r.as_ref()
            .filter(|s| s.owner == owner)
            .map(|s| (owner.weapon, s.stacks))
    })
}

#[cfg(skill_fx)]
pub(super) unsafe fn level(actor: u32) -> usize {
    usize::from(SKILL.enabled() && unsafe { stacks(actor) }.is_some_and(|(_, n)| n > 0))
}

// Optional controller service. The service only reports active ignition and
// never owns the skill's points, so missing providers keep normal recovery.
unsafe fn locked(owner: Owner) -> bool {
    owner.raw == 9 && unsafe { mhfz_sdk::combat::gunlance::locked(owner.actor) }
}

unsafe fn step() {
    let Some(owner) = (unsafe { hunter::local().and_then(|a| Owner::current(a)) }) else {
        reset();
        return;
    };
    let actor = owner.actor;
    let dt = scene_frames();
    if !supported(owner.raw) || !SKILL.enabled() {
        if RUN.with(Option::take).is_some_and(|s| s.stacks != 0) {
            unsafe { equipment::refresh(actor) };
        }
        return;
    }
    if !(dt > 0. && dt <= 120.) {
        return;
    }
    let area = unsafe { hunter::area(actor) };
    let up = unsafe { setsuna::guarding(owner) }.0;
    let stamina = unsafe { *((actor + 5088) as *const f32) };
    // GU 2EE508 -> 2F22E8. 2B99D4 dispatches the two knockdown strengths
    // to 2BA82C and the high launch to 2BB164. Both enter airborne mode 2.
    let launch = matches!(unsafe { action::current(actor) }, (64, 4..=7 | 25 | 36));
    let release =
        RUN.with(|r| r.as_ref().is_some_and(|s| s.deferred != 0)) && !unsafe { locked(owner) };
    let direct = super::direct::active(SKILL.effect_id);
    let cap = if direct {
        stack_cap(crate::menu::boost(23) != 0)
    } else {
        0
    };
    let (refresh, _pulse, restore) = RUN.with(|r| {
        let before = r.as_ref().is_some_and(|s| s.stacks != 0);
        let s = Run::bind(r, owner, area);
        // 817E8CEE checks airborne/landing in group 7. Unblocked damage alone,
        // recoil, chip damage and allied launches cannot empty the gauge.
        if core::mem::take(&mut s.hit) && launch && !direct {
            s.stacks = 0;
            s.lock = 0.;
            s.pulse = 0.;
            s.window = Window::default();
        }
        s.window.sample(up, stamina, dt);
        s.lock = (s.lock - dt).max(0.);
        // A prefilled gauge has no guard event (81149AFE / 81146E1A).
        // Only block() may emit a guard flash or restore sharpness.
        let rise = direct && s.stacks != cap;
        if rise {
            s.stacks = cap;
        }
        // 8114706E decrements a running timer. 811470C0 emits at zero
        // and starts 30 ticks from that update, including the first one.
        if s.pulse > 0. {
            s.pulse -= dt;
        }
        let pulse = s.stacks > 0 && s.pulse <= 0.;
        if pulse {
            s.pulse = 60. - (-s.pulse % 60.);
        }
        let amount = if release {
            core::mem::take(&mut s.deferred)
        } else {
            0
        };
        (rise || before && s.stacks == 0, pulse, amount)
    });
    unsafe {
        if refresh {
            equipment::refresh(actor);
        }
        if restore != 0 {
            hunter::restore_sharpness(actor, restore);
        }
        #[cfg(skill_fx)]
        if _pulse {
            fx::play(actor, 4);
        }
    }
}

unsafe fn block(actor: u32, just: bool, dual: bool) {
    let Some(owner) = (unsafe { Owner::current(actor) }) else {
        return;
    };
    if !supported(owner.raw)
        || dual != (owner.raw == 11)
        || !unsafe { guard::is_monster_contact(actor) }
    {
        return;
    }
    let boost = crate::menu::boost(23) != 0;
    let cap = stack_cap(boost);
    let precise = boost && (just || unsafe { setsuna::active(actor, dual) });
    let area = unsafe { hunter::area(actor) };
    let Some((increased, _route, amount)) = RUN.with(|r| {
        let s = Run::bind(r, owner, area);
        if s.lock > 0. {
            return None;
        }
        s.lock = 60.;
        let timed = precise || boost && s.window.timed;
        let old = s.stacks;
        if old == 0 {
            // The contact falls between updates. Both E514 and E516 first
            // advance on the next Frontier tick (two GU scene frames).
            s.pulse = 2.;
        }
        s.stacks = (old + if timed { 3 } else { 1 }).min(cap);
        let route = 2 * u16::from(timed) + u16::from(s.stacks == cap);
        let amount = if boost && old == cap {
            recovery(owner.weapon, timed)
        } else {
            0
        };
        Some((s.stacks != old, route, amount))
    }) else {
        return;
    };
    unsafe {
        if increased {
            equipment::refresh(actor);
        }
        if amount > 0 {
            if locked(owner) {
                RUN.with(|r| {
                    if let Some(s) = r.as_mut().filter(|s| s.owner == owner) {
                        s.deferred = s.deferred.saturating_add(amount);
                    }
                });
            } else {
                #[cfg(skill_fx)]
                let missing = *((actor + 10100) as *const i32) < *((actor + 10104) as *const i32);
                // Pass through GU even if the main hand is full so a paired
                // offhand can receive the same recovery through 2AD288.
                hunter::restore_sharpness(actor, amount);
                #[cfg(skill_fx)]
                if missing {
                    fx::sharpen(actor, owner.weapon);
                }
            }
        }
        #[cfg(skill_fx)]
        fx::guard(actor, _route);
    }
}

unsafe fn apply(event: Event<'_>) {
    if matches!(event, Event::CollisionStart { .. }) {
        if running() || SKILL.enabled() {
            unsafe { step() };
        }
        return;
    }
    if !SKILL.enabled() {
        return;
    }
    unsafe {
        match event {
            Event::Guard { actor, just, dual } => block(actor, just, dual),
            Event::DamageSettled {
                actor,
                protected: false,
                ..
            } if hunter::local() == Some(actor) && guard::is_monster_contact(actor) => {
                RUN.with(|r| {
                    if let Some(s) = r.as_mut().filter(|s| s.owner.actor == actor) {
                        s.hit = true;
                    }
                });
            }
            Event::Stats { actor, modifiers } => {
                if let Some((row, count)) = stacks(actor) {
                    modifiers.add_attack(attack(row, count, crate::menu::boost(23) != 0));
                }
            }
            _ => {}
        }
    }
}
