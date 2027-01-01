//! W07, style 12, stock long_sword_extreme build 1d9280d9.
//! All instruction sites are in the NRO. GU owns input, damage and packets.
use super::{Frame, Site, read, write};
use core::sync::atomic::{
    AtomicBool, AtomicU32,
    Ordering::{Acquire, Relaxed, Release},
};
use mhfz_sdk::flavor::{self, enabled};
use mhgu_sdk::weapon::style::{
    action, guard, input, movement,
    remote::{self, PeerStates, Roster},
};

pub(super) static SITES: &[Site] = &[
    Site::new(0x5a8c, [0xe92d4800, 0xe1a0b00d], physical),
    Site::new(0x1e34, [0xe92d4ff0, 0xe28db01c], tick),
    Site::new(0x5424, [0xe92d4c70, 0xe28db010], exit),
    Site::new(0x073c, [0xe1a00005, 0xe1a0100a], begin),
    Site::new(0x0f88, [0xe3a02000, 0xe303032c], begin_peer),
    Site::new(0x5188, [0xe28d0008, 0xe1a01006], blade),
    Site::new(0x519c, [0xe3030077, 0xe3a01000], blade_flash),
    Site::new(0x6c48, [0xe1a0a300, 0xe1dd02dd], wave),
    Site::new(0x452c, [0xe1a00004, 0xe3a01001], fade),
    Site::new(0x300c, [0xed8a9aad, 0xed8a0aae], instant),
    Site::new(0x2d6c, [0xe59d0044, 0xe3500000], draw_idle),
    Site::new(0x2c98, [0xe2100602, 0xe59d103c], draw_run),
    Site::new(0x42d8, [0x03e0100e, 0xe3a02000], spirit_debit),
    Site::new(0x0560, [0xe1a0000a, 0xe3e01013], dash_debit),
    Site::new(0x58e0, [0xe3a0001f, 0xe351000e], request),
    Site::new(0x262c, [0xe3a0400e, 0xe7962002], hold),
    Site::new(0x31b8, [0xe1a0a005, 0xe59d8030], branch),
    Site::new(0x3378, [0xe3a02055, 0xe3180004], idle),
    Site::new(0x3798, [0xe59d0054, 0xe3500030], combo),
];

const OWNER: u32 = 0x35018;
const FULL_TIME: u32 = 0x3501c;
static BASE: AtomicU32 = AtomicU32::new(0);
static LOCAL: AtomicU32 = AtomicU32::new(u32::MAX);
static WATCH: AtomicBool = AtomicBool::new(false);

#[derive(Default, Copy, Clone)]
struct Peer {
    full: f32,
    next: Option<(u8, bool)>,
    current: Option<(u8, bool)>,
}
static PEERS: PeerStates<Peer> = PeerStates::new();

unsafe fn peer(actor: u32, change: impl FnOnce(&mut Peer)) -> Peer {
    let mut out = Peer::default();
    if let Some(i) = unsafe { Roster::current() }.and_then(|r| r.peer_index(actor)) {
        PEERS.update(i, actor, |saved, _| {
            let p = saved.get_or_insert_default();
            change(p);
            out = *p;
        });
    }
    out
}

// This version of the controller owns Playback without an observe callback.
// Use the companion's per-frame callback, even when the receiver uses another weapon.
pub(super) unsafe fn observe() {
    if WATCH.swap(false, Relaxed) {
        unsafe {
            PEERS.visit_live(7, |_, actor, p| {
                p.full = (p.full - read::<f32>(actor, 28).max(0.)).max(0.);
                if read::<i16>(actor, 5078) <= 0 {
                    p.full = 0.;
                }
                WATCH.store(true, Relaxed);
            });
        }
    }
}

unsafe fn state(actor: u32) -> Option<u8> {
    let (g, s) = unsafe { action::current(actor) };
    action::custom_id(g, s)
}

unsafe fn full(base: u32, actor: u32) -> f32 {
    if base != 0
        && actor != 0
        && unsafe { read::<u32>(base, OWNER) } == actor
        && enabled(flavor::LS_DAY)
    {
        unsafe { read(base, FULL_TIME) }
    } else {
        0.
    }
}

unsafe fn physical(f: &mut Frame) {
    let actor = f.r[0];
    if actor == unsafe { read::<u32>(f.base, OWNER) } {
        // The original owner path still checks the flash and adds 10 before 99/80.
        if unsafe { full(f.base, actor) } > 0. {
            f.r[1] = f.r[1].wrapping_add(30);
        }
    } else if unsafe { peer(actor, |_| {}) }.full > 0. {
        f.r[0] = ((f.r[1] as i32 + 40) * 99 / 80) as u32;
        f.pc = f.lr;
    }
}

unsafe extern "C" fn encode(actor: u32) -> remote::PositionSample {
    let base = BASE.load(Acquire);
    let saved = LOCAL.load(Relaxed);
    let action = if actor == unsafe { read::<u32>(base, OWNER) }
        && unsafe { state(actor) } == Some(saved as u8)
        && saved != u32::MAX
    {
        (saved >> 8) as u8
    } else {
        u8::MAX
    };
    let remaining = unsafe { full(base, actor) };
    let weapon =
        u8::from(remaining > 0.) + u8::from(remaining > 600.) + u8::from(remaining > 1200.);
    remote::PositionSample { action, weapon }
}

unsafe extern "C" fn decode(actor: u32, sample: remote::PositionSample) {
    unsafe {
        peer(actor, |p| {
            WATCH.store(true, Relaxed);
            if sample.weapon <= 3 {
                p.full = 600. * f32::from(sample.weapon);
            }
            // Bits 25 and 26 can belong to Azure. Only consume bit 24.
            if sample.action <= 7
                && let Some(s) = state(actor)
            {
                let value = Some((s, sample.action & 1 != 0));
                if action::waiting_to_start(actor) {
                    p.next = value;
                } else if p.current.is_some_and(|(prev, _)| prev == s) {
                    p.current = value;
                }
            }
        });
    }
}

unsafe fn begin_peer(f: &mut Frame) {
    let s = f.r[10] as u8;
    unsafe {
        peer(f.r[8], |p| {
            p.current = Some((s, p.next.take() == Some((s, true))));
            WATCH.store(true, Relaxed);
        })
    };
}

unsafe fn begin(f: &mut Frame) {
    // Cursor installed, lead already selected, before step 0 can submit a blade.
    let s = unsafe { read::<u8>(f.r[5], 0x2c4) };
    let active = match s {
        48..=53 => enabled(flavor::LS_THRUST),
        10 | 20 => enabled(flavor::LS_RISE),
        19 | 30 | 31 => enabled(flavor::LS_DRAW),
        54..=56 if unsafe { read::<u16>(f.r[5], 0x354) } == 1447 => enabled(flavor::LS_DRAW),
        77 => enabled(flavor::LS_FLASH),
        _ => false,
    };
    LOCAL.store(u32::from(s) | ((active as u32) << 8), Relaxed);
}

unsafe fn boosted(f: &Frame, actor: u32) -> bool {
    let Some(s) = (unsafe { state(actor) }) else {
        return false;
    };
    if actor == unsafe { read::<u32>(f.base, OWNER) } {
        LOCAL.load(Relaxed) == u32::from(s) | 0x100
    } else {
        unsafe { peer(actor, |_| {}) }.current == Some((s, true))
    }
}

unsafe fn blade(f: &mut Frame) {
    let scale = match f.r[4] as u16 {
        158..=162 => 1.35,
        74 | 75 | 57 | 69 | 79 | 203 => 1.5,
        59 | 208 => 1.2,
        _ => return,
    };
    unsafe {
        if boosted(f, f.r[6]) {
            let raw = read::<u16>(f.sp(), 10);
            write(f.sp(), 10, (f32::from(raw) * scale + 0.1) as u16);
        }
    }
}

unsafe fn blade_flash(f: &mut Frame) {
    // The post-submit path is reached only on success. The original row is intact.
    if unsafe { read::<u16>(f.sp(), 10) != read::<u16>(f.r[7], 4) } {
        flavor::sigil_flash(f.r[6]);
    }
}

unsafe fn wave(f: &mut Frame) {
    // Both wave contacts share this power. Only the initial three draw tiers qualify.
    let actor = f.r[4];
    if matches!(unsafe { state(actor) }, Some(54..=56)) && unsafe { boosted(f, actor) } {
        f.r[7] = f.r[7] * 3 / 2;
        flavor::sigil_flash(actor);
    }
}

unsafe fn fade(f: &mut Frame) {
    let actor = f.r[4];
    unsafe {
        if enabled(flavor::LS_FADE) && movement::has_evade_stamina(actor, 150f32.next_up()) {
            let late = f32::from_bits(f.s[20]);
            let frames = (14. + mhfz_sdk::combat::evade_bonus_frames(actor) - late).max(0.);
            movement::grant_evade_invulnerability(actor, frames);
            movement::spend_stamina(actor, 150., 300.);
            LOCAL.fetch_or(0x100, Relaxed);
        }
    }
}

// 1451, horizontal displacement already baked into the common male/female
// root by hunter.rs. The replay compares these samples to the shipped LMT.
const PATH: [[f32; 2]; 19] = [
    [0., 0.],
    [-0.194, 0.],
    [-0.7571, 80.1837],
    [-1.6615, 159.4118],
    [-2.8793, 237.8843],
    [-4.3812, 315.8012],
    [-6.1401, 393.4069],
    [-8.128, 470.8793],
    [-10.3157, 548.4406],
    [-12.6753, 626.313],
    [-15.1796, 704.7188],
    [-17.7994, 783.858],
    [-20.5068, 863.9529],
    [-23.2738, 945.2033],
    [-26.072, 1027.8094],
    [-28.8741, 1112.0157],
    [-31.6509, 1198.0443],
    [-34.3745, 1286.0508],
    [-37.017, 1376.3019],
];

fn at(frame: f32, axis: usize) -> f32 {
    let t = (frame - 26.).clamp(0., 18.);
    let i = (t as usize).min(17);
    PATH[i][axis] + (PATH[i + 1][axis] - PATH[i][axis]) * (t - i as f32)
}

unsafe fn instant(f: &mut Frame) {
    if LOCAL.load(Relaxed) != (0x100 | 77) {
        return;
    }
    let actor = unsafe { read::<u32>(f.sp(), 0x64) };
    let (last, frame) = (f32::from_bits(f.s[20]), f32::from_bits(f.s[18]));
    if frame <= last || last >= 44. || frame <= 26. || unsafe { read::<f32>(actor, 28) } <= 0. {
        return;
    }
    let delta = |axis| (at(frame, axis) - at(last, axis)) * ((4.2 - 2.8) / 3.8);
    unsafe { movement::displace_horizontal(actor, delta(0), delta(1)) };
}

// Consume the previous hold only once. Interruptions, disabled input and
// returning to the native dispatcher cannot renew a pending draw.
const CLEAR: u32 = u32::MAX;
static HELD: AtomicU32 = AtomicU32::new(CLEAR);
static PREVIOUS: AtomicU32 = AtomicU32::new(CLEAR);
static INPUT: AtomicU32 = AtomicU32::new(0);

unsafe fn tick(f: &mut Frame) {
    PREVIOUS.store(HELD.swap(CLEAR, Relaxed), Relaxed);
    INPUT.store(unsafe { read(f.r[2], 0) }, Relaxed);
}

unsafe fn exit(_: &mut Frame) {
    LOCAL.store(CLEAR, Relaxed);
    HELD.store(CLEAR, Relaxed);
}

unsafe fn draw_idle(f: &mut Frame) {
    if unsafe { read::<u32>(f.sp(), 0x44) } == 0 {
        unsafe { draw(f) };
    }
}

unsafe fn draw_run(f: &mut Frame) {
    if f.r[0] & 0x200000 == 0 && movement::sheathed_movement(unsafe { action::current(f.r[6]) }) {
        unsafe { draw(f) };
    }
}

unsafe fn draw(f: &mut Frame) {
    let actor = f.r[6];
    let last = PREVIOUS.load(Relaxed);
    let keys = INPUT.load(Relaxed);
    unsafe {
        if (last == CLEAR && keys & (1 << 18) == 0)
            || !input::commands_enabled(actor)
            || read::<i16>(actor, 5078) <= 0
            || !enabled(flavor::LS_DRAW)
        {
            return;
        }
        write(f.r[10], 0x26c, 0u32); // clear the ordinary R hold
        let held = keys & (1 << 27) != 0 && input::attack_chord_held(actor);
        let elapsed = f32::from_bits(last).max(0.) + read::<f32>(actor, 28).max(0.);
        if held && elapsed < 28. {
            HELD.store(elapsed.to_bits(), Relaxed);
            f.pc = f.base + 0x2d5c; // return true
            return;
        }
        let g = gate(read(actor, 10112));
        f.r[2] = if held && g >= 50 {
            54 + u32::from(g >= 75) + u32::from(g >= 100)
        } else if g >= 15 {
            30
        } else {
            31
        };
        f.pc = f.base + 0x2a78; // Battle::begin(actor, R2), no facing override
    }
}

// g >= floor(cost / 2) iff 2*g+1 >= cost. Feed only the individual
// eligibility comparisons. Never write to the real gauge or scale a gain.
fn gate(g: u32) -> u32 {
    if flavor::hiden::active(7) {
        g.saturating_mul(2).saturating_add(1)
    } else {
        g
    }
}
unsafe fn request(f: &mut Frame) {
    f.r[1] = gate(f.r[1]);
}
unsafe fn idle(f: &mut Frame) {
    f.r[3] = gate(f.r[3]);
}
unsafe fn combo(f: &mut Frame) {
    f.r[8] = gate(f.r[8]);
}
unsafe fn hold(f: &mut Frame) {
    f.r[4] = 14;
    f.r[2] = gate(unsafe { read(f.r[6], f.r[2]) });
    f.pc = f.base + 0x2634;
}
unsafe fn branch(f: &mut Frame) {
    // Cursor eligibility (20,25,50) shares a stack word with the 100-point
    // strong thrust check. Keep 100 exclusive to genuinely full spirit.
    if f.r[0] < 100 {
        f.r[0] = gate(f.r[0]).min(99);
    }
}
unsafe fn spirit_debit(f: &mut Frame) {
    if flavor::hiden::active(7) {
        let cost = match f.r[5] {
            13 => 7,
            14 => 10,
            _ => 12,
        };
        f.r[1] = (-cost) as u32;
        f.r[2] = 0;
        f.pc = f.base + 0x42e0;
    }
}
unsafe fn dash_debit(f: &mut Frame) {
    if flavor::hiden::active(7) {
        f.r[0] = f.r[10];
        f.r[1] = (-10i32) as u32;
        f.pc = f.base + 0x568;
    }
}

unsafe fn guard_policy(actor: u32, out: *mut guard::GuardResult) -> guard::Decision {
    let policy: guard::Policy = unsafe { core::mem::transmute(BASE.load(Acquire) + 0x4d64) };
    unsafe { policy(actor, out) }
}
unsafe extern "C" fn record_guard(actor: u32) {
    let record: unsafe extern "C" fn(u32) =
        unsafe { core::mem::transmute(BASE.load(Acquire) + 0x4e80) };
    unsafe { record(actor) }
}
mhfz_sdk::boosted_guard!(guard_policy, 18204, Some(record_guard));

pub(super) unsafe fn ready(base: u32) {
    static POSITION: remote::PositionState = remote::PositionState { encode, decode };
    BASE.store(base, Release);
    remote::bind_position_state(12, &POSITION);
    if unsafe {
        read::<[u32; 2]>(base, 0x4d64) == [0xe92d48f0, 0xe28db010]
            && read::<[u32; 2]>(base, 0x4e80) == [0xe92d4c10, 0xe28db008]
    } {
        guard::bind_in_place(12, boosted_guard);
    }
}
