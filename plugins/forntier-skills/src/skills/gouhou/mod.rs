//! T156 / E401. PC mhfdat +0x594 rows 69..=71 grant E288, E350 and E349.
use super::Skill;

pub(super) const SKILL: Skill = Skill {
    system_id: 156,
    effect_id: 401,
    children: &[288, 350, 349],
    install: None,
    events: None,
    changed: None,
};

pub(super) const FIRST: Skill = Skill {
    effect_id: 399,
    children: &[92, 197, 145],
    ..SKILL
};
pub(super) const SECOND: Skill = Skill {
    effect_id: 400,
    children: &[93, 197, 146],
    ..SKILL
};
pub(super) const MENU: super::MenuEntry = super::MenuEntry {
    effect_id: SKILL.effect_id,
    bit: 2,
    name: c"豪放+3",
    help: c"免疫咆哮、风压、震动，骑乘也防吼。\r\n耳栓强化+1起可抵御辿异强吼。\r\n风压强化+1起可抵御辿异强风。",
    sections: sections!(
        "免疫咆哮、风压和震动造成的硬直。\r\n骑乘时也能抵御咆哮。",
        "豪放+1、+2、+3抵御辿异强吼，\r\n分别需要耳栓强化+3、+2、+1。",
        "辿异强风需要风压强化+3、+2、+1。\r\n仅限本人。普通攻击伤害另算。",
    ),
};
