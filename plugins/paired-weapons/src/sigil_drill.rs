//! 67/1 (174) drill charge. The original GU action still owns the charge
//! cadence and serials. Only a confirmed monster impact creates an echo.
use super::{
    combat::{get, put},
    enabled, flavor, sigils,
};
use mhgu_sdk::{
    combat::collision::{Contact, ContactPool},
    sync::Shared,
    weapon::style::{
        action, hunter, movement,
        particle::{self, Anchor},
        sound,
    },
};

static FX: particle::Bank = particle::Bank::new(
    cr"effect\frontier_drill\particles",
    include_bytes!("../target/drill/routes.bin"),
);
static SOUND: sound::Bank = sound::Bank::new(cr"sound\se\pl\frontier_drill\blade");

// 16B15C visits ten monster slots. Keep independent storage across overlapping
// charges. A full pool drops the new effect, never an active native contact.
const CAPACITY: usize = 20;
static POOL: Shared<Option<ContactPool>> = Shared::new(None);
static ECHOES: Shared<[Option<Echo>; CAPACITY]> = Shared::new([None; CAPACITY]);
static OWNER: Shared<Option<Charge>> = Shared::new(None);

#[derive(Clone, Copy)]
struct Charge {
    actor: u32,
    equip: u32,
    area: u8,
    shape: u32,
    serial: u16,
    targets: [u32; 10],
    sound: f32,
    particle: f32,
    running: bool,
}
#[derive(Clone, Copy)]
struct Echo {
    hit: u32,
    target: u32,
    status: u32,
    center: [f32; 3],
    age: f32,
}

static READY: core::sync::atomic::AtomicBool = core::sync::atomic::AtomicBool::new(false);

pub(super) fn ready() {
    READY.store(true, core::sync::atomic::Ordering::Release);
}

unsafe fn active(actor: u32) -> bool {
    unsafe {
        READY.load(core::sync::atomic::Ordering::Acquire)
            && enabled(flavor::LANCE_DRILL)
            && sigils::kind(actor) == Some(3)
            && hunter::is_alive(actor)
    }
}

// GU 1178504 and 1178AEC switch to motion 5102 and issue (0,7,5)
// on entering these phases. Earlier phases are startup or airborne.
unsafe fn running(actor: u32) -> bool {
    unsafe {
        matches!(
            (action::current(actor), get::<u8>(actor, 5)),
            ((16, 3 | 4 | 47 | 49 | 106..=111), 3) | ((16, 50 | 68..=70), 2)
        )
    }
}

unsafe fn same(s: Charge, actor: u32) -> bool {
    unsafe {
        s.actor == actor
            && s.equip == get::<u32>(actor, 5060)
            && s.area == hunter::area(actor)
            && s.shape == get::<u32>(actor, 12700)
    }
}

// 82585B2E → PC row 49, SDT 0/17, flags zero (common 3013:12).
pub(super) unsafe fn issue(actor: u32, hit: u32, row: u32) -> bool {
    unsafe {
        if actor == 0 || hit.wrapping_sub(actor) != 12320 || !active(actor) {
            return false;
        }
        let shape = get::<u32>(actor, 12700);
        let hdp = get::<u32>(actor, 12696);
        if hdp == 0
            || shape == 0
            || get::<u32>(hit, 132) != shape
            || get::<u32>(hit, 12) != actor
            || get::<u8>(hit, 16) != 0
            || get::<u32>(hit, 48) & 0x2000 == 0
            || !running(actor)
        {
            return false;
        }
        let base = get::<u32>(hdp, 104);
        let power = get::<i16>(hit, 56);
        if base == 0 || row != base + 7 * 56 || power <= 0 {
            return false;
        }
        if let Some(old) = OWNER.with(|s| *s)
            && !same(old, actor)
        {
            leave(old.actor);
        }
        let serial = get::<u16>(hit, 52);
        let fresh = OWNER.with(|state| {
            if let Some(s) = state {
                if s.serial == serial {
                    return false;
                }
                s.serial = serial;
                s.targets.fill(0);
                s.running = true;
            } else {
                *state = Some(Charge {
                    actor,
                    equip: get(actor, 5060),
                    area: hunter::area(actor),
                    shape,
                    serial,
                    targets: [0; 10],
                    sound: 0.,
                    particle: 0.,
                    running: true,
                });
            }
            true
        });
        if fresh {
            put(hit, 56, (i32::from(power) * 5 / 4).min(32767) as i16);
        }
        fresh
    }
}

// 811E57E8 rotates shape 5's end + radius and its direction into joint 14.
// Its basis below is sampled from the real Vita 8100C134, before GU's wrist.
unsafe fn emit(actor: u32) {
    unsafe {
        let Some(matrix) = particle::joint_matrix(actor, 8) else {
            return;
        };
        let Some(parent) = particle::parent(actor) else {
            return;
        };
        let reach = if enabled(flavor::AZURE_LANCE) {
            340.
        } else if enabled(flavor::AZURE_LANCE + 1) || enabled(flavor::AZURE_LANCE + 2) {
            485.
        } else {
            280.
        };
        let axis = [0.5058315, 0.11088559, 0.8554759];
        let mut pose = get::<[f32; 16]>(matrix, 0);
        for i in 0..3 {
            pose[8 + i] = pose[i] * axis[0] + pose[i + 4] * axis[1] + pose[i + 8] * axis[2];
        }
        if !pose[8..11].iter().all(|v| v.is_finite()) {
            return;
        }
        let [pitch, yaw, _] = mhfz_sdk::effects::world_pose_angles(&pose);
        FX.emit(
            0,
            Anchor::JointAngles {
                parent,
                joint: 8,
                offset: Some(axis.map(|x| x * reach)),
                angles: [pitch, yaw, 0],
            },
        );
    }
}

// Retire only the retained HTS. GU can still walk +44 until 16AAD0
// clears the intrusive list. The pool's stable addresses live for the NRO.
unsafe fn retire(index: usize) {
    if let Some(e) = ECHOES.with(|slots| slots[index].take()) {
        unsafe {
            put(e.hit, 5, 0u8);
            let shape = get::<u32>(e.hit, 132);
            if shape != 0 {
                put(e.hit, 132, 0u32);
                let release: unsafe extern "C" fn(u32) =
                    core::mem::transmute(forge::mem::text_addr() + 0x887660);
                release(shape);
            }
        }
    }
}

pub(super) fn leave(actor: u32) {
    if OWNER.with(|state| state.take_if(|s| s.actor == actor).is_some()) {
        for i in 0..CAPACITY {
            unsafe { retire(i) }
        }
    }
}

pub(super) unsafe fn update(actor: u32, weapon: Option<u8>) {
    unsafe {
        let Some(mut s) = OWNER.with(|s| *s) else {
            return;
        };
        let manager = get::<u32>(forge::mem::text_addr(), 0x1857830);
        if weapon != Some(3) || manager == 0 || !active(actor) || !same(s, actor) {
            leave(s.actor);
            return;
        }
        let dt = movement::scene_frames(actor);
        if !dt.is_finite() || dt <= 0. {
            return;
        }
        if running(actor) {
            s.sound -= dt;
            s.particle -= dt;
            if s.sound <= 0. {
                s.sound = if s.running && s.sound > -dt {
                    s.sound + 20.
                } else {
                    20.
                };
                if hunter::in_displayed_area(actor) {
                    SOUND.play(actor, 22)
                }
            }
            if s.particle <= 0. {
                s.particle = if s.running && s.particle > -dt {
                    s.particle + 18.
                } else {
                    18.
                };
                if hunter::in_displayed_area(actor) {
                    emit(actor)
                }
            }
        } else {
            s.running = false;
            s.sound = 0.;
            s.particle = 0.;
        }
        OWNER.with(|state| *state = Some(s));
        // 81E8D238 and 817006A6 use five delay ticks then six live ticks.
        // Like GU's other world contacts, re-enqueue the same serial per pass.
        for i in 0..CAPACITY {
            let Some(mut echo) = ECHOES.with(|slots| slots[i]) else {
                continue;
            };
            let Some(contact) = Contact::from_raw(echo.hit) else {
                continue;
            };
            echo.age += dt;
            if echo.age >= 22. || !contact.enabled() || contact.struck_monster() {
                retire(i);
                continue;
            }
            ECHOES.with(|slots| slots[i] = Some(echo));
            if echo.age >= 10. {
                contact.set_window(0., 22. - echo.age);
                contact.enqueue(manager);
            }
        }
    }
}

unsafe fn arm(actor: u32, hit: u32, target: u32, serial: u16) {
    unsafe {
        let center = get::<[f32; 3]>(hit, 32);
        let status = get::<u32>(target, 5160);
        if status == 0 || !center.iter().all(|v| v.is_finite()) {
            return;
        }
        let Some(s) = OWNER.with(|owner| {
            let s = owner.as_mut()?;
            if !same(*s, actor) || s.serial != serial || s.targets.contains(&target) {
                return None;
            }
            *s.targets.iter_mut().find(|p| **p == 0)? = target;
            Some(*s)
        }) else {
            return;
        };
        let Some(i) = ECHOES.with(|slots| slots.iter().position(Option::is_none)) else {
            return;
        };
        let child = POOL.with(|pool| {
            pool.get_or_insert_with(|| ContactPool::new(CAPACITY))
                .iter()
                .nth(i)
                .map(|c| c.as_raw())
        });
        let Some(child) = child else { return };
        // Use 168960 once for a fresh serial, area and retained HTS. Copy the
        // already adjusted scalar fields, never pointers, +44 or hit history.
        // Running 2B76CC again could roll another weapon status proc.
        let hdp = get::<u32>(actor, 12696);
        if hdp == 0 {
            return;
        }
        let base = get::<u32>(hdp, 104);
        if base == 0 {
            return;
        }
        let init: unsafe extern "C" fn(u32, u32, u32, u32, u32, u32, u32, u32) =
            core::mem::transmute(forge::mem::text_addr() + 0x168960);
        init(child, 0, actor, base + 7 * 56, s.shape, 0, 2, 1);
        put(child, 56, get::<[u32; 9]>(hit, 56));
        put(child, 148, get::<[u32; 2]>(hit, 148));
        // GU world flags include no-sharpness-cost. 169188/169878 target
        // only the original monster. No hunter art gain or second hitstop.
        put(child, 48, 0x0a80_0428u32);
        put(child, 140, target);
        put(child, 156, 0u16);
        put(child, 108, 0u8);
        ECHOES.with(|slots| {
            slots[i] = Some(Echo {
                hit: child,
                target,
                status,
                center,
                age: 0.,
            })
        });
    }
}

fn echo(hit: u32) -> Option<Echo> {
    ECHOES.with(|slots| slots.iter().flatten().find(|s| s.hit == hit).copied())
}

pub(super) unsafe fn expand(hit: u32) -> Option<u32> {
    unsafe {
        let e = echo(hit)?;
        let manager = get::<u32>(forge::mem::text_addr(), 0x1857830);
        let contact = Contact::from_raw(hit)?;
        if manager == 0
            || get::<u32>(manager, 10288) >= 63
            || e.age < 10.
            || !active(contact.owner_address())
            || !contact.enabled()
        {
            contact.disable();
            return Some(0);
        }
        Some(u32::from(contact.submit_world_sphere(e.center, 100.)))
    }
}

pub(super) unsafe fn with_hit(
    _manager: u32,
    hit: u32,
    target: u32,
    run: impl FnOnce() -> u32,
) -> u32 {
    unsafe {
        let actor = get::<u32>(hit, 12);
        if hit.wrapping_sub(actor) != 12320 {
            let Some(e) = echo(hit) else { return run() };
            if target == 0
                || target != e.target
                || e.age < 10.
                || !active(actor)
                || get::<u32>(target, 5160) != e.status
                || get::<u8>(hit, 5) == 0
                || get::<u32>(hit, 176) != 0
            {
                return 0;
            }
            // 81DBDC4A picks the ratio on impact, including after a cancel.
            // 81DBC40E and 816FE058 save and restore damage on a miss.
            let d = if running(actor) { 2 } else { 5 };
            let old = get::<[u32; 9]>(hit, 56);
            put(hit, 56, get::<u16>(hit, 56) / d);
            let elem = get::<u16>(hit, 80);
            if elem > 0 {
                put(hit, 80, (elem / d).max(1))
            }
            for field in [86, 89] {
                let amount = get::<i8>(hit, field);
                if amount > 0 {
                    put(hit, field, amount / d as i8)
                }
            }
            let result = run();
            put(hit, 56, old);
            if get::<u32>(hit, 176) == target {
                put(hit, 5, 0u8)
            }
            return result;
        }
        let serial = get::<u16>(hit, 52);
        if target == 0
            || !OWNER.with(|s| s.is_some_and(|v| v.actor == actor && v.serial == serial))
            || !active(actor)
            || get::<u32>(hit, 176) == target
        {
            return run();
        }
        let result = run();
        if get::<u16>(hit, 52) == serial
            && get::<u32>(hit, 176) == target
            && get::<u8>(hit, 180) == 1
            && get::<u32>(hit, 172) != 0
        {
            arm(actor, hit, target, serial);
        }
        result
    }
}
