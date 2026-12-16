//! Independent MHF-Z effects. GU resistance events already exclude menu and crafting checks.
use super::super::events::Ailment;
use super::{Event, Skill, Source, local_defender};

// E011 also blocks GU deadly poison, which bypasses the ordinary skill lookup.
pub(in crate::skills) const POISON: Skill =
    Skill::passive(46, 11, &[Source::Resistance, Source::Unguarded], poison);
pub(in crate::skills) const PARALYSIS: Skill =
    Skill::passive(57, 2, &[Source::Resistance], |e| unsafe {
        resist(e, Ailment::Paralysis)
    });
pub(in crate::skills) const SLEEP: Skill =
    Skill::passive(25, 5, &[Source::Resistance], |e| unsafe {
        resist(e, Ailment::Sleep)
    });
pub(in crate::skills) const SNOW: Skill =
    Skill::passive(75, 17, &[Source::Resistance], |e| unsafe {
        resist(e, Ailment::Snow)
    });
pub(in crate::skills) const DEODORANT: Skill =
    Skill::passive(74, 14, &[Source::Resistance], |e| unsafe {
        resist(e, Ailment::Stench)
    });
pub(in crate::skills) const IRON_SKIN: Skill =
    Skill::passive(146, 366, &[Source::Resistance], |e| unsafe {
        resist(e, Ailment::DefenseDown)
    });
pub(in crate::skills) const BLAST_RESISTANCE: Skill =
    Skill::passive(204, 498, &[Source::Resistance], |e| unsafe {
        resist(e, Ailment::Blast)
    });

unsafe fn resist(event: Event<'_>, target: Ailment) {
    if let Event::Resistance {
        actor,
        ailment,
        protection,
    } = event
        && ailment == target
        && unsafe { local_defender(actor) }
    {
        protection.grant();
    }
}

unsafe fn poison(event: Event<'_>) {
    match event {
        Event::Unguarded {
            actor,
            deadly_poison: Some(block),
            ..
        } if unsafe { local_defender(actor) } => block.grant(),
        _ => unsafe { resist(event, Ailment::Poison) },
    }
}

// GU stores new poison doses and the two disable timers in the incoming hit.
// Only reduce a newly applied amount. Full immunity wins through the stock checks.
const fn half(t: u16, e: u16, idx: usize) -> Skill {
    let apply: unsafe fn(Event<'_>) = match idx {
        0 => |e| unsafe { reduce(e, 0) },
        1 => |e| unsafe { reduce(e, 1) },
        _ => |e| unsafe { reduce(e, 2) },
    };
    Skill::passive(t, e, &[Source::Unguarded, Source::Resistance], apply)
}
pub(in crate::skills) const HALF_POISON: Skill = half(46, 10, 0);
pub(in crate::skills) const HALF_PARALYSIS: Skill = half(57, 1, 1);
pub(in crate::skills) const HALF_SLEEP: Skill = half(25, 4, 2);

unsafe fn reduce(event: Event<'_>, idx: usize) {
    if let Event::Mitigate { actor, mask } = event
        && unsafe { local_defender(actor) }
    {
        mask.set(mask.get() | (1 << idx));
    }
}
