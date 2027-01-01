//! T218 / E520. Count accepted hits, independently of the damage dealt.
use super::{
    Skill,
    buildup::{Owner, attacker},
    equipment,
    events::{Event, Source, Subscription, party::MAKUNASHI},
};
use mhgu_sdk::{
    combat::collision::{hurt::MonsterSpawn, scene_frames},
    sync::Shared,
    weapon::style::{hunter, remote::Roster},
};

#[cfg(skill_fx)]
mod fx;
#[cfg(skill_fx)]
pub(crate) use fx::{play, preload};

pub(super) const SKILL: Skill = Skill {
    system_id: 218,
    effect_id: 520,
    children: &[],
    install: None,
    changed: Some(changed),
    events: Some(Subscription::new(
        &[
            Source::Contact,
            Source::CollisionStart,
            Source::Stats,
            Source::Critical,
            Source::SendStats,
            Source::ReceiveStats,
        ],
        apply,
    )),
};
pub(super) const MENU: super::MenuEntry = super::MenuEntry {
    bit: 37,
    effect_id: SKILL.effect_id,
    name: c"幕无",
    help: c"连续命中提升会心率和正会心倍率。\r\n普通最高两段，强化最高三段。\r\n命中可续时，收刀后继续计时。",
    sections: sections!(
        "会心率增加35、50、60个百分点。\r\n正会心倍率加0.10、0.15、0.20。",
        "命中次数因武器而异，限时10至15秒。\r\n普通超时清空，强化超时逐段降低。",
        "弓弩、炮击、剑术追加和反击均可累积。\r\n仅对自己生效，力尽或换武器清空。",
    ),
};

struct Row {
    ticks: u16,
    normal: [u8; 2],
    boosted: [u8; 3],
}

impl Row {
    const fn new(ticks: u16, normal: [u8; 2], boosted: [u8; 3]) -> Self {
        Self {
            ticks,
            normal,
            boosted,
        }
    }

    fn thresholds(&self, boosted: bool) -> &[u8] {
        if boosted { &self.boosted } else { &self.normal }
    }
}

// PC 0x65C, row stride 228, +218/220/222. Q027 uses 0xC79B80 for hit counts.
const ROWS: [Row; 14] = [
    Row::new(450, [7, 21], [5, 16, 26]),
    Row::new(390, [28, 76], [21, 57, 93]),
    Row::new(450, [8, 28], [6, 21, 36]),
    Row::new(360, [13, 36], [10, 27, 44]),
    Row::new(300, [20, 46], [15, 35, 54]),
    Row::new(330, [36, 98], [27, 74, 120]),
    Row::new(330, [16, 38], [12, 29, 45]),
    Row::new(360, [14, 38], [11, 29, 47]),
    Row::new(420, [11, 32], [8, 24, 40]),
    Row::new(360, [13, 36], [10, 27, 44]),
    Row::new(360, [16, 48], [12, 36, 60]),
    Row::new(330, [15, 36], [11, 27, 43]),
    Row::new(360, [13, 36], [10, 27, 44]),
    Row::new(360, [11, 30], [8, 23, 38]),
];

const AFFINITY: [i16; 4] = [0, 35, 50, 60];
const CRITICAL: [f32; 4] = [0., 0.10, 0.15, 0.20];

struct Run {
    owner: Owner,
    hits: u8,
    ticks: u16,
    frames: f32,
    stage: usize,
    pulse: u8,
}

impl Run {
    // 81812400: reaching zero and consuming the timeout are separate updates.
    fn tick(&mut self, boosted: bool) -> bool {
        let row = &ROWS[self.owner.weapon];
        let thresholds = row.thresholds(boosted);
        if self.ticks > 0 {
            self.ticks -= 1;
        } else if boosted && self.stage >= 2 {
            self.hits = thresholds[self.stage - 2];
            self.ticks = row.ticks;
        } else {
            self.hits = 0;
        }
        self.stage = thresholds.iter().take_while(|&&n| n <= self.hits).count();
        if self.pulse != 0 {
            self.pulse -= 1;
            return false;
        }
        if self.stage == 0 {
            return false;
        }
        self.pulse = if self.stage == 2 { 20 } else { 15 };
        true
    }
}

static RUN: Shared<Option<Run>> = Shared::new(None);

pub(super) fn running() -> bool {
    RUN.with(|s| s.is_some()) || MAKUNASHI.running()
}

pub(super) fn reset() {
    RUN.with(Option::take);
    MAKUNASHI.reset();
}

pub(crate) fn changed() {
    if RUN.with(Option::take).is_some_and(|s| s.stage > 0) {
        equipment::request_refresh();
    }
    MAKUNASHI.changed();
}

pub(crate) unsafe fn stage(actor: u32) -> usize {
    if !running_local() || !SKILL.enabled() {
        return 0;
    }
    let Some(owner) = (unsafe { Owner::current(actor) }) else {
        return 0;
    };
    RUN.with(|s| {
        s.as_ref()
            .filter(|r| r.owner == owner)
            .map_or(0, |r| r.stage)
    })
}

fn running_local() -> bool {
    RUN.with(|s| s.is_some())
}

fn accumulate(owner: Owner, full: bool) {
    let row = &ROWS[owner.weapon];
    let boosted = crate::menu::boost(25) != 0;
    let max = if boosted {
        row.boosted[2]
    } else {
        row.normal[1]
    };
    RUN.with(|state| {
        if state.as_ref().is_none_or(|s| s.owner != owner) {
            *state = Some(Run {
                owner,
                hits: 0,
                ticks: 0,
                frames: 0.,
                stage: 0,
                pulse: 0,
            });
        }
        let s = state.as_mut().unwrap();
        s.hits = if full { max } else { (s.hits + 1).min(max) };
        s.ticks = row.ticks;
    });
}

unsafe fn advance(actor: u32) -> u8 {
    let direct = super::direct::active(SKILL.effect_id);
    if !direct && !running_local() {
        return 0;
    }
    let owner = unsafe { Owner::current(actor) };
    let boosted = crate::menu::boost(25) != 0;
    let dt = scene_frames();
    if direct
        && dt > 0.
        && dt <= 120.
        && let Some(owner) = owner
    {
        accumulate(owner, true);
    }
    let (old, next, _pulse) = RUN.with(|state| {
        let Some(s) = state else { return (0, 0, false) };
        let old = s.stage;
        if Some(s.owner) != owner {
            *state = None;
            return (old, 0, false);
        }
        let mut pulse = false;
        if dt > 0. && dt <= 120. {
            s.frames += dt;
            if direct && old == 0 {
                s.frames = s.frames.max(2.);
            }
            while s.frames >= 2. {
                s.frames -= 2.;
                pulse |= s.tick(boosted);
            }
        }
        let next = s.stage;
        if s.hits == 0 {
            *state = None;
        }
        (old, next, pulse)
    });
    if old != next {
        MAKUNASHI.changed();
        if owner.is_some() {
            unsafe { equipment::refresh(actor) };
        }
        trace!("makunashi stage={next} previous={old}");
    }
    #[cfg(skill_fx)]
    if _pulse && next > 0 {
        unsafe { play(actor, next, next > old) };
    }
    next as u8
}

unsafe fn apply(event: Event<'_>) {
    unsafe {
        match event {
            Event::CollisionStart { .. } => {
                let next = advance(hunter::local().unwrap_or(0));
                MAKUNASHI.tick(Roster::current().as_ref(), next);
            }
            Event::SendStats { actor, packet } => MAKUNASHI.send(actor, packet, stage(actor) as u8),
            Event::ReceiveStats { slot, packet } => MAKUNASHI.receive(slot as usize, packet),
            Event::Stats { actor, modifiers } => modifiers.add_affinity(AFFINITY[stage(actor)]),
            Event::PositiveCritical {
                actor,
                contact,
                multiplier,
                flash,
                ..
            } if actor != 0 && contact != 0 && *((contact + 58) as *const u8) != 66 => {
                let level = if hunter::local() == Some(actor) {
                    stage(actor)
                } else {
                    MAKUNASHI.rank(actor) as usize
                };
                if level != 0 {
                    multiplier.set(multiplier.get() + CRITICAL[level]);
                    // E252 and E501 have the same flash. Keep their original attribution.
                    if flash.get().is_none() {
                        flash.set(Some((SKILL.effect_id, 9)));
                    }
                }
            }
            Event::Strike { contact, target } if SKILL.enabled() => {
                if let Some(actor) = attacker(contact)
                    && let Some(owner) = Owner::current(actor)
                    && MonsterSpawn::from_damage_target(actor, target).is_some()
                {
                    accumulate(owner, false);
                }
            }
            Event::CounterStrike { actor } if SKILL.enabled() => {
                if let Some(owner) = Owner::current(actor) {
                    accumulate(owner, false);
                }
            }
            _ => {}
        }
    }
}
