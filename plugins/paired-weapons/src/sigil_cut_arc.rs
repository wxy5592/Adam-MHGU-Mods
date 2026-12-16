//! 79/4 (212). Replace the ordinary GU 52 -> 53 dispatch with seven
//! independent 86/6 contacts. GU has no fourth arc type in its equipment cache.
use super::{
    combat::{get, put},
    enabled, sigils,
};
use core::sync::atomic::{AtomicBool, Ordering};
use mhgu_sdk::{
    combat::collision::{Contact, ContactPool},
    geometry::{Angle, Bearing},
    sync::Shared,
    weapon::style::{
        hunter, movement,
        particle::{self, Anchor, Bank},
        sound,
    },
};

static READY: AtomicBool = AtomicBool::new(false);
static FX: Bank = Bank::new(
    cr"effect\frontier_cut_arc\particles",
    include_bytes!("../target/cut_arc/routes.bin"),
);
static SOUND: sound::Bank = sound::Bank::new(cr"sound\se\pl\frontier_cut_arc\bow");

pub(super) fn ready() {
    READY.store(true, Ordering::Release);
}
pub(super) fn available() -> bool {
    READY.load(Ordering::Acquire) && super::azure::available()
}

core::arch::global_asm!(
    r#"
.syntax unified
.arm
.fpu vfpv3
.text
.align 2
.global enter_cut_arc
.hidden enter_cut_arc
.hidden pair_cut_arc
enter_cut_arc:
    b pair_cut_arc
.global next_cut_arc
.hidden next_cut_arc
next_cut_arc:
    ldr ip, 2f
1:  ldr pc,[pc,ip]
2:  .word saved_cut_arc - (1b + 8)
.pushsection .data
.align 2
.global saved_cut_arc
.hidden saved_cut_arc
saved_cut_arc: .word 0
.popsection

@ Same charge, coating and multiplier as 47BEEC..47BF28. The ordinary
@ 52 setup is still live, before 47B7F4 copies its snapshot into 53.
.global cut_arc_damage
.hidden cut_arc_damage
cut_arc_damage:
    push {r4,r5,r6,lr}
    sub sp,sp,#24
    mov ip,r0
    mov r0,r1
    mov r1,r2
    vldr s0,[r3,#24]
    ldr r2,[r3,#28]
    ldrb r4,[r3,#17]
    mov r5,#1
    mov r6,#0
    stm sp,{r4,r5,r6}
    str r5,[sp,#12]
    ldr r4,[sp,#40]
    ldr r5,[sp,#44]
    strd r4,r5,[sp,#16]
    mov r3,#0
    blx ip
    add sp,sp,#24
    pop {r4,r5,r6,pc}
"#,
    options(raw)
);
unsafe extern "C" {
    fn next_cut_arc(shell: u32) -> u32;
    fn cut_arc_damage(target: u32, actor: u32, hit: u32, setup: u32, seed: u32, snapshot: u32);
}

const ROWS: usize = 7;
const MAX: usize = 2;
#[derive(Clone, Copy, Default)]
struct Arrow {
    hit: u32,
    offset: [f32; 2],
    trails: [[f32; 2]; 2],
    power: u16,
    element: u16,
    ailment: [i8; 2],
    center: [f32; 3],
    landed: u32,
    ground: Option<f32>,
}

#[derive(Clone, Copy)]
struct Volley {
    actor: u32,
    equip: u32,
    shape: u32,
    area: u8,
    shot: (u32, u8),
    origin: [f32; 3],
    age: f32,
    arrows: [Arrow; ROWS],
}

static POOL: Shared<Option<ContactPool>> = Shared::new(None);
static VOLLEYS: Shared<[Option<Volley>; MAX]> = Shared::new([None; MAX]);

// FZ 52 consults 86's captured charge and coating even after changing bottles.
pub(super) fn shot(actor: u32, hit: u32) -> Option<(u32, u8)> {
    VOLLEYS.with(|list| {
        list.iter()
            .flatten()
            .find(|v| v.actor == actor && v.arrows.iter().any(|a| a.hit == hit))
            .map(|v| v.shot)
    })
}

// 820EA242, local state seeded from GU's shot snapshot. Never advance
// GU's own RNG. The selection cursor wraps, skipping filled rows.
fn draw(seed: &mut u32) -> u32 {
    let x = (*seed).max(1);
    *seed = ((x >> 1) ^ if x & 1 != 0 { 0x80200003 } else { 0 }).wrapping_sub(1);
    *seed
}
fn scatter(mut seed: u32) -> [i32; ROWS] {
    let mut order = [-1; ROWS];
    for _ in 0..ROWS {
        draw(&mut seed);
    }
    let mut i = 0;
    for rank in 0..ROWS {
        // 81E953C8..D0 uses the old state before 81E95402 advances it.
        let mut n = seed % (ROWS - rank) as u32;
        draw(&mut seed);
        loop {
            if order[i] < 0 {
                if n == 0 {
                    break;
                }
                n -= 1;
            }
            i = (i + 1) % ROWS;
        }
        order[i] = rank as i32;
    }
    order
}

unsafe fn start(shell: u32) -> bool {
    unsafe {
        let base = forge::mem::text_addr();
        if !available()
            || !enabled(super::flavor::BOW_CUT_ARC)
            || shell == 0
            || get::<u32>(shell, 0) != base + 0x1761870
            || !matches!(get::<u32>(shell, 12) & 7, 1 | 2)
            || get::<u8>(shell, 5619) != 0
            || get::<u32>(base, 0x1857830) == 0
        {
            return false;
        }
        let vy = get::<f32>(shell, 4116);
        let setup = get::<u32>(shell, 4972);
        if !vy.is_finite()
            || vy >= 0.
            || setup == 0
            || get::<u32>(setup, 4) != 52
            || !matches!(get::<u32>(setup, 8), 15 | 16)
            || get::<u8>(setup, 16) != 1
            || get::<u8>(setup, 17) > 3
            || get::<u8>(setup, 34) != 0
            || !get::<f32>(setup, 24).is_finite()
        {
            return false;
        }
        let actor = get::<u32>(setup, 12);
        if sigils::kind(actor) != Some(10)
            || !hunter::is_alive(actor)
            || hunter::area(actor) != get::<u8>(shell, 4180)
        {
            return false;
        }
        let equip = get::<u32>(actor, 5060);
        let shape = get::<u32>(actor, 12700);
        let hdp = get::<u32>(actor, 12696);
        let mut origin = get::<[f32; 3]>(shell, 64);
        if equip == 0
            || get::<u16>(equip, 854) > 2
            || shape == 0
            || hdp == 0
            || !origin.iter().all(|v| v.is_finite())
        {
            return false;
        }
        let ptr = get::<u32>(hdp, 104);
        let Some(index) = VOLLEYS.with(|list| list.iter().position(Option::is_none)) else {
            return false;
        };
        if ptr == 0 {
            return false;
        }
        // Borrow the shape group from GU bow HDP 0. PC 1632
        // +970/+1066 give 12. +1018's 24 requires the Frontier-only
        // explosive power coating, unrelated to GU blast status.
        let mut row = get::<[u32; 14]>(ptr, 0);
        row[0] = 240 << 16;
        row[1] = 12;
        row[12] = 0;
        let init: unsafe extern "C" fn(u32, u32, u32, *const u32, u32, u32, u32, u32) =
            core::mem::transmute(base + 0x168960);
        let seed = u32::from(get::<u16>(shell, 5534));
        let mut random = seed;
        let order = scatter(seed);
        let (sin, cos) = Angle::from_units(get(shell, 4076)).sin_cos();
        let mut arrows = [Arrow::default(); ROWS];
        POOL.with(|pool| {
            for (arrow, c) in arrows.iter_mut().zip(
                pool.get_or_insert_with(|| ContactPool::new(MAX * ROWS))
                    .iter()
                    .skip(index * ROWS),
            ) {
                arrow.hit = c.as_raw();
            }
        });
        if arrows.iter().any(|a| a.hit == 0) {
            return false;
        }
        for (i, a) in arrows.iter_mut().enumerate() {
            let x = (3 - order[i]) as f32 * 50. / 3.;
            let z = i as f32 * 120.;
            a.offset = [x * cos + z * sin, z * cos - x * sin];
            // 81E95AC6..C98: independent per-row seed, 4096 units/turn.
            // The two delayed visuals form a permuted diametric pair.
            let mut child = draw(&mut random);
            let angle = (child << 4) as u16;
            for _ in 0..3 {
                draw(&mut child);
            }
            let (s, c) =
                Angle::from_units(angle ^ if child & 1 == 0 { 0 } else { 32768 }).sin_cos();
            a.trails = [[50. * s, 50. * c], [-50. * s, -50. * c]];
            init(a.hit, 0, actor, row.as_ptr(), shape, 0, 2, 1);
            cut_arc_damage(
                base + 0x11b7af4,
                actor,
                a.hit,
                setup,
                seed,
                u32::from(get::<u8>(shell, 5536)),
            );
            // 86/6 has 0x2008 at +144, +119 bit 1 and no 0x8000 at +124.
            // 816FD968 uses the shot hitzone. GU 178660 with reaction 18
            // selects the same column but reports type 0 to the cut counter.
            put(a.hit, 48, 0x0a00_0409u32);
            put(a.hit, 82, 18u8);
            put(a.hit, 108, 0u8);
            put(a.hit, 156, 0u16);
            a.power = get(a.hit, 56);
            a.element = get(a.hit, 80);
            a.ailment = [get(a.hit, 86), get(a.hit, 89)];
        }
        // PC 1632+920: 32 ticks at 130 - 5*n, vy=-30 at split.
        // Anchor to the GU aim point, preserving the native first flight.
        if let Some((y, _)) = particle::ground_heights(actor, origin)
            && y.is_finite()
        {
            origin[1] = y;
        }
        origin[1] += 1520.;
        VOLLEYS.with(|list| {
            list[index] = Some(Volley {
                actor,
                equip,
                shape,
                area: hunter::area(actor),
                shot: (get(setup, 28), get(setup, 17)),
                origin,
                age: 0.,
                arrows,
            })
        });
        if hunter::in_displayed_area(actor) {
            FX.emit(0, Anchor::World(origin, 0));
            render(origin, &arrows[0], 0);
            SOUND.play_at(actor, 0, origin);
        }
        true
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn pair_cut_arc(shell: u32) -> u32 {
    unsafe {
        // The native cleanup still owns the shell, parent FX and its setup.
        // 47B624 skips child creation for an already handled dispatch.
        if start(shell) {
            put(shell, 5619, 1u8);
        }
        next_cut_arc(shell)
    }
}

// 81E96F2A moves 1/8 of the remaining planar displacement each tick.
fn position(origin: [f32; 3], offset: [f32; 2], n: u32) -> [f32; 3] {
    let mut rest = 1.;
    for _ in 0..n {
        rest *= 0.875;
    }
    let t = n as f32;
    [
        origin[0] + offset[0] * (1. - rest),
        origin[1] - 30. * t - 2.5 * t * (t + 1.),
        origin[2] + offset[1] * (1. - rest),
    ]
}

unsafe fn render(origin: [f32; 3], a: &Arrow, n: u32) {
    unsafe {
        // 81E9767E: the two delayed copies of mesh 352 are visual only.
        for i in 0..3 {
            let Some(t) = n.checked_sub(3 * i) else {
                continue;
            };
            if a.landed != 0 && t >= a.landed {
                continue;
            }
            let mut pos = position(origin, a.offset, t);
            let next = position(origin, a.offset, t + 1);
            let dir = Bearing::between_xz((pos[0], pos[2]), (next[0], next[2]));
            let pitch = Bearing::between_xz((0., 0.), (pos[1] - next[1], dir.distance));
            if i != 0 {
                let [dx, dz] = a.trails[i as usize - 1];
                pos[0] += dx;
                pos[2] += dz;
            }
            FX.emit(
                2,
                Anchor::RotatedWorld(pos, [pitch.yaw.units(), dir.yaw.units(), 0]),
            );
        }
    }
}

unsafe fn retire(hit: u32) {
    unsafe {
        // Preserve the intrusive +44 links until GU clears the list.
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

pub(super) fn leave(actor: u32) {
    for i in 0..MAX {
        if let Some(v) = VOLLEYS.with(|list| list[i].take_if(|v| v.actor == actor)) {
            for a in v.arrows {
                unsafe { retire(a.hit) };
            }
        }
    }
}

pub(super) unsafe fn update(actor: u32, weapon: Option<u8>) {
    unsafe {
        for index in 0..MAX {
            let Some(mut v) = VOLLEYS.with(|list| list[index]) else {
                continue;
            };
            let manager = get::<u32>(forge::mem::text_addr(), 0x1857830);
            if actor != v.actor
                || weapon != Some(10)
                || manager == 0
                || !available()
                || !enabled(super::flavor::BOW_CUT_ARC)
                || !hunter::is_alive(actor)
                || hunter::area(actor) != v.area
                || get::<u32>(actor, 5060) != v.equip
                || get::<u32>(actor, 12700) != v.shape
            {
                leave(v.actor);
                continue;
            }
            let dt = movement::scene_frames(actor);
            if !dt.is_finite() || dt <= 0. {
                continue;
            }
            let prior = v.age as u32;
            v.age += dt * 0.5;
            let tick = v.age as u32;
            let visible = hunter::in_displayed_area(actor);
            let mut done = true;
            for (i, a) in v.arrows.iter_mut().enumerate() {
                let Some(n) = tick.checked_sub(3 * i as u32) else {
                    done = false;
                    continue;
                };
                if a.landed != 0 && n > a.landed + 6 {
                    continue;
                }
                done = false;
                if a.landed == 0 {
                    a.center = position(v.origin, a.offset, n.min(120));
                    let (y, surface) = particle::ground_heights(actor, a.center)
                        .filter(|(y, _)| y.is_finite())
                        .unwrap_or((v.origin[1] - 1520., None));
                    // 8279B2A4[6].impact -> 81E9729C disables the primary
                    // contact while delayed visual copies continue to fall.
                    let struck = Contact::from_raw(a.hit).is_some_and(|c| c.struck_monster());
                    if a.center[1] <= y || n >= 120 || struck {
                        a.landed = n.max(1);
                        retire(a.hit);
                        if visible && n < 120 && !struck {
                            a.ground = Some(y);
                            let pos = [a.center[0], y, a.center[2]];
                            FX.emit(1, Anchor::World(pos, 0));
                            if surface.is_some() {
                                SOUND.play_at(actor, 8, pos);
                            } else if i % 2 == 0 {
                                SOUND.play_at(actor, 4, pos);
                            }
                        }
                    } else if let Some(c) = Contact::from_raw(a.hit)
                        && c.enabled()
                    {
                        if n > 24 {
                            // 81E961A8: 23..30 use the tick before the advance.
                            let fade = |value: u16| {
                                if value == 0 {
                                    0
                                } else if n >= 31 {
                                    1
                                } else {
                                    ((n - 24 + u32::from(value) * (31 - n)) / 7) as u16
                                }
                            };
                            put(a.hit, 56, fade(a.power));
                            put(a.hit, 80, fade(a.element));
                            for (field, value) in [86, 89].into_iter().zip(a.ailment) {
                                if value > 0 {
                                    put(a.hit, field, fade(value as u16) as i8);
                                }
                            }
                        }
                        c.set_window(0., 240. - 2. * n as f32);
                        c.enqueue(manager);
                    }
                }
                if visible && tick != prior && n < 126 {
                    // 81E96C5A splashes the two trailing models on contact
                    // with terrain. Neither one submits a second hit.
                    if let Some(y) = a.ground {
                        for (j, [dx, dz]) in a.trails.into_iter().enumerate() {
                            if n == a.landed + (j as u32 + 1) * 3 {
                                FX.emit(
                                    1,
                                    Anchor::World([a.center[0] + dx, y, a.center[2] + dz], 0),
                                );
                            }
                        }
                    }
                    render(v.origin, a, n);
                }
            }
            VOLLEYS.with(|list| list[index] = (!done).then_some(v));
        }
    }
}

pub(super) unsafe fn expand(hit: u32) -> Option<u32> {
    let (actor, area, a) = VOLLEYS.with(|list| {
        list.iter().flatten().find_map(|v| {
            v.arrows
                .iter()
                .find(|a| a.hit == hit)
                .map(|a| (v.actor, v.area, *a))
        })
    })?;
    unsafe {
        let c = Contact::from_raw(hit)?;
        let manager = get::<u32>(forge::mem::text_addr(), 0x1857830);
        if manager == 0
            || get::<u32>(manager, 10288) >= 64
            || !c.enabled()
            || c.struck_monster()
            || a.landed != 0
            || !available()
            || !enabled(super::flavor::BOW_CUT_ARC)
            || sigils::kind(actor) != Some(10)
            || hunter::area(actor) != area
        {
            return Some(0);
        }
        Some(u32::from(c.submit_world_sphere(a.center, 50.)))
    }
}
