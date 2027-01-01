//! MHF-Z 817CF8E6, effect 518 -> object 104 -> attack 105 -> shape 53.
use super::{
    Skill,
    events::{Event, Source, Subscription},
};
use mhgu_sdk::weapon::style::guard;
#[cfg(damage_trace)]
use mhgu_sdk::weapon::style::{action, hunter};

#[cfg(skill_fx)]
pub(super) mod fx;
pub(super) mod hit;

pub(super) const SKILL: Skill = Skill {
    system_id: 157,
    effect_id: 518,
    children: &[],
    install: None,
    events: Some(
        Subscription::new(
            &[Source::Guard, Source::Valor, Source::CollisionEnd],
            on_event,
        )
        .with_synthetic(hit::intercept),
    ),
    changed: None,
};

pub(super) const fn lower(effect_id: u16) -> Skill {
    Skill {
        effect_id,
        events: Some(Subscription::active(
            &[Source::Guard, Source::Valor, Source::CollisionEnd],
            |event| {
                if matches!(event, Event::Guard { .. }) {
                    unsafe { handle_guard(event) }
                }
            },
        )),
        ..SKILL
    }
}
pub(super) fn rank() -> usize {
    if SKILL.enabled() {
        return 4;
    }
    for (i, e) in [402, 403, 404].into_iter().enumerate() {
        if super::NODES.iter().any(|s| s.effect_id == e && s.enabled()) {
            return i + 1;
        }
    }
    0
}
pub(super) const MENU: super::MenuEntry = super::MenuEntry {
    effect_id: SKILL.effect_id,
    bit: 0,
    name: c"反射",
    #[cfg(skill_fx)]
    help: c"防御、GP或太刀化解成功时闪光反击，\r\n打击前方最近的部位，命中时溅出火花。\r\n挡下吼叫也能触发，不额外消耗斩味。",
    #[cfg(not(skill_fx))]
    help: c"防御、GP或太刀化解成功时，\r\n对前方范围内最近的部位造成打击伤害。\r\n挡下吼叫也能触发，不额外消耗斩味。",
    sections: sections!(
        "反击造成动作值68的打击伤害，\r\n不额外消耗斩味。",
        "成功防御怪物攻击、GP或太刀化解。\r\n挡下吼叫也能触发，勇气纳刀无效。",
        "仅限带斩味的近战武器。\r\n只打击前方范围内最近的一个部位。",
    ),
};
const REFLECT_RADIUS: f32 = 300.0;

unsafe fn on_event(event: Event<'_>) {
    if let Event::CollisionEnd { manager } = event {
        return unsafe { hit::after_collision(manager) };
    }
    // This lifecycle subscription also services jewel-only guards and pending hits.
    if matches!(rank(), 0 | 4) {
        unsafe { handle_guard(event) }
    }
}
unsafe fn handle_guard(event: Event<'_>) {
    if let Event::Guard {
        actor, dual: _dual, ..
    } = event
    {
        unsafe {
            let accepted = guard::is_monster_contact(actor);
            trace!(
                "guard weapon={} action={:?} source={} type={} valor={} accepted={} enabled={}",
                hunter::equipped_weapon(actor).unwrap_or(255),
                action::current(actor),
                *((actor + 12826) as *const u16),
                *((actor + 12822) as *const u8),
                u32::from(_dual),
                accepted,
                enabled()
            );
            if accepted {
                if let Some(owner) = super::setsuna::timed_owner(actor, _dual) {
                    hit::counter(
                        actor,
                        if rank() == 4 { REFLECT_RADIUS } else { 200. },
                        Some(owner),
                    );
                } else {
                    on_guard(actor);
                }
            }
        }
    }
}

// Named for the matching-ELF replay only. Keep these calls local to the NRO.
core::arch::global_asm!(
    ".hidden frontier_reflect",
    ".hidden skills_reflect_enabled",
    ".hidden skills_on_guard"
);

#[inline(never)]
#[unsafe(export_name = "skills_reflect_enabled")]
extern "C" fn enabled() -> bool {
    rank() != 0
}

/// Only called on the game thread, with a live local quest hunter.
#[inline(never)]
#[unsafe(export_name = "skills_on_guard")]
unsafe extern "C" fn on_guard(actor: u32) {
    if enabled() {
        unsafe { hit::reflect(actor, if rank() == 4 { REFLECT_RADIUS } else { 200. }) };
    } else {
        trace!("skip skill_off");
    }
}
