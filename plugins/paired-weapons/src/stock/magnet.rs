//! Magnet Spike build 11a44ed2566f5d61cb4ece3b3ecbc6bb4d405d37.
//! Keep stock contact serials, authority transfers and projectile bookkeeping.
use super::{Frame, Site, read, write};
use core::sync::atomic::{AtomicU8, AtomicU32, Ordering::Relaxed};
use mhfz_sdk::flavor::{self, hiden};
use mhgu_sdk::weapon::style::{
    guard,
    particle::{self, Anchor, Bank},
    remote,
};

pub(super) static SITES: &[Site] = &[
    Site::new(0x2144, [0xe1c010b2, 0xe3a00000], super::zin::charge),
    Site::new(0x229f8, [0xe2870001, 0xe5810000], super::zin::spark),
    Site::new(0x11fb0, [0xe92d4c70, 0xe28db010], send_mode),
    Site::new(0x11f2c, [0xe92d4c70, 0xe28db010], receive_mode),
    Site::new(0x135dc, [0xe5cd7010, 0xe5cd400e], melee),
    Site::new(0x10320, [0xe1a02004, 0xe1a03005], shock),
    Site::new(0x32594, [0xe92d48f0, 0xe28db010], finisher),
    Site::new(0x2d2b0, [0xe92d4ff0, 0xe28db01c], hold),
    Site::new(0x14f60, [0xe5815032, 0xe58721b0], confirmed_contest),
    Site::new(0x15244, [0xe1c020b0, 0xe50b106c], local_contest),
    Site::new(0x1e734, [0xe28130c8, 0xe59d1018], refill),
    Site::new(0x25b4, [0xe6ff0070, 0xe3500010], local_mark),
    Site::new(0x1faa0, [0xe59d000c, 0xe58d0004], notify),
    Site::new(0x3419c, [0xe92d48f0, 0xe28db010], send_mark),
    Site::new(0xdea8, [0xe5d40004, 0xe3500040], receive_mark),
    Site::new(0x9874, [0xe586406c, 0xe586104c], accept_mark),
    Site::new(0xe0bc, [0xe92d4ff0, 0xe28db01c], receive_control),
    Site::new(0xc9f0, [0xee300a41, 0xed800a00], peer_mark),
    Site::new(0x1ddec, [0xe92d4ff0, 0xe28db01c], reset_owner),
];

static BASE: AtomicU32 = AtomicU32::new(0);
const LOCAL: u32 = 0xd0bd8;
const SHOTS: u32 = 0xd0270;
const STRIDE: u32 = 0x80;

pub(super) fn visual_boosts(actor: u32) -> Option<u8> {
    let base = BASE.load(Relaxed);
    // The stock accessor waits on LOCAL. A native part update may run while
    // that same lock is held on this game thread, so skip that sample.
    if base == 0 || unsafe { read::<u8>(base + LOCAL, 0xf0) } != 0 {
        return None;
    }
    let boosts: unsafe extern "C" fn(u32) -> u8 = unsafe { core::mem::transmute(base + 0x1f630) };
    Some(unsafe { boosts(actor) })
}

static DAYS: remote::PeerStates<bool> = remote::PeerStates::new();

fn day(actor: u32) -> bool {
    let Some(roster) = (unsafe { remote::Roster::current() }) else {
        return false;
    };
    if actor == roster.local() {
        return flavor::enabled(flavor::MAGNET_DAY);
    }
    let mut enabled = false;
    if let Some(index) = roster.peer_index(actor) {
        DAYS.update(index, actor, |saved, _| enabled = *saved == Some(true));
    }
    enabled
}

unsafe fn send_mode(f: &mut Frame) {
    // The controller may still be changing modes. Sample its real mode once
    // through the saved entry, then use the same second bit as Adam 3.1.
    if flavor::enabled(flavor::MAGNET_DAY) {
        let original: unsafe extern "C" fn(u32) -> u8 = unsafe { core::mem::transmute(f.pc) };
        f.r[0] = u32::from(unsafe { original(f.r[0]) }) | 2;
        f.pc = f.lr;
    }
}

unsafe fn receive_mode(f: &mut Frame) {
    let actor = f.r[0];
    if let Some(index) = unsafe { remote::Roster::current() }.and_then(|r| r.peer_index(actor)) {
        let enabled = matches!(f.r[1] as u8, 2 | 3);
        super::watch_peers();
        DAYS.update(index, actor, |saved, _| *saved = Some(enabled));
        if enabled {
            f.r[1] &= 1;
        }
    }
}

// The three accepted cutting shapes are the stock CachedHitShape handles
// for melee selectors 1 and 3, plus the targeted family-121 finisher.
extern "C" fn cut(actor: u32, shape: u32) -> u32 {
    let base = BASE.load(Relaxed);
    if shape != 0
        && [0xd07a4u32, 0xd07bc, 0xd0818]
            .iter()
            .any(|&offset| unsafe { read::<u32>(base + offset, 8) == shape })
        && day(actor)
    {
        2
    } else {
        0
    }
}

fn stun(actor: u32, value: u32) -> u32 {
    if value != 0 && day(actor) {
        (value * 13 / 10).min(127)
    } else {
        value
    }
}

unsafe fn melee(f: &mut Frame) {
    f.r[6] = stun(f.r[8], f.r[6]);
}

unsafe fn shock(f: &mut Frame) {
    // Each shock wave owns its own copy of the strike, including its KO.
    unsafe {
        let value = read::<u8>(f.r[4], 13);
        write(f.r[4], 13, stun(f.r[1], u32::from(value)) as u8);
    }
}

unsafe fn finisher(f: &mut Frame) {
    if f.lr == f.base + 0x108e0 && day(f.r[1]) {
        unsafe { write(f.r[0], 8, 750u16) };
    }
}

unsafe fn hold(f: &mut Frame) {
    // Local landing or a peer request accepted by this monster's controller.
    let caster = match f.lr - f.base {
        0x151c8 => unsafe { remote::Roster::current() }.map(|r| r.local()),
        0x65e4 => Some(unsafe { read::<u32>(f.r[5], 0x48) }),
        _ => None,
    };
    if caster.is_some_and(day) {
        f.r[2] = 1080f32.to_bits();
    }
}

const CONTEST: u32 = 300 | (90 << 16); // duration and initial 30 percent
fn local_day() -> bool {
    unsafe { remote::Roster::current() }.is_some_and(|r| day(r.local()))
}

unsafe fn confirmed_contest(f: &mut Frame) {
    if local_day() {
        f.r[5] = CONTEST;
    }
}

unsafe fn local_contest(f: &mut Frame) {
    if local_day() {
        f.r[1] = CONTEST;
    }
}

static REFILL_OWNER: AtomicU32 = AtomicU32::new(0);
static LOCAL_FLAGS: AtomicU8 = AtomicU8::new(0);
static CHANGED: AtomicU8 = AtomicU8::new(0);
static MARKS: [AtomicU8; remote::PLAYER_COUNT] = [const { AtomicU8::new(0) }; remote::PLAYER_COUNT];
const FROZEN: u8 = 64;
const FREEZE: u32 = 5 << 24;

extern "C" fn grant(actor: u32) {
    REFILL_OWNER.store(actor, Relaxed);
}

unsafe fn reset_owner(_: &mut Frame) {
    grant(0);
    CHANGED.store(0, Relaxed);
    LOCAL_FLAGS.store(0, Relaxed);
}

unsafe fn refill(f: &mut Frame) {
    let actor = REFILL_OWNER.load(Relaxed);
    if actor != 0 && actor == unsafe { read::<u32>(f.base + LOCAL, 0xe4) } && hiden::active(16) {
        // Stock adds 200 and clamps to 10000. Adjust its pre-clamped addend
        // so cell flashes and the 30-tick clock still advance in stock code.
        f.r[1] = (f.r[1] + 100).min(9800);
    }
}

unsafe fn local_mark(f: &mut Frame) {
    let star = hiden::active(16);
    let old = LOCAL_FLAGS.load(Relaxed);
    if (old & FROZEN != 0) != star {
        let flags = old ^ FROZEN;
        LOCAL_FLAGS.store(flags, Relaxed);
        CHANGED.store(flags | 128, Relaxed);
    }
    if star {
        // The same branch used by an attraction action: still check the
        // target, joint, hunter and area, but do not debit the mark clock.
        f.pc = f.base + 0x2778;
    }
}

unsafe fn notify(f: &mut Frame) {
    // LOCAL has been released. Send a freeze change before this tick's hits.
    let flags = CHANGED.swap(0, Relaxed);
    if flags != 0 {
        let actor = unsafe { read::<u32>(f.r[5], 0) };
        remote::send_position_event(16, actor, FREEZE | u32::from(flags & 127));
    }
}

unsafe fn send_mark(f: &mut Frame) {
    if f.lr == f.base + 0x1fb60 {
        let flags = (f.r[2] as u8 & 63) | if hiden::active(16) { FROZEN } else { 0 };
        LOCAL_FLAGS.store(flags, Relaxed);
        f.r[2] = u32::from(flags);
    }
}

unsafe fn receive_mark(f: &mut Frame) {
    let flags = unsafe { read::<u8>(f.r[4], 4) };
    if flags >= 128 {
        return;
    }
    // The completed roster lookup leaves 48 bytes of dead scratch in the
    // caller. Give stock deduplication a six-bit serial and preserve the
    // received flags in the scratch copy only, never in the SDK packet.
    const _: () = assert!(size_of::<remote::TargetEvent>() == 48);
    let copy = f.sp();
    unsafe {
        core::ptr::copy(
            f.r[4] as *const remote::TargetEvent,
            copy as *mut remote::TargetEvent,
            1,
        );
        write(copy, 4, flags & 63);
        write(copy, 5, flags);
    }
    f.r[4] = copy;
}

fn mark(base: u32, replay: u32) -> Option<&'static AtomicU8> {
    MARKS.get((replay.wrapping_sub(base + SHOTS) / STRIDE) as usize)
}

unsafe fn accept_mark(f: &mut Frame) {
    // Runs only after the controller accepts this serial as the newest mark.
    if let Some(flags) = mark(f.base, f.r[6]) {
        flags.store(unsafe { read(f.r[7], 5) }, Relaxed);
    }
}

unsafe fn receive_control(f: &mut Frame) {
    let payload = unsafe { read::<u32>(f.r[0], 16) };
    if payload & !127 != FREEZE {
        return;
    }
    f.pc = f.lr;
    let actor = unsafe { read::<u32>(f.r[0], 0) };
    if let Some(index) = unsafe { remote::Roster::current() }.and_then(|r| r.peer_index(actor)) {
        let replay = f.base + SHOTS + index as u32 * STRIDE;
        if unsafe { read::<u32>(replay, 0x78) == actor && read::<u32>(replay, 0x20) != 0 }
            && (MARKS[index].load(Relaxed) ^ payload as u8) & 63 == 0
        {
            MARKS[index].store(payload as u8, Relaxed);
        }
    }
}

unsafe fn peer_mark(f: &mut Frame) {
    if mark(f.base, f.r[5]).is_some_and(|flags| flags.load(Relaxed) & FROZEN != 0) {
        f.s[2] = 0;
    }
}

// Adam 4038 selectors 40..42 from the extended frontier_ms PEL.
static BANK: Bank = Bank::new_async(
    cr"effect\frontier_ms\particles",
    &[0x4c, 5, 7, 0, 0x53, 5, 4, 0, 0x57, 5, 6, 0],
);
unsafe extern "C" fn emit(actor: u32, selector: u16) {
    let joint = match selector {
        0 => return unsafe { BANK.preload() },
        40 | 41 => 2,
        42 => 8,
        _ => return,
    };
    if actor != 0
        && let Some(parent) = unsafe { particle::parent(actor) }
    {
        unsafe {
            BANK.emit(
                usize::from(selector - 40),
                Anchor::JointPose {
                    parent,
                    joint,
                    offset: None,
                },
            )
        };
    }
}

unsafe extern "C" fn guard_policy(actor: u32, result: *mut guard::GuardResult) -> guard::Decision {
    let policy: unsafe extern "C" fn(u32, *mut guard::GuardResult) -> guard::Decision =
        unsafe { core::mem::transmute(BASE.load(Relaxed) + 0x1a680) };
    unsafe { policy(actor, result) }
}

unsafe extern "C" fn record_guard(actor: u32) {
    let record: unsafe extern "C" fn(u32) =
        unsafe { core::mem::transmute(BASE.load(Relaxed) + 0x1a8a4) };
    unsafe { record(actor) }
}

mhfz_sdk::boosted_guard!(guard_policy, 18204, Some(record_guard));

pub(super) unsafe fn ready(base: u32) {
    BASE.store(base, Relaxed);
    static CUT: flavor::MagnetCut = flavor::MagnetCut(cut);
    static STAR: hiden::MagnetStar = hiden::MagnetStar {
        refill_owner: grant,
        emit,
    };
    unsafe {
        flavor::publish_magnet_cut(&CUT);
        STAR.publish();
        guard::bind_in_place(16, boosted_guard);
    }
}

pub(super) unsafe fn retire(i: usize, actor: Option<u32>) {
    if BASE.load(Relaxed) == 0 {
        return;
    }
    let live = actor
        .filter(|&p| remote::is_position_event_peer(16, p))
        .unwrap_or(0);
    DAYS.update(i, live, |_, changed| {
        if live == 0
            || (changed
                && unsafe { read::<u32>(BASE.load(Relaxed) + SHOTS + i as u32 * STRIDE, 0x78) }
                    != live)
        {
            MARKS[i].store(0, Relaxed);
        }
    });
}
