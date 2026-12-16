//! MHF-Z T148 / E491. GU's strongest poison is fully blocked on request.
use super::Skill;

// E370, PC combination rows 235..237. E491 remains a separate parent.
pub(super) const NORMAL: Skill = Skill {
    system_id: 148,
    effect_id: 370,
    children: &[11, 2, 5],
    install: None,
    events: None,
    changed: None,
};

pub(super) const SKILL: Skill = Skill {
    system_id: 148,
    effect_id: 491,
    children: &[11, 2, 5, 17, 14, 366, 498],
    install: None,
    events: None,
    changed: None,
};

pub(super) const HALF: Skill = Skill {
    effect_id: 369,
    children: &[10, 1, 4],
    ..NORMAL
};
pub(super) const MENU: super::MenuEntry = super::MenuEntry {
    effect_id: SKILL.effect_id,
    bit: 3,
    name: c"状态异常无效【多种】",
    help: c"免疫毒、猛毒、剧毒、麻痹和睡眠。\r\n防止雪人、全身泡沫、恶臭、爆破异常\r\n和防御力下降。攻击本身仍会造成伤害。",
    sections: sections!(
        "免疫毒、猛毒、剧毒、麻痹、睡眠、雪人、\r\n全身泡沫、恶臭、爆破异常及降防。",
        "任务中开启即生效，防止新的异常。\r\n已经生效的异常不会立即解除。",
        "仅保护自己的猎人，不减免攻击伤害。\r\n轻度泡沫、气绝和属性异常仍会生效。",
    ),
};
