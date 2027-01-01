//! GU 1.4. Snapshot one impact at guard success, then submit it after
//! native contacts, when the new damage buffers are ready for monster AI.
extern crate alloc;
use crate::skills::events::Source;
use alloc::vec::Vec;
pub(in crate::skills) use display::intercept;
use mhgu_sdk::{
    combat::collision::hurt::{HurtScene, MonsterSpawn},
    geometry::Angle,
    sync::Shared,
    weapon::style::{hunter, movement, particle},
};

const COLLISION: u32 = 0x1857830;
const ROSTER: u32 = 0x1851fe0;
use crate::skills::{buildup::Owner, setsuna};
// tools/mhfz2mhgu/src/hunter.rs: BONES[12 - 2] maps FSKL node 12 to GU 6.
const ANCHOR: u32 = 6;
const FORWARD: f32 = 260.;

#[cfg(damage_trace)]
mod diagnostic;
mod display;

unsafe fn read<T: Copy>(addr: u32, offset: u32) -> T {
    unsafe { ((addr + offset) as *const T).read() }
}

type Point = [f32; 3];

// GU 16ABAC expands each hunter body and monster hurt row into this pool.
#[repr(C)]
#[derive(Clone, Copy)]
struct Shape {
    kind: u8,
    _pad: [u8; 3],
    radius: f32,
    start: Point,
    end: Point,
}

unsafe fn shape(manager: u32, index: u32) -> Shape {
    unsafe { read(manager, 28 + index * 32) }
}

fn dot(a: Point, b: Point) -> f32 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

// Return the same distance used for target selection and the corresponding
// world-space contact. GU's damage display uses the latter for projection.
fn closest_point(center: Point, body: Shape) -> Option<(f32, Point)> {
    if !body.radius.is_finite() || body.radius <= 0. || !(1..=3).contains(&body.kind) {
        return None;
    }
    let delta: Point = core::array::from_fn(|i| center[i] - body.start[i]);
    let sphere = |v| {
        let len = libm::sqrtf(dot(v, v));
        let gap = (len - body.radius).max(0.);
        let scale = if gap > 0. { gap / len } else { 0. };
        (gap, core::array::from_fn(|i| center[i] - scale * v[i]))
    };
    if !delta.into_iter().all(f32::is_finite) {
        return None;
    }
    if body.kind == 1 {
        return Some(sphere(delta));
    }
    let axis: Point = core::array::from_fn(|i| body.end[i] - body.start[i]);
    let len2 = dot(axis, axis);
    if !len2.is_finite() {
        return None;
    }
    if len2 == 0. {
        return (body.kind == 2).then(|| sphere(delta));
    }
    let t = dot(delta, axis) / len2;
    if !t.is_finite() {
        return None;
    }
    if body.kind == 2 {
        let segment = t.clamp(0., 1.);
        return Some(sphere(core::array::from_fn(|i| {
            delta[i] - segment * axis[i]
        })));
    }
    // For a flat cylinder, clamp the radial and axial components separately.
    let (radial, point) = sphere(core::array::from_fn(|i| delta[i] - t * axis[i]));
    let len = libm::sqrtf(len2);
    let along = dot(delta, axis) / len;
    let past = along - along.clamp(0., len);
    Some((
        libm::sqrtf(radial * radial + past * past),
        core::array::from_fn(|i| point[i] - past * (axis[i] / len)),
    ))
}

// 16DC6C accepts cut/impact weights in s0/s1. Pass no hunter modifier,
// keep the monster's hardened-state penalty and its virtual +396 scale,
// and return the final impact multiplier (s0) to the soft-float caller.
#[unsafe(naked)]
unsafe extern "C" fn impact(
    _manager: u32,
    _monster: u32,
    _row: u32,
    _zone: u32,
    _entry: u32,
) -> u32 {
    core::arch::naked_asm!(
        "ldr ip, [sp]",
        "push {{r4,lr}}",
        "sub sp, sp, #16",
        "str r3, [sp,#4]",
        "add r3, sp, #8",
        "mov r4, #0",
        "str r4, [sp]",
        "vmov s0, r4",
        "movt r4, #0x42c8",
        "vmov s1, r4",
        "blx ip",
        "vmov r0, s0",
        "add sp, sp, #16",
        "pop {{r4,pc}}",
    );
}

#[derive(Clone, Copy)]
struct Target {
    slot: u8,
    spawn: MonsterSpawn,
    actor: u32,
    status: u32,
    part: u8,
    zone: u8,
    point: Point,
    // Snapshot the 44-byte BDD entry. GU may rebuild it before submission.
    body: [u32; 11],
}

// Resolve the live hitzone table for each query. Do not retain BAB60's
// pointer between the guard and collision callbacks.
unsafe fn impact_ratio(manager: u32, target: &Target) -> Option<f32> {
    unsafe {
        let base = forge::mem::text_addr();
        let lookup: unsafe extern "C" fn(u32, u32) -> u32 = core::mem::transmute(base + 0xbab60);
        let zone = u32::from(target.zone);
        let row = lookup(target.actor, zone);
        (row != 0)
            .then(|| f32::from_bits(impact(manager, target.actor, row, zone, base + 0x16dc6c)))
    }
}

// Use the current GU roster every time. Cached addresses are compared as
// identities only and never used to resolve a stale actor.
unsafe fn monster_at(slot: u8) -> Option<(u32, u32)> {
    unsafe {
        let roster = read::<u32>(forge::mem::text_addr(), ROSTER);
        if roster == 0 {
            return None;
        }
        let actor = read::<u32>(roster, 28 + 4 * u32::from(slot));
        if actor == 0 {
            return None;
        }
        let status = read::<u32>(actor, 5160);
        // 81A14 rejects invulnerable targets, 97DDC rejects these two states.
        (status != 0
            && read::<u8>(status, 1452) == 0
            && read::<u8>(actor, 29664) != 14
            && read::<u8>(status, 23756) == 0)
            .then_some((actor, status))
    }
}

unsafe fn nearest(
    scene: &HurtScene<'_>,
    manager: u32,
    center: Point,
    radius: f32,
) -> Option<Target> {
    unsafe {
        let used = read::<u32>(manager, 8220).min(255);
        let rows: unsafe extern "C" fn(u32) -> u32 =
            core::mem::transmute(forge::mem::text_addr() + 0x710b0);
        let mut best = None;
        let mut closest = f32::INFINITY;
        trace!(
            "search area={} shapes={} center=({},{},{}) radius={}",
            scene.area(),
            used,
            center[0] as i32,
            center[1] as i32,
            center[2] as i32,
            radius as i32
        );
        for monster in scene.monsters() {
            let slot = monster.local_slot();
            let Some((actor, status)) = monster_at(slot) else {
                trace!("skip slot={slot} unavailable");
                continue;
            };
            let first = read::<u32>(status, 1280);
            let table = rows(actor);
            trace!(
                "candidate slot={slot} kind={} first={first} has_rows={} hp={} owned={}",
                monster.spawn().kind,
                table != 0,
                read::<i32>(status, 880),
                monster.locally_owned()
            );
            if first >= used || table == 0 {
                continue;
            }
            let disabled: unsafe extern "C" fn(u32, u32) -> u32 =
                core::mem::transmute(read::<u32>(read(actor, 0), 880));
            for i in 0..used - first {
                let row = table + i * 44;
                if read::<u16>(row, 0) == 0xffff {
                    break;
                }
                // 16C0C0 uses separate indices for hitzone and stagger part.
                let part = read::<u8>(row, 8);
                if part >= 8
                    || read::<u16>(row, 10) & 0x8152 != 0
                    || disabled(actor, u32::from(read::<u16>(row, 12))) != 0
                {
                    continue;
                }
                let Some((gap, point)) = closest_point(center, shape(manager, first + i)) else {
                    continue;
                };
                if gap < closest {
                    closest = gap;
                    best = Some(Target {
                        slot,
                        spawn: monster.spawn(),
                        actor,
                        status,
                        part,
                        zone: read(row, 6),
                        point,
                        body: (row as *const [u32; 11]).read_unaligned(),
                    });
                }
            }
        }
        if closest > radius {
            trace!(
                "miss nearest_gap={} (-1=no_valid_shape)",
                if best.is_some() { closest as i32 } else { -1 }
            );
            return None;
        }
        best
    }
}

struct Pending {
    manager: u32,
    owner: u32,
    equipment: u32,
    area: u8,
    target: Target,
    amount: u16,
    jewel: Option<Owner>,
    needs_reflect: bool,
    kouryu: Option<Owner>,
}

static EVASION: Shared<Vec<Pending>> = Shared::new(Vec::new());

pub(in crate::skills) fn cancel_evasion() {
    EVASION.with(Vec::clear);
}

pub(in crate::skills) unsafe fn finish_evasion(manager: u32) {
    for hit in EVASION.with(core::mem::take) {
        if hit.kouryu == unsafe { Owner::current(hit.owner) }
            && crate::skills::kouryu::SKILL.enabled()
            && crate::menu::boost(21) != 0
        {
            unsafe {
                submit(manager, hit);
            }
        }
    }
}

pub(in crate::skills) unsafe fn evasion(owner: Owner, origin: Point) {
    unsafe {
        snapshot(owner.actor, 450., None, Some((owner, origin)));
    }
}

static PENDING: Shared<Vec<Pending>> = Shared::new(Vec::new());

/// Called on the game thread once per confirmed local monster guard.
#[inline(never)]
#[unsafe(export_name = "frontier_reflect")]
pub unsafe extern "C" fn reflect(owner: u32, radius: f32) {
    unsafe { counter(owner, radius, None) }
}

pub(super) unsafe fn counter(owner: u32, radius: f32, jewel: Option<Owner>) {
    unsafe {
        snapshot(owner, radius, jewel, None);
    }
}

unsafe fn snapshot(owner: u32, radius: f32, jewel: Option<Owner>, dodge: Option<(Owner, Point)>) {
    // 817CF8E6 chooses object 103 or 104. 81DDBF9C then adds the
    // +44 halfword of row 89 once, independently of attack selection.
    let rank = if dodge.is_some() { 0 } else { super::rank() };
    let compact = rank != 4;
    let (motion, forward) = if dodge.is_some() {
        // 81F04AC8 object 127, attack row 128, sphere 66. No jewel bonus.
        (30., 0.)
    } else {
        match (jewel.is_some(), compact) {
            (false, true) => (
                match rank {
                    1 => 24.,
                    2 => 36.,
                    _ => 48.,
                },
                150.,
            ),
            (false, false) => (68., FORWARD),
            (true, true) => (72., 150.),
            (true, false) => (92., FORWARD),
        }
    };
    unsafe {
        if !Source::CollisionEnd.ready()
            || !radius.is_finite()
            || radius <= 0.
            || hunter::local() != Some(owner)
            || !hunter::is_quest(owner)
            || !hunter::is_alive(owner)
            || read::<i32>(owner, 10104) <= 0
        {
            trace!(
                "skip invalid_owner_or_sharpness max_sharpness={} collision_hook={}",
                read::<i32>(owner, 10104),
                Source::CollisionEnd.ready()
            );
            return;
        }
        // 178030 bypasses blade sharpness for HBG, LBG and bow (4/6/10).
        // The unused 5 and Prowler 15 are not hunter blade categories.
        if matches!(
            crate::skills::equipment::local_kind(owner),
            None | Some(4 | 5 | 6 | 10 | 15)
        ) {
            trace!("skip weapon");
            return;
        }
        let grade = hunter::sharpness_grade(owner);
        let equipment = read::<u32>(owner, 5060);
        let raw = read::<i16>(equipment, 800);
        let base = forge::mem::text_addr();
        let manager = read::<u32>(base, COLLISION);
        if grade > 6 || raw <= 0 || manager == 0 {
            trace!(
                "skip inputs raw={raw} grade={grade} manager={}",
                manager != 0
            );
            return;
        }
        let Some(scene) = HurtScene::from_raw(owner) else {
            trace!("skip no_scene");
            return;
        };
        let Some(origin) = dodge
            .map(|(_, p)| p)
            .or_else(|| particle::joint_position(owner, ANCHOR))
        else {
            trace!("skip no_joint");
            return;
        };
        let yaw = movement::yaw(owner);
        // 817CF8E6 keeps the original joint position for 3010:32 even on a miss.
        #[cfg(skill_fx)]
        if dodge.is_none() {
            crate::skills::events::party::visuals::point(
                owner,
                super::SKILL.effect_id,
                if compact { 5 } else { 1 },
                origin,
            );
            if jewel.is_some() {
                super::fx::counter_sound(owner, origin);
            }
            if compact {
                super::fx::setsuna(owner, &origin, yaw);
            } else {
                super::fx::emit(owner, &origin, yaw);
            }
        }
        let [x, y, z] = origin;
        let (sin, cos) = Angle::from_units(yaw).sin_cos();
        let center = [x + forward * sin, y, z + forward * cos];
        let Some(target) = nearest(&scene, manager, center, radius) else {
            return;
        };
        let Some(ratio) = impact_ratio(manager, &target) else {
            trace!("skip missing_hitzone zone={}", target.zone);
            return;
        };
        let sharpness = read::<f32>(base, 0x1624b4c + grade * 4);
        // Match 169548 -> 178030 -> 176AD0 operation order and truncation.
        let physical = motion * (f32::from(raw) / 100.) * (sharpness * ratio);
        trace!(
            "selected slot={} kind={} part={} zone={} raw={raw} grade={grade} sharp_x1000={} impact_x1000={} physical={}",
            target.slot,
            target.spawn.kind,
            target.part,
            target.zone,
            (sharpness * 1000.) as i32,
            (ratio * 1000.) as i32,
            physical as i32
        );
        if physical > 0. && physical.is_finite() {
            let pending = if dodge.is_some() { &EVASION } else { &PENDING };
            pending.with(|queue| {
                queue.push(Pending {
                    manager,
                    owner,
                    jewel,
                    needs_reflect: dodge.is_none() && (jewel.is_none() || !compact),
                    kouryu: dodge.map(|(id, _)| id),
                    equipment,
                    area: scene.area(),
                    target,
                    amount: physical.clamp(1., i16::MAX as f32) as u16,
                })
            });
        } else {
            trace!("skip zero_or_invalid_damage");
        }
    }
}

unsafe fn submit(manager: u32, hit: Pending) {
    unsafe {
        let Some(owner) = hunter::local() else {
            trace!("cancel no_owner");
            return;
        };
        if manager != hit.manager
            || owner != hit.owner
            || !hunter::is_quest(owner)
            || read::<u32>(owner, 5060) != hit.equipment
            || hunter::area(owner) != hit.area
        {
            trace!("cancel owner_or_area_changed");
            return;
        }
        let target = hit.target;
        let Some(scene) = HurtScene::from_raw(owner) else {
            trace!("cancel no_scene");
            return;
        };
        let Some(monster) = scene.monster_at(target.slot) else {
            trace!("cancel monster_gone");
            return;
        };
        let Some((actor, status)) = monster_at(target.slot) else {
            trace!("cancel monster_unavailable");
            return;
        };
        if monster.spawn() != target.spawn || actor != target.actor || status != target.status {
            trace!("cancel spawn_changed");
            return;
        }
        // Decide ownership at submission, not guard time. A handoff must
        // neither lose an impact nor cause a second damage submission.
        if !monster.locally_owned() && target.spawn.set_id >= 10_000 {
            trace!("cancel no_hitsync_target set_id={}", target.spawn.set_id);
            return;
        }
        #[cfg(damage_trace)]
        let sample = diagnostic::Sample::before(&hit);
        display::queue(&monster, &hit);
        #[cfg(damage_trace)]
        sample.after(&hit, monster.locally_owned());
    }
}

// MHGURecomp observes the entire 170968 call, including 9DD40 and
// the change to GU's part buffers. Keep all three contributions together.
unsafe fn settle(hit: &Pending) {
    unsafe {
        let target = &hit.target;
        let actor = target.actor;
        let amount = u32::from(hit.amount);
        let slot = u32::from(read::<u8>(hit.owner, 4177));
        let credit: unsafe extern "C" fn(u32, u32, u32, u32, u32) =
            core::mem::transmute(forge::mem::text_addr() + 0x9dd40);
        credit(actor, 0, slot, amount, 0);
        // queue_part_hit discards the accepted value. Use the same GU submission
        // on both local and remote replicas, once, inside the hit-sync scope.
        *((target.status + 1092) as *mut u8) = 1;
        let queue: unsafe extern "C" fn(u32, u32, u32, u32) -> i32 =
            core::mem::transmute(forge::mem::text_addr() + 0x9d6f8);
        let accepted = queue(actor, u32::from(target.part), amount, 0);
        crate::skills::events::counter_strike(hit.owner);
        // Like 176AD0 for contact+64 bit 0, submit impact-only break
        // buildup. It does not add a second hit or accumulate KO.
        let buildup: unsafe extern "C" fn(u32, u32, u32, u32, u32, u32) =
            core::mem::transmute(read::<u32>(read(actor, 0), 1036));
        buildup(actor, u32::from(target.part), 0, amount, 0, 0);
        crate::skills::events::utilities::counter(
            hit.kouryu.is_some(),
            hit.owner,
            actor,
            target.part,
            target.zone,
            target.point,
            accepted,
        );
        #[cfg(skill_fx)]
        {
            crate::skills::events::party::visuals::point(
                hit.owner,
                if hit.kouryu.is_some() {
                    480
                } else {
                    super::SKILL.effect_id
                },
                if hit.kouryu.is_some() { 7 } else { 2 },
                target.point,
            );
            super::fx::impact(hit.owner, &target.point);
        }
    }
}

// 16AB18 tail-calls 17C11C after 16B15C. A hit submitted sooner can
// be cleared by 17260C or preempt a native contact via status+1092.
pub(super) unsafe fn after_collision(manager: u32) {
    unsafe {
        #[cfg(damage_trace)]
        diagnostic::poll(manager);
        let hits = PENDING.with(core::mem::take);
        for hit in hits {
            if (!hit.needs_reflect || super::enabled())
                && hit.jewel.is_none_or(|owner| setsuna::still_enabled(owner))
            {
                submit(manager, hit);
            }
        }
    }
}
