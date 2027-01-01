use mhfz_sdk::sound::Clock;

use mhgu_sdk::weapon::style::{
    feedback::PadBank,
    sound::{Bank, ContactSound, contact},
};

static BANKS: [Bank; 5] = [
    Bank::new(c"sound\\se\\pl\\frontier_hm\\blade"),
    Bank::new(c"sound\\se\\pl\\frontier_hm\\common"),
    Bank::new(c"sound\\se\\pl\\frontier_hm\\weapon"),
    Bank::new(cr"sound\se\pl\frontier_hm\voice_m"),
    Bank::new(cr"sound\se\pl\frontier_hm\voice_f"),
];
pub(crate) static PAD: PadBank = PadBank::new(c"sound\\se\\pl\\frontier_hm\\feedback");

const TRACKS: &[u8] = include_bytes!("../target/assets/frontier_hm_sound.flse");

pub(super) unsafe fn preload() {
    unsafe {
        for shape in &SHAPES {
            shape.preload();
        }
        PAD.preload()
    };
    for bank in &BANKS {
        unsafe { bank.preload() };
    }
    unsafe { PARTICLES.preload() };
}

pub(super) unsafe fn update(
    clock: &mut Clock,
    actor: u32,
    clip: Option<u16>,
    frame: f32,
    first: Option<f32>,
) {
    unsafe {
        clock.update_with(TRACKS, clip, frame, first, |bank, cue| match bank {
            3 => contact(actor, ContactSound::Footstep(cue)),
            4 => match cue {
                0 => contact(actor, ContactSound::Armour),
                3 => contact(actor, ContactSound::ArmArmour),
                4 => contact(actor, ContactSound::WaistArmour),
                _ => {}
            },
            2 if cue >= 32 => {
                let female = mhgu_sdk::weapon::style::hunter::is_female(actor);
                BANKS[3 + usize::from(female)].play(actor, cue);
            }
            0..=2 => BANKS[usize::from(bank)].play(actor, cue),
            _ => {}
        });
    }
}

use crate::{program, read};
use mhfz_sdk::{combat, effects, flavor::hammer::Snapshot};
use mhgu_sdk::{
    combat::collision::CachedHitShape,
    weapon::style::{
        action::{self, Attack, MotionFrame},
        hunter,
        particle::{self, Anchor, TrackedUnits},
    },
};
static SHAPES: [CachedHitShape; 12] = [
    CachedHitShape::new(cr"player\hit\frontier_hm\hit_3_0"),
    CachedHitShape::new(cr"player\hit\frontier_hm\hit_3_1"),
    CachedHitShape::new(cr"player\hit\frontier_hm\hit_3_2"),
    CachedHitShape::new(cr"player\hit\frontier_hm\hit_4_0"),
    CachedHitShape::new(cr"player\hit\frontier_hm\hit_4_1"),
    CachedHitShape::new(cr"player\hit\frontier_hm\hit_4_2"),
    CachedHitShape::new(cr"player\hit\frontier_hm\hit_26_0"),
    CachedHitShape::new(cr"player\hit\frontier_hm\hit_26_1"),
    CachedHitShape::new(cr"player\hit\frontier_hm\hit_26_2"),
    CachedHitShape::new(cr"player\hit\frontier_hm\hit_37_0"),
    CachedHitShape::new(cr"player\hit\frontier_hm\hit_37_1"),
    CachedHitShape::new(cr"player\hit\frontier_hm\hit_37_2"),
];
const ROWS: &[[u8; 18]] = include_bytes!("../target/assets/effects/motion_fx.bin")
    .as_chunks::<18>()
    .0;
static PARTICLES: particle::Bank = particle::Bank::new(
    cr"effect\frontier_hm\particles",
    include_bytes!("../target/assets/effects/routes.bin"),
);
static AURA: TrackedUnits<20> = TrackedUnits::new();
extern "C" fn forget(unit: u32) {
    AURA.forget(unit)
}
pub fn install() {
    if !AURA.bind(crate::STYLE_ID, forget) {
        forge::log::prelude::warn!("Hammer: particle release unavailable");
    }
}
pub fn stop(slot: usize) {
    unsafe { AURA.stop_slots(4 * slot..4 * slot + 4) }
}
pub unsafe fn charge(a: u32, slot: usize, level: u8) {
    unsafe {
        if !hunter::in_displayed_area(a) {
            return;
        }
        let Some(parent) = particle::parent(a) else {
            return;
        };
        let anchor = Anchor::Joint {
            parent,
            joint: 2,
            offset: None,
        };
        if level == 0 {
            stop(slot);
            AURA.emit_layers(&PARTICLES, 21, anchor, u32::MAX, 4 * slot);
        } else {
            PARTICLES.emit(21 + usize::from(level), anchor);
        }
    }
}
pub unsafe fn sound(a: u32, cue: u8) {
    unsafe { BANKS[if cue == 0 { 0 } else { 2 }].play(a, cue) }
}
pub unsafe fn impact(a: u32, kind: u16, selector: u16) {
    unsafe {
        if kind == 6 && !matches!(selector, 2 | 4) {
            if !hunter::in_displayed_area(a) {
                return;
            }
            if let Some(parent) = particle::parent(a) {
                let route = if selector >= 7 {
                    selector - 1
                } else {
                    selector
                };
                // 811E3B66 and 811E41CC bind these 4024 layers to node 10.
                PARTICLES.emit(
                    usize::from(route),
                    Anchor::Joint {
                        parent,
                        joint: 2,
                        offset: None,
                    },
                );
            }
            return;
        }
        emit(
            a,
            effects::MotionEvent {
                kind,
                selector,
                bank: if kind == 6 { 4024 } else { 4035 },
                node: 21,
                mode: 3,
                offset: [0.; 3],
                frame: 0.,
            },
        )
    }
}
unsafe fn emit(a: u32, e: effects::MotionEvent) {
    unsafe {
        if !hunter::in_displayed_area(a) {
            return;
        }
        let mut point = match e.node {
            0 | 1 => particle::world_offset(a, e.offset).0,
            5 | 8 | 14 => {
                let joint = match e.node {
                    5 => 16,
                    8 => 19,
                    _ => 8,
                };
                let Some(m) = particle::joint_matrix(a, joint) else {
                    return;
                };
                particle::transform_offset(&read(m, 0), e.offset)
            }
            21 => {
                let mut offset = e.offset;
                offset[2] += 200.;
                particle::world_offset(a, offset).0
            }
            _ => return,
        };
        let Some((floor, water)) = particle::ground_heights(a, point) else {
            return;
        };
        point[1] = water.unwrap_or(floor);
        let route = match e.kind {
            6 => [0, 1, 2, 3, 4, 5, 7, 8]
                .iter()
                .position(|&v| v == e.selector),
            5 => [0, 7, 10, 11, 12]
                .iter()
                .position(|&v| v == e.selector)
                .map(|n| n + if water.is_some() { 13 } else { 8 }),
            1 => Some(if water.is_some() {
                point[1] += 5.;
                18
            } else if e.bank == 7 {
                20
            } else {
                19
            }),
            _ => None,
        };
        if let Some(route) = route {
            let yaw = read::<u16>(a, 4076);
            PARTICLES.emit(
                route,
                Anchor::World(
                    point,
                    if e.mode == 4 {
                        yaw.wrapping_add(0x4000)
                    } else {
                        yaw
                    },
                ),
            );
        }
    }
}

#[derive(Default)]
pub struct Playback {
    audio: Clock,
    particles: effects::MotionClock,
}
impl Playback {
    pub unsafe fn seek(&mut self, a: u32, clip: u16, start: f32) {
        self.particles.seek(clip, start);
        unsafe { update(&mut self.audio, a, Some(clip), start, Some(start)) }
    }
    pub unsafe fn tick(&mut self, a: u32, clip: Option<u16>, sample: MotionFrame) {
        unsafe {
            update(&mut self.audio, a, clip, sample.frame, None);
            let Some(clip) = clip else {
                self.particles.seek(0, 0.);
                return;
            };
            for e in self.particles.advance(ROWS, clip, sample) {
                emit(a, e);
            }
        }
    }
}

/// Keep GU's blunt hit pipeline, but use the source timing, actual KO,
/// hitstop and private radius variant. The optional STA1 service is the
/// same one used by other Frontier weapons.
pub unsafe fn strike(a: u32, id: u16, frame: f32, late: f32, slot: usize) {
    let local = slot == 0;
    let Some(row) = program::hit(id) else { return };
    let Some(window) = combat::HitWindow::new(row.start, row.length, frame, late) else {
        return;
    };
    let base = match row.shape {
        3 => 0,
        4 => 3,
        26 => 6,
        37 => 9,
        _ => return,
    };
    let Some(shape) = (unsafe { SHAPES[base + usize::from(Snapshot::azure(a))].load() }) else {
        return;
    };
    let attack = Attack {
        template: if id == 34 { 5 } else { 1 },
        power: row.power,
        delay: window.delay,
        duration: window.duration,
        flags: 7
            | Attack::NO_MOUNT
            | if row.shape == 3 {
                Attack::DEFLECTABLE
            } else {
                0
            },
        shape: shape.as_raw(),
        no_sharpness_cost: 0,
    };
    if local {
        crate::battle::FINISHER.store(0, core::sync::atomic::Ordering::Relaxed);
        crate::battle::row(id)
    }
    unsafe {
        let stop = combat::attacker_hitstop(row.stop);
        // STA1 stores HDP+34 as signed. Only SDT 259 exceeds 127.
        // Preserve the SDK cap: GU 17AF94 also reads signed contact+86.
        let hit = a + action::melee::BLADE_CONTACT_OFFSETS[0];
        let before = read::<u16>(hit, 52);
        if !action::stun::submit_with_hitstop(a, &attack, row.stun, stop) {
            attack.submit_with_hitstop(a, stop);
        } else if local
            && id == 259
            && row.stun == 130
            && read::<u32>(hit, 12) == a
            && read::<u8>(hit, 86) == 127
            && read::<u32>(hit, 132) == shape.as_raw()
            && read::<u16>(hit, 52) != before
        {
            crate::battle::FINISHER.store(
                u32::from(read::<u16>(hit, 52)) + 1,
                core::sync::atomic::Ordering::Relaxed,
            );
        }
    }
    if local {
        crate::battle::row(0)
    }
}
