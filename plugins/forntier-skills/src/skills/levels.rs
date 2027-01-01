//! One menu row per system. Each rank is an independent graph root.
use super::{MENU, MenuEntry, NODES, index};
use core::ffi::CStr;

// Keep the on bit. A zero offset means the old maximum rank.
pub(crate) const START: usize = 448;
pub(crate) const fn field(row: &MenuEntry) -> usize {
    match row.effect_id { 485 => crate::menu::STEADY_FIELDS, 454 => crate::menu::AMMO_FIELDS, 461 => crate::menu::VAMPIRE_FIELDS, 463 => 472, 473 => 462, 512 => 500, 517 => 504, _ => START + row.bit * 2 }
}

const fn lower(top: u16) -> &'static [u16] {
    match top {
        454 => &[453],
        485 => &[483, 484],
        461 => &[460],
        463 => &[462],
        473 => &[472],
        252 => &[251],
        491 => &[369, 370],
        401 => &[399, 400],
        518 => &[402, 403, 404],
        456 => &[455],
        459 => &[458],
        525 => &[492, 493],
        512 => &[511],
        517 => &[413, 414],
        497 => &[496],
        528 => &[527],
        _ => &[],
    }
}

impl MenuEntry {
    pub(crate) const fn max(&self) -> u32 {
        if self.effect_id == 517 {
            2
        } else if self.effect_id == 518 {
            3
        } else {
            lower(self.effect_id).len() as u32 + 1
        }
    }
    pub(crate) fn effect(&self, level: u32) -> u16 {
        if level == 0 {
            return 0;
        }
        lower(self.effect_id)
            .get(level as usize - 1)
            .copied()
            .unwrap_or(self.effect_id)
    }
    pub(crate) fn effective(&self, level: u32) -> u16 {
        let rank = if self.effect_id == 454 && level != 0 {
            (level + crate::menu::boost(16)).min(2)
        } else if self.effect_id == 461 && level != 0 {
            (level + crate::menu::boost(13)).min(2)
        } else if self.effect_id == 463 && level != 0 {
            (level + crate::menu::boost(18)).min(2)
        } else if self.effect_id == 517 && level != 0 {
            (level + crate::menu::boost(19)).min(3)
        } else if self.effect_id == 518 && level != 0 {
            (level + crate::menu::boost(20)).min(4)
        } else {
            level
        };
        self.effect(rank)
    }
    pub(crate) fn labels(&self) -> &'static [&'static CStr] {
        match self.effect_id {
            473 => &[c"关", c"红焰的威光+1", c"红焰的威光+2"],
            454 => &[c"关", c"节约名人", c"节约达人"],
            485 => &[c"关", c"稳射+1", c"稳射+2", c"稳射+3"],
            461 => &[c"关", c"吸血+1", c"吸血+2"],
            463 => &[c"关", c"适应击+1", c"适应击+2"],
            252 => &[c"关", c"饿狼+1", c"饿狼+2"],
            491 => &[
                c"关",
                c"状态异常减半",
                c"状态异常无效",
                c"状态异常无效【多种】",
            ],
            401 => &[c"关", c"豪放+1", c"豪放+2", c"豪放+3"],
            518 => &[c"关", c"反射+1", c"反射+2", c"反射+3"],
            456 => &[c"关", c"蓄力威力提升+1", c"蓄力威力提升+2"],
            459 => &[c"关", c"赤魂", c"青魂"],
            525 => &[c"关", c"剑神+1", c"剑神+2", c"剑神+3"],
            517 => &[c"关", c"激励+1", c"激励+2"],
            512 => &[c"关", c"要塞+1", c"要塞+2"],
            497 => &[c"关", c"拔纳术+1", c"拔纳术+2"],
            528 => &[c"关", c"手练+1", c"手练+2"],
            _ => &[c"关", c"开"],
        }
    }
    /// A read-only summary of this row alone. Other sources (including party
    /// grants and temporary combat stages) never change a saved selection.
    pub(crate) fn list_label(&self, level: u32) -> &'static CStr {
        let labels = self.labels();
        let base = labels[level as usize];
        if level == 0 || self.restriction().is_some() {
            return base;
        }
        let effective = self.effective(level);
        let Some(i) = ROOTS.iter().position(|r| r.effect_id == effective) else {
            return base;
        };
        if super::GRAPH.required[i] & !super::events::ready() != 0 {
            return base;
        }
        let boost = crate::menu::boost;
        match self.effect_id {
            // The limit effects are not selectable basic ranks.
            454 if level + boost(16) > 2 => c"节约达人 ↑",
            454 => labels[if effective == 453 { 1 } else { 2 }],
            461 if level + boost(13) > 2 => c"吸血+2 ↑",
            461 => labels[if effective == 460 { 1 } else { 2 }],
            463 if level + boost(18) > 2 => c"适应击+2 ↑",
            463 => labels[if effective == 462 { 1 } else { 2 }],
            518 | 517 => match effective {
                518 => c"反射+3 ↑",
                517 => c"激励+2 ↑",
                _ => (1..=self.max()).find(|&n| self.effect(n) == effective)
                    .map_or(base, |n| labels[n as usize]),
            },
            401 | 491 => self.resistance_label(level),
            473 if boost(24) != 0 => match effective {
                472 => c"红焰的威光+1 ↑",
                _ => c"红焰的威光+2 ↑",
            },
            514 if boost(23) != 0 => c"开 ↑",
            520 if boost(25) != 0 => c"开 ↑",
            459 if boost(24) != 0 => match effective {
                458 => c"赤魂 ↑",
                _ => c"青魂 ↑",
            },
            // Guard promotion does not grant the stamina skill of Fortress +2.
            512 if boost(17) != 0 && super::equipment::can_promote_guard() => match effective {
                511 => c"要塞+1 ↑",
                _ => c"要塞+2 ↑",
            },
            480 if boost(21) != 0 => c"开 ↑",
            502 if boost(3) != 0 => c"开 ↑",
            494 if boost(5) != 0 => c"开 ↑",
            516 if boost(26) != 0 => c"开 ↑",
            522 if boost(14) != 0 => c"开 ↑",
            _ => base,
        }
    }

    // Z007..012 raise individual children. Only a full match with a basic
    // tier can use its name. Higher tiers can have additional children.
    fn resistance_label(&self, level: u32) -> &'static CStr {
        let children = |rank| NODES[index(self.effect(rank))].children;
        let labels = self.labels();
        let [a, b, c] = *children(level) else {
            return labels[level as usize];
        };
        let raised = [a, b, c].map(|mut e| {
            if let Some((z, _)) = upgrade(e) {
                for _ in 0..crate::menu::boost(z) {
                    let Some((_, next)) = upgrade(e) else { break };
                    e = next;
                }
            }
            e
        });
        for rank in level..=self.max() {
            let candidate = children(rank);
            if candidate.len() == raised.len() && raised.iter().all(|e| candidate.contains(e)) {
                return labels[rank as usize];
            }
        }
        match self.effect(level) {
            399 => c"豪放+1 ↑",
            400 => c"豪放+2 ↑",
            369 => c"状态异常减半 ↑",
            _ => labels[level as usize],
        }
    }

    pub(crate) fn title(&self) -> &'static CStr {
        match self.effect_id {
            252 => c"饿狼",
            491 => c"状态异常耐性",
            401 => c"豪放",
            518 => c"反射",
            456 => c"蓄力威力提升",
            459 => c"喝",
            473 => c"红焰的威光",
            525 => c"剑神",
            517 => c"激励",
            512 => c"要塞",
            497 => c"拔纳术",
            528 => c"手练",
            _ => self.name,
        }
    }
    pub(crate) fn describe(&self, level: u32) -> &'static CStr {
        if self.max() == 1 {
            return self.help;
        }
        let effect = self.effective(level);
        if self.effect_id == 518 && self.effect(level) != effect {
            return match effect {
                403 => c"强化后为反射+2，反击动作值36。\r\n前移150，半径200。挡下吼叫也能触发。",
                404 => c"强化后为反射+3，反击动作值48。\r\n前移150，半径200。挡下吼叫也能触发。",
                #[cfg(skill_fx)]
                _ => c"强化后为反射+4，反击动作值68。\r\n防御、GP或太刀化解成功时闪光反击，\r\n命中时溅出火花。",
                #[cfg(not(skill_fx))]
                _ => c"强化后为反射+4，反击动作值68。\r\n防御、GP或太刀化解成功时反击。",
            };
        }
        match effect {
            483 => c"稳射+1：弩的普通反动减2，装填数提升。\r\n铳枪可更早派生跳步。\r\n弓和盾斧只获得装填数提升。",
            484 => c"稳射+2：弩的普通反动减4，装填数提升。\r\n铳枪可使用短后坐动作。\r\n弓和盾斧只获得装填数提升。",
            472 => c"火事场力+1、赤魂、炸弹客、炮术王。\r\n暑无效、地形伤害减少小。\r\n火属性攻击×1.10，火耐性+20。",
            473 => c"火事场力+2、赤魂、炸弹客、炮术神。\r\n夏男夏女、地形伤害减少大。\r\n火属性攻击×1.20，火耐性+30。",
            453 => c"节约名人：通常有15%概率节约弹或瓶。\r\n保底后两次各有20%概率节约。",
            454 if level + crate::menu::boost(16) > 2 => c"节约达人强化至上限：通常概率47%。\r\n保底后两次各有90%概率节约。",
            454 => c"节约达人：通常有30%概率节约弹或瓶。\r\n保底后两次各有60%概率节约。",
            460 => c"60%概率回复伤害的3%，每次1至20。\r\n成功时累积物攻，最多增加80。",
            461 if level + crate::menu::boost(13) > 2 => c"每次回复伤害的5%，每次1至30。\r\n成功时累积物攻，最多增加80。",
            461 => c"80%概率回复伤害的5%，每次1至30。\r\n成功时累积物攻，最多增加80。",
            462 => c"体力100以上，比较斩、打、弹肉质。\r\n转换倍率为近战72%、弓弩64%。",
            463 if level + crate::menu::boost(18) > 2 => c"体力100以上，转换倍率达到上限。\r\n近战90%、弓弩81%。",
            463 => c"体力100以上，比较斩、打、弹肉质。\r\n转换倍率为近战81%、弓弩72%。",
            413 => c"激励+1：自身获得吹笛名人。\r\n全队回避性能+1，昏厥积蓄减半。",
            414 => c"激励+2：自身获得吹笛名人。\r\n全队回避性能+2、昏厥无效。",
            517 => c"激励+2（强化）：自身获得吹笛名人。\r\n全队回避性能+2、昏厥无效、绝伦，\r\n耐力自然回复速度为2倍。",
            251 => c"饿狼+1：耐力上限不超过25且无强走。\r\n会心率+50%，回避性能+1。\r\n不提高正会心倍率。",
            369 => c"状态异常减半：毒、麻痹、睡眠减轻。\r\n对应辿异强化开启时提升为无效。",
            370 => c"状态异常无效：防止毒、麻痹、睡眠。\r\n不防雪人、泡沫、恶臭、爆破和降防。",
            491 => c"状态异常无效【多种】：防止毒、麻痹、睡眠、\r\n雪人、全身泡沫、恶臭、爆破和降防。\r\n剧毒也有效，不减免攻击伤害。",
            399 => c"豪放+1：耳栓、耐震+1、大风压无效。\r\n耳栓强化+3可抵御辿异强吼。\r\n风压强化+3起可抵御辿异强风。",
            400 => c"豪放+2：高级耳栓、耐震+1、龙风压无效。\r\n耳栓强化+2起可抵御辿异强吼。\r\n风压强化+2起可抵御辿异强风。",
            402 => c"反射+1：成功防御、GP或太刀化解后，\r\n反击动作值24，前移150，半径200。",
            403 => c"反射+2：成功防御、GP或太刀化解后，\r\n反击动作值36，前移150，半径200。",
            404 => c"反射+3：成功防御、GP或太刀化解后，\r\n反击动作值48，前移150，半径200。",
            455 => c"蓄力威力提升+1：提高指定蓄力动作值。\r\n大剑属性×1.20，其他适用武器×1.05。\r\n弓只强化属性，不提升异常积蓄。",
            458 if crate::menu::boost(24) != 0 => c"赤魂：物攻+100。赋予队友后，\r\n队友冲刺不耗耐力。受到青魂时\r\n攻击有概率追加气绝值。",
            458 => c"赤魂：物攻+30，击中队友可赋予赤魂。\r\n受到青魂时攻击有概率追加气绝值。",
            459 if crate::menu::boost(24) != 0 => c"青魂：防御+200。赋予队友时解除异常，\r\n半血以上缓慢回复。受到赤魂后，\r\n有12.5%概率使怪物伤害归零。",
            459 => c"青魂：防御+100，击中队友可解除异常。\r\n受到赤魂后，有12.5%概率\r\n使怪物伤害归零。",
            492 => c"剑神+1：匠、业物+1、剑术+1。\r\n不弹刀，不追加第二击。",
            493 => c"剑神+2：匠、业物+2、剑术+2。\r\n近战追加20%威力的攻击。\r\n不附带高速磨刀和磨刀保护。",
            496 => c"拔纳术+1：持刀时跑者、回避性能+1。\r\n收刀时红血回复2倍，自然回耐1.5倍。\r\n普通拔刀、收刀加速。",
            511 => c"要塞+1：防御性能+1、跑者、武器操作。\r\n强化+1升至防性+2，强化+2突破上限。",
            527 => c"手练+1：集中+1、体术。\r\n强化普通徒手攻击，无回旋踢和飞踢。\r\n不附带队友保护。",
            _ => self.help,
        }
    }
}
const fn count() -> usize {
    let mut n = 0;
    let mut i = 0;
    while i < MENU.len() {
        n += 1 + lower(MENU[i].effect_id).len();
        i += 1;
    }
    n
}
pub(super) const ROOTS: &[MenuEntry] = &{
    let mut roots = [MENU[0]; count()];
    let mut i = 0;
    let mut at = 0;
    while i < MENU.len() {
        let row = MENU[i];
        let ids = lower(row.effect_id);
        if !ids.is_empty() {
            // Keep rank offsets disjoint from boosts and the E480 numbers switch.
            assert!(field(&row) != 462 || row.effect_id == 473);
            assert!(field(&row) != 472 || row.effect_id == 463);
            assert!(!matches!(field(&row), 450 | 458 | 474 | 476));
            assert!((field(&row) + 1 < 480 || (row.effect_id == 512 && field(&row) == 500) || (row.effect_id == 517 && field(&row) == 504)) && ids.len() <= 3);
        }
        let mut j = 0;
        while j < ids.len() {
            assert!(NODES[index(ids[j])].system_id == NODES[index(row.effect_id)].system_id);
            assert!(ids[j] < row.effect_id && (j == 0 || ids[j - 1] < ids[j]));
            roots[at] = MenuEntry {
                effect_id: ids[j],
                ..row
            };
            at += 1;
            j += 1;
        }
        roots[at] = row;
        at += 1;
        i += 1;
    }
    roots
};

// PC Z007..012 promote only existing child grants.
pub(super) const fn upgrade(e: u16) -> Option<(u8, u16)> {
    match e {
        92 => Some((7, 93)),
        93 => Some((7, 288)),
        145 => Some((8, 146)),
        146 => Some((8, 349)),
        197 => Some((9, 350)),
        10 => Some((10, 11)),
        1 => Some((11, 2)),
        4 => Some((12, 5)),
        _ => None,
    }
}
