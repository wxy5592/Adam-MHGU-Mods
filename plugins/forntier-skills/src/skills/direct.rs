//! Direct activation is a per-character preview. No bits or paths in FSK1.
#[cfg(not(feature = "direct-test"))]
#[inline(always)]
pub(super) const fn rank(_: u16) -> Option<u16> {
    None
}

#[inline]
pub(super) fn active(e: u16) -> bool {
    rank(e).is_some()
}

#[cfg(feature = "direct-test")]
pub(crate) use preview::*;

#[cfg(feature = "direct-test")]
mod preview {
    use super::super::{GRAPH, MENU, MenuEntry, NODES, equipment, events, index, levels};
    use crate::menu;
    use core::ffi::CStr;
    use mhgu_sdk::sync::Shared;

    // Indexed by the menu bit, independent of menu order and promoted rank.
    // menu_order checks the bound for every registered skill.
    static OPTIONS: Shared<[[bool; menu::STEADY_FIELDS]; 3]> =
        Shared::new([[false; menu::STEADY_FIELDS]; 3]);

    pub(crate) fn help(e: u16) -> Option<&'static CStr> {
        Some(match e {
            252 => c"测试：按所选档发动饿狼。\r\n无视耐力上限和强走，不改耐力。\r\n需开启技能，重启后关闭。",
            454 => c"测试：每次实际消耗弹或瓶时\r\n直接触发保底节约。\r\n需开启技能，重启后关闭。",
            459 => c"测试：所选魂直接满足紫喝条件。\r\n仍按原概率判定，不赠送另一色。\r\n需开启技能，重启后关闭。",
            461 => c"测试：物攻直接叠满至+80。\r\n回血仍需命中，按原档位判定。\r\n需开启技能，重启后关闭。",
            463 => c"测试：体力不足100也可转换。\r\n仍按实际命中部位比较肉质。\r\n需开启技能，重启后关闭。",
            473 | 501 => c"测试：直接发动自带的火事场力。\r\n按实际档位加成，不扣体力。\r\n需开启技能，重启后关闭。",
            480 => c"测试：触发一次回斩。强化时\r\n保持免耗，反击仍需成功回避。\r\n需开启技能，重启后关闭。",
            525 => c"测试：剑神+3常驻磨刀保护。\r\n不回满斩味，低档无此效果。\r\n需开启技能，重启后关闭。",
            494 => c"测试：缠雷直接蓄满并保持。\r\n关闭后从头蓄积。\r\n需开启技能，重启后关闭。",
            502 => c"测试：巧击物攻保持+100，\r\n开启任一档强化时保持+220。\r\n需开启技能，重启后关闭。",
            514 => c"测试：雌伏直接满层。强化时\r\n仍需防御成功才能回斩。\r\n需开启技能，重启后关闭。",
            516 => c"测试：持刀时猛进保持二段，\r\n强化时保持三段，收刀解除。\r\n需开启技能，重启后关闭。",
            520 => c"测试：幕无保持二段，\r\n强化时保持三段。\r\n需开启技能，重启后关闭。",
            523 => c"测试：空隙直接蓄满并保持。\r\n射击增伤仍需命中适正距离前段。\r\n需开启技能，重启后关闭。",
            529 => c"测试：狮子奋迅保持三段。\r\n无需攻击或防御蓄积。\r\n需开启技能，重启后关闭。",
            _ => return None,
        })
    }

    pub(crate) fn selected(slot: usize, row: &MenuEntry) -> bool {
        OPTIONS.with(|s| s[slot][row.bit])
    }

    // A switch can only bypass a condition on an already equipped root.
    // Never test a promoted child or a party grant as a substitute for it.
    pub(crate) fn rank(e: u16) -> Option<u16> {
        let slot = menu::slot()?;
        let row = MENU.iter().find(|r| r.effect_id == e)?;
        if !selected(slot, row) {
            return None;
        }
        available(row)
    }

    fn available(row: &MenuEntry) -> Option<u16> {
        if row.restriction().is_some() {
            return None;
        }
        let id = row.effective(menu::selected_rank(row));
        let i = levels::ROOTS.iter().position(|r| r.effect_id == id)?;
        (GRAPH.required[i] & !events::ready() == 0).then_some(id)
    }

    pub(crate) fn set(slot: usize, row: &MenuEntry, value: u32) -> bool {
        if value > 1 || menu::slot() != Some(slot) || help(row.effect_id).is_none() {
            return false;
        }
        let on = value != 0;
        if OPTIONS.with(|s| core::mem::replace(&mut s[slot][row.bit], on)) == on {
            return true;
        }
        if let Some(id) = available(row) {
            // Retire the previous gauge/timer even if the grant itself is unchanged.
            if matches!(row.effect_id, 473 | 501) {
                equipment::request_refresh();
            } else if let Some(change) = NODES[index(id)].changed {
                change();
            }
            equipment::finish_changes();
        }
        true
    }
}

// E179 and E180 can come from different roots at the same time.
// Resolve the precise grant before taking the strongest active bonus.
#[inline]
pub(super) fn heroics(e: u16) -> bool {
    [473, 501].into_iter().filter_map(rank)
        .any(|id| super::NODES[super::index(id)].children.contains(&e))
}
