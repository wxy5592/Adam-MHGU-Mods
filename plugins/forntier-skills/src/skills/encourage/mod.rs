//! T162. Type 1 grants include E212, type 5 propagates only the other children.
use super::{
    Skill,
    components::local,
    events::{Event, Source, Subscription, party},
};
use core::sync::atomic::{AtomicU16, Ordering};
use mhgu_sdk::weapon::style::{hunter, remote::Roster};

pub(super) const FIRST: Skill = Skill {
    system_id: 162,
    effect_id: 413,
    children: &[212, 177, 7],
    install: None,
    events: None,
    changed: Some(changed),
};
pub(super) const SECOND: Skill = Skill {
    effect_id: 414,
    children: &[212, 178, 8],
    // One lifecycle listener even when our own menu is off.
    install: Some(install),
    events: Some(Subscription::new(
        &[
            Source::SendStats,
            Source::ReceiveStats,
            Source::CollisionStart,
        ],
        transport,
    )),
    ..FIRST
};
pub(super) const LIMIT: Skill = Skill {
    effect_id: 517,
    children: &[212, 178, 8, 289, 356],
    ..FIRST
};

pub(super) const MENU: super::MenuEntry = super::MenuEntry {
    effect_id: 517,
    bit: 17,
    name: c"激励+2",
    help: c"自身获得吹笛名人。全队提升回避性能、\r\n减轻或免疫昏厥。强化超过+2后\r\n追加绝伦与耐力急速回复【大】。",
    sections: sections!(
        "自身获得吹笛名人。全队回避性能提高，\r\n昏厥积蓄减半或无效。",
        "任务中自动生效，无需演奏。\r\n强化超过+2追加绝伦和2倍自然回耐。",
        "同任务猎人跨区有效，多人取最高档。\r\n队友需安装同版，吹笛名人仅限本人。",
    ),
};

pub(super) const HALF: Skill = Skill::passive(13, 7, &[Source::Stun], |event| {
    if let Event::Stun { actor, halve } = event
        && unsafe { local(actor) }
    {
        halve.grant();
    }
});
pub(super) const IMMUNE: Skill = Skill::passive(13, 8, &[Source::Resistance], |event| {
    if let Event::HunterSkill {
        actor,
        skill: 7,
        grant,
    } = event
        && unsafe { local(actor) }
    {
        grant.grant();
    }
});
pub(super) const MAESTRO: Skill = Skill::passive(85, 212, &[Source::Resistance], |event| {
    if let Event::HunterSkill {
        actor,
        skill: 174,
        grant,
    } = event
        && unsafe { local(actor) }
    {
        grant.grant();
    }
});

static LOW: party::Channel = party::Channel::quest_wide(0x0800_0000);
static HIGH: party::Channel = party::Channel::quest_wide(0x1000_0000);
static REMOTE: AtomicU16 = AtomicU16::new(0);

// Collision callbacks can stop entirely when leaving a quest.
// Expire the party grant even in builds without the HUD.
static AGE: AtomicU16 = AtomicU16::new(3);

pub(crate) fn expire() {
    let age = AGE.load(Ordering::Relaxed);
    if age < 3 {
        AGE.store(age + 1, Ordering::Relaxed);
        if age == 2 {
            REMOTE.store(0, Ordering::Relaxed);
            #[cfg(skill_fx)]
            hud::clear();
        }
    }
}

fn changed() {
    LOW.changed();
    HIGH.changed();
}

pub(super) fn grants(root: u16, child: u16) -> bool {
    matches!(root, 413 | 414 | 517)
        && child != root
        && child != 212
        && REMOTE.load(Ordering::Relaxed) == root
}

fn own() -> u8 {
    if LIMIT.enabled() {
        3
    } else if SECOND.enabled() {
        2
    } else {
        FIRST.enabled() as u8
    }
}

unsafe fn refresh(roster: Option<&Roster>) {
    let mut best = 0;
    if let Some(r) = roster {
        for slot in 0..4 {
            if let Some(peer) = r.peer(slot) {
                let rank = unsafe { LOW.enabled(peer) as usize + 2 * HIGH.enabled(peer) as usize };
                best = best.max(rank);
            }
        }
    }
    REMOTE.store([0, 413, 414, 517][best], Ordering::Relaxed);
}

unsafe fn transport(event: Event<'_>) {
    unsafe {
        match event {
            Event::SendStats { actor, packet } => {
                let rank = if local(actor) && hunter::is_alive(actor) {
                    own()
                } else {
                    0
                };
                LOW.send(actor, packet, rank & 1 != 0);
                HIGH.send(actor, packet, rank & 2 != 0);
            }
            Event::ReceiveStats { slot, packet } => {
                LOW.receive(slot as usize, packet);
                HIGH.receive(slot as usize, packet);
                refresh(Roster::current().as_ref());
            }
            Event::CollisionStart { .. } => {
                AGE.store(0, Ordering::Relaxed);
                let roster = Roster::current();
                let rank = match roster.as_ref() {
                    Some(r) if local(r.local()) && hunter::is_alive(r.local()) => own(),
                    _ => 0,
                };
                LOW.tick(roster.as_ref(), rank & 1 != 0);
                HIGH.tick(roster.as_ref(), rank & 2 != 0);
                refresh(roster.as_ref());
                #[cfg(skill_fx)]
                hud::update(rank, roster.as_ref());
            }
            _ => {}
        }
    }
}

unsafe fn install() {
    #[cfg(skill_fx)]
    unsafe {
        hud::bind()
    };
}

#[cfg(skill_fx)]
pub(crate) mod hud {
    use super::*;
    use core::sync::atomic::AtomicU32;
    use mhgu_sdk::{combat::collision::scene_frames, service, sync::Shared};

    static HUD: Shared<Option<&'static AtomicU32>> = Shared::new(None);
    static CLOCK: Shared<f32> = Shared::new(0.);

    pub(super) unsafe fn bind() {
        let slot = unsafe { service::find(c"adam::DrumV1", u32::from_le_bytes(*b"DRM1")) };
        HUD.with(|p| *p = slot);
    }

    pub(super) fn clear() {
        if let Some(p) = HUD.with(|p| *p) {
            p.store(0, Ordering::Relaxed);
        }
    }

    pub(super) unsafe fn update(rank: u8, roster: Option<&Roster>) {
        let Some(p) = HUD.with(|p| *p) else { return };
        let remote = match REMOTE.load(Ordering::Relaxed) {
            413 => 1,
            414 | 517 => 2,
            _ => 0,
        };
        let visible = if remote > rank && crate::menu::show_peer(517) {
            remote
        } else {
            rank
        };
        let dt = scene_frames();
        let tick = CLOCK.with(|t| {
            *t = (*t + dt) % 81.;
            *t as u32
        });
        let frame = match roster {
            Some(r) if unsafe { local(r.local()) && hunter::is_alive(r.local()) } => {
                match visible {
                    0 => 0,
                    1 => 1,
                    _ => 2 + tick,
                }
            }
            _ => 0,
        };
        p.store(frame, Ordering::Relaxed);
    }
}
