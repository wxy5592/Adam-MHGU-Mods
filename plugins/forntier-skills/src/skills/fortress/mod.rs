//! PC T212, type-1 combinations 354..359. No stance gate on these edges.
use super::{
    Skill,
    components::local,
    equipment,
    events::{Event, Source},
};

pub(super) const FIRST: Skill = Skill {
    system_id: 212,
    effect_id: 511,
    children: &[40, 184, 353],
    install: None,
    events: None,
    changed: None,
};
pub(super) const SECOND: Skill = Skill {
    effect_id: 512,
    children: &[41, 289, 353],
    ..FIRST
};

pub(super) const MENU: super::MenuEntry = super::MenuEntry {
    effect_id: 512,
    bit: 16,
    name: c"要塞+2",
    help: c"防御性能+2、绝伦、武器操作。\r\n强化+1即可突破防御性能上限。",
    sections: sections!(
        "两档均加快普通拔刀和收刀。\r\n低档提供跑者，高档提供绝伦。",
        "防御性能强化只提高防御部分。\r\n防性超过+2时扩大防御范围并减耗。",
        "突破后长枪和铳枪举盾可全向防御，\r\n龙击炮冷却缩短20%。",
    ),
};

// 8122AFA0 promotes the child, then Q020 tests the excess, not the
// selected Z rank. Resolve the strongest source once for each query.
const SOURCES: &[Source] = &[
    Source::Resistance,
    Source::GuardAngle,
    Source::GuardPower,
    Source::Wyvern,
    Source::Health,
];
pub(super) const GUARD_ONE: Skill = Skill::passive(5, 40, SOURCES, apply::<1>);
pub(super) const GUARD_TWO: Skill = Skill::passive(5, 41, SOURCES, apply::<2>);

unsafe fn apply<const BASE: u8>(event: Event<'_>) {
    let Event::Defense { actor, rank, .. } = event else {
        return;
    };
    if !unsafe { local(actor) } {
        return;
    }
    // Native probes or the controller still own the action window. Heavy
    // bowgun (FZ 1) is excluded from promotion by 8122AFA0.
    let Some(kind) = (unsafe { equipment::local_kind(actor) }) else {
        return;
    };
    if !matches!(kind, 0 | 1 | 3 | 4 | 7 | 8 | 9 | 14 | 16..=18) {
        return;
    }
    let boost = if kind == 4 {
        0
    } else {
        crate::menu::boost(17) as u8
    };
    rank.set(rank.get().max((BASE + boost).min(3)));
}
