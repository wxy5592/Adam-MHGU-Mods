//! E288, E350 and E349 protect independent GU reaction families.
use super::super::events::Protection;
use super::{Event, Skill, Source, local_defender};

pub(in crate::skills) const SUPER_EARPLUGS: Skill =
    Skill::passive(36, 288, &[Source::Roar], earplugs);
pub(in crate::skills) const TREMOR_RESISTANCE_2: Skill =
    Skill::passive(77, 350, &[Source::Unguarded], tremor);
pub(in crate::skills) const STORM_WIND: Skill = Skill::passive(54, 349, &[Source::Unguarded], wind);

unsafe fn grant(actor: u32, _kind: u32, protection: &Protection) {
    if !protection.granted() && unsafe { local_defender(actor) } {
        protection.grant();
        trace!("reaction actor={:x} kind={}", actor, _kind);
    }
}

unsafe fn earplugs(event: Event<'_>) {
    if let Event::Roar {
        actor,
        kind: kind @ 37..=47,
        protection,
    } = event
    {
        unsafe { grant(actor, kind, protection) };
    }
}

unsafe fn tremor(event: Event<'_>) {
    if let Event::Unguarded {
        actor,
        kind: kind @ (18 | 19),
        protection,
        ..
    } = event
    {
        unsafe { grant(actor, kind.into(), protection) };
    }
}

unsafe fn wind(event: Event<'_>) {
    // GU 2F2874 reduces wind 7 to 6 even with skill 12. Protect all four.
    if let Event::Unguarded {
        actor,
        kind: kind @ 4..=7,
        protection,
        ..
    } = event
    {
        unsafe { grant(actor, kind.into(), protection) };
    }
}

macro_rules! reaction {
    ($name:ident,$sys:literal,$e:literal,$src:ident,$pattern:pat) => {
        pub(in crate::skills) const $name: Skill =
            Skill::passive($sys, $e, &[Source::$src], |event| {
                if let Event::$src {
                    actor,
                    kind: kind @ $pattern,
                    protection,
                    ..
                } = event
                {
                    unsafe { grant(actor, kind as u32, protection) }
                }
            });
    };
}
reaction!(EARPLUGS, 36, 92, Roar, 37..=41);
reaction!(HIGH_EARPLUGS, 36, 93, Roar, 37..=47);
reaction!(TREMOR_RESISTANCE, 77, 197, Unguarded, 18);
reaction!(LARGE_WIND, 54, 145, Unguarded, 4..=5);
reaction!(DRAGON_WIND, 54, 146, Unguarded, 4..=6);
