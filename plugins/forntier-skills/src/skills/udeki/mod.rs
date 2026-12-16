//! T217 / E519 腕利き. PC combination rows 364..=367 in source order.
use super::Skill;

pub(super) const SKILL: Skill = Skill {
    system_id: 217,
    effect_id: 519,
    children: &[190, 452, 353, 232],
    install: None,
    events: None,
    changed: None,
};

pub(super) const MENU: super::MenuEntry = super::MenuEntry {
    effect_id: SKILL.effect_id,
    bit: 5,
    name: c"熟练",
    help: c"快吃、收刀移速+2、快速拔刀收刀。\r\n体力和耐力上限均达50时，\r\n致命伤留1血。麻痹、爆破异常时无效。",
    sections: sections!(
        "加快吃喝、收刀移动和普通拔刀收刀。\r\n真根性可在致命一击后保留1点体力。",
        "真根性要求体力和耐力上限均达到50，\r\n且自己未陷入麻痹或爆破异常。",
        "仅限自己的猎人。持刀移动、拔刀攻击\r\n和勇气纳刀不加速。",
    ),
};
