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
    help: c"免疫咆哮、风压和震动引起的硬直。\r\n骑乘时也有听觉保护。\r\n仍会受到攻击本身的伤害。",
    sections: sections!(
        "免疫咆哮、风压和震动造成的硬直。\r\n骑乘时也能抵御咆哮。",
        "任务中开启即生效，无需主动防御。\r\n免疫咆哮不会自动触发反射。",
        "仅保护自己的猎人，队友不受影响。\r\n攻击本身仍会造成伤害。",
    ),
};
