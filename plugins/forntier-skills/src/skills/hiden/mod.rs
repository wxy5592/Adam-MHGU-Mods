//! Frontier weapon skills. These graph roots have their own WFL1 page,
//! never a second switch in the regular skill menu.
use super::{
    GRAPH, HIDDEN, Skill, equipment,
    events::{self, Event, Source, Subscription},
    levels,
};
use mhfz_sdk::flavor::hiden::{self as api, WEAPONS};
use mhgu_sdk::{sync::Shared, weapon::style::hunter};

// E313, E321 and E329 are three routes in the same particle list.
#[cfg(skill_fx)]
pub(super) static BANK: mhgu_sdk::weapon::style::particle::Bank =
    mhgu_sdk::weapon::style::particle::Bank::new_async(
        cr"effect\frontier_hiden\particles",
        include_bytes!(concat!(env!("CARGO_MANIFEST_DIR"), "/target/skills-fx/hiden.bin")),
    );

// Each row contains T and the full skill E. The
// preceding three ranks run in descending E order, not in ascending order.
const IDS: [(u16, u16); WEAPONS.len()] = [
    (129, 305),
    (130, 309),
    (131, 313),
    (132, 317),
    (133, 321),
    (134, 325),
    (135, 329),
    (136, 333),
    (137, 337),
    (138, 341),
    (139, 345),
    (187, 466),
    (211, 506),
    (224, 530),
];
const RANKS: usize = 4;

struct Extension {
    kind: u8,
    min: u8,
    sources: &'static [Source],
    apply: unsafe fn(Event<'_>),
    changed: fn(),
}

macro_rules! extensions {
    ($($name:ident => ($kind:literal, $min:literal),)*) => {
        $(pub(in crate::skills) mod $name;)*
        const EXTENSIONS: &[Extension] = &[$(Extension {
            kind: $kind,
            min: $min,
            sources: $name::SOURCES,
            apply: $name::apply,
            changed: $name::changed,
        },)*];
    };
}

// SnS movement uses paired-weapons' 281F00 hook. Tonfa gauges use the
// tonfa controller. Both read HID1 without an extra combat handler here.
extensions! {
    dual => (11, 4),
    great => (0, 4),
    long => (7, 4),
    hammer => (2, 4),
    horn => (12, 4),
    lance => (3, 4),
    gunlance => (9, 4),
    heavy => (4, 4),
    light => (6, 2),
    bow => (10, 2),
    axe => (8, 4),
    magnet => (16, 4),
}

const fn extension(kind: u8, rank: u8) -> Option<&'static Extension> {
    let mut i = 0;
    while i < EXTENSIONS.len() {
        let ext = &EXTENSIONS[i];
        if ext.kind == kind && rank >= ext.min {
            return Some(ext);
        }
        i += 1;
    }
    None
}

const fn node(index: usize) -> Skill {
    let row = index / RANKS;
    let rank = (index % RANKS + 1) as u8;
    let kind = WEAPONS[row] as u8;
    let (system_id, base) = IDS[row];
    let children: &[u16] = match (kind, rank) {
        (_, 1) => &[],
        (4, 2..=3) => &[457],
        (4, _) => &[457, 288],
        (6 | 10, 2..=3) => &[],
        (6 | 10, _) => &[288],
        (_, 2..=3) => &[367],
        (7, 4) => &[367, 288, 293],
        _ => &[367, 288],
    };
    let mut sub = Subscription::active(&[Source::Stats], apply);
    if kind == 0 && rank >= 4 {
        sub.required |= super::setsuna::EVENTS.required;
    }
    if let Some(ext) = extension(kind, rank) {
        sub.required |= Subscription::active(ext.sources, ext.apply).required;
        if kind == 10 && rank >= 4 {
            sub.required |= Subscription::active(bow::FULL, ext.apply).required;
        }
    }
    Skill {
        system_id,
        effect_id: base + 4 - rank as u16,
        events: Some(sub),
        install: None,
        children,
        changed: Some(super::refresh_status),
    }
}

pub(super) const fn nodes() -> [Skill; IDS.len() * RANKS] {
    let mut out = [node(0); IDS.len() * RANKS];
    let mut i = 0;
    while i < out.len() {
        out[i] = node(i);
        i += 1;
    }
    out
}

pub(super) const fn combine<const N: usize>(a: &[Skill], b: &[Skill]) -> [Skill; N] {
    let mut out = [a[0]; N];
    let mut i = 0;
    while i < N {
        out[i] = if i < a.len() { a[i] } else { b[i - a.len()] };
        i += 1;
    }
    out
}

fn row(weapon: u32) -> Option<usize> {
    WEAPONS.iter().position(|&kind| kind == weapon)
}

extern "C" fn read(weapon: u32) -> u32 {
    row(weapon).and_then(crate::menu::hiden).unwrap_or(u32::MAX)
}

extern "C" fn write(weapon: u32, value: u32) -> bool {
    value <= 4 && row(weapon).is_some_and(|i| crate::menu::set_hiden(i, value))
}

pub(super) fn selected(ready: u64) -> Option<usize> {
    if HIDDEN.is_empty() || crate::jewel_only() || !crate::menu::any_hiden() {
        return None;
    }
    let kind = unsafe {
        let manager = *((forge::mem::text_addr() + 0x1885b58) as *const u32);
        let actor = hunter::local()?;
        if manager == 0
            || *((manager + 40028) as *const u8) != 0
            || *((actor + 5068) as *const u8) & 4 != 0
        {
            return None;
        }
        equipment::local_kind(actor)?
    };
    let i = row(u32::from(kind))?;
    let level = crate::menu::hiden(i)?;
    if level == 0 {
        return None;
    }
    let root = levels::ROOTS.len() + i * RANKS + level as usize - 1;
    (GRAPH.required[root] & !ready == 0).then_some(root)
}

fn key(root: usize) -> (u8, u8) {
    let index = root - levels::ROOTS.len();
    (WEAPONS[index / RANKS] as u8, (index % RANKS + 1) as u8)
}

pub(super) fn grants(root: usize, effect: u16) -> bool {
    if effect == 293 && key(root).0 == 7 {
        // The same GU gauge that 2A309C updates. Neither the blinking
        // timer nor the katana's blade colour is a source of Razor Sharp.
        return unsafe { hunter::local().is_some_and(|a| *((a + 10112) as *const i32) >= 100) };
    }
    true
}

pub(crate) fn rank(weapon: u8) -> u8 {
    selected(events::ready())
        .map(key)
        .filter(|&(w, _)| w == weapon)
        .map_or(0, |(_, r)| r)
}

extern "C" fn active(weapon: u32) -> u32 {
    u8::try_from(weapon).map_or(0, |w| u32::from(rank(w)))
}

pub(super) unsafe fn publish() {
    static API: api::Api = api::Api {
        read,
        write,
        rank: active,
    };
    if HIDDEN.is_empty() {
        return;
    }
    if !unsafe { api::publish(&API) } {
        forge::log::prelude::warn!("skills: duplicate HidenV1 service");
    }
}

// Changes made in the weapon menu are visible immediately. Detect equipment
// and character changes even when no previous weapon event is dispatched.
pub(crate) fn observe() {
    if HIDDEN.is_empty() {
        return;
    }
    static LAST: Shared<Option<(usize, u32, u8, u8)>> = Shared::new(None);
    let current = selected(events::ready()).and_then(|root| {
        let (w, r) = key(root);
        Some((crate::menu::slot()?, unsafe { hunter::local()? }, w, r))
    });
    let before = LAST.with(|last| core::mem::replace(last, current));
    if before != current {
        for ext in EXTENSIONS {
            if [before, current]
                .into_iter()
                .flatten()
                .any(|(_, _, w, r)| w == ext.kind && r >= ext.min)
            {
                (ext.changed)();
            }
        }
    }
}

fn multiplier(kind: u8, rank: u8) -> f32 {
    match (kind, rank) {
        (_, 1) => 0.8,
        (_, 2) => 1.0,
        (1, 3) => 1.2,
        (_, 3) => 1.1,
        (1 | 4 | 6 | 10, _) => 1.3,
        _ => 1.2,
    }
}

unsafe fn apply(event: Event<'_>) {
    let Some((kind, level)) = selected(events::ready()).map(key) else {
        return;
    };
    if let Event::Stats { actor, modifiers } = event
        && unsafe { hunter::local() } == Some(actor)
    {
        modifiers.base_hiden(multiplier(kind, level));
    }
    if let Some(ext) = extension(kind, level) {
        unsafe { (ext.apply)(event) };
    }
}
