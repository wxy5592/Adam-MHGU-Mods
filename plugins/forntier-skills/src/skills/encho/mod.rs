//! T189. PC 0x594 rows 187–206. No Sword Crystals on GU.
use super::{
    Skill,
    components::local,
    equipment,
    events::{
        Event, Source, Subscription,
        party::{self, FLAME},
    },
};
use mhgu_sdk::weapon::style::{hunter, remote::Roster};

pub(super) const MENU: super::MenuEntry = super::MenuEntry {
    effect_id: SECOND.effect_id,
    bit: 35,
    name: c"红焰的威光+2",
    help: c"赤魂、炸弹客、火事场力+2和炮术神。\r\n火攻击1.2倍、火耐性+30。\r\n耐暑、热区红血回复加快，减轻地形伤害。",
    sections: sections!(
        "两档都有赤魂、炸弹客和耐暑。\r\n火耐性+20或+30，火攻击1.1或1.2倍。",
        "体力1至40时加防，第二档再加物攻。\r\n第二档在热区加快红血回复。",
        "炮术王或炮术神，灼热地面扣血减慢。\r\n喝强化共用。两项剑晶暂未移植。",
    ),
};
pub(super) const FIRST: Skill = Skill {
    system_id: 189,
    effect_id: 472,
    children: &[179, 458, 72, 298, 136, 193, 241, 105],
    install: None,
    changed: None,
    events: None,
};
pub(super) const SECOND: Skill = Skill {
    effect_id: 473,
    children: &[180, 458, 72, 299, 296, 194, 242, 106],
    ..FIRST
};

pub(super) const SUMMER: Skill = Skill {
    system_id: 30,
    effect_id: 296,
    children: &[136, 27],
    ..FIRST
};
pub(super) const HEAT: Skill = Skill::passive(30, 136, &[Source::Resistance], |event| {
    if let Event::HunterRule {
        actor,
        caller: 0x2a6bdc,
        result,
        ..
    } = event
        && unsafe { local(actor) }
    {
        result.set(Some(1));
    }
});
pub(super) const GROUND_SMALL: Skill = Skill::passive(73, 193, &[Source::Resistance], |e| {
    if !GROUND_LARGE.enabled() {
        unsafe { ground(e, 1.5) }
    }
});
pub(super) const GROUND_LARGE: Skill =
    Skill::passive(73, 194, &[Source::Resistance], |e| unsafe { ground(e, 3.) });
unsafe fn ground(e: Event<'_>, factor: f32) {
    // 2A56A0 has just initialized the timer. Let GU 17 halve it later.
    if let Event::HunterRule {
        actor,
        caller: 0x2a56a8,
        ..
    } = e
        && unsafe { local(actor) }
    {
        unsafe {
            let timer = (actor + 10376) as *mut f32;
            let base = timer.read();
            if base == 22. || base == 32. {
                timer.write(base * factor);
            }
        }
    }
}

unsafe fn read<T: Copy>(ptr: u32, offset: u32) -> T {
    unsafe { ((ptr + offset) as *const T).read() }
}

// E3750 and both E690C calls receive cEquip, including pause and off-hand copies.
unsafe fn equipment_rank(event: Event<'_>, fire: bool, level: u32) {
    if let Event::EquipmentSkill {
        actor,
        calc,
        caller,
        rank,
        ..
    } = event
        && (if fire {
            matches!(caller, 0xe6b48 | 0xe6b7c | 0xe6bbc)
        } else {
            caller == 0xe3a90
        })
        && calc != 0
        && unsafe { live(actor) }
    {
        rank.set(rank.get().max(level));
    }
}
pub(super) const RESIST20: Skill = Skill {
    changed: Some(equipment::request_refresh),
    ..Skill::passive(53, 105, &[Source::Equipment], |e| unsafe {
        equipment_rank(e, false, 1)
    })
};
pub(super) const RESIST30: Skill = Skill {
    changed: Some(equipment::request_refresh),
    ..Skill::passive(53, 106, &[Source::Equipment], |e| unsafe {
        equipment_rank(e, false, 2)
    })
};

// The peer rank describes the paired artillery/fire effects in the two table
// rows. This transport never enables a local parent or changes the save file.
unsafe fn live(a: u32) -> bool {
    unsafe { local(a) && hunter::is_alive(a) && party::is_hunter(a) }
}
unsafe fn peer(a: u32) -> u32 {
    unsafe {
        if a != 0
            && let Some(me) = hunter::local()
            && me != a
            && live(me)
            && (1..=2).contains(&FLAME.rank(a))
            && hunter::area(me) == hunter::area(a)
            && hunter::is_alive(a)
        {
            return u32::from(FLAME.rank(a));
        }
        0
    }
}
pub(super) unsafe fn level(actor: u32) -> u32 {
    unsafe {
        if live(actor) {
            if GOD.enabled() {
                2
            } else {
                u32::from(KING.enabled())
            }
        } else {
            peer(actor)
        }
    }
}

pub(super) const BOMBER: Skill = Skill {
    system_id: 50,
    effect_id: 72,
    children: &[],
    events: Some(Subscription::new(
        &[Source::Resistance, Source::Contact],
        bomber,
    )),
    ..FIRST
};
unsafe fn bomber(event: Event<'_>) {
    if let Event::BlastHit {
        contact,
        target,
        prior,
    } = event
    {
        unsafe { blast(contact, target, prior) };
        return;
    }
    let Event::HunterRule {
        actor,
        skill: 178 | 305 | 295,
        caller,
        object,
        result,
        ..
    } = event
    else {
        return;
    };
    unsafe {
        if !(live(actor) && BOMBER.enabled() || peer(actor) != 0) {
            return;
        }
        if caller == 0x1947d0 {
            result.set(Some(1));
            return;
        }
        // Only the first of each chain of three queries has the bomb in r4.
        // Skip GU's 1.30 branch for all three, including composite armors.
        if object != 0 {
            let ptr = (object + 5088) as *mut i16;
            let n = ptr.read();
            if n > 0 {
                ptr.write((i32::from(n) * 3 / 2).min(255) as i16);
            }
        }
        result.set(Some(0));
    }
}

// 816FB4C8 -> 8102B6D2 scales the monster's burst value, never buildup.
// GU 97DDC calls AAB9C -> A2034 just once for all queued contacts. Only
// the hit actually crossing the threshold may contribute the difference.
unsafe fn blast(contact: u32, target: u32, prior: i16) {
    use mhgu_sdk::combat::collision::hurt::MonsterSpawn;
    unsafe {
        let Some(a) = super::buildup::attacker(contact) else {
            return;
        };
        if !(live(a) && BOMBER.enabled() || peer(a) != 0)
            || MonsterSpawn::from_owned_damage_target(a, target).is_none()
            || read::<u8>(target, 29664) == 14
        {
            return;
        }
        let status = read::<u32>(target, 5160);
        let tune = read::<u32>(target, 30188);
        if tune == 0 || read::<u8>(status, 23756) != 0 || read::<u8>(status, 1452) != 0 {
            return;
        }
        let row = read::<u32>(tune, 184); // 71078 +84
        let part = u32::from(read::<u8>(status, 23984));
        let limit = read::<i16>(status, 23976);
        let current = read::<i16>(status, 23978);
        let queued = read::<i16>(status, 1232);
        if row == 0
            || part >= 8
            || limit <= 0
            || prior < 0
            || current < 0
            || current.wrapping_add(prior) >= limit
            || current.wrapping_add(queued) < limit
        {
            return;
        }
        let table = read::<u32>(target, 0);
        if table == 0 || read::<u32>(table, 924) == 0 {
            return;
        }
        let locked: unsafe extern "C" fn(u32) -> u32 =
            core::mem::transmute(read::<u32>(table, 924));
        if locked(target) == 1 {
            return;
        }
        // Mirror the two AAC54 queue entries only. 9D6F8 would apply
        // defense and consume sleep, which the native blast bypasses.
        let extra = read::<i16>(row, 12) / 5;
        if extra <= 0 {
            return;
        }
        let add = |offset| {
            let p = (status + offset) as *mut i16;
            p.write(p.read().saturating_add(extra));
        };
        add(1160 + 2 * part);
        let kind: unsafe extern "C" fn(u32, u32) -> u32 =
            core::mem::transmute(forge::mem::text_addr() + 0x710f0);
        if let i @ 0..=2 = kind(target, 126) {
            add(1176 + 16 * i + 2 * part);
        }
    }
}

const SHOTS: &[Source] = &[
    Source::Contact,
    Source::Resistance,
    Source::CollisionStart,
    Source::SendStats,
    Source::ReceiveStats,
];
pub(super) const KING: Skill = Skill {
    system_id: 81,
    effect_id: 298,
    children: &[],
    changed: Some(|| FLAME.changed()),
    events: Some(Subscription::new(SHOTS, king)),
    ..FIRST
};
pub(super) const GOD: Skill = Skill {
    effect_id: 299,
    events: Some(Subscription::new(SHOTS, |e| unsafe { artillery(e, 2) })),
    ..KING
};
unsafe fn king(e: Event<'_>) {
    unsafe {
        match e {
            Event::SendStats { actor, packet } => FLAME.send(actor, packet, level(actor) as u8),
            Event::ReceiveStats { slot, packet } if slot < 4 => {
                FLAME.receive(slot as usize, packet)
            }
            Event::CollisionStart { .. } => {
                let roster = Roster::current();
                let rank = roster.as_ref().map_or(0, |r| level(r.local()) as u8);
                FLAME.tick(roster.as_ref(), rank);
            }
            _ => artillery(e, 1),
        }
    }
}

unsafe fn projectile(contact: u32) -> Option<(u32, u32, u8)> {
    unsafe {
        if read::<u8>(contact, 16) != 2
            || read::<u8>(contact, 109) != 1
            || read::<u8>(contact, 110) != 0
            || read::<u32>(contact, 48) & 0x18000 != 0
        {
            return None;
        }
        let a: u32 = read(contact, 112);
        if a == 0 {
            return None;
        }
        let family = match hunter::equipped_weapon(a)? {
            4 | 6 => 42,
            9 => 48,
            _ => return None,
        };
        let setup = equipment::setup(a, contact, family)?;
        Some((a, family, read(setup, 8)))
    }
}
fn normal(row: u8) -> bool {
    matches!(row, 0..=8 | 15..=20 | 24..=29 | 33..=41)
}

unsafe fn artillery(e: Event<'_>, rank: u32) {
    unsafe {
        match e {
            Event::HunterRule {
                actor,
                skill: 175 | 176 | 287,
                caller,
                object,
                result,
                ..
            } if level(actor) == rank => {
                let grant = match caller {
                    // 47631C: contact applies the MHF-Z shell multiplier.
                    0x476434 | 0x476454 | 0x476468 => false,
                    // 46FCDC sets projectile flags. Stock GU-only shots get
                    // Artillery Expert; crag gets its separate two multipliers.
                    0x46fedc | 0x46fefc | 0x46ff10 => {
                        if object == 0 {
                            return;
                        }
                        let s = read::<u32>(object, 4972);
                        if s == 0 || read::<u32>(s, 12) != actor {
                            return;
                        }
                        caller == 0x46fefc && !matches!(read::<u8>(s, 8), 9..=11 | 68 | 79)
                    }
                    0x11e020c => false,
                    _ => true,
                };
                result.set(Some(u32::from(grant)));
            }
            Event::BeforeStrike {
                contact,
                motion_add,
                ..
            } => {
                let Some((a, family, row)) = projectile(contact) else {
                    return;
                };
                if level(a) != rank {
                    return;
                }
                let base = u32::from(read::<u16>(contact, 56));
                let power = if family == 48 && row <= 41 {
                    let percent = (if normal(row) { 110 } else { 120 }) + rank * 10;
                    base * percent / 100
                } else if family == 42
                    && matches!(row, 9..=11 | 79)
                    && read::<u8>(contact, 58) == 2
                    && read::<u32>(contact, 72) == 16
                {
                    let fire = (contact + 80) as *mut u16;
                    fire.write((u32::from(fire.read()) * (15 + rank) / 10).clamp(1, 255) as u16);
                    (base * 3 / 2).clamp(1, 255)
                } else {
                    return;
                };
                motion_add.set(
                    motion_add
                        .get()
                        .saturating_add(power.saturating_sub(base) as u16),
                );
            }
            _ => {}
        }
    }
}

const FIRE: &[Source] = &[
    Source::Equipment,
    Source::Contact,
    Source::Resistance,
    Source::Stats,
];
pub(super) const FIRE_SMALL: Skill = Skill {
    system_id: 111,
    effect_id: 241,
    children: &[],
    events: Some(Subscription::new(FIRE, |e| unsafe { fire(e, 1) })),
    changed: Some(equipment::request_refresh),
    ..FIRST
};
pub(super) const FIRE_LARGE: Skill = Skill {
    effect_id: 242,
    events: Some(Subscription::new(FIRE, |e| unsafe { fire(e, 2) })),
    ..FIRE_SMALL
};
unsafe fn fire(e: Event<'_>, rank: u32) {
    unsafe {
        let active = || {
            if FIRE_LARGE.enabled() {
                2
            } else {
                u32::from(FIRE_SMALL.enabled())
            }
        };
        let applies = |a| (if live(a) { active() } else { peer(a) }) == rank;
        match e {
            Event::Stats { actor, modifiers } if live(actor) && active() == rank => {
                modifiers.cap_fire()
            }
            Event::EquipmentSkill { actor, .. } if actor != 0 && active() == rank => {
                equipment_rank(e, true, rank)
            }
            Event::HunterRule {
                actor,
                caller: 0x46ff7c,
                result,
                ..
            } if applies(actor) => result.set(Some(0)),
            Event::BeforeStrike {
                contact, factor, ..
            } => {
                let Some((a, family, row)) = projectile(contact) else {
                    return;
                };
                if read::<u32>(contact, 72) != 16 || !applies(a) {
                    return;
                }
                let amount = (contact + 80) as *mut u16;
                if family == 48 && normal(row) {
                    // Native shells only. Imported Extreme shells have their
                    // own profile. Lion also edits +80 inside this dispatch.
                    amount.write((u32::from(amount.read()) * (10 + rank) / 10).min(65535) as u16);
                } else if family == 42
                    && matches!(row, 15 | 50 | 55 | 56)
                    && read::<u8>(contact, 58) == 1
                {
                    let p = read::<u32>(contact, 12);
                    let n = f32::from(amount.read());
                    if n == 0. {
                        return;
                    }
                    // GU fire-up adds a constant. Use only the positive
                    // difference when that skill already boosted this shot.
                    let target = if rank == 2 { 1.2 } else { 1.1 };
                    let f = if read::<u32>(p, 5608) & 0x80000 != 0 {
                        ((n - 4.) / 1.05 * target / n).max(1.)
                    } else if read::<u8>(p, 5612) & 1 != 0 {
                        ((n - 6.) / 1.1 * target / n).max(1.)
                    } else {
                        target
                    };
                    factor.set(factor.get() * f);
                }
            }
            _ => {}
        }
    }
}
