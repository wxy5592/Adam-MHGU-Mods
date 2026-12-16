//! GU option panel lent by Adam. The root owns parent dispatch and page transitions.
use super::*;
use core::ffi::CStr;
pub(super) const NAME: &CStr = c"游戏平衡调整";
const MODES: [&CStr; 3] = [c"关", c"固定值", c"根据武器浮动"];
const GAME: u32 = 0x1772c88;
const BASE: u32 = 0x1772b0c;
const CONFIRM: u32 = 0x2000;
const CANCEL: u32 = 0x4000;
const BROWSE: u32 = 1;
const EDIT: u32 = 2;

// Count GU repeat pulses, not render frames. A new press always steps by one.
static REPEATS: Shared<(u32, u32)> = Shared::new((0, 0));

fn step(value: i32, min: i32, max: i32, keys: u32, repeat: u32) -> i32 {
    let next = adam_sdk::input::adjust(value, min, max, keys, repeat);
    if next == value {
        return value;
    }
    let direction = (keys | repeat) & 0xa0;
    let stride = REPEATS.with(|(last, n)| {
        if *last != direction || keys & 0xa0 != 0 {
            *last = direction;
            *n = 0;
        }
        *n = n.saturating_add(1);
        match *n {
            1..=16 => 1,
            17..=36 => 10,
            _ => 50,
        }
    });
    (value + (next - value) * stride).clamp(min, max)
}

static CHARACTER: Shared<Option<usize>> = Shared::new(None);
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
        if read::<u32>(game, 24) != base + 0x5e6f98
            || read::<u32>(game, 28) != base + 0x5e6fcc
            || read::<u32>(common, 24) != base + 0x5e5664
            || read::<u32>(common, 76) != base + 0x5e5840
            || read::<u32>(common, 144) != base + 0x5e635c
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

pub(super) unsafe extern "C" fn attach(_: u32, panel: u32) -> bool {
    let Some(index) = slot() else { return false };
    if settings(index).is_none() {
        let Some(value) = Options::load(index) else {
            return false;
        };
        CACHE.with(|s| s[index] = Some(value));
    }
    CHARACTER.with(|s| *s = Some(index));
    unsafe {
        *(panel as *mut u32) = methods();
    }
    true
}

unsafe extern "C" fn hide(panel: u32) -> u32 {
    unsafe {
        // GU reuses these same widgets in the ordinary options screen.
        let result = gu!(0x56dc88, extern "C" fn(u32) -> u32)(panel);
        if read::<u32>(panel, 0) == methods() {
            *(panel as *mut u32) = forge::mem::text_addr() + GAME;
            CHARACTER.with(|active| *active = None);
        }
        result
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

extern "C" fn count(_: u32) -> u32 {
    4
}
extern "C" fn title(_: u32) -> u32 {
    NAME.as_ptr() as u32
}

// Separate stable strings for each visible row. GU retains pointers between
// describe() and draw(), so never return the address of a temporary.
static DIGITS: Shared<[[u8; 10]; 4]> = Shared::new([[0; 10]; 4]);
fn number(line: u32, n: i32, percent: bool) -> u32 {
    DIGITS.with(|rows| {
        let buf = &mut rows[line as usize];
        let mut i = buf.len() - 1;
        if percent {
            i -= 1;
            buf[i] = b'%';
        }
        let mut x = n.unsigned_abs();
        loop {
            i -= 1;
            buf[i] = b'0' + (x % 10) as u8;
            x /= 10;
            if x == 0 {
                break;
            }
        }
        if n < 0 || (n > 0 && percent) {
            i -= 1;
            buf[i] = if n < 0 { b'-' } else { b'+' };
        }
        buf[i..].as_ptr() as u32
    })
}

unsafe fn preview(panel: u32) -> Options {
    let mut opts = CHARACTER
        .with(|s| *s)
        .and_then(settings)
        .unwrap_or(Options::DEFAULT);
    unsafe {
        if read::<u32>(panel, 116) == EDIT {
            let n = read::<i32>(panel, 124);
            match read::<u8>(panel, 89) {
                0 => opts.mode = n as u32,
                1 if opts.mode == FIXED => opts.fixed = n,
                1 => opts.percent = n,
                _ => (),
            }
        }
    }
    opts
}

unsafe extern "C" fn describe(panel: u32, out: *mut Item, _: u32, line: u32) {
    let opts = unsafe { preview(panel) };
    let mut strings = [0; 16];
    let dash = c"—".as_ptr() as u32;
    let base = unsafe { base_attack() };
    let ptr = match line {
        0 => MODES[0].as_ptr() as u32,
        1 if opts.mode == FIXED => number(line, opts.fixed, false),
        1 if opts.mode == RELATIVE => number(line, opts.percent, true),
        2 => base.map_or(dash, |x| number(line, i32::from(x), false)),
        3 => opts
            .limit(base.unwrap_or(0))
            .map_or(dash, |x| number(line, x, false)),
        _ => dash,
    };
    let name = match line {
        0 => c"物理攻击力上限",
        1 if opts.mode == FIXED => c"固定上限",
        1 if opts.mode == RELATIVE => c"浮动比例",
        1 => c"调整数值",
        2 => c"武器原始攻击力",
        3 => c"当前设定上限",
        _ => c"",
    };
    strings[0] = ptr;
    let labels = if line == 0 {
        for (i, s) in MODES.iter().enumerate() {
            strings[i] = s.as_ptr() as u32;
        }
        3
    } else if line == 1 && opts.mode != 0 {
        // Supply both arrow labels without enumerating 1601 possible values.
        strings[1] = ptr;
        2
    } else {
        1
    };
    unsafe {
        out.write(Item {
            name: name.as_ptr() as u32,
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

unsafe extern "C" fn value(panel: u32, _: u32, line: u32) -> u32 {
    if line == 0 {
        unsafe { preview(panel).mode }
    } else {
        0
    }
}
unsafe fn help(text: &CStr) {
    unsafe {
        gu!(
            0x65e5bc,
            extern "C" fn(u32, u32, u32, u32, u32, u32, *const u8) -> u32
        )(4, 0, 1, 14, 0, 1, text.as_ptr().cast());
    }
}
unsafe fn sound(id: u32) {
    unsafe {
        gu!(0x54f260, extern "C" fn(u32, u32))(0, id);
    }
}
unsafe extern "C" fn draw(panel: u32) {
    unsafe {
        gu!(0x5e635c, extern "C" fn(u32))(panel);
        help(match read::<u8>(panel,89) {
            0=>c"只限制物理攻击力，不提高数值。\r\n按确认编辑，左右切换模式。",
            1=>match preview(panel).mode {
                FIXED=>c"范围 0 至 1600。左右调整，长按连调。\r\n确认保存，返回取消。",
                RELATIVE=>c"范围 -100% 至 +1000%。0% 等于武器原值。\r\n左右调整，长按连调。确认保存，返回取消。",
                _=>c"请先选择固定值或根据武器浮动。",
            },
            2=>c"不包含技能和道具加成。双持显示主手原值，\r\n副手单独计算。",
            _=>c"设定上限不解除游戏原有的攻击力限制。"
        });
    }
}

unsafe extern "C" fn update(panel: u32) {
    unsafe {
        if read::<u8>(panel, 24) == 0 {
            return;
        }
        let Some(index) = slot().filter(|i| CHARACTER.with(|s| *s == Some(*i))) else {
            *((panel + 116) as *mut u32) = 8;
            *((panel + 128) as *mut u32) = 2;
            return;
        };
        let Some(opts) = settings(index) else { return };
        let pad = read::<u32>(forge::mem::text_addr(), 0x188c670);
        if pad == 0 {
            return;
        }
        let keys = read::<u32>(pad, 27644);
        let line = read::<u8>(panel, 89);
        let lock = gu!(0x54ecc0, extern "C" fn(u32, u32));
        let state = (panel + 116) as *mut u32;
        let field = (panel + 124) as *mut i32;
        if *state == BROWSE {
            if keys & CANCEL != 0 {
                CHARACTER.with(|s| *s = None);
                adam_sdk::menu::back(panel);
                return;
            }
            if keys & CONFIRM != 0 {
                *field = match line {
                    0 => opts.mode as i32,
                    1 if opts.mode == FIXED => opts.fixed,
                    1 if opts.mode == RELATIVE => opts.percent,
                    _ => {
                        sound(3);
                        return;
                    }
                };
                REPEATS.with(|s| *s = (0, 0));
                *state = EDIT;
                lock(panel + 76, 1);
                sound(1);
                draw(panel);
                return;
            }
        }
        if *state != EDIT {
            gu!(0x5e5840, extern "C" fn(u32))(panel);
            return;
        }
        if keys & (CONFIRM | CANCEL) != 0 {
            if keys & CANCEL == 0 && !preview(panel).save(index) {
                sound(3);
                help(c"未保存，请重新确认。返回可取消本次更改。");
                return;
            }
            *state = BROWSE;
            lock(panel + 76, 0);
            sound(if keys & CANCEL != 0 { 2 } else { 1 });
        } else {
            let next = if line == 0 {
                match keys & 0xa0 {
                    0x20 => (*field + 1) % 3,
                    0x80 => (*field + 2) % 3,
                    _ => return,
                }
            } else {
                let (min, max) = if opts.mode == FIXED {
                    (0, 1600)
                } else {
                    (-100, 1000)
                };
                step(*field, min, max, keys, read(pad, 27700))
            };
            if next == *field {
                return;
            }
            *field = next;
            sound(4);
        }
        draw(panel);
    }
}
