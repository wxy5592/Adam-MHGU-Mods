//! Borrow GU's options window (start-menu child 31) for one visit. Use
//! the base option window's layout, cursor and renderer, not its game-settings
//! subclass. The original table is restored on every hide, even a forced exit.
use super::{
    CHOICES, MENU, MenuEntry, NAME, NUMBERS, PARTY, Setting, confirm, help, load, read, slot,
};
use core::ffi::CStr;
use mhgu_sdk::sync::Shared;

const GAME: u32 = 0x1772c88;
const BASE: u32 = 0x1772b0c;
const PER_PAGE: usize = 8;
const CONFIRM: u32 = 0x2000;
const CANCEL: u32 = 0x4000;
const HORIZONTAL: u32 = 0x80 | 0x20;
const BROWSE: u32 = 1;
const EDIT: u32 = 2;

static CHARACTER: Shared<Option<usize>> = Shared::new(None);
static DIMMED: Shared<u8> = Shared::new(0);
// Fortress stays selectable even if the equipped weapon cannot benefit
// from Z017. Its marker can therefore change without a tint change.
static GUARD_MARKER: Shared<bool> = Shared::new(false);
static ROW_COLORS: Shared<[[u32; 2]; PER_PAGE]> = Shared::new([[0; 2]; PER_PAGE]);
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

pub(super) unsafe fn attach(panel: u32, party: bool) -> bool {
    unsafe {
        let Some(index) = slot() else { return false };
        if CHOICES.with(|s| s[index].is_none()) {
            load(index);
        }
        CHARACTER.with(|active| *active = Some(index));
        VIEW.with(|v| *v = if party { View::Party } else { View::List });
        *(panel as *mut u32) = methods();
        true
    }
}

unsafe extern "C" fn hide(panel: u32) -> u32 {
    unsafe {
        // GU reuses these same widgets in the ordinary options screen.
        tint(panel, 0);
        let result = gu!(0x56dc88, extern "C" fn(u32) -> u32)(panel);
        if read(panel, 0) == methods() {
            *(panel as *mut u32) = forge::mem::text_addr() + GAME;
            CHARACTER.with(|active| *active = None);
        }
        result
    }
}

#[derive(Clone, Copy)]
enum View {
    List,
    Detail(usize, usize),
    Party,
}
static VIEW: Shared<View> = Shared::new(View::List);
fn view() -> View {
    VIEW.with(|v| *v)
}

#[derive(Clone, Copy)]
enum Row {
    Setting(Setting),
    Text(&'static CStr, &'static CStr, &'static CStr),
}
use Row::{Setting as Edit, Text};
use Setting::{Boost, Mode, Numbers, Peer, Skill};
#[cfg(feature = "direct-test")]
use Setting::Direct;

const PAGE_LABELS: [&CStr; 3] = [c"1/3", c"2/3", c"3/3"];

fn details(skill: &'static MenuEntry, section: usize) -> [Option<Row>; 7 + cfg!(feature = "direct-test") as usize] {
    let e = skill.effect_id;
    [
        Some(Edit(Skill(skill))),
        crate::skills::peer_slot(e).map(|i| Edit(Peer(i))),
        NUMBERS
            .iter()
            .position(|&id| e == id)
            .map(|i| Edit(Numbers(i))),
        match e {
            454 => Some(Edit(Boost(16))),
            461 => Some(Edit(Boost(13))),
            463 => Some(Edit(Boost(18))),
            480 => Some(Edit(Boost(21))),
            502 => Some(Edit(Boost(3))),
            518 => Some(Edit(Boost(20))),
            494 => Some(Edit(Boost(5))),
            459 | 473 => Some(Edit(Boost(24))),
            514 => Some(Edit(Boost(23))),
            520 => Some(Edit(Boost(25))),
            517 => Some(Edit(Boost(19))),
            512 => Some(Edit(Boost(17))),
            516 => Some(Edit(Boost(26))),
            522 => Some(Edit(Boost(14))),
            401 => Some(Edit(Boost(7))),
            491 => Some(Edit(Boost(10))),
            _ => None,
        },
        match e {
            401 => Some(Edit(Boost(8))),
            491 => Some(Edit(Boost(11))),
            _ => None,
        },
        match e {
            401 => Some(Edit(Boost(9))),
            491 => Some(Edit(Boost(12))),
            _ => None,
        },
        #[cfg(feature = "direct-test")]
        crate::skills::direct::help(e).map(|_| Edit(Direct(skill))),
        Some(Text(c"详情", PAGE_LABELS[section], {
            let level = Skill(skill).read(character());
            match (skill.effective(level), section) {
                (492, 1) => c"发动条件：近战命中时生效。\r\n减少较大的斩味消耗，无磨刀保护。",
                (493, 1) => c"发动条件：近战命中时追加第二击。\r\n第二击不额外耗斩，无磨刀保护。",
                (527, 1) => c"发动条件：使用适用的蓄力或蓄槽动作，\r\n或使用普通徒手攻击。",
                (527, 2) => c"影响范围：仅对自己生效。\r\n不会改变队友受到攻击时的反应。",
                (496, 2) => c"影响范围：仅限自己。拔刀攻击和\r\n勇气纳刀不加速，强走免耗仍有效。",
                (_, 0) if skill.max() > 1 && level != 0 => skill.describe(level),
                _ => skill.sections[section],
            }
        })),
    ]
}

extern "C" fn count(_: u32) -> u32 {
    match view() {
        View::List => MENU.len() as u32,
        View::Party => 1 + [506, 530, 313, 321, 329].into_iter().filter_map(crate::skills::peer_slot).count() as u32,
        View::Detail(i, section) => details(&MENU[i], section).into_iter().flatten().count() as u32,
    }
}

extern "C" fn title(_: u32) -> u32 {
    match view() {
        View::List => NAME,
        View::Party => PARTY,
        View::Detail(i, _) => MENU[i].title(),
    }
    .as_ptr() as u32
}

fn row(page: u32, line: u32) -> Option<Row> {
    if line >= PER_PAGE as u32 {
        return None;
    }
    let i = page as usize * PER_PAGE + line as usize;
    match view() {
        View::List => MENU.get(i).map(|s| Edit(Skill(s))),
        View::Party if i == 0 => Some(Edit(Mode)),
        View::Party => [506, 530, 313, 321, 329].into_iter().filter_map(crate::skills::peer_slot)
            .nth(i - 1).map(|slot| Edit(Peer(slot))),
        View::Detail(skill, section) => details(&MENU[skill], section).into_iter().flatten().nth(i),
    }
}

fn character() -> usize {
    CHARACTER.with(|c| c.unwrap_or(0))
}

impl Row {
    fn name(self) -> &'static CStr {
        match self {
            Edit(Skill(s)) if matches!(view(), View::List) => s.title(),
            Edit(Skill(s)) if s.max() > 1 => c"技能等级",
            Edit(Skill(_)) => c"技能开关",
            #[cfg(feature = "direct-test")]
            Edit(Direct(_)) => c"直接发动",
            Edit(Peer(8)) => c"剑斧技·斩将",
            Edit(Peer(9)) => c"磁斩锤技·磁星",
            Edit(Peer(10)) => c"大剑技·剑王",
            Edit(Peer(11)) => c"锤技·钝器兽",
            Edit(Peer(12)) => c"枪技·天枪",
            Edit(Peer(_)) => c"显示队友特效",
            Edit(Numbers(_)) => c"伤害显示",
            Edit(Mode) => c"队友技能特效",
            Edit(Boost(z)) => match z {
                3 => c"巧击强化",
                21 => c"巧流强化",
                5 => c"缠雷强化",
                7 => c"耳栓强化",
                8 => c"风压强化",
                9 => c"耐震强化",
                10 => c"耐毒强化",
                11 => c"耐麻痹强化",
                12 => c"耐睡眠强化",
                14 => c"剧物强化",
                23 => c"雌伏强化",
                24 => c"喝强化",
                25 => c"幕无强化",
                16 => c"弹丸节约术强化",
                13 => c"吸血强化",
                18 => c"适应击强化",
                19 => c"鼓舞强化",
                17 => c"防御性能强化",
                26 => c"猛进强化",
                _ => c"反射强化",
            },
            Text(label, ..) => label,
        }
    }
    fn options(self) -> &'static [&'static CStr] {
        match self {
            Edit(Skill(s)) => s.labels(),
            Edit(Boost(z)) => super::boost_labels(z),
            Edit(Mode) => &[c"默认开", c"默认关", c"强制全开", c"强制全关"],
            Edit(Peer(_)) => &[c"跟随默认", c"开", c"关"],
            Edit(Numbers(i)) if matches!(NUMBERS[i], 525 | 522) => &[c"合并显示", c"独立显示"],
            _ => &[c"关", c"开"],
        }
    }
    fn blocked(self) -> Option<&'static CStr> {
        match self {
            Edit(Skill(s)) => s.restriction(),
            Edit(Peer(_)) if Mode.read(character()) >= 2 => {
                Some(c"当前为强制全开或强制全关。\r\n单独设置已保留，切回默认模式后可修改。")
            }
            _ => None,
        }
    }
    fn help(self) -> &'static CStr {
        if let Some(reason) = self.blocked() {
            return reason;
        }
        match self {
            Edit(Skill(s)) => s.help,
            #[cfg(feature = "direct-test")]
            Edit(Direct(s)) => crate::skills::direct::help(s.effect_id).unwrap(),
            Edit(Boost(20))=> c"每级使已开启的反射提高一档。\r\n反射+3配反射强化+1即达上限。\r\n最高动作值68，半径300，前移260。",
            Edit(Boost(5))=> c"缠雷强化+1延长20秒，+2延长60秒。\r\n从下次蓄满时开始计算。",
            Edit(Boost(23)) => c"雌伏上限变为六层，适时防御叠三层。\r\n满层后每次有效防御回复斩味。\r\n满层物攻加成不变。",
            Edit(Boost(25)) => c"减少所需命中数，解锁第三段。\r\n最高会心率+60%，正会心倍率+0.20。\r\n超时逐段回落。",
            Edit(Boost(24))=> c"赤魂物攻+100，青魂防御+200。\r\n攻击不打断队友，可用音爆弹赋予，\r\n并向被击中队友周围传播。",
            Edit(Boost(16)) => c"每级使弹丸节约术提升一档。\r\n超过节约达人后，通常概率提高至47%，\r\n保底后两次的概率提高至90%。",
            Edit(Boost(13)) => c"每级使吸血提升一档。\r\n超过吸血+2时发动率升至100%。\r\n未开启吸血时无效。",
            Edit(Boost(18)) => c"每级使适应击提升一档。\r\n适应击+2配强化+1达到上限。\r\n转换时近战最高90%，弓弩最高81%。",
            Edit(Boost(19)) => c"每档提高一级激励。超过+2后，\r\n全队追加绝伦和耐力急速回复【大】。\r\n关闭激励时不生效。",
            Edit(Boost(17))=> c"提高防御性能，超过+2后扩大防御范围，\r\n减轻防御消耗，龙击炮冷却缩短20%。\r\n要塞+2配强化+1即达上限。",
            Edit(Boost(26))=> c"猛进可蓄至三段，物攻共+200。\r\n约30秒内免耗耐力，不能续时。\r\n结束后退回二段，收刀会清空。",
            Edit(Boost(14))=> c"剧物处理皆传的异常积蓄倍率\r\n从0.38提高到0.42。",
            Edit(Boost(3)) => c"首次物攻+100，每隔1秒可再叠一层。\r\n+1每层增加20，+2每层增加40。\r\n两档最高均为+220。",
            Edit(Boost(21)) => c"免除接下来2至5次普通斩味消耗。\r\n同时发动一次动作值30的范围反击。\r\n满斩时也能发动。",
            Edit(Boost(_))=> c"辿异技能：提高对应子技能的档位。\r\n须已发动该子技能，达到上限后不再增加。\r\nGU没有对应的辿异异常或辿异硬直。",
            Edit(Mode) => c"默认开、默认关只影响跟随默认的技能。\r\n强制全开、强制全关会锁定单项，\r\n保留每项技能原有的选择。",
            Edit(Peer(_)) if Mode.read(character())==0 => c"显示同区队友的此技能特效，默认开。\r\n可单独开关，或选择跟随默认。\r\n双方需安装支持此功能的边境技能。",
            Edit(Peer(_)) => c"显示同区队友的此技能特效，默认关。\r\n可单独开关，或选择跟随默认。\r\n双方需安装支持此功能的边境技能。",
            Edit(Numbers(i)) => match NUMBERS[i] {
                480 => c"显示巧流强化的反击伤害。\r\n需开启 MHGU Utilities 对应飘字。",
                518 => c"显示自己的反射伤害。\r\n需开启 MHGU Utilities 对应飘字。\r\n关闭不影响伤害结算。",
                525 => c"独立显示时，第二击单独飘字。\r\n合并显示时，第二击计入首击数字。\r\n怪奇追伤在怪奇的详情中设置。",
                _ => c"独立显示时，毒和麻痹追伤单独飘蓝字。\r\n合并显示时，追伤计入该击的主伤害。\r\n只影响飘字，不改变实际伤害。",
            },
            Text(_, _, body) => body,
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

unsafe extern "C" fn describe(_: u32, out: *mut Item, page: u32, line: u32) {
    let item = row(page, line).unwrap_or(Text(c"", c"", c""));
    let mut strings = [0; 16];
    let labels = if let Text(_, v, _) = item {
        strings[0] = v.as_ptr() as u32;
        1
    } else {
        let options = item.options();
        for (i, v) in options.iter().enumerate() {
            strings[i] = v.as_ptr() as u32;
        }
        // Keep the native index, editor labels and stored rank unchanged.
        // Only the current value on the read-only overview is substituted.
        if matches!(view(), View::List) && let Edit(Skill(skill)) = item {
            let saved = Skill(skill).read(character());
            strings[saved as usize] = skill.list_label(saved).as_ptr() as u32;
        }
        options.len() as u8
    };
    unsafe {
        out.write(Item {
            name: item.name().as_ptr() as u32,
            kind: 8,
            wrap: 1,
            reserved: 0,
            min: 0,
            max: labels as u16 - 1,
            labels,
            padding: 0,
            strings,
        });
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
    let Some(item @ Edit(setting)) = row(page, line) else {
        return 0;
    };
    unsafe {
        if read(panel, 116) == EDIT && cursor(panel) == (page, line) && item.blocked().is_none() {
            return read(panel, 124);
        }
    }
    setting.read(character())
}

fn guard_marker(page: u32) -> bool {
    matches!(view(), View::List)
        && MENU.iter().skip(page as usize * PER_PAGE).take(PER_PAGE)
            .any(|s| s.effect_id == 512 && Skill(s).read(character()) != 0)
        && super::boost(17) != 0
        && crate::skills::can_promote_guard()
}

fn dimmed(page: u32) -> u8 {
    let mut mask = 0;
    for line in 0..PER_PAGE {
        if row(page, line as u32).and_then(Row::blocked).is_some() {
            mask |= 1 << line;
        }
    }
    mask
}

unsafe fn tint(panel: u32, mask: u8) {
    let previous = DIMMED.with(|old| core::mem::replace(old, mask));
    unsafe {
        // 5E635C reuses eight groups across pages and only changes their text.
        // Save each column once before dimming. Palette 0 would turn values white.
        let original = gu!(0x547288, extern "C" fn(u32, u32, u32, u32) -> u32);
        let palette = gu!(0x550354, extern "C" fn(u32, u32, u32, u32) -> u32);
        let color = gu!(0x56e6fc, extern "C" fn(u32, u32, u32, u32));
        for line in 0..PER_PAGE {
            let bit = 1 << line;
            if (previous | mask) & bit == 0 {
                continue;
            }
            let group = read(forge::mem::text_addr() + 0x16256bc, 4 * line as u32);
            let [name, value] = if mask & bit != 0 {
                if previous & bit == 0 {
                    let layout = read(panel, 36);
                    let pair = [original(layout, group, 1, 0), original(layout, group, 2, 0)];
                    ROW_COLORS.with(|rows| rows[line] = pair);
                }
                [palette(0, 0, 0, 0); 2]
            } else {
                ROW_COLORS.with(|rows| rows[line])
            };
            color(panel, group, 1, name);
            color(panel, group, 2, value);
        }
    }
}

unsafe extern "C" fn draw(panel: u32) {
    unsafe {
        gu!(0x5e635c, extern "C" fn(u32))(panel);
        let (page, line) = cursor(panel);
        tint(panel, dimmed(page));
        GUARD_MARKER.with(|old| *old = guard_marker(page));
        if let Some(skill) = row(page, line) {
            if let Edit(Skill(s)) = skill
                && skill.blocked().is_none()
            {
                help(s.describe(value(panel, page, line)));
            } else {
                help(skill.help());
            }
        }
    }
}

unsafe fn sound(id: u32) {
    unsafe { gu!(0x54f260, extern "C" fn(u32, u32))(0, id) };
}

// Reset only the native pager, leaving the borrowed window and its parent open.
unsafe fn switch(panel: u32, next: View, index: usize) {
    unsafe {
        VIEW.with(|v| *v = next);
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
        let Some(index) = slot().filter(|i| CHARACTER.with(|s| *s == Some(*i))) else {
            *((panel + 116) as *mut u32) = 8;
            *((panel + 128) as *mut u32) = 2;
            return;
        };
        let state = read(panel, 116);
        let pad = read(forge::mem::text_addr(), 0x188c670);
        if pad == 0 {
            return;
        }
        let keys = read(pad, 27644);
        let (page, line) = cursor(panel);
        let Some(item) = row(page, line) else { return };
        let lock = gu!(0x54ecc0, extern "C" fn(u32, u32));
        if state == BROWSE {
            if let View::Detail(i, section) = view() {
                if keys & CANCEL != 0 {
                    sound(2);
                    switch(panel, View::List, i);
                    return;
                }
                // Keep the cursor on the read-only detail row. Do not enter
                // native edit mode, turn the skill list page or write FSK1.
                if matches!(item, Text(..)) && keys & (CONFIRM | HORIZONTAL) != 0 {
                    let n = PAGE_LABELS.len();
                    let step = if keys & HORIZONTAL == 0x80 { n - 1 } else { 1 };
                    VIEW.with(|v| *v = View::Detail(i, (section + step) % n));
                    sound(4);
                    draw(panel);
                    return;
                }
            }
            if keys & CANCEL != 0 {
                tint(panel, 0);
                CHARACTER.with(|active| *active = None);
                adam_sdk::menu::back(panel);
                return;
            }
            if keys & CONFIRM != 0 {
                if matches!(view(), View::List) {
                    sound(1);
                    switch(
                        panel,
                        View::Detail(page as usize * PER_PAGE + line as usize, 0),
                        0,
                    );
                } else if let Edit(setting) = item
                    && item.blocked().is_none()
                {
                    *((panel + 124) as *mut u32) = setting.read(index);
                    *((panel + 116) as *mut u32) = EDIT;
                    lock(panel + 76, 1);
                    sound(1);
                    draw(panel);
                } else {
                    sound(3);
                    draw(panel);
                }
                return;
            }
            let mask = dimmed(page);
            if DIMMED.with(|old| *old != mask) || GUARD_MARKER.with(|old| *old) != guard_marker(page) {
                draw(panel);
            }
        }
        if state != EDIT {
            gu!(0x5e5840, extern "C" fn(u32))(panel);
            return;
        }
        let Edit(setting) = item else { return };
        let preview = (panel + 124) as *mut u32;
        if item.blocked().is_some() || keys & (CONFIRM | CANCEL) != 0 {
            let accept = item.blocked().is_none() && keys & CANCEL == 0;
            if accept && !confirm(index, setting, *preview) {
                sound(3);
                help(c"未保存，请重新确认。\r\n返回可取消本次更改。");
                return;
            }
            lock(panel + 76, 0);
            *((panel + 116) as *mut u32) = BROWSE;
            sound(if accept { 1 } else { 2 });
        } else {
            let n = item.options().len() as u32;
            *preview = match keys & HORIZONTAL {
                0x20 => (*preview + 1) % n,
                0x80 => (*preview + n - 1) % n,
                _ => return,
            };
            sound(4);
        }
        draw(panel);
    }
}
