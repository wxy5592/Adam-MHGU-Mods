//! Style 10. Keep the controller's own action, HitWindow and packet format.
use super::{Frame, Site, read, write};
use core::sync::atomic::{AtomicU32, Ordering};
use mhfz_sdk::flavor;
use mhgu_sdk::{
    sync::Shared,
    weapon::style::{self, action, guard, hunter, physical, remote::Roster},
};

pub(super) static SITES: &[Site] = &[
    Site::new(0x9eb4, [0xe1cd70b2, 0x33a02271], blade),
    Site::new(0x9f3c, [0xe59b0008, 0xe3500000], success),
    Site::new(0x2cf0, [0xe92d4800, 0xe1a0b00d], encode),
    Site::new(0x2c3c, [0xe92d4830, 0xe28db008], decode),
    Site::new(0x801c, [0xe92d4800, 0xe1a0b00d], tick),
    Site::new(0xa128, [0xe92d48f0, 0xe28db010], expand),
    Site::new(0x7fdc, [0xe92d4800, 0xe1a0b00d], clear),
    Site::new(0x819c, [0xe92d4c10, 0xe28db008], clear),
    Site::new(0x6f54, [0xe3a00000, 0xe58500bc], start),
    Site::new(0x5238, [0xeeb41a42, 0xeef1fa10], four),
    Site::new(0x525c, [0xeeb42a43, 0xeef1fa10], third),
    Site::new(0x5444, [0xeeb41a43, 0xeef1fa10], vertical),
    Site::new(0x5498, [0xeeb40a41, 0xeef1fa10], timeout),
    Site::new(0x3d60, [0xeeb41a42, 0xeef1fa10], peer_four),
];

static BASE: AtomicU32 = AtomicU32::new(0);
static ADVANCE: AtomicU32 = AtomicU32::new(0);
static JUMP: Shared<Option<(u32, u16)>> = Shared::new(None);
static BONUS: Shared<Option<(u32, u16, i32)>> = Shared::new(None);
static PEERS: Shared<[(u32, u32, u8); 4]> = Shared::new([(0, 0, 0); 4]);
static POWER: physical::Rule = physical::Rule {
    scope: physical::Scope::BladeSlots,
    adjust: attack,
};

unsafe fn local(p: u32) -> bool {
    unsafe {
        p != 0
            && read::<u32>(p, 0) == forge::mem::text_addr() + 0x1749a88
            && hunter::local() == Some(p)
            && hunter::equipped_weapon(p) == Some(0)
            && style::selected(0) == Some(10)
    }
}

unsafe extern "C" fn attack(p: u32, raw: i32) -> i32 {
    if let Some((owner, serial, bonus)) = BONUS.with(|v| *v) {
        if owner == p && unsafe { read::<u16>(p, 12372) == serial && local(p) } {
            return raw + bonus;
        }
    }
    raw
}

unsafe fn day(p: u32, eligible: bool) {
    unsafe {
        if !local(p) {
            return;
        }
        BONUS.with(|v| *v = None);
        let (g, s) = action::current(p);
        if !(eligible
            || read::<u8>(p, 10057) & 8 != 0
            || matches!(action::custom_id(g, s), Some(68 | 69)))
            || !flavor::enabled(flavor::GS_DAY)
        {
            return;
        }
        let hit = p + 12320;
        if read::<u32>(hit, 48) & 0x20000 == 0 {
            return;
        }
        let affinity = read::<i16>(hit, 144).saturating_add(100).min(32766);
        write(hit, 144, affinity);
        if affinity > 100 {
            let extra = (49 * (i32::from(affinity) - 100)).isqrt();
            BONUS.with(|v| *v = Some((p, read(hit, 52), extra)));
        }
    }
}

unsafe fn state(p: u32) -> Option<(u8, u32)> {
    let (g, s) = unsafe { action::current(p) };
    let id = action::custom_id(g, s)?;
    Some((
        id,
        match id {
            0 | 5..=8 | 37 | 38 => flavor::GS_SWEEP,
            54 => flavor::GS_RISE,
            _ => return None,
        },
    ))
}

unsafe fn encode(f: &mut Frame) {
    if unsafe { state(f.r[0]) }.is_some_and(|(_, bit)| flavor::enabled(bit)) {
        f.r[0] = 6;
        f.pc = f.lr;
    }
}
unsafe fn decode(f: &mut Frame) {
    let p = f.r[0];
    unsafe {
        let Some(i) = Roster::current().and_then(|r| r.peer_index(p)) else {
            return;
        };
        let sigil = state(p);
        if sigil.is_some() || f.r[1] <= 4 {
            let mark = sigil
                .filter(|_| f.r[1] == 6)
                .map_or((0, 0, 0), |(id, _)| (p, read(p, 5060), id));
            if mark.0 != 0 {
                super::watch_peers();
            }
            PEERS.with(|slots| slots[i] = mark);
            if f.r[1] > 4 {
                f.r[1] = 0;
            }
        }
    }
}

unsafe fn enhanced(f: &Frame) -> bool {
    let bit = match f.r[6] {
        1 | 164 => flavor::GS_RISE,
        2 => flavor::GS_SWEEP,
        _ => return false,
    };
    let p = f.r[8];
    unsafe {
        if local(p) {
            return flavor::enabled(bit);
        }
        let Some((id, _)) = state(p) else {
            return false;
        };
        let Some(i) = Roster::current().and_then(|r| r.peer_index(p)) else {
            return false;
        };
        PEERS.with(|slots| slots[i] == (p, read(p, 5060), id))
    }
}
unsafe fn blade(f: &mut Frame) {
    if unsafe { enhanced(f) } {
        f.r[7] = (f.r[7] as f32 * 1.3 + 0.1) as u16 as u32;
    }
}
unsafe fn success(f: &mut Frame) {
    unsafe {
        if enhanced(f) {
            flavor::sigil_flash(f.r[8]);
        }
        day(f.r[8], f.r[6] == 0xff08);
    }
}
unsafe fn jump(p: u32) -> bool {
    matches!(unsafe { action::current(p) }, (action::GROUP, 38 | 67))
}
unsafe fn tick(f: &mut Frame) {
    let p = f.r[0];
    unsafe {
        if !jump(p) {
            JUMP.with(|v| *v = None);
        } else if read::<u8>(p, 5) == 0 || JUMP.with(|v| v.is_none_or(|(who, _)| who != p)) {
            JUMP.with(|v| *v = Some((p, read(p, 12372))));
            BONUS.with(|v| *v = None);
        }
    }
}
unsafe fn expand(f: &mut Frame) {
    let p = f.r[0];
    unsafe {
        if f.r[1] == p + 12320
            && jump(p)
            && JUMP.with(|v| {
                v.as_mut().is_some_and(|(who, seen)| {
                    let serial = read(p, 12372);
                    *who == p && core::mem::replace(seen, serial) != serial
                })
            })
        {
            day(p, true);
        }
    }
}
unsafe fn clear(_: &mut Frame) {
    JUMP.with(|v| *v = None);
    BONUS.with(|v| *v = None);
    ADVANCE.store(0, Ordering::Relaxed);
}

// Latch at charge start. The GU timer counts two units per Frontier tick.
unsafe fn start(f: &mut Frame) {
    if unsafe { local(f.r[9]) } {
        let value = if !flavor::hiden::active(0) {
            0
        } else if matches!(f.r[10], 47..=53 | 70) {
            7
        } else {
            3
        };
        ADVANCE.store(value, Ordering::Relaxed);
    }
}
fn advance() -> f32 {
    ADVANCE.load(Ordering::Relaxed) as f32
}
unsafe fn peer_four(f: &mut Frame) {
    f.s[4] = (5. * f32::from_bits(f.s[0])).to_bits();
}
unsafe fn four(f: &mut Frame) {
    f.s[4] = (5. * f32::from_bits(f.s[0]) - advance()).to_bits();
}
unsafe fn third(f: &mut Frame) {
    f.s[4] = (f32::from_bits(f.s[4]) + 2. * advance()).to_bits();
}
unsafe fn vertical(f: &mut Frame) {
    f.s[2] = (f32::from_bits(f.s[2]) + 2. * advance()).to_bits();
}
unsafe fn timeout(f: &mut Frame) {
    if f.r[4] == 0 {
        f.s[2] = (f32::from_bits(f.s[2]) - advance()).to_bits();
    }
}

unsafe extern "C" fn record_guard(actor: u32) {
    let record: unsafe extern "C" fn(u32) =
        unsafe { core::mem::transmute(BASE.load(Ordering::Acquire) + 0x7f74) };
    unsafe { record(actor) }
}
unsafe fn guard_policy(actor: u32, out: *mut guard::GuardResult) -> guard::Decision {
    let policy: guard::Policy =
        unsafe { core::mem::transmute(BASE.load(Ordering::Acquire) + 0x7df4) };
    unsafe { policy(actor, out) }
}
mhfz_sdk::boosted_guard!(guard_policy, 18204, Some(record_guard));
pub(super) unsafe fn ready(base: u32) {
    unsafe {
        physical::bind(10, &POWER);
        if read::<[u32; 2]>(base, 0x7df4) == [0xe92d4df0, 0xe28db018]
            && read::<[u32; 2]>(base, 0x7f74) == [0xe92d4800, 0xe1a0b00d]
        {
            BASE.store(base, Ordering::Release);
            guard::bind_in_place(10, boosted_guard);
        }
    }
}

pub(super) unsafe fn retire(i: usize, actor: Option<u32>) {
    PEERS.with(|slots| {
        let (p, eq, _) = slots[i];
        if p != 0
            && (actor != Some(p)
                || unsafe {
                    !hunter::is_quest(p)
                        || hunter::equipped_weapon(p) != Some(0)
                        || read::<u32>(p, 5060) != eq
                })
        {
            slots[i] = (0, 0, 0);
        }
    });
}
