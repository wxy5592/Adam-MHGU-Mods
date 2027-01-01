//! Native HDP and horizontal root travel. Never modify a shared table.
use super::{
    combat::{get, put},
    enabled, flavor, registry,
};
use mhgu_sdk::{
    sync::Shared,
    weapon::{
        EquippedWeapon,
        style::{
            action, hunter, movement,
            particle::{Anchor, Bank},
            remote::Roster,
        },
    },
};

unsafe extern "C" {
    fn next_sigil(actor: u32, hit: u32, row: u32, flags: u32) -> u32;
}

static FX: Bank = Bank::new(cr"effect\frontier_sigil\particles", &[0, 0, 2, 0]);
static SERVICE: flavor::SigilFx = flavor::SigilFx(schedule);

pub(super) fn publish() {
    if !unsafe { flavor::publish_fx(&SERVICE) } {
        forge::log::prelude::warn!("07: duplicate SigilFxV1");
    }
}

#[derive(Clone, Copy)]
struct Flash {
    actor: u32,
    area: u8,
    action: (u16, u16),
    clip: u16,
    frame: f32,
    origin: [f32; 3],
    yaw: u16,
    delay: f32,
}

static FLASHES: Shared<[Option<Flash>; 4]> = Shared::new([None; 4]);
static WAVE: Shared<Option<u32>> = Shared::new(None);

pub(super) fn leave(actor: u32) {
    super::azure::leave(actor);
    super::sigil_fade::leave(actor);
    super::sns_wave::leave(actor);
    super::sigil_cut_arc::leave(actor);
    super::sigil_shells::leave(actor);
    super::sigil_drill::leave(actor);
    WAVE.with(|s| {
        s.take_if(|p| *p == actor);
    });
    if actor != 0 {
        unsafe { taunt(actor, None) };
    }
    super::sigil_loadout::leave(actor);
    FLASHES.with(|slots| {
        for slot in slots {
            slot.take_if(|s| s.actor == actor);
        }
    });
}

// 81DBC0D6 deduplicates by current clip. 81E98874 saves a fixed origin,
// 81E98C92 emits bank 3013 selector 12 after two FZ ticks.
extern "C" fn schedule(actor: u32) {
    unsafe {
        let Some(roster) = Roster::current() else {
            return;
        };
        if actor == 0 || !hunter::in_displayed_area(actor) {
            return;
        }
        let index = if roster.local() == actor {
            0
        } else {
            let Some(peer) = roster.peer_index(actor) else {
                return;
            };
            // Local member need not occupy roster slot zero.
            1 + (0..peer).filter(|&i| roster.peer(i).is_some()).count()
        };
        let now = Flash {
            actor,
            area: hunter::area(actor),
            action: action::current(actor),
            clip: get(actor, 1204),
            frame: get(actor, 1280),
            origin: movement::position(actor),
            yaw: movement::yaw(actor),
            delay: 4.,
        };
        FLASHES.with(|slots| {
            let Some(slot) = slots.get_mut(index) else {
                return;
            };
            if slot.is_some_and(|s| {
                s.actor == actor
                    && s.area == now.area
                    && s.action == now.action
                    && s.clip == now.clip
                    && now.frame >= s.frame
            }) {
                return;
            }
            *slot = Some(now);
        });
    }
}

unsafe fn advance(actor: u32) {
    let emit = FLASHES.with(|slots| unsafe {
        let slot = slots
            .iter_mut()
            .find(|s| s.is_some_and(|v| v.actor == actor))?;
        let s = slot.as_mut()?;
        let frame = get::<f32>(actor, 1280);
        if s.area != hunter::area(actor)
            || s.action != action::current(actor)
            || s.clip != get::<u16>(actor, 1204)
            || frame < s.frame
        {
            *slot = None;
            return None;
        }
        s.frame = frame;
        if s.delay <= 0. {
            return None;
        }
        s.delay -= movement::scene_frames(actor).max(0.);
        (s.delay <= 0.).then_some(*s)
    });
    if let Some(s) = emit {
        unsafe {
            if hunter::in_displayed_area(actor) && s.origin.iter().all(|x| x.is_finite()) {
                FX.emit(0, Anchor::World(s.origin, s.yaw));
            }
        }
    }
}

pub(super) unsafe fn kind(actor: u32) -> Option<u8> {
    unsafe {
        if actor == 0 || hunter::local() != Some(actor) || !hunter::is_quest(actor) {
            return None;
        }
        let raw = hunter::equipped_weapon(actor)?;
        if raw == 0
            && let Some(EquippedWeapon::Custom(id)) =
                registry::WeaponRegistry::current().and_then(|r| r.equipped())
        {
            return u8::try_from(id.get()).ok();
        }
        Some(raw)
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn pair_balloon(actor: u32) -> u32 {
    if unsafe { kind(actor) }.is_some_and(|w| w <= 18 && enabled(flavor::BALLOON + u32::from(w)))
        && WAVE.with(|s| s.replace(actor) != Some(actor))
    {
        forge::mem::text_addr() + 0x2b8fa4
    } else {
        0
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn pair_ballista(actor: u32, item: u32, from: u32) -> u32 {
    let base = forge::mem::text_addr();
    if !matches!(from.wrapping_sub(base), 0x2d9d60 | 0x1210564)
        || !matches!(item, 1730 | 1731 | 2637)
    {
        return 0;
    }
    unsafe {
        if !kind(actor).is_some_and(|w| w <= 18 && enabled(flavor::BALLISTA + u32::from(w)))
            || u32::from(get::<u16>(actor, 9504)) != item
        {
            return 0;
        }
        let roll: unsafe extern "C" fn() -> u32 = core::mem::transmute(base + 0x27c8f8);
        u32::from(roll() % 300 < 100)
    }
}

// 8183FF34: a valid common result gets one independent second draw.
// We enter after GU selected the first row. Never call the node consumer
// again. Fixed drops have no probability table and are not affected.
#[unsafe(no_mangle)]
unsafe extern "C" fn pair_gather(actor: u32, item: u32, amount: u32, node: u32) -> u32 {
    unsafe {
        if node == 0 || item == 0 || item >= 65535 || get::<u16>(node, 82) != 0 {
            return 0;
        }
        let Some(w) = kind(actor).filter(|&w| w <= 18) else {
            return 0;
        };
        let p = super::menu::amount(flavor::TREASURE + 8 * u32::from(w));
        if p == 0 {
            return 0;
        };
        let table = get::<u32>(node, 56);
        if table == 0 {
            return 0;
        }
        let mut total = 0u32;
        let mut weight = u32::MAX;
        // Native 31B37C rows terminate with FF. If identical drops have
        // different weights, all matching rows must meet the threshold.
        for i in 0..256 {
            let row = table + 4 * i;
            let chance = u32::from(get::<u8>(row, 0));
            if chance == 255 {
                if total == 0 || weight == u32::MAX || weight * 100 < 30 * total {
                    return 0;
                }
                let base = forge::mem::text_addr();
                let roll: unsafe extern "C" fn(u32) -> u32 = core::mem::transmute(base + 0x3f8344);
                if roll(get(base, 0x188ca48)) % 100 >= 9 + p {
                    return 0;
                }
                let select: unsafe extern "C" fn(u32, u32, *mut u16, *mut u8) -> u32 =
                    core::mem::transmute(base + 0x31b37c);
                let mut next = 0u16;
                let mut count = 0u8;
                if select(get(base, 0x1889ec0), table, &mut next, &mut count) == 1
                    && next != 0
                    && next != u16::MAX
                    && count != 0
                {
                    return u32::from(next) | (u32::from(count) << 16);
                }
                return 0;
            }
            total += chance;
            if u32::from(get::<u16>(row, 2)) == item && u32::from(get::<u8>(row, 1)) == amount {
                weight = weight.min(chance);
            }
        }
        0
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn pair_carve(actor: u32) -> u32 {
    unsafe { kind(actor) }.is_some_and(|w| w <= 18 && enabled(flavor::CARVE_MEAT + u32::from(w)))
        as u32
}

// Only a matching, in-flight 16C0C8 call can contribute an amount above
// the signed HDP limit. Nested collisions restore the previous context.
type HammerContact = (u32, u32, u16, u8);
static OVERFLOW: Shared<Option<HammerContact>> = Shared::new(None);
pub(super) static STUN: flavor::hammer::Stun = flavor::hammer::Stun(hammer_stun);

extern "C" fn hammer_stun(actor: u32, hit: u32, serial: u16) -> u8 {
    OVERFLOW.with(|value| match *value {
        Some((a, h, s, amount)) if (actor, hit, serial) == (a, h, s) => amount,
        _ => 0,
    })
}

// Vita 816FA71A checks presence, not the rolled parameter. Apply once
// per GU contact and restore the reusable hit for subsequent targets.
pub(super) unsafe fn with_stun(actor: u32, hit: u32, run: impl FnOnce() -> u32) -> u32 {
    unsafe {
        let before = get::<i8>(hit, 86);
        if before <= 0 {
            return run();
        }
        let Some(w) = kind(actor) else { return run() };
        let sigil = w <= 18 && enabled(flavor::SIGIL_STUN + u32::from(w));
        let hammer = w == 2 && matches!(hit.wrapping_sub(actor), 12320 | 12504)
            && mhgu_sdk::weapon::style::selected(2) == Some(20);
        let day = hammer && enabled(flavor::HAMMER_DAY);
        if !day && (!sigil || before < 10) {
            return run();
        }
        // 816FA756 and 816FA79E multiply before the one integer conversion.
        let raw = if hammer && before == 127 && flavor::hammer::Snapshot::finisher(actor, hit) {
            130
        } else {
            before as u16
        };
        let amount = raw * if sigil { 11 } else { 10 } * if day { 3 } else { 2 } / 20;
        let during = amount.min(127) as i8;
        let serial = get::<u16>(hit, 52);
        let previous = (hammer && amount > 127).then(|| {
            OVERFLOW.with(|value| value.replace((actor, hit, serial, amount as u8)))
        });
        put(hit, 86, during);
        let result = run();
        if let Some(previous) = previous {
            OVERFLOW.with(|value| *value = previous);
        }
        if get::<u32>(hit, 12) == actor && get::<u16>(hit, 52) == serial && get::<i8>(hit, 86) == during {
            put(hit, 86, before);
        }
        result
    }
}

unsafe fn native(actor: u32, hit: u32, row: u32, flags: u32) -> Option<(u32, u16, u16, bool)> {
    unsafe {
        if row == 0
            || !matches!(hit.wrapping_sub(actor), 12320 | 12504)
            || get::<u32>(hit, 12) != actor
            || get::<u8>(hit, 16) != 0
        {
            return None;
        }
        let weapon = kind(actor)?;
        let (group, slot) = action::current(actor);
        if let Some(state) = action::custom_id(group, slot) {
            if weapon != 2 {
                return None;
            }
            // Private HDP copies share a GU template. Only the controller
            // knows the exact Frontier row during this submission.
            return match (state, flavor::hammer::Snapshot::for_slot(actor, state) >> 16) {
                (108, 34) => Some((flavor::HAMMER_RISE, 150, 120, true)),
                (131, 139) => Some((flavor::HAMMER_SWING, 130, 120, true)),
                _ => None,
            };
        }
        let obj = get::<u32>(actor, 12696);
        if obj == 0 {
            return None;
        }
        let base = get::<u32>(obj, 104);
        let offset = row.checked_sub(base)?;
        if base == 0 || offset % 56 != 0 {
            return None;
        }
        let index = offset / 56;
        let (setting, power, ko) = match (weapon, index) {
            (11, 7 | 10..=12 | 25 | 26 | 114..=117) => (flavor::BLADE_SWEEP, 150, 100),
            (9, 7) if flags & 16 != 0 && enabled(flavor::GL_DRAW) => (flavor::GL_DRAW, 150, 100),
            (9, 5..=7) => (flavor::GL_RISE, 150, 100),
            (7, 7) if super::sigil_fade::consume(actor) => (flavor::LS_FADE, 120, 100),
            (7, 5 | 6 | 21 | 65) => (flavor::LS_RISE, 150, 100),
            (7, 1 | 8 | 9) if flags & 16 != 0 => (flavor::LS_DRAW, 150, 100),
            (3, 14 | 30) => (flavor::LANCE_BASH, 150, 120),
            (3, 8 | 19 | 33) => (flavor::LANCE_FINISH, 150, 100),
            (3, 1 | 2 | 4) if flags & 16 != 0 => (flavor::LANCE_DRAW, 150, 100),
            (2, 5) => (flavor::HAMMER_RISE, 150, 120),
            (12, 8 | 11..=16 | 18 | 44 | 54..=57) => (flavor::HORN_PLAY, 150, 120),
            (12, 3) => (flavor::HORN_HANDLE, 170, 100),
            (0, 5) => (flavor::GS_RISE, 130, 100),
            (0, 6) => (flavor::GS_SWEEP, 130, 100),
            (1, 9 | 10) => (flavor::SNS_BASH, 150, 120),
            _ => return None,
        };
        Some((
            setting,
            power,
            ko,
            weapon != 11 || !matches!(index, 11 | 12 | 116 | 117),
        ))
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn pair_sigil(actor: u32, hit: u32, row: u32, flags: u32) -> u32 {
    unsafe {
        if let Some((id, power, ko, flash)) = native(actor, hit, row, flags)
            && enabled(id)
            && get::<i16>(hit, 56) > 0
        {
            let motion = u32::from(get::<u16>(hit, 56));
            put(hit, 56, (motion * u32::from(power) / 100).min(32767) as u16);
            let stun = get::<i8>(hit, 86);
            if stun > 0 && ko != 100 {
                put(hit, 86, (stun as u16 * ko / 100).min(127) as u8);
            }
            if flash {
                schedule(actor);
            }
        }
        if super::sigil_drill::issue(actor, hit, row) {
            schedule(actor)
        }
        super::sns_wave::arm(actor, hit, row);
        next_sigil(actor, hit, row, flags)
    }
}

// 8152D492 shares the horn flag. Keep any GU-owned 0x200 intact.
static TAUNT: Shared<Option<u32>> = Shared::new(None);
unsafe fn taunt(actor: u32, weapon: Option<u8>) {
    unsafe {
        let active = weapon.is_some_and(|w| {
            w <= 18
                && action::current(actor) == (0x800, 2)
                && get::<u8>(actor, 5) == 1
                && enabled(flavor::DECOY + u32::from(w))
        });
        TAUNT.with(|owner| {
            let flags = get::<u32>(actor, 9488);
            if active && flags & 0x200 == 0 {
                put(actor, 9488, flags | 0x200);
                *owner = Some(actor);
            } else if !active && *owner == Some(actor) {
                // 1/154 is the GU horn action. It can take over this bit.
                if action::current(actor) != (1, 154) {
                    put(actor, 9488, flags & !0x200);
                }
                *owner = None;
            }
        });
    }
}

pub(super) static TRAVEL: flavor::travel::Weapon = flavor::travel::Weapon {
    before: prepare_travel,
    after: finish_travel,
};

unsafe fn travel_bonus(actor: u32, weapon: Option<u8>, skill: f32) -> f32 {
    use flavor::travel::{self, Motion};
    let Some(w) = weapon else { return skill };
    let Some(motion) = (unsafe { travel::motion(actor, w) }) else { return skill };
    // 817CC7F2 takes the largest common contribution. 817DF7EE (SnS)
    // and weapon-specific charge bonuses are outside that maximum.
    let common = if w <= 18 && enabled(flavor::DRAWN_MOVE + u32::from(w)) {
        skill.max(0.2)
    } else {
        skill
    };
    common + match motion {
        Motion::Walk if w == 1 && flavor::hiden::active(1) => 0.2,
        Motion::Axe if enabled(flavor::AXE_MOVE) => 0.2,
        Motion::Hammer if enabled(39) => 0.15,
        Motion::Hammer if enabled(40) => 0.25,
        Motion::Hammer if enabled(41) => 0.35,
        _ => 0.,
    }
}

unsafe extern "C" fn prepare_travel(actor: u32, skill: f32) -> f32 {
    unsafe {
        let weapon = kind(actor);
        let sigils = super::components::active(flavor::component::SIGILS);
        if !sigils && weapon != Some(1) {
            if weapon == Some(9) {
                super::sigil_loadout::update(actor, weapon);
            }
            return skill;
        }
        if sigils && (weapon.is_some() || hunter::local() == Some(actor)) {
            if action::current(actor) != (0x800, 0) || get::<u8>(actor, 5) != 1 {
                WAVE.with(|s| *s = None);
            }
            super::sigil_loadout::update(actor, weapon);
            super::sigil_cut_arc::update(actor, weapon);
            super::sigil_shells::update(actor, weapon);
            super::sigil_drill::update(actor, weapon);
            taunt(actor, weapon);
        }
        travel_bonus(actor, weapon, skill)
    }
}

unsafe extern "C" fn finish_travel(actor: u32) {
    unsafe {
        if super::components::active(flavor::component::SIGILS) {
            advance(actor);
            super::azure::update(actor);
        }
    }
}

// 38. GU has just initialized the personal reward factor to 1. The native
// kitchen roll, fees, extra payments, rounding and wallet cap follow this.
#[unsafe(no_mangle)]
unsafe extern "C" fn pair_reward(equip: u32, result: u32) {
    unsafe {
        let mgr = get::<u32>(forge::mem::text_addr(), 0x1885b58);
        if mgr == 0 || equip != mgr + 124 || get::<u8>(mgr, 40028) != 0 {
            return;
        }
        let mut w = u32::from(get::<u8>(equip, 1236));
        if w == 0
            && let Some(EquippedWeapon::Custom(id)) =
                registry::WeaponRegistry::current().and_then(|r| r.equipped())
        {
            w = u32::from(id.get());
        }
        if w > 18 {
            return;
        }
        let p = super::menu::amount(flavor::REWARD + 6 * w);
        if p != 0 {
            put(result, 120, (100 + p) as f32 / 100.0);
        }
    }
}
