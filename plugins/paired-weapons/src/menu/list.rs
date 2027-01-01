//! Borrow the GU options panel for one visit and restore its original vtable on hide.
use super::hiden;
use super::{CHOICES, NAME, enabled, help, load, read, set, slot};
use core::ffi::CStr;
use mhfz_sdk::flavor;
use mhgu_sdk::sync::Shared;

struct OptionRow {
    bit: usize,
    label: &'static CStr,
    help: &'static CStr,
}

// A variant group is one visible row. Each selectable value has its
// own stable WFL1 bit. Zero restores the weapon's original configuration.
const fn group(bit: usize) -> Option<(usize, usize, usize)> {
    match bit {
        39..=41 => Some((39, 3, 1)),
        42..=44 => Some((42, 3, 1)),
        512..=529 => Some((512 + (bit - 512) / 3 * 3, 3, 1)),
        261..=287 => Some((261 + (bit - 261) % 9, 3, 9)),
        313..=315 => Some((313, 3, 1)),
        316..=336 => Some((316 + (bit - 316) / 7 * 7, 7, 1)),
        337..=340 => Some((337, 4, 1)),
        _ => None,
    }
}

pub(super) fn exclude_others(record: &mut super::storage::Choices, bit: usize) {
    if let Some((first, count, step)) = group(bit) {
        for i in 0..count {
            record.set(first + i * step, false);
        }
    }
}

// Unlike variant groups, numeric sigils store their socket sum in binary.
// 5E635C can display just sixteen explicit labels per row. Supply only
// Off and the currently selected percentage to its fixed-size record.
pub(super) const fn numeric(bit: usize) -> Option<(usize, u32)> {
    match bit {
        115..=228 => Some((6, 45)),
        576..=727 => Some((8, 91)),
        _ => None,
    }
}

const fn percentages() -> [[u8; 6]; 202] {
    let mut out = [[0; 6]; 202];
    let mut i = 0;
    while i < 202 {
        let n = i % 101;
        let mut p = 0;
        if i >= 101 {
            out[i][p] = b'+';
            p += 1;
        }
        if n >= 100 {
            out[i][p] = b'1';
            p += 1;
        }
        if n >= 10 {
            out[i][p] = b'0' + ((n / 10) % 10) as u8;
            p += 1;
        }
        out[i][p] = b'0' + (n % 10) as u8;
        out[i][p + 1] = b'%';
        i += 1;
    }
    out
}
static PERCENT: [[u8; 6]; 202] = percentages();

impl OptionRow {
    fn labels(&self) -> &'static [&'static CStr] {
        match self.bit {
            736..=754 => &[
                c"关",
                c"刹那之守护【小】",
                c"刹那之守护【中】",
                c"刹那之守护【大】",
            ],
            39 | 42 | 512..=529 => &[c"关", c"一枚", c"两枚", c"三枚"],
            261..=269 => &[c"原样", c"速射", c"超速射", c"取消速射"],
            313 => &[c"原样", c"通常", c"扩散", c"放射"],
            316 | 323 | 330 => &[c"原样", c"白", c"紫", c"蓝", c"黄", c"红", c"绿", c"天蓝"],
            337 => &[c"原样", c"放散", c"集中", c"爆裂", c"切断"],
            _ => &[c"关", c"开"],
        }
    }

    fn selected(&self) -> u32 {
        if (736..=754).contains(&self.bit) {
            let w = self.bit - 736;
            return if !enabled(self.bit) {
                0
            } else if enabled(flavor::SETSUNA_SMALL as usize + w) {
                1
            } else if enabled(flavor::SETSUNA_MEDIUM as usize + w) {
                2
            } else {
                3
            };
        }
        if numeric(self.bit).is_some() {
            return super::amount(self.bit as u32);
        }
        let Some((first, count, step)) = group(self.bit) else {
            return enabled(self.bit) as u32;
        };
        (0..count)
            .find(|i| enabled(first + i * step))
            .map_or(0, |i| i as u32 + 1)
    }

    fn save(&self, value: u32) -> bool {
        if (736..=754).contains(&self.bit) {
            return super::save_setsuna(self.bit, value);
        }
        if numeric(self.bit).is_some() {
            return super::save_amount(self.bit, value);
        }
        let Some((first, count, step)) = group(self.bit) else {
            return set(self.bit, value != 0);
        };
        let index = if value == 0 { self.selected() } else { value } as usize;
        index == 0 || (index <= count && set(first + (index - 1) * step, value != 0))
    }
}

struct Weapon {
    id: u32,
    name: &'static CStr,
    hint: &'static CStr,
    main: &'static [OptionRow],
    common: &'static [OptionRow],
    specific: &'static [OptionRow],
}

const fn register<const N: usize>(result: &mut [bool; N], rows: &[OptionRow]) {
    let mut i = 0;
    while i < rows.len() {
        let bit = rows[i].bit;
        if bit >= flavor::SETSUNA as usize && bit <= 754 {
            let w = bit - flavor::SETSUNA as usize;
            let a = flavor::SETSUNA_SMALL as usize + w;
            let b = flavor::SETSUNA_MEDIUM as usize + w;
            assert!(!result[a] && !result[b]);
            result[a] = true;
            result[b] = true;
        }
        let (first, count, step) = if let Some((width, _)) = numeric(bit) {
            (bit, width, 1)
        } else {
            match group(bit) {
                Some(g) => g,
                None => (bit, 1, 1),
            }
        };
        assert!(first == bit);
        let mut j = 0;
        while j < count {
            let at = first + j * step;
            assert!(at < N && !result[at]);
            result[at] = true;
            j += 1;
        }
        i += 1;
    }
}

pub(super) const fn allowed<const N: usize>() -> [bool; N] {
    let mut result = [false; N];
    let mut w = 0;
    while w < WEAPONS.len() {
        let weapon = &WEAPONS[w];
        assert!(weapon.common[0].bit == (flavor::DRAWN_MOVE + weapon.id) as usize);
        register(&mut result, weapon.main);
        register(&mut result, weapon.common);
        register(&mut result, weapon.specific);
        w += 1;
    }
    result
}

const fn setsuna(weapon: u32) -> OptionRow {
    assert!(flavor::setsuna_weapon(weapon));
    OptionRow {
        bit: (flavor::SETSUNA + weapon) as usize,
        label: c"【专属强化】刹那之守护",
        help: c"小、中、大分别有6、8、8帧及时防御。\r\n仅【大】自带反击并增加24动作值。\r\n需装战斗组件，按武器分别保存。",
    }
}

const fn day(id: u32, help: &'static CStr) -> OptionRow {
    OptionRow {
        bit: id as usize,
        label: c"武器日",
        help,
    }
}

const fn speed(weapon: u32) -> OptionRow {
    OptionRow {
        bit: (flavor::DRAWN_MOVE + weapon) as usize,
        label: c"拔刀移动术",
        help: c"拔刀行走距离提升两成。\r\n不影响收刀、冲刺、回避和攻击。",
    }
}

const fn reward(weapon: u32) -> OptionRow {
    OptionRow {
        bit: (flavor::REWARD + weapon * 6) as usize,
        label: c"报酬能手",
        help: c"增加分配给自己的任务报酬金。\r\n可与餐食加成叠加，契约金不变。",
    }
}

const fn sonic(weapon: u32) -> OptionRow {
    OptionRow {
        bit: (flavor::SONIC + weapon) as usize,
        label: c"音爆范围扩大",
        help: c"音爆弹、高周波和爆桶的音爆半径\r\n扩大五成。爆炸伤害范围不变。",
    }
}

const fn treasure(weapon: u32) -> OptionRow {
    OptionRow {
        bit: (flavor::TREASURE + weapon * 8) as usize,
        label: c"寻宝",
        help: c"采到权重至少三成的物品时，\r\n按所选概率重抽一次。剥取除外。",
    }
}

const fn carve(weapon: u32) -> OptionRow {
    OptionRow {
        bit: (flavor::CARVE_MEAT + weapon) as usize,
        label: c"解体屋",
        help: c"剥取到生肉时固定获得两块。\r\n其他采集和道具不变。",
    }
}

const fn stun(weapon: u32) -> OptionRow {
    OptionRow {
        bit: (flavor::SIGIL_STUN + weapon) as usize,
        label: c"气绝值",
        help: c"已有的气绝积蓄提升一成。\r\n不会使无气绝值的攻击产生气绝。",
    }
}

const fn balloon(weapon: u32) -> OptionRow {
    OptionRow {
        bit: (flavor::BALLOON + weapon) as usize,
        label: c"气球的朋友",
        help: c"面向气球挥手，可重复查询大型怪物位置。",
    }
}

const fn ballista(weapon: u32) -> OptionRow {
    OptionRow {
        bit: (flavor::BALLISTA + weapon) as usize,
        label: c"弩炮节约",
        help: c"场地弩炮发射时约三分之一概率不耗弹。",
    }
}

const fn decoy(weapon: u32) -> OptionRow {
    OptionRow {
        bit: (flavor::DECOY + weapon) as usize,
        label: c"诱饵",
        help: c"做出鼓掌动作时，像使用角笛一样吸引怪物。",
    }
}

const fn common(w: u32) -> [OptionRow; 9] {
    [
        speed(w),
        carve(w),
        stun(w),
        balloon(w),
        ballista(w),
        decoy(w),
        treasure(w),
        sonic(w),
        reward(w),
    ]
}

// GU 1.4 smithy (0x6F2C90, equipment categories at 0x1650022) followed
// by the SDK's extension categories in ascending weapon ID order.
static WEAPONS: &[Weapon] = &[
    Weapon {
        id: 0,
        name: c"大剑",
        hint: c"设置大剑的武器日、专属强化和纹章。",
        main: &[
            day(flavor::GS_DAY, c"极之型拔刀攻击、精防派生和辉烈剑\r\n会心率加100，溢出部分折算为攻击。"),
            setsuna(0),
        ],
        common: &common(0),
        specific: &[
            OptionRow {
                bit: flavor::GS_RISE as usize,
                label: c"上捞斩",
                help: c"上捞斩威力提升三成。",
            },
            OptionRow {
                bit: flavor::GS_SWEEP as usize,
                label: c"横扫斩",
                help: c"横扫斩威力提升三成。",
            },
            OptionRow {
                bit: flavor::AZURE_GREAT as usize,
                label: c"苍辉大剑",
                help: c"一枚长，两枚极长，三枚仍为极长。\r\n物攻减25一次，注意近身判定。",
            },
        ],
    },
    Weapon {
        id: 7,
        name: c"太刀",
        hint: c"设置太刀的武器日、专属强化和纹章。",
        main: &[
            day(flavor::LS_DAY, c"极之型练气槽闪烁时，物理攻击加成\r\n从10提高至40。刃色和斩槽不变。"),
            setsuna(7),
        ],
        common: &common(7),
        specific: &[
            OptionRow {
                bit: flavor::LS_THRUST as usize,
                label: c"贯刺",
                help: c"贯刺威力提升35%。",
            },
            OptionRow {
                bit: flavor::LS_RISE as usize,
                label: c"上捞斩",
                help: c"上捞斩威力提升五成。",
            },
            OptionRow {
                bit: flavor::LS_FADE as usize,
                label: c"后退斩",
                help: c"强化后退斩并增加回避效果。",
            },
            OptionRow {
                bit: flavor::LS_FLASH as usize,
                label: c"瞬斩",
                help: c"延长瞬斩的回避距离。",
            },
            OptionRow {
                bit: flavor::LS_DRAW as usize,
                label: c"拔刀攻击",
                help: c"强化拔刀踏步斩和拔刀气刃斩。\r\n极之型收刀长按R+X+A可放出。",
            },
            OptionRow {
                bit: flavor::AZURE_LONG as usize,
                label: c"苍辉刀",
                help: c"一枚长，两枚极长，三枚仍为极长。\r\n物攻减25一次，注意近身判定。",
            },
        ],
    },
    Weapon {
        id: 1,
        name: c"片手剑",
        hint: c"设置片手剑的武器日、专属强化和纹章。",
        main: &[
            day(flavor::SNS_DAY, c"极之型攻击的属性与异常值提升两成。\r\n装备面板不变。"),
            setsuna(1),
        ],
        common: &common(1),
        specific: &[
            OptionRow {
                bit: flavor::SNS_VACUUM as usize,
                label: c"真空回旋斩",
                help: c"控制回旋斩的直线波和狩技风环。\r\n关闭后保留招式本身。",
            },
            OptionRow {
                bit: flavor::SNS_SLIDE as usize,
                label: c"滑入斩",
                help: c"极之型滑入斩威力提升五成。",
            },
            OptionRow {
                bit: flavor::SNS_BASH as usize,
                label: c"盾击",
                help: c"盾击威力提升五成，气绝值提升两成。",
            },
            OptionRow {
                bit: flavor::SNS_COMBO as usize,
                label: c"无限连斩",
                help: c"极之型无限连斩威力提升12%。",
            },
            OptionRow {
                bit: flavor::AZURE_SWORD as usize,
                label: c"苍辉剑",
                help: c"加长剑刃，与真空回旋斩共存。\r\n攻击减25，两枚极长，贴身可能落空。",
            },
            OptionRow {
                bit: flavor::SNS_NEUTRAL as usize,
                label: c"无属性片手强化",
                help: c"无属性、无异常的片手剑命中时\r\n根据斩味和肉质追加伤害。",
            },
        ],
    },
    Weapon {
        id: 11,
        name: c"双刀",
        hint: c"设置武器日、双持、刹那和纹章。\r\n双刀省斩可单独开关。",
        main: &[
            day(flavor::BLADE_DAY, c"极之型普通鬼人耗耐减半，\r\n配跑者约为原速的三分之一。\r\n真、极鬼人体力消耗间隔加倍。"),
            OptionRow {
                bit: flavor::PAIR as usize,
                label: c"【专属强化】双刀双持",
                help: c"在装备箱中可为左右手分别选择双刀。\r\n关闭会解除配对，重新开启后需再选择。",
            },
            OptionRow {
                bit:flavor::DUAL_WEAR as usize,
                label:c"【专属强化】双刀省斩",
                help:c"开启后有一半概率免除斩味消耗。\r\n独立于装备技能。"
            },
            setsuna(11),
        ],
        common: &common(11),
        specific: &[
            OptionRow {
                bit: flavor::BLADE_POLISH as usize,
                label: c"刃打术",
                help: c"极之型每段连招首次刃打时多加一层。\r\n后续每次加一层，最多四层。",
            },
            OptionRow {
                bit: flavor::BLADE_SWEEP as usize,
                label: c"扫斩",
                help: c"扫斩威力提升五成。",
            },
            OptionRow {
                bit: flavor::AZURE_DUAL as usize,
                label: c"苍辉双剑",
                help: c"一枚长，两枚极长，三枚仍为极长。\r\n物攻减25一次，注意近身判定。",
            },
        ],
    },
    Weapon {
        id: 2,
        name: c"大锤",
        hint: c"设置大锤的武器日与纹章。",
        main: &[day(flavor::HAMMER_DAY, c"极之型大锤的气绝积蓄提高五成。")],
        common: &common(2),
        specific: &[
            OptionRow {
                bit: flavor::HAMMER_RISE as usize,
                label: c"上挥",
                help: c"上挥威力提升五成，气绝值提升两成。",
            },
            OptionRow {
                bit: flavor::HAMMER_SWING as usize,
                label: c"挥击",
                help: c"极之型挥击威力提升三成，气绝值提升两成。",
            },
            OptionRow {
                bit: 39,
                label: c"蓄力移动术",
                help: c"蓄力移动增幅依次为15%、25%、35%。",
            },
            OptionRow {
                bit: flavor::AZURE_HAMMER as usize,
                label: c"苍辉锤",
                help: c"一枚长，两枚极长，三枚仍为极长。\r\n物攻减25一次，注意近身判定。",
            },
        ],
    },
    Weapon {
        id: 12,
        name: c"狩猎笛",
        hint: c"设置狩猎笛的纹章。",
        main: &[],
        common: &common(12),
        specific: &[
            OptionRow {
                bit: flavor::HORN_PLAY as usize,
                label: c"演奏攻击",
                help: c"演奏攻击威力提升五成，气绝值提升两成。",
            },
            OptionRow {
                bit: flavor::HORN_HANDLE as usize,
                label: c"柄击",
                help: c"柄击威力提升七成。",
            },
            OptionRow {
                bit: 316,
                label: c"第一音色",
                help: c"更换演奏的第一音色。",
            },
            OptionRow {
                bit: 323,
                label: c"第二音色",
                help: c"更换演奏的第二音色。",
            },
            OptionRow {
                bit: 330,
                label: c"第三音色",
                help: c"更换演奏的第三音色。",
            },
        ],
    },
    Weapon {
        id: 3,
        name: c"长枪",
        hint: c"设置长枪的专属强化和纹章。",
        main: &[setsuna(3)],
        common: &common(3),
        specific: &[
            OptionRow {
                bit: flavor::LANCE_BASH as usize,
                label: c"盾击",
                help: c"防御冲锋盾击威力提升五成，气绝值提升两成。",
            },
            OptionRow {
                bit: flavor::LANCE_FINISH as usize,
                label: c"突进终结",
                help: c"突进终结刺威力提升五成。",
            },
            OptionRow {
                bit: flavor::LANCE_DRAW as usize,
                label: c"拔刀突刺",
                help: c"拔刀中段和上段突刺威力提升五成。",
            },
            OptionRow {
                bit: flavor::AZURE_LANCE as usize,
                label: c"苍辉枪",
                help: c"一枚长，两枚极长，三枚仍为极长。\r\n物攻减25一次，注意近身判定。",
            },
            OptionRow {
                bit: flavor::LANCE_DRILL as usize,
                label: c"钻头突进",
                help: c"强化长枪突进。命中怪物后追加一次判定。",
            },
        ],
    },
    Weapon {
        id: 9,
        name: c"铳枪",
        hint: c"设置铳枪的武器日、专属强化和纹章。",
        main: &[
            day(flavor::GL_DAY, c"极之型炮击的无属性部分提升五成。\r\n火属性部分不变。"),
            setsuna(9),
        ],
        common: &common(9),
        specific: &[
            OptionRow {
                bit: flavor::GL_RISE as usize,
                label: c"踏步上捞斩",
                help: c"踏步上捞斩威力提升五成。",
            },
            OptionRow {
                bit: flavor::GL_SWEEP as usize,
                label: c"踏步横扫",
                help: c"踏步横扫威力提升五成。",
            },
            OptionRow {
                bit: flavor::GL_DRAW as usize,
                label: c"拔刀攻击",
                help: c"拔刀踏步上捞和横扫威力提升五成。",
            },
            OptionRow {
                bit: flavor::GL_FAMILY as usize,
                label: c"炮击变化",
                help: c"通常5发、扩散2发、放射3发。\r\n炮皇为7、3、4发，装填数另加1发。\r\n缩容裁掉多余弹药，扩容需装填。",
            },
            OptionRow {
                bit: flavor::GL_LEVEL as usize,
                label: c"炮击强化",
                help: c"每枚提升一级，升档时等级变色。\r\n原生最高五级，极之型最高九级。\r\n弹数和炮焰由炮击变化决定。",
            },
        ],
    },
    Weapon {
        id: 8,
        name: c"斩斧 F",
        hint: c"设置斩斧 F 的武器日、专属强化和纹章。",
        main: &[
            day(flavor::AXE_DAY, c"极之型成功吸收怪物攻击时，\r\n光剑槽回复量翻倍。\r\n斧击和自然回复不受影响。"),
            setsuna(8),
        ],
        common: &common(8),
        specific: &[
            OptionRow {
                bit: flavor::AXE_MOVE as usize,
                label: c"蓄力移动术",
                help: c"极之型移动蓄力时额外提高两成移动距离。",
            },
            OptionRow {
                bit: flavor::AXE_STUN as usize,
                label: c"爆发气绝",
                help: c"极之型爆炸攻击按招式增加气绝值。",
            },
            OptionRow {
                bit: flavor::AXE_GUARD as usize,
                label: c"防御",
                help: c"极之型扩大吸收防御角度，成功时回复体力。",
            },
        ],
    },
    Weapon {
        id: 14,
        name: c"盾斧",
        hint: c"设置盾斧的专属强化和纹章。",
        main: &[setsuna(14)],
        common: &common(14),
        specific: &[],
    },
    Weapon {
        id: 13,
        name: c"操虫棍",
        hint: c"设置操虫棍的纹章。",
        main: &[],
        common: &common(13),
        specific: &[],
    },
    Weapon {
        id: 6,
        name: c"轻弩",
        hint: c"设置轻弩的武器日和纹章。",
        main: &[day(flavor::LBG_DAY, c"极之型异常弹积蓄提高两成。\r\n适正距离倍率1.70，空隙前段2.14。\r\n普通散弹不享受距离加成。")],
        common: &common(6),
        specific: &[
            ammo(133, c"通常弹1"),
            ammo(134, c"通常弹2"),
            ammo(135, c"贯通弹1"),
            ammo(136, c"散弹1"),
            ammo(137, c"彻甲榴弹1"),
            ammo(138, c"火炎弹"),
            ammo(139, c"水冷弹"),
            ammo(140, c"电击弹"),
            ammo(141, c"冰结弹"),
            scatter(flavor::LBG_SCATTER),
            cluster(flavor::LBG_CLUSTER),
            OptionRow {
                bit: flavor::LBG_JUST as usize,
                label: c"J槽延长",
                help: c"极之型轻弩的精准射击、装填等\r\n成功窗口延长。完美射击窗口不变。\r\n速射弹不能开启J槽。",
            },
        ],
    },
    Weapon {
        id: 4,
        name: c"重弩",
        hint: c"设置重弩的纹章。",
        main: &[],
        common: &common(4),
        specific: &[
            scatter(flavor::HBG_SCATTER),
            cluster(flavor::HBG_CLUSTER),
        ],
    },
    Weapon {
        id: 10,
        name: c"弓",
        hint: c"设置弓的纹章。",
        main: &[],
        common: &common(10),
        specific: &[
            OptionRow {
                bit: 337,
                label: c"曲射",
                help: c"更换弓的曲射类型。\r\n切断只改变普通曲射。",
            },
            OptionRow {
                bit: flavor::BOW_NEUTRAL as usize,
                label: c"无属性弓强化",
                help: c"无属性弓根据蓄力和弹肉质追加伤害。\r\n赋予异常时无效。",
            },
        ],
    },
    Weapon {
        id: 16,
        name: c"磁斩锤",
        hint: c"设置磁斩锤的武器日、专属强化和纹章。",
        main: &[
            day(flavor::MAGNET_DAY, c"延长磁缚时间，提升磁缚终结威力\r\n和打击的气绝积蓄。"),
            setsuna(16),
        ],
        common: &common(16),
        specific: &[],
    },
    Weapon {
        id: 17,
        name: c"穿龙棍",
        hint: c"设置武器日、短棍反转、刹那和纹章。\r\n穿龙棍省斩可单独开关。",
        main: &[
            day(flavor::TONFA_DAY, c"极之型龙气穿击延长头部气绝弱化，\r\n增加尾部出血和切断积蓄。\r\n其他部位提高攻击和斩味回复。"),
            OptionRow {
                bit: flavor::INVERSION as usize,
                label: c"【专属强化】短棍肉质反转",
                help: c"短棍按最高与最低打击肉质之和\r\n减去命中部位的打击肉质来计算伤害。\r\n长棍、属性和异常不受影响。",
            },
            OptionRow {
                bit:flavor::TONFA_WEAR as usize,
                label:c"【专属强化】穿龙棍省斩",
                help:c"开启后有一半概率免除斩味消耗。\r\n独立于装备技能。"
            },
            setsuna(17),
        ],
        common: &common(17),
        specific: &[
            OptionRow {
                bit: flavor::TONFA_EX as usize,
                label: c"EX槽",
                help: c"提升EX槽积攒量。",
            },
            OptionRow {
                bit: flavor::TONFA_COMBO as usize,
                label: c"连段计时",
                help: c"连段宽限时间的消耗速度降至七成。",
            },
        ],
    },
    Weapon {
        id: 18,
        name: c"爆速斧",
        hint: c"设置爆速斧的刹那之守护和通用纹章。",
        main: &[setsuna(18)],
        common: &common(18),
        specific: &[],
    },
];

const GAME: u32 = 0x1772c88;

const fn cluster(bit: u32) -> OptionRow {
    OptionRow {
        bit: bit as usize,
        label: c"扩散弹大爆炸",
        help: c"扩散弹极低概率附着后大爆炸。\r\n每次任务最多一次。",
    }
}

const fn scatter(bit: u32) -> OptionRow {
    OptionRow {
        bit: bit as usize,
        label: c"散弹打击化",
        help: c"散弹改用打击肉质，附带气绝积蓄。\r\n不再适用散弹强化。",
    }
}

const fn ammo(row: usize, label: &'static CStr) -> OptionRow {
    OptionRow {
        bit: 128 + row,
        label,
        help: c"只影响可装填的弹种。\r\n极之型超速射在一轮结束前再次射击，\r\n可接续下一轮，每轮多射一发。",
    }
}
const BASE: u32 = 0x1772b0c;
const PER_PAGE: usize = 8;
const CONFIRM: u32 = 0x2000;
const CANCEL: u32 = 0x4000;
const HORIZONTAL: u32 = 0x80 | 0x20;
const BROWSE: u32 = 1;
const EDIT: u32 = 2;
static CHARACTER: Shared<Option<usize>> = Shared::new(None);
static SCREEN: Shared<Screen> = Shared::new(Screen::Weapons);

#[derive(Clone, Copy, PartialEq, Eq)]
enum Section {
    Common,
    Specific,
}

impl Section {
    fn name(self) -> &'static CStr {
        match self {
            Self::Common => c"通用纹章",
            Self::Specific => c"专用纹章",
        }
    }

    fn index(self, weapon: &Weapon) -> Option<usize> {
        Some(visible_main(weapon).count() + sections(weapon).position(|s| s == self)?)
    }
}

fn sections(weapon: &Weapon) -> impl Iterator<Item = Section> {
    [Section::Common, Section::Specific]
        .into_iter()
        .filter(|s| match s {
            Section::Common => sigils(),
            Section::Specific => sigils() && !weapon.specific.is_empty(),
        })
}

#[derive(Clone, Copy)]
enum Screen {
    Weapons,
    Weapon(usize),
    Detail(usize, Section),
}

impl Screen {
    fn parent(self) -> Option<(Self, usize)> {
        match self {
            Self::Weapons => None,
            Self::Weapon(i) => Some((Self::Weapons, visible_weapons().position(|w| w == i)?)),
            Self::Detail(i, section) => Some((Self::Weapon(i), section.index(&WEAPONS[i])?)),
        }
    }
}

// Two words of RTTI followed by 41 virtual methods. Only the instance pointer
// changes at runtime. Other screens and the game's vtable are never modified.
static mut TABLE: [u32; 43] = [0; 43];

fn methods() -> u32 {
    (&raw const TABLE) as u32 + 8
}

pub(super) unsafe fn init() -> bool {
    unsafe {
        let base = forge::mem::text_addr();
        let game = base + GAME;
        let common = base + BASE;
        if read(game, 24) != base + 0x5e6f98
            || read(game, 28) != base + 0x5e6fcc
            || read(common, 24) != base + 0x5e5664
            || read(common, 76) != base + 0x5e5840
            || read(common, 144) != base + 0x5e635c
        {
            return false;
        }
        let vt = methods();
        core::ptr::copy_nonoverlapping((game - 8) as *const u32, (vt - 8) as *mut u32, 43);
        // Retain the real object's type and destructor. Drop every setter and
        // confirmation callback for sound, camera, controls and other GU data.
        for offset in (24..=156).step_by(4) {
            *((vt + offset) as *mut u32) = read(common, offset);
        }
        for (offset, callback) in [
            (28, hide as *const ()),
            (76, update as *const ()),
            (96, count as *const ()),
            (100, title as *const ()),
            (104, describe as *const ()),
            (108, value as *const ()),
            (144, draw as *const ()),
        ] {
            *((vt + offset) as *mut u32) = callback as u32;
        }
        true
    }
}

pub(super) unsafe extern "C" fn attach(_owner: u32, panel: u32) -> bool {
    unsafe {
        let Some(index) = slot() else {
            return false;
        };
        if panel == 0 || visible_weapons().next().is_none() {
            return false;
        }
        if crate::components::any_active() && CHOICES.with(|s| s[index].is_none()) {
            load(index);
        }
        CHARACTER.with(|active| *active = Some(index));
        SCREEN.with(|v| *v = Screen::Weapons);
        *(panel as *mut u32) = methods();
        true
    }
}

unsafe extern "C" fn hide(panel: u32) -> u32 {
    unsafe {
        let result = gu!(0x56dc88, extern "C" fn(u32) -> u32)(panel);
        if read(panel, 0) == methods() {
            *(panel as *mut u32) = forge::mem::text_addr() + GAME;
            CHARACTER.with(|active| *active = None);
        }
        result
    }
}

fn screen() -> Screen {
    SCREEN.with(|s| *s)
}

fn visible_main(w: &Weapon) -> impl Iterator<Item = &'static OptionRow> {
    w.main.iter().filter(|row| super::registered(row.bit))
}
fn visible_specific(w: &Weapon) -> impl Iterator<Item = &'static OptionRow> {
    w.specific.iter().filter(|row| super::registered(row.bit))
}
fn sigils() -> bool {
    crate::components::active(flavor::component::SIGILS)
}
fn visible_weapons() -> impl Iterator<Item = usize> {
    (0..WEAPONS.len()).filter(|&i| {
        let weapon = &WEAPONS[i];
        sigils() || visible_main(weapon).next().is_some() || hiden::family(weapon.id).is_some()
    })
}
extern "C" fn count(_: u32) -> u32 {
    let len = match screen() {
        Screen::Weapons => visible_weapons().count(),
        Screen::Weapon(i) => weapon_rows(i).count(),
        Screen::Detail(i, Section::Common) => WEAPONS[i].common.len(),
        Screen::Detail(i, Section::Specific) => visible_specific(&WEAPONS[i]).count(),
    };
    len as u32
}

extern "C" fn title(_: u32) -> u32 {
    let name = match screen() {
        Screen::Weapons => NAME,
        Screen::Weapon(i) => WEAPONS[i].name,
        Screen::Detail(_, section) => section.name(),
    };
    name.as_ptr() as u32
}

enum Row {
    Weapon(usize),
    Category(usize, Section),
    Setting(Setting),
}

#[derive(Clone, Copy)]
enum Setting {
    Flavor(&'static OptionRow),
    Rank(&'static hiden::Family),
}

impl Setting {
    fn selected(self) -> u32 {
        match self {
            Self::Flavor(row) => row.selected(),
            Self::Rank(f) => f.selected(),
        }
    }

    fn save(self, value: u32) -> bool {
        match self {
            Self::Flavor(row) => row.save(value),
            Self::Rank(f) => f.save(value),
        }
    }

    fn choices(self) -> u32 {
        match self {
            Self::Flavor(row) => {
                numeric(row.bit).map_or_else(|| row.labels().len() as u32, |(_, max)| max + 1)
            }
            Self::Rank(f) => f.labels.len() as u32,
        }
    }
}

fn weapon_rows(w: usize) -> impl Iterator<Item = Row> {
    let weapon = &WEAPONS[w];
    visible_main(weapon)
        .map(|option| Row::Setting(Setting::Flavor(option)))
        .chain(sections(weapon).map(move |s| Row::Category(w, s)))
        .chain(hiden::family(weapon.id).map(|f| Row::Setting(Setting::Rank(f))))
}

fn row(page: u32, line: u32) -> Option<Row> {
    if line >= PER_PAGE as u32 {
        return None;
    }
    let i = page as usize * PER_PAGE + line as usize;
    match screen() {
        Screen::Weapons => visible_weapons().nth(i).map(Row::Weapon),
        Screen::Weapon(w) => weapon_rows(w).nth(i),
        Screen::Detail(w, section) => {
            let weapon = &WEAPONS[w];
            Some(Row::Setting(match section {
                Section::Common => Setting::Flavor(weapon.common.get(i)?),
                Section::Specific => Setting::Flavor(visible_specific(weapon).nth(i)?),
            }))
        }
    }
}

// The 80-byte record consumed by GU 5E635C. Type 8 takes explicit strings,
// unlike type 0, which uses the game's inverted Yes/No indices.
#[repr(C)]
struct Item {
    name: u32,
    kind: u32,
    wrap: u8,
    reserved: u8,
    min: u16,
    max: u16,
    labels: u8,
    padding: u8,
    strings: [u32; 16],
}
const _: () = assert!(size_of::<Item>() == 80);

unsafe extern "C" fn describe(panel: u32, out: *mut Item, page: u32, line: u32) {
    let row = row(page, line);
    let (name, values): (&CStr, &[&CStr]) = match row {
        Some(Row::Weapon(i)) => (WEAPONS[i].name, &[c"设置"]),
        Some(Row::Category(_, section)) => (section.name(), &[c"设置"]),
        Some(Row::Setting(Setting::Flavor(option))) => (option.label, option.labels()),
        Some(Row::Setting(Setting::Rank(f))) => (c"秘传", &f.labels),
        None => (c"", &[c""]),
    };
    let mut strings = [0; 16];
    for (i, s) in values.iter().enumerate() {
        strings[i] = s.as_ptr() as u32;
    }
    unsafe {
        if let Some(Row::Setting(Setting::Flavor(option))) = row
            && numeric(option.bit).is_some()
        {
            let n = preview(panel, page, line, Setting::Flavor(option)) as usize;
            let index = if option.bit >= 576 {
                (n + 9).min(100)
            } else {
                101 + n.min(100)
            };
            strings[1] = PERCENT[index].as_ptr() as u32;
        }
        out.write(Item {
            name: name.as_ptr() as u32,
            kind: 8,
            wrap: 1,
            reserved: 0,
            min: 0,
            max: values.len() as u16 - 1,
            labels: values.len() as u8,
            padding: 0,
            strings,
        })
    }
}

unsafe fn cursor(panel: u32) -> (u32, u32) {
    unsafe {
        (
            *((panel + 92) as *const u16) as u32,
            *((panel + 89) as *const u8) as u32,
        )
    }
}

unsafe extern "C" fn value(panel: u32, page: u32, line: u32) -> u32 {
    let Some(Row::Setting(option)) = row(page, line) else {
        return 0;
    };
    let n = unsafe { preview(panel, page, line, option) };
    if matches!(option, Setting::Flavor(v) if numeric(v.bit).is_some()) {
        u32::from(n != 0)
    } else {
        n
    }
}

unsafe fn preview(panel: u32, page: u32, line: u32, option: Setting) -> u32 {
    unsafe {
        if read(panel, 116) == EDIT && cursor(panel) == (page, line) {
            return read(panel, 124);
        }
    }
    option.selected()
}

unsafe extern "C" fn draw(panel: u32) {
    unsafe {
        gu!(0x5e635c, extern "C" fn(u32))(panel);
        let (page, line) = cursor(panel);
        match row(page, line) {
            Some(Row::Weapon(i)) if hiden::family(WEAPONS[i].id).is_some() => {
                help(c"按A设置该武器的秘传和已安装的强化。")
            }
            Some(Row::Weapon(i)) => help(WEAPONS[i].hint),
            Some(Row::Category(_, Section::Common)) => {
                help(c"按A设置通用纹章。\r\n每把武器单独保存。")
            }
            Some(Row::Category(_, Section::Specific)) => help(c"按A设置当前武器的专用纹章。"),
            Some(Row::Setting(Setting::Flavor(option))) => help(option.help),
            Some(Row::Setting(Setting::Rank(_))) => help(
                c"按A后左右选择秘传等级，再按A保存。\r\n从高到低依次为秘传、皆传、达人、未熟。",
            ),
            None => 0,
        };
    }
}

unsafe fn sound(id: u32) {
    unsafe {
        gu!(0x54f260, extern "C" fn(u32, u32))(0, id);
    }
}

unsafe fn switch(panel: u32, next: Screen, index: usize) {
    unsafe {
        SCREEN.with(|s| *s = next);
        gu!(0x54edec, extern "C" fn(u32, u32, u32, u32))(panel + 76, 8, 1, 0);
        gu!(0x54ee34, extern "C" fn(u32, u32, u32))(panel + 76, count(panel), 3);
        *((panel + 92) as *mut u16) = (index / PER_PAGE) as u16;
        *((panel + 89) as *mut u8) = (index % PER_PAGE) as u8;
        draw(panel);
    }
}

unsafe extern "C" fn update(panel: u32) {
    unsafe {
        if *((panel + 24) as *const u8) == 0 {
            return;
        }
        if slot().is_none_or(|i| CHARACTER.with(|s| *s != Some(i))) {
            *((panel + 116) as *mut u32) = 8;
            *((panel + 128) as *mut u32) = 2;
            return;
        }
        let state = read(panel, 116);
        let pad = read(forge::mem::text_addr(), 0x188c670);
        if pad == 0 {
            return;
        }
        let keys = read(pad, 27644);
        let (page, line) = cursor(panel);
        let lock = gu!(0x54ecc0, extern "C" fn(u32, u32));
        let preview = (panel + 124) as *mut u32;
        if state == BROWSE {
            if keys & CANCEL != 0 {
                if let Some((parent, index)) = screen().parent() {
                    sound(2);
                    switch(panel, parent, index);
                    return;
                }
                CHARACTER.with(|s| *s = None);
                adam_sdk::menu::back(panel);
                return;
            } else if keys & CONFIRM != 0 {
                sound(1);
                match row(page, line) {
                    Some(Row::Weapon(i)) => switch(panel, Screen::Weapon(i), 0),
                    Some(Row::Category(i, section)) => switch(panel, Screen::Detail(i, section), 0),
                    Some(Row::Setting(option)) => {
                        *preview = option.selected();
                        *((panel + 116) as *mut u32) = EDIT;
                        lock(panel + 76, 1);
                        draw(panel);
                    }
                    None => (),
                }
                return;
            }
        }
        if state != EDIT {
            gu!(0x5e5840, extern "C" fn(u32))(panel);
            return;
        }
        let Some(Row::Setting(option)) = row(page, line) else {
            return;
        };
        if keys & (CONFIRM | CANCEL) != 0 {
            let accept = keys & CANCEL == 0;
            if accept && !option.save(*preview) {
                sound(3);
                help(c"未保存，请重新确认。\r\n返回可取消本次更改。");
                return;
            }
            lock(panel + 76, 0);
            *((panel + 116) as *mut u32) = BROWSE;
            sound(if accept { 1 } else { 2 });
        } else if matches!(keys & HORIZONTAL, 0x20 | 0x80) {
            let n = option.choices();
            *preview = (*preview + if keys & 0x20 != 0 { 1 } else { n - 1 }) % n;
            sound(4);
        } else {
            return;
        }
        draw(panel);
    }
}
