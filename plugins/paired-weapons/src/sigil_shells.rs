//! 84/1 (233) and 84/2 (244). Replace only local primary family-42 shots.
//! Keep GU's setup and ammo id for inventory, rapid-fire and network ownership.
use super::{
    combat::{get, put},
    enabled, flavor, sigils,
};
use core::sync::atomic::{AtomicBool, Ordering::Relaxed};
use mhgu_sdk::{
    combat::collision::{Contact, ContactPool},
    sync::Shared,
    weapon::style::{
        hunter, movement,
        particle::{self, Anchor, Bank},
        sound,
    },
};

static READY: AtomicBool = AtomicBool::new(false);
static FX: Bank = Bank::new(
    cr"effect\frontier_scatter\particles",
    include_bytes!("../target/scatter/routes.bin"),
);

pub(super) fn ready() {
    READY.store(true, Relaxed);
}

// GU 4A3164 returns the parameter in s0. This crate targets the soft-float
// ABI, so pass its bits explicitly and tail-call GU for all unhandled queries.
core::arch::global_asm!(
    r#"
.syntax unified
.arm
.fpu vfpv3
.text
.macro scatter_jump name
    ldr ip, 2f
1:  ldr pc, [pc, ip]
2:  .word saved_\name - (1b + 8)
    .pushsection .data
    .align 2
    .global saved_\name
    .hidden saved_\name
saved_\name: .word 0
    .popsection
.endm
.align 2
.global enter_scatter
.hidden enter_scatter
.global next_scatter
.hidden next_scatter
.hidden pair_scatter
enter_scatter:
    b pair_scatter
next_scatter:
    scatter_jump scatter

.macro scatter_param name
    .global enter_\name
    .hidden enter_\name
    .hidden pair_\name
enter_\name:
    push {r0-r3,ip,lr}
    mov r3,lr
    bl pair_\name
    cmp r0, #0x80000000
    beq 1f
    .ifc \name,scatter_float
        vmov s0, r0
    .endif
    add sp, sp, #4
    pop {r1-r3,ip,pc}
1:
    pop {r0-r3,ip,lr}
    scatter_jump \name
.endm
scatter_param scatter_int
scatter_param scatter_float

.global enter_scatter_zone
.hidden enter_scatter_zone
.hidden pair_scatter_zone
enter_scatter_zone:
    @ BAB60 returned a shared row. 1786A0 reads [r0,+2] only. Select
    @ [row,+1] for this one hit without writing the row or touching 05's
    @ following ShotRow hook. The trampoline reloads r1/r7 and tests bit 0.
    push {r0-r3,ip,lr}
    mov r0,r4
    bl pair_scatter_zone
    cmp r0,#0
    pop {r0-r3,ip,lr}
    subne r0,r0,#1
    scatter_jump scatter_zone
"#,
    options(raw)
);

unsafe extern "C" {
    fn next_scatter(shell: u32) -> u32;
}

unsafe fn primary(shell: u32) -> Option<u32> {
    unsafe {
        if !READY.load(Relaxed)
            || shell == 0
            || get::<u32>(shell, 0) != forge::mem::text_addr() + 0x1760820
        {
            return None;
        }
        let setup = get::<u32>(shell, 4972);
        if setup == 0 || get::<u32>(setup, 4) != 42 || get::<u32>(setup, 16) != 0 {
            return None;
        }
        Some(setup)
    }
}

pub(super) unsafe fn scatter(shell: u32) -> Option<usize> {
    unsafe {
        let setup = primary(shell)?;
        let id = get::<u8>(setup, 8);
        if !(6..=8).contains(&id) {
            return None;
        }
        let bit = match sigils::kind(get(setup, 12))? {
            4 => flavor::HBG_SCATTER,
            6 => flavor::LBG_SCATTER,
            _ => return None,
        };
        enabled(bit).then_some(usize::from(id - 6))
    }
}

const STOCK: u32 = 0x8000_0000;

#[unsafe(no_mangle)]
unsafe extern "C" fn pair_scatter_int(shell: u32, key: u32, row: i32, caller: u32) -> u32 {
    if row != -1 {
        return STOCK;
    }
    let Some(i) = (unsafe { scatter(shell) }) else {
        let site = caller.wrapping_sub(forge::mem::text_addr());
        if matches!((key, site), (4, 0x46d028 | 0x46d844) | (5, 0x46d858)) {
            return unsafe { cluster_key(shell, site) }.unwrap_or(STOCK);
        }
        return STOCK;
    };
    // PC A70 rows 49..51. 46CFFC uses type 8 and +5592 to stop
    // after 2/3/5 contacts, rearming via 46F810 after four GU frames.
    // FZ critical through tick 7, then normal through tick 15/17/19.
    // GU 4706B8 accumulates durations rather than absolute boundaries.
    match key {
        0 => 0,
        4 => 8,
        5 => [2, 3, 5][i],
        6 => 0,
        7 => 14,
        8 => [16, 20, 24][i],
        9..=11 => u32::MAX,
        _ => STOCK,
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn pair_scatter_float(shell: u32, key: u32, row: i32) -> u32 {
    if row != -1 || key > 5 || unsafe { scatter(shell) }.is_none() {
        return STOCK;
    }
    // GU wbc.arc sh000..008 converts velocity and drag at 1/2, gravity
    // at 1/4. FZ 115,-10,0.8,0.25,0.0035,5 are common to all levels.
    [57.5f32, -5., 0.2, 0.0625, 0.00175, 2.5][key as usize].to_bits()
}

#[unsafe(no_mangle)]
unsafe extern "C" fn pair_scatter(shell: u32) -> u32 {
    unsafe {
        let Some(i) = scatter(shell) else {
            return next_scatter(shell);
        };
        // 8270E96C[50..52] +4, +33. 81DC6DE8 scales KO by the
        // projectile multiplier, independently of the attack snapshot.
        let multiplier = get::<f32>(shell, 5544);
        let skills = get::<u32>(shell, 5608);
        put(shell, 5088, [10i16, 9, 7][i]);
        put(shell, 5118, (8. * multiplier) as u8);
        // 81DC5FAE excludes these rows from the normal spread boost.
        put(shell, 5608, skills & !4);
        let result = next_scatter(shell);
        put(shell, 5608, skills);
        if get::<u8>(shell, 5592) == 0 {
            // 46BE08 supplies the same projectile parent to GU's PEL.
            // Use the shell root, never a player joint. No extra burst on
            // a rearmed contact after 46CFFC increments +5592.
            let parent: unsafe extern "C" fn(u32) -> u32 =
                core::mem::transmute(get::<u32>(get(shell, 0), 304));
            let parent = parent(shell);
            if parent != 0 {
                FX.emit(
                    0,
                    Anchor::JointPose {
                        parent,
                        joint: -1,
                        offset: None,
                    },
                );
            }
        }
        result
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn pair_scatter_zone(hit: u32) -> u32 {
    unsafe {
        if get::<u8>(hit, 16) != 2 || get::<u32>(hit, 48) & 1 == 0 {
            return 0;
        }
        let shell = get::<u32>(hit, 12);
        u32::from(hit.wrapping_sub(shell) == 5032 && scatter(shell).is_some())
    }
}

// 81DC9D06 sets owner flag 0x10 on attachment. 81DCACBC clears
// 0x08 only for a miss. A successful attachment consumes the opportunity
// until the hunter reset at 818190C6/CE, including a lost target.
#[derive(Clone, Copy)]
struct Cluster {
    actor: u32,
    shell: u32,
    setup: u32,
    cancelled: bool,
    target: u32,
    status: u32,
    weapon: u8,
    area: u8,
    hit: u32,
    center: [f32; 3],
    age: f32,
    air: bool,
    batch: usize,
}

static CLUSTER: Shared<Option<Cluster>> = Shared::new(None);
static POOL: Shared<Option<ContactPool>> = Shared::new(None);

fn cluster_enabled(weapon: u8) -> bool {
    if !super::azure::available() {
        return false;
    }
    match weapon {
        4 => enabled(flavor::HBG_CLUSTER),
        6 => enabled(flavor::LBG_CLUSTER),
        _ => false,
    }
}

// Keep the contact allocation stable. Only the retained HTS is released,
// since GU may still traverse the +44 intrusive links during this pass.
unsafe fn retire(hit: u32) {
    if hit != 0 {
        unsafe {
            put(hit, 5, 0u8);
            let shape = get::<u32>(hit, 132);
            if shape != 0 {
                put(hit, 132, 0u32);
                let release: unsafe extern "C" fn(u32) =
                    core::mem::transmute(forge::mem::text_addr() + 0x887660);
                release(shape);
            }
        }
    }
}

pub(super) fn leave(actor: u32) {
    if let Some(s) = CLUSTER.with(|state| state.take_if(|s| s.actor == actor)) {
        unsafe { retire(s.hit) };
    }
}

pub(super) unsafe fn update(actor: u32, weapon: Option<u8>) {
    unsafe {
        let Some(mut s) = CLUSTER.with(|state| *state) else {
            return;
        };
        if s.actor != actor || weapon != Some(s.weapon) {
            leave(s.actor);
            return;
        }
        let manager = get::<u32>(forge::mem::text_addr(), 0x1857830);
        if !cluster_enabled(s.weapon)
            || !hunter::is_alive(actor)
            || hunter::area(actor) != s.area
            || manager == 0
        {
            s.cancelled = true;
            retire(s.hit);
            s.hit = 0;
            CLUSTER.with(|state| *state = Some(s));
            return;
        }
        let Some(contact) = Contact::from_raw(s.hit) else {
            return;
        };
        let dt = movement::scene_frames(actor);
        if !dt.is_finite() || dt <= 0. {
            return;
        }
        s.age += dt;
        if s.age >= 80. || !contact.enabled() {
            retire(s.hit);
            s.hit = 0;
        } else {
            contact.set_window(0., 80. - s.age);
            contact.enqueue(manager);
            burst(&mut s);
        }
        CLUSTER.with(|state| *state = Some(s));
    }
}

pub(super) unsafe fn expand(hit: u32) -> Option<u32> {
    let s = CLUSTER.with(|state| state.filter(|s| hit != 0 && s.hit == hit))?;
    unsafe {
        let manager = get::<u32>(forge::mem::text_addr(), 0x1857830);
        let contact = Contact::from_raw(hit)?;
        if manager == 0
            || get::<u32>(manager, 10288) >= 64
            || !contact.enabled()
            || !cluster_enabled(s.weapon)
            || sigils::kind(s.actor) != Some(s.weapon)
            || hunter::area(s.actor) != s.area
        {
            return Some(0);
        }
        Some(u32::from(contact.submit_world_sphere(s.center, 2300.)))
    }
}

// Preserve route order, spreading the 141/162-layer routes across updates.
// A Bank owns one cached PEL, even when multiple subranges are emitted.
const fn batches() -> [u8; 64] {
    let src = include_bytes!("../target/cluster/routes.bin");
    let mut result = [0; 64];
    let mut r = 0;
    let mut row = 0;
    while r < 4 {
        let mut start = u16::from_le_bytes([src[r * 4], src[r * 4 + 1]]);
        let mut remain = u16::from_le_bytes([src[r * 4 + 2], src[r * 4 + 3]]);
        assert!(remain == [27, 141, 8, 162][r]);
        while remain > 0 {
            let n = if r == 0 || remain <= 24 { remain } else { 24 };
            let [lo, hi] = start.to_le_bytes();
            result[row] = lo;
            result[row + 1] = hi;
            result[row + 2] = n as u8;
            start += n;
            remain -= n;
            row += 4;
        }
        r += 1;
    }
    result
}
static BLAST: Bank = Bank::new(cr"effect\frontier_cluster\particles", &batches());
static HEAVY: sound::Bank = sound::Bank::new(cr"sound\se\pl\frontier_cluster\blast1");
static LIGHT: sound::Bank = sound::Bank::new(cr"sound\se\pl\frontier_cluster\blast5");

fn cue(weapon: u8) -> &'static sound::Bank {
    if weapon == 4 { &HEAVY } else { &LIGHT }
}

unsafe fn burst(s: &mut Cluster) {
    if s.batch < if s.air { 15 } else { 7 } {
        unsafe { BLAST.emit(s.batch, Anchor::World(s.center, 0)) };
        s.batch += 1;
    }
}

unsafe fn detonate(s: &mut Cluster) {
    unsafe {
        let manager = get::<u32>(forge::mem::text_addr(), 0x1857830);
        let shape = get::<u32>(s.shell, 5032 + 132);
        s.center = get(s.shell, 64);
        s.shell = 0;
        if manager == 0 || shape == 0 || !s.center.iter().all(|v| v.is_finite()) {
            return;
        }
        let Some(hit) = POOL.with(|pool| {
            pool.get_or_insert_with(|| ContactPool::new(1))
                .iter()
                .next()
                .map(|c| c.as_raw())
        }) else {
            return;
        };
        // Vita 82713EB8[121..123], replaced by 817C440C, is a fixed
        // explosion, no element. Shape 63 is a unit sphere (82713D78).
        // Use the same hunter-owned fixed damage flags as SDK contacts,
        // with GU sh039 hit[1] (HDS 45)'s launch reaction. Match the
        // 46F42C victim mask and 0x440 blast flags. As on 81DDC12E
        // (8182D3CC bit 4), the owner is in range too. GU 175FF4 skips
        // player HP for hunter source 1, bit 0x80 clear, reaction != 29.
        let mut row = [0u32; 14];
        row[1] = 1600 | (16 << 16);
        row[2] = 2 | (30 << 16);
        row[3] = 0x01000009;
        row[4] = 4;
        row[8] = 255 << 24;
        row[9] = 255;
        row[10] = 1f32.to_bits();
        row[11] = 1f32.to_bits();
        let init: unsafe extern "C" fn(u32, u32, u32, *const u32, u32, u32, u32, u32) =
            core::mem::transmute(forge::mem::text_addr() + 0x168960);
        init(hit, 0, s.actor, row.as_ptr(), shape, 0, 31, 1);
        put(hit, 48, 0x02000440u32);
        let Some(contact) = Contact::from_raw(hit) else {
            return;
        };
        s.hit = hit;
        contact.set_window(0., 80.);
        contact.enqueue(manager);
        cue(s.weapon).play_at(s.actor, 44, s.center);
        let [x, y, z] = s.center;
        let floor = particle::ground_heights(s.actor, s.center)
            .map(|h| h.0)
            .filter(|h| h.is_finite() && y - h <= 1000.);
        s.air = floor.is_none();
        if let Some(h) = floor {
            BLAST.emit(7, Anchor::World([x, h, z], 0));
        }
        s.batch = if s.air { 8 } else { 1 };
        burst(s);
    }
}

unsafe fn cluster_key(shell: u32, site: u32) -> Option<u32> {
    unsafe {
        let setup = primary(shell)?;
        if !(12..=14).contains(&get::<u8>(setup, 8)) {
            return None;
        }
        let actor = get::<u32>(setup, 12);
        let base = forge::mem::text_addr();
        let invalid: unsafe extern "C" fn(u32) -> u32 = core::mem::transmute(base + 0x7ff44);
        if site == 0x46d028 {
            // GU's own shot RNG snapshot (setup+28 copied from actor+9506).
            // Never consume the draw on ground, hunters, or a missing part.
            let weapon = sigils::kind(actor)?;
            if !cluster_enabled(weapon)
                || !hunter::is_alive(actor)
                || CLUSTER.with(|state| state.is_some())
                || get::<u16>(setup, 28) % 100 != 0
                || get::<u8>(shell, 5212) != 1
                || get::<u32>(shell, 5204) == 0
                || get::<u32>(shell, 5164) == 0
            {
                return None;
            }
            let target = get::<u32>(shell, 5208);
            if target == 0 || get::<u32>(target, 5160) == 0 || invalid(target) != 0 {
                return None;
            }
            let area = hunter::area(actor);
            if get::<u8>(target, 4180) != area || get::<u8>(shell, 4180) != area {
                return None;
            }
            let center = get::<[f32; 3]>(shell, 5064);
            if !center.iter().all(|v| v.is_finite()) {
                return None;
            }
            CLUSTER.with(|state| {
                *state = Some(Cluster {
                    actor,
                    weapon,
                    area,
                    shell,
                    setup,
                    target,
                    status: get(target, 5160),
                    cancelled: false,
                    center,
                    hit: 0,
                    age: 0.,
                    batch: 0,
                    air: false,
                })
            });
            let parent: unsafe extern "C" fn(u32) -> u32 =
                core::mem::transmute(get::<u32>(get(shell, 0), 304));
            let parent = parent(shell);
            if parent != 0 {
                BLAST.emit(
                    0,
                    Anchor::JointPose {
                        parent,
                        joint: -1,
                        offset: None,
                    },
                );
            }
            cue(weapon).play_at(actor, 43, center);
            // 46CFFC -> 471BD0 stores the impacted joint, local position
            // and monster slot. Unlike case 7, no sh039 children are created.
            return Some(1);
        }
        let mut s = CLUSTER.with(|state| *state)?;
        if (s.shell, s.setup, s.actor) != (shell, setup, actor) || get::<u8>(shell, 6) == 0 {
            return None;
        }
        if site == 0x46d844 {
            return Some(1);
        }
        // 46D810 case 1 invokes 4705A0 until expiry. Resolve the live
        // monster before accessing it. An old address is for identity only.
        let monsters = get::<u32>(base, 0x1851fe0);
        let lookup: unsafe extern "C" fn(u32, u32) -> u32 = core::mem::transmute(base + 0x5ceb4);
        let target = if monsters == 0 {
            0
        } else {
            lookup(monsters, u32::from(get::<u16>(shell, 5552)))
        };
        if s.cancelled
            || !cluster_enabled(s.weapon)
            || sigils::kind(actor) != Some(s.weapon)
            || !hunter::is_alive(actor)
            || hunter::area(actor) != s.area
            || target != s.target
            || get::<u32>(target, 5160) != s.status
            || get::<u8>(target, 4180) != s.area
            || invalid(target) != 0
        {
            CLUSTER.with(|state| state.as_mut().unwrap().shell = 0);
            return Some(0);
        }
        if get::<f32>(shell, 4984) >= 110. {
            detonate(&mut s);
            CLUSTER.with(|state| *state = Some(s));
        }
        Some(110)
    }
}
