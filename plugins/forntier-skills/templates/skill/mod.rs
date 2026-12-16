//! 填写 MHF-Z 效果编号、原始表行或函数地址、GU 适配差异。
use super::Skill;

pub(super) const SKILL: Skill = Skill {
    system_id: 0,    // 填 MHF-Z 技能系统 T 编号，如 T223 填 223。菜单按此编号升序排列。
    effect_id: 0,    // 填 MHF-Z 发动效果 E 编号，如 E529 填 529。同一系统按此编号升序排列。
    children: &[], // 只列直接子 E。复合技能也可作子技能。
    install: None, // 仅供额外 SDK 注册，禁止在此安装战斗 Hook。
    events: None,  // 需要事件时按下方示例填写，列出所有必需来源。
    changed: None, // 保存后首次启用或最后一个有效来源关闭时调用。
};

// 仅需被引用时省略此行及整个菜单定义，只在 NODES 注册一次。
pub(super) const MENU: super::MenuEntry = super::MenuEntry {
    effect_id: SKILL.effect_id,
    bit: usize::MAX, // 改成未使用的永久存档位，范围 0..=506。
    name: c"技能名称", // 原版发动效果的简中名。保留原有数字或文字档位，仅多档同名且无法区分时补标等级。
    help: c"触发条件。\r\n技能效果。",
    sections: sections!(
        "说明技能的实际效果。",
        "说明何时发动和失效。",
        "说明适用对象及例外。",
    ),
};

// use super::events::{Event, Source, Subscription};
// events: Some(Subscription::new(&[Source::Guard, Source::Valor], on_event)),
// unsafe fn on_event(event: Event<'_>) {
//     if !SKILL.enabled() { return; }
//     if let Event::Guard { actor, just, dual } = event {
//         // 先校验猎人和攻击来源，再处理技能效果。
//     }
// }
