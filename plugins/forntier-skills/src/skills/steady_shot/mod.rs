//! T196. PC 0x594 rows 207..212. Parents only grant their two direct E IDs.
use super::{
    MenuEntry, Skill,
    buildup::Owner,
    equipment,
    events::{Event, Source, Subscription},
};
use mhgu_sdk::{sync::Shared, weapon::style::hunter};

pub(super) const FIRST: Skill = Skill {
    system_id: 196,
    effect_id: 483,
    children: &[52, 186],
    install: None,
    events: None,
    changed: None,
};
pub(super) const SECOND: Skill = Skill {
    effect_id: 484,
    children: &[53, 186],
    ..FIRST
};
pub(super) const THIRD: Skill = Skill {
    effect_id: 485,
    children: &[482, 186],
    ..FIRST
};

pub(super) const MENU: MenuEntry = MenuEntry {
    bit: 41,
    effect_id: 485,
    name: c"稳射",
    help: c"稳射+3：弩的普通反动减6，装填数提升。\r\n铳枪可使用短后坐动作。\r\n弓和盾斧只获得装填数提升。",
    sections: sections!(
        "普通反动依次减2、4、6，取较强效果。\r\n弩和铳枪容量加1，不自动补弹。",
        "速射和超速射仍用专用后坐。\r\n极型铳枪从+2起使用短后坐动作。",
        "弓多开一段蓄力，最高四段。\r\n盾斧按原生装填数提升增加装瓶量。"
    ),
};

pub(super) fn available() -> bool {
    unsafe {
        let manager = ((forge::mem::text_addr() + 0x1885b58) as *const u32).read();
        manager != 0
            && ((manager + 40028) as *const u8).read() == 0
            && matches!(hunter::local().and_then(|a| equipment::local_kind(a)), Some(4 | 6 | 9 | 10 | 14))
    }
}

const fn recoil<const R: u32>(effect: u16) -> Skill {
    Skill {
        changed: Some(equipment::request_refresh),
        ..Skill::passive(52, effect, &[Source::Equipment, Source::Resistance], apply_recoil::<R>)
    }
}

pub(super) const SMALL: Skill = recoil::<1>(52);
pub(super) const MEDIUM: Skill = recoil::<2>(53);
pub(super) const LARGE: Skill = recoil::<3>(482);
pub(super) const LOAD: Skill = Skill {
    system_id: 68,
    effect_id: 186,
    children: &[],
    install: None,
    changed: Some(change_load),
    events: Some(Subscription::active(
        &[Source::Equipment, Source::Resistance, Source::CollisionStart],
        apply_load,
    )),
};

// Only the live local cEquip or its matching GU status copy. Neither a
// preview of other equipment nor a remote hunter may inherit the skill.
unsafe fn local(calc: u32, pause_copy: bool) -> Option<u8> {
    unsafe {
        let actor = hunter::local()?;
        let eq = ((actor + 5060) as *const u32).read();
        if eq == 0 || calc == 0 {
            return None;
        }
        if eq + 4 == calc
            || (pause_copy
                && ((calc + 1288) as *const u32).read() == actor
                && ((calc + 4) as *const [u16; 7]).read() == ((eq + 8) as *const [u16; 7]).read())
        {
            equipment::local_kind(actor)
        } else {
            None
        }
    }
}

unsafe fn apply_recoil<const R: u32>(event: Event<'_>) {
    match event {
        // 81847002 uses 2/4/6. Let GU keep the stronger native -3 branch
        // ahead of -2, and do not change the separate rapid-fire profiles.
        Event::EquipmentSkill { calc, skill, caller, rank, grant, pause_copy, .. }
            if matches!((skill, caller), (102, 0xe7324) | (103, 0xe7340))
                && matches!(unsafe { local(calc, pause_copy) }, Some(4 | 6)) =>
        {
            if R == 1 && skill == 103 {
                grant.grant();
            } else if R >= 2 && skill == 102 {
                rank.set(rank.get().max(2 * R));
            }
        }
        // The extreme gunlance already asks GU 104 for the hop branch,
        // and 103 or stronger for the short recoil motion (81204554).
        Event::HunterSkill { actor, skill, grant }
            if skill == (105 - R) && unsafe { Owner::current(actor) }.is_some_and(|o| o.raw == 9) =>
        {
            grant.grant();
        }
        _ => {}
    }
}

static CHECKED: Shared<Option<Owner>> = Shared::new(None);
static CHANGED: Shared<bool> = Shared::new(false);

fn change_load() {
    equipment::request_refresh();
    CHANGED.with(|pending| *pending = true);
}

pub(super) fn reset() {
    CHECKED.with(Option::take);
}

pub(super) fn running() -> bool {
    CHECKED.with(|who| who.is_some())
}

// Run only after the shared post-menu E1FE4 refresh (once per commit).
pub(super) fn finish_changes() {
    if CHANGED.with(core::mem::take) {
        unsafe {
            let owner = hunter::local().and_then(|a| Owner::current(a));
            CHECKED.with(|last| *last = owner.filter(|_| LOAD.enabled()));
            if let Some(who) = owner {
                resize(who);
            }
        }
    }
}

unsafe fn apply_load(event: Event<'_>) {
    match event {
        Event::EquipmentSkill { calc, caller, skill: 137, grant, pause_copy, .. }
            if matches!((caller, unsafe { local(calc, pause_copy) }),
                (0xe743c, Some(4 | 6)) | (0xe6064, Some(10)) | (0xe2310, Some(9))) =>
        {
            // GU checks 137 || 308 once. This also keeps the zero-capacity
            // and maximum bow-charge branches in the original code.
            grant.grant();
        }
        Event::HunterSkill { actor, skill: 137, grant }
            if unsafe { Owner::current(actor) }.is_some_and(|o| matches!(o.raw, 9 | 14)) =>
        {
            grant.grant();
        }
        Event::CollisionStart { .. } => unsafe {
            let current = hunter::local().and_then(|a| Owner::current(a));
            if CHECKED.with(|last| core::mem::replace(last, current)) != current
                && let Some(who) = current
                && matches!(who.raw, 4 | 6 | 9 | 10)
            {
                // Equipment may have been built before the character slot
                // became available. Never refresh a cached actor on exit.
                equipment::refresh(who.actor);
                resize(who);
            }
        },
        _ => {}
    }
}

// GU maintains a chamber separate from cEquip. A normal gun holds up to
// 13 rounds (2FEC70). Siege has its own count and must not be resized.
unsafe fn resize(who: Owner) {
    unsafe {
        let actor = who.actor;
        let eq = ((actor + 5060) as *const u32).read();
        if eq == 0 {
            return;
        }
        let target = match who.raw {
            4 | 6 => {
                let table = ((eq + 1060) as *const u32).read();
                let index = ((actor + 11128) as *const u32).read();
                if table == 0 || index >= 74 {
                    return;
                }
                let row = table + 12 * index;
                if ((row + 4) as *const u8).read() & 1 == 0 {
                    return;
                }
                ((row + 5) as *const u8).read().min(13)
            }
            9 => {
                use mhfz_sdk::flavor;
                // E1FE4 produced the *unmodified family* here. 281F00
                // applies the selected shell type and Hiden together. Do
                // not shrink a full magazine to the intermediate size.
                if flavor::hiden::active(9)
                    || (0..3).any(|i| flavor::enabled(flavor::GL_FAMILY + i))
                {
                    return;
                }
                ((eq + 858) as *const i16).read().clamp(0, 8) as u8
            }
            _ => return,
        };
        let cap = (actor + 11140) as *mut u8;
        let old = cap.read();
        if target == 0 || old == 0 || old.abs_diff(target) != 1 || (target > old) != LOAD.enabled() {
            return;
        }
        cap.write(target);
        let loaded = (actor + 11138) as *mut u8;
        let rounds = loaded.read();
        if rounds > target && rounds <= old {
            loaded.write(target);
            if loaded.add(1).read() == rounds {
                loaded.add(1).write(target);
            }
        }
    }
}
