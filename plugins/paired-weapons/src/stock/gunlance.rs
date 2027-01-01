//! GU style 15, gunlance_extreme NRO build 26aafee9. These sites are inside
//! the weapon, including its existing GU packet codecs, never in the SDK.
use super::{Frame, Site};
use core::sync::atomic::{AtomicU32, Ordering};
use mhfz_sdk::{
    combat::gunlance,
    flavor::{self, enabled},
};
use mhgu_sdk::weapon::style::{
    action, guard, hunter,
    remote::{self, PeerStates, Roster},
};

pub(super) static SITES: &[Site] = &[
    Site::new(0x15a1c, [0xe1a01b80, 0xe1a004a0], day),
    Site::new(0x15674, [0xe92d4ff0, 0xe28db01c], profile),
    Site::new(0x11f4, [0xe30a2aab, 0xe2411001], chamber_cooldown),
    Site::new(0x150dc, [0xe30a1aab, 0xe3580000], shell_family),
    Site::new(0x112a0, [0xe1a0600d, 0xe1a04000], muzzle_family),
    Site::new(0x151c8, [0xe3500009, 0xe1a01000], shell_level),
    Site::new(0x432c, [0xe3031120, 0xe1a0200a], ignition_level),
    Site::new(0x6eac, [0x17df1410, 0x11a00001], send_position),
    Site::new(0x6c24, [0xe92d4df0, 0xe28db018], receive_position),
    Site::new(0x1024, [0xc3800002, 0xe1500001], timer_flags),
    Site::new(0x10ec, [0xe1a00a86, 0xe1800587], send_timers),
    Site::new(0x8184, [0xe00064a1, 0xe3010ffc], receive_timers),
    Site::new(0x6440, [0xe92d4830, 0xe28db008], reset_peers),
    Site::new(0x74a8, [0xe92d4800, 0xe1a0b00d], retire_peers),
    Site::new(0x6918, [0xe3020b82, 0xe7d46000], send_ammo),
    Site::new(0x30e4, [0xe2271001, 0xe3e00051], begin_action),
    Site::new(0x3400, [0xe1500001, 0x31a01000], burst_count),
    Site::new(0x5590, [0xe1510007, 0x31a07001], burst_debit),
    Site::new(0x3e90, [0xe28d0048, 0xe1a0100a], melee),
    Site::new(0x3e9c, [0xeeb5aa40, 0xeef1fa10], melee_flash),
    Site::new(0x1cd70, [0xe92d4830, 0xe28db008], artillery),
    Site::new(0x6b24, [0xe92d4c10, 0xe28db008], windup),
    Site::new(0x6c04, [0x41a00001, 0xe24bd008], startup),
    Site::new(0x6f68, [0xe92d4df0, 0xe28db018], strong_guard),
];

unsafe fn read<T: Copy>(ptr: u32, off: u32) -> T {
    unsafe { ((ptr + off) as *const T).read_unaligned() }
}

unsafe fn write<T>(ptr: u32, off: u32, value: T) {
    unsafe { ((ptr + off) as *mut T).write_unaligned(value) }
}

// Packet state belongs to the sender. Only retain a reference to a known
// resident peer slot for the controller's own 240-frame timer countdown.
#[derive(Clone, Copy, Default)]
struct Peer {
    equipment: u32,
    day: bool,
    sigils: bool,
    family: u8,
    level: u8,
    timer: u32,
    melee: bool,
    rounds: u8,
}
static PEERS: PeerStates<Peer> = PeerStates::new();

unsafe fn peer(actor: u32, change: impl FnOnce(&mut Peer)) -> Peer {
    let mut state = Peer::default();
    if let Some(i) = unsafe { Roster::current() }.and_then(|r| r.peer_index(actor)) {
        let equipment = unsafe { read::<u32>(actor, 5060) };
        PEERS.update(i, actor, |saved, _| {
            let p = saved.get_or_insert_with(Peer::default);
            if p.equipment != equipment {
                *p = Peer {
                    equipment,
                    ..Peer::default()
                };
            }
            change(p);
            state = *p;
        });
    }
    state
}

unsafe fn reset_peers(_: &mut Frame) {
    for i in 0..remote::PLAYER_COUNT {
        PEERS.update(i, 0, |_, _| {});
    }
}

unsafe fn retire_peers(_: &mut Frame) {
    unsafe { PEERS.visit_live(9, |_, _, _| {}) };
}

fn choice(first: u32) -> u8 {
    (0..3)
        .find(|&n| enabled(first + n))
        .map_or(0, |n| n as u8 + 1)
}

unsafe fn overrides(actor: u32) -> (u8, u8) {
    unsafe {
        if hunter::local() == Some(actor) {
            return (choice(flavor::GL_FAMILY), choice(flavor::GL_LEVEL));
        }
        let p = peer(actor, |_| {});
        if p.sigils
            && p.timer != 0
            && read::<u32>(p.timer, 0x150) == actor
            && read::<u32>(p.timer, 0) != 2
            && read::<f32>(p.timer, 0xfc) > 0.
        {
            return (p.family, p.level);
        }
    }
    (0, 0)
}

// At DD9C the caller saved the actor at SP+7C. Profile's frame is 50h
// bytes. R0:R2 is the full physical numerator immediately before division.
// Apply Vita 81E48838 here, before truncation and the separate chamber scale.
unsafe fn day(f: &mut Frame) {
    let actor = unsafe { read::<u32>(f.sp(), 0xcc) };
    let active = if unsafe { hunter::local() } == Some(actor) {
        enabled(flavor::GL_DAY)
    } else {
        unsafe { peer(actor, |_| {}) }.day
    };
    if active {
        let value = (u64::from(f.r[0]) << 32) | u64::from(f.r[2]);
        let scaled = value + value / 2;
        f.r[0] = (scaled >> 32) as u32;
        f.r[2] = scaled as u32;
    }
}

fn chamber_limit(family: u32) -> u8 {
    [8, 4, 5][(family % 3) as usize]
}

// After firing, the stock controller rereads slot 27 and the original
// chamber count for a separate cooldown lookup. The zero case bypasses
// this site. Keep the same family and valid rows as the damage lookup.
unsafe fn chamber_cooldown(f: &mut Frame) {
    let effective = unsafe { family(f.r[5], f.r[0]) };
    f.r[0] = effective;
    f.r[1] = f.r[1].min(u32::from(chamber_limit(effective)));
}

// The shot and both element fractions here are call-local copies. Keep
// artillery out of the edge/ignition clocks and do not double-apply Fire Up.
unsafe fn profile(f: &mut Frame) {
    unsafe {
        let sp = f.sp();
        let actor = read::<u32>(sp, 0x7c);
        let cap = chamber_limit(f.r[3]);
        let count = read::<u8>(f.r[1], 4);
        // The three FZ tables end at 8/4/5 rounds even without sigils.
        // A remote chamber snapshot can exceed the receiver's family limit.
        if count > cap {
            write(f.r[1], 4, cap);
        }
        let flame = gunlance::flame(actor);
        if flame == 0 {
            return;
        }
        write(sp, 8, read::<u32>(sp, 8).max(flame + 1));
        if f.r[2] as u8 == 3 && read::<u8>(sp, 16) != 1 {
            return;
        }
        let fire = if flame == 2 || hunter::has_skill(actor, 61) {
            12u64
        } else {
            11
        };
        let global = if hunter::has_skill(actor, 76) || hunter::has_skill(actor, 319) {
            11
        } else if hunter::has_skill(actor, 77) {
            9
        } else {
            10
        };
        write(sp, 0x18, fire * global);
        write(sp, 0x20, 100u64);
    }
}

unsafe fn family(actor: u32, raw: u32) -> u32 {
    let (group, slot) = unsafe { action::current(actor) };
    match action::custom_id(group, slot) {
        Some(30 | 31) => 0,
        Some(42 | 44) => 1,
        Some(43 | 45) => 2,
        _ => unsafe { overrides(actor) }
            .0
            .checked_sub(1)
            .map_or(raw, u32::from),
    }
}

unsafe fn shell_family(f: &mut Frame) {
    f.r[0] = unsafe { family(f.r[5], f.r[0]) };
}

unsafe fn muzzle_family(f: &mut Frame) {
    f.r[0] = unsafe { family(f.r[8], f.r[0]) };
}

unsafe fn level(actor: u32, raw: u32) -> u32 {
    // GU 27C708 slot 28 is zero-based. Both FZ lookups are one-based
    // even when no sigil provider is installed. Leave GU's cache untouched.
    let bonus = unsafe { overrides(actor) }.1;
    (raw.min(8) + 1 + u32::from(bonus)).min(9)
}

unsafe fn shell_level(f: &mut Frame) {
    f.r[0] = unsafe { level(f.r[5], f.r[0]) };
}

unsafe fn ignition_level(f: &mut Frame) {
    f.r[0] = unsafe { level(f.r[10], f.r[0]) };
}

// Keep the upstream windup result. Only the 0..7 action range permits
// simultaneous weapon bits. 0xFF denotes an absent action.
unsafe fn send_position(f: &mut Frame) {
    let present = f.r[2] & 0xfd != 0;
    if present && f.r[1] as u8 > 7 {
        return;
    }
    let value = u32::from(enabled(flavor::GL_DAY))
        | (u32::from(choice(flavor::GL_LEVEL) != 0 || choice(flavor::GL_FAMILY) != 0) << 1);
    f.r[0] = if present { value } else { (value << 8) | 255 };
}

unsafe fn receive_position(f: &mut Frame) {
    let flags = (f.r[1] >> 8) as u8;
    if flags <= 3 {
        unsafe {
            peer(f.r[0], |p| {
                p.day = flags & 1 != 0;
                p.sigils = flags & 2 != 0;
            });
        }
    }
}

unsafe fn timer_flags(f: &mut Frame) {
    f.r[0] |=
        (u32::from(choice(flavor::GL_LEVEL)) << 2) | (u32::from(choice(flavor::GL_FAMILY)) << 4);
}

unsafe fn send_timers(f: &mut Frame) {
    // 11 heat bits, 2 family bits, 8 steam bits and 6 sequence bits.
    let flags = unsafe { read::<u8>(f.r[4], 0x143) };
    f.r[6] = ((f.r[6] + 3) & 60) | u32::from((flags >> 2) & 3);
    f.r[7] = (f.r[7].div_ceil(4).min(255) << 2) | u32::from((flags >> 4) & 3);
}

unsafe fn receive_timers(f: &mut Frame) {
    // Only reached after the controller accepted the peer's sequence.
    let slot = f.r[4];
    let off = slot.wrapping_sub(f.base + 0x351e4);
    if off % 0x158 != 0 || off / 0x158 >= remote::PLAYER_COUNT as u32 {
        return;
    }
    let payload = f.r[1];
    unsafe {
        peer(read(slot, 0xc8), |p| {
            p.timer = slot;
            p.family = (payload >> 11) as u8 & 3;
            p.level = (payload >> 21) as u8 & 3;
        });
    }
    f.r[0] &= !12; // Exclude family from the stock four-frame steam count.
}

fn boosted(state: u8) -> bool {
    match state {
        6 | 52 => enabled(flavor::GL_RISE),
        20 => enabled(flavor::GL_RISE) || enabled(flavor::GL_DRAW),
        46 | 76 => enabled(flavor::GL_SWEEP),
        29 => enabled(flavor::GL_SWEEP) || enabled(flavor::GL_DRAW),
        _ => false,
    }
}

unsafe fn send_ammo(f: &mut Frame) {
    let state = f.r[5] as u8;
    let ammo = unsafe { read::<u8>(f.r[4], 11138) };
    // The three-bit value 7 is a skill marker on melee actions. Empty
    // bursts have their own state, freeing value zero to encode eight.
    f.r[6] = u32::from(if boosted(state) {
        7
    } else if matches!(state, 30 | 31) {
        ammo & 7
    } else {
        ammo.min(6)
    });
    f.pc = f.base + 0x6920;
}

unsafe fn begin_action(f: &mut Frame) {
    if unsafe { read::<u8>(f.r[4], 0x133) } != 0 {
        return;
    }
    let state = f.r[10] as u8;
    let received = f.r[9] != 0;
    let marked = received && f.r[5] == 7 && matches!(state, 6 | 20 | 29 | 46 | 52 | 76);
    if marked {
        f.r[9] = 0; // The skill marker is not an ammo snapshot.
    }
    if received && matches!(state, 30 | 31) && f.r[5] == 0 {
        f.r[5] = 8;
    }
    unsafe {
        peer(read(f.r[4], 0xc8), |p| {
            p.melee = marked;
            p.rounds = if received { f.r[5] as u8 } else { 0 };
        });
    }
}

unsafe fn burst_count(f: &mut Frame) {
    if unsafe { read::<u8>(f.r[4], 0x133) } == 0 {
        f.r[0] = u32::from(unsafe { peer(f.r[10], |_| {}) }.rounds);
    }
}

unsafe fn burst_debit(f: &mut Frame) {
    unsafe {
        if read::<u8>(f.r[8], 0x133) == 0 && f.r[7] != 0 {
            let actor = f.r[5];
            let left = read::<u8>(f.r[8], 0x148).saturating_sub(f.r[7] as u8);
            write(actor, 11138, left.min(read::<u8>(actor, 11140)));
            f.pc = f.base + 0x55bc;
        }
    }
}

unsafe fn blade(f: &Frame) -> bool {
    let actor = f.r[10];
    if !matches!(f.r[7], 70 | 150) {
        return false;
    }
    if unsafe { hunter::local() } == Some(actor) {
        let (group, slot) = unsafe { action::current(actor) };
        action::custom_id(group, slot).is_some_and(boosted)
    } else {
        unsafe { peer(actor, |_| {}) }.melee
    }
}

unsafe fn melee(f: &mut Frame) {
    unsafe {
        if blade(f) {
            let power = read::<u16>(f.sp(), 0x4a);
            write(f.sp(), 0x4a, power * 3 / 2);
        }
    }
}

unsafe fn melee_flash(f: &mut Frame) {
    if f.r[0] != 0 && unsafe { blade(f) } {
        flavor::sigil_flash(f.r[10]);
    }
}

// Restrict the extra positive answers to the five private ignition /
// cooldown queries, never the identically numbered shell attack checks.
unsafe fn artillery(f: &mut Frame) {
    let actor = f.r[0];
    let active = match (f.r[1], f.lr.wrapping_sub(f.base)) {
        (175, 0x12a4 | 0x1888 | 0x2f50 | 0x67e8 | 0xd578) => {
            (unsafe { hunter::local() }) == Some(actor) && flavor::hiden::active(9)
        }
        (176, 0x1304 | 0xd5a8) => flavor::guard_boost(actor),
        _ => false,
    };
    if active {
        f.r[0] = 1;
        f.pc = f.lr;
    }
}

static BASE: AtomicU32 = AtomicU32::new(0);

unsafe extern "C" fn locked(actor: u32) -> bool {
    let base = BASE.load(Ordering::Acquire);
    if base == 0 || actor == 0 {
        return false;
    }
    let check: unsafe extern "C" fn(u32) -> bool = unsafe { core::mem::transmute(base + 0xc414) };
    unsafe { check(actor) }
}

pub(super) unsafe fn ready(base: u32) {
    static LOCK: gunlance::Ignition = gunlance::Ignition(locked);
    unsafe {
        if read::<[u32; 2]>(base, 0xc414) == [0xe92d4800, 0xe1a0b00d]
            && read::<[u32; 2]>(base, 0x6960) == [0xe92d4830, 0xe28db008]
            && read::<[u32; 2]>(base, 0x704c) == [0xe92d4c70, 0xe28db010]
        {
            BASE.store(base, Ordering::Release);
            gunlance::publish_ignition(&LOCK);
        }
    }
}

unsafe fn guard_policy(actor: u32, out: *mut guard::GuardResult) -> guard::Decision {
    let base = BASE.load(Ordering::Acquire);
    if base == 0 {
        return guard::Decision::Native;
    }
    let policy: guard::Policy = unsafe { core::mem::transmute(base + 0x6960) };
    unsafe { policy(actor, out) }
}
mhfz_sdk::boosted_guard!(guard_policy, 21845, None);

unsafe fn windup(f: &mut Frame) {
    let actor = f.r[0];
    let (group, slot) = unsafe { action::current(actor) };
    if matches!(action::custom_id(group, slot), Some(3 | 37 | 38 | 47 | 49)) {
        f.r[0] = unsafe { boosted_guard(actor) } as u32;
        f.pc = f.lr;
    }
}

unsafe extern "C" fn settle(actor: u32, angle: u16, power: u32, damage: i32) -> i32 {
    let base = BASE.load(Ordering::Acquire);
    let apply: unsafe extern "C" fn(u32, u16, u32, i32) -> i32 =
        unsafe { core::mem::transmute(base + 0x704c) };
    unsafe { apply(actor, angle, power, damage) }
}

unsafe fn startup(f: &mut Frame) {
    static WIDE: guard::InPlaceGuard = guard::InPlaceGuard {
        half_angle: 21845,
        settle,
    };
    if BASE.load(Ordering::Acquire) == f.base && flavor::guard_boost(f.r[4]) {
        f.r[1] = &WIDE as *const _ as u32;
    }
}

unsafe fn strong_guard(f: &mut Frame) {
    if f.r[1] <= 21845 && flavor::guard_boost(f.r[0]) {
        f.r[1] = f.r[1].min(0x4000);
    }
}
