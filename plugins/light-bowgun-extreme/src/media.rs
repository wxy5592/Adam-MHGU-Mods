use mhfz_sdk::sound::Clock;

use mhgu_sdk::weapon::style::{
    feedback::PadBank,
    sound::{Bank, ContactSound, contact},
};

static BANKS: [Bank; 5] = [
    Bank::new(c"sound\\se\\pl\\frontier_lbg\\blade"),
    Bank::new(c"sound\\se\\pl\\frontier_lbg\\common"),
    Bank::new(c"sound\\se\\pl\\frontier_lbg\\weapon"),
    Bank::new(cr"sound\se\pl\frontier_lbg\voice_m"),
    Bank::new(cr"sound\se\pl\frontier_lbg\voice_f"),
];
pub(crate) static PAD: PadBank = PadBank::new(c"sound\\se\\pl\\frontier_lbg\\feedback");

const TRACKS: &[u8] = include_bytes!("../target/assets/frontier_lbg_sound.flse");

pub(super) unsafe fn preload() {
    unsafe {
        BLADE.preload();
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
use mhfz_sdk::{combat, effects};
use mhgu_sdk::{
    combat::collision::CachedHitShape,
    weapon::style::{
        action::{
            MotionFrame,
            melee::{DamageKind, MonsterReaction, Strike, StrikePower},
        },
        hunter,
        particle::{self, Anchor},
    },
};

const ROWS: &[[u8; 18]] = include_bytes!("../target/assets/effects/motion_fx.bin")
    .as_chunks::<18>()
    .0;
static PARTICLES: particle::Bank = particle::Bank::new(
    cr"effect\frontier_lbg\particles",
    include_bytes!("../target/assets/effects/routes.bin"),
);
static BLADE: CachedHitShape = CachedHitShape::new(cr"player\hit\frontier_lbg\blade_8");

#[derive(Default)]
pub struct Playback {
    audio: Clock,
    particles: effects::MotionClock,
    warned: bool,
}
impl Playback {
    pub unsafe fn seek(&mut self, a: u32, clip: u16, start: f32) {
        self.warned = false;
        self.particles.seek(clip, start);
        unsafe {
            update(&mut self.audio, a, Some(clip), start, Some(start));
        }
    }
    // Vita 811DCB30, +790: issue request 4003:15 once per eligible recoil.
    // 817C78FE uses the local scope state. GU cUIOQuestScope (61E20C)
    // queries w06 vtable +456 (2A1C48) for its live scope flag.
    pub unsafe fn cue_just(&mut self, a: u32, window: program::Window, frame: f32) {
        let (start, end) = window.bounds(program::Key::Shoot);
        if self.warned || !(start - 20. ..end).contains(&frame) {
            return;
        }
        self.warned = true;
        unsafe {
            if !hunter::in_displayed_area(a) {
                return;
            }
            if let Some(parent) = particle::parent(a) {
                let (joint, offset) = if read::<u8>(a, 10006) != 0 {
                    // FZ joint 14, 824EA134
                    (8, Some([0., 0., -300.]))
                } else {
                    (12, None) // FZ joint 18
                };
                PARTICLES.emit(
                    4,
                    Anchor::JointPose {
                        parent,
                        joint,
                        offset,
                    },
                );
            }
        }
    }
    pub unsafe fn tick(&mut self, a: u32, clip: Option<u16>, sample: MotionFrame) {
        unsafe {
            update(&mut self.audio, a, clip, sample.frame, None);
            let Some(clip) = clip else {
                self.particles.seek(0, 0.);
                return;
            };
            for e in self.particles.advance(ROWS, clip, sample) {
                if !hunter::in_displayed_area(a) {
                    continue;
                }
                let yaw = read::<u16>(a, 4076);
                let mut point = match e.node {
                    0 => particle::world_offset(a, e.offset).0,
                    5 | 8 => {
                        let joint = if e.node == 5 { 16 } else { 19 };
                        let Some(m) = particle::joint_matrix(a, joint) else {
                            continue;
                        };
                        particle::transform_offset(&read(m, 0), e.offset)
                    }
                    _ => continue,
                };
                let Some((floor, water)) = particle::ground_heights(a, point) else {
                    continue;
                };
                point[1] = water.unwrap_or(floor);
                let route = match (e.kind, water.is_some()) {
                    (5, false) => 2,
                    (5, true) => 3,
                    (1, true) => {
                        point[1] += 5.;
                        5
                    }
                    (1, false) if e.bank == 7 => 7,
                    (1, false) => 6,
                    _ => continue,
                };
                let turn = if e.mode == 4 {
                    yaw.wrapping_add(0x4000)
                } else {
                    yaw
                };
                PARTICLES.emit(route, Anchor::World(point, turn));
            }
        }
    }
}

pub unsafe fn muzzle(actor: u32, perfect: bool) {
    unsafe {
        if !hunter::in_displayed_area(actor) {
            return;
        }
        if let Some(parent) = particle::parent(actor) {
            PARTICLES.emit(
                usize::from(perfect),
                Anchor::JointPose {
                    parent,
                    joint: 8,
                    offset: Some([10., -10., -87.]),
                },
            );
        }
        BANKS[0].play(actor, 1);
    }
}

pub unsafe fn bash(actor: u32, id: u16, frame: f32, late: f32) {
    let Some((start, len, power, stop)) = program::strike(id) else {
        return;
    };
    let Some(window) = combat::HitWindow::new(start, len, frame, late) else {
        return;
    };
    let Some(shape) = (unsafe { BLADE.load() }) else {
        return;
    };
    Strike {
        delay: window.delay,
        duration: window.duration,
        power: StrikePower {
            motion: power,
            bonus: 0,
        },
        damage: DamageKind::Slash,
        stun: 0,
        hitstop: combat::attacker_hitstop(stop),
        deflectable: false,
        reaction: MonsterReaction::Native,
    }
    .submit(actor, &shape);
}
