//! T102 / E232. 81742C8C -> 81742BE0. Stamina *capacity*, not current stamina.
use super::{Event, Skill, Source, action, local};

pub(in crate::skills) const TRUE_GUTS: Skill = Skill::passive(102, 232, &[Source::Health], apply);

unsafe fn apply(event: Event<'_>) {
    if let Event::Lethal {
        actor,
        hp,
        route: 0 | 2 | 5,
        survive,
        ..
    } = event
        && hp >= 50
        && unsafe { local(actor) }
    {
        // GU 2F38F8 applies incoming paralysis after HP loss. Test the existing
        // status only. Sleep, ordinary stun and a new paralysis hit are distinct.
        let capacity = unsafe { *((actor + 5092) as *const f32) };
        let paralysis = unsafe { *((actor + 10412) as *const i32) };
        // FZ 0x40800000 is the E498-cleared blast status. GU 2F38F8
        // writes the timer from +12850 only after settling the current hit.
        let blast = unsafe { *((actor + 10464) as *const i16) };
        // 2A9820 also covers the transitional and alternate paralysis actions.
        let allowed = capacity >= 300.
            && paralysis <= 0
            && blast <= 0
            && !matches!(unsafe { action::current(actor) }, (64, 30..=32 | 113..=114));
        trace!(
            "E232 hp={} capacity={} paralysis={} blast={} granted={}",
            hp, capacity as i32, paralysis, blast, allowed
        );
        if allowed {
            survive.grant();
        }
    }
}
