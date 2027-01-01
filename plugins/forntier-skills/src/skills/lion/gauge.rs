//! Vita 8114AFBE / B0C2 -> 8114AD4A. Table offsets are for decoded PC mhfdat.
const THRESHOLDS: [u32; 4] = [12000, 64000, 200000, 240000]; // C79C84 and C79C74
const CAP: u32 = THRESHOLDS[3];
// FZ w00..w13, mhfdat C79AC0 +24/+28/+32/+36.
const ATTACK: [u32; 14] = [120, 4, 125, 100, 125, 3, 110, 110, 150, 80, 4, 100, 90, 90];
const DODGE: [u32; 14] = [
    16000, 16000, 16000, 16000, 10000, 16000, 10000, 12000, 16000, 16000, 16000, 10000, 12000,
    12000,
];
const SPECIAL: [u32; 14] = [12000, 0, 0, 0, 0, 0, 0, 12000, 0, 0, 0, 0, 12000, 12000];
const TIMED: [u32; 14] = [
    20000, 0, 0, 16000, 16000, 0, 0, 20000, 0, 16000, 0, 16000, 20000, 20000,
];
const SHELL: [f32; 9] = [2., 2., 2., 2.6, 3.4, 4., 4.6, 5.4, 6.];

// The matching-ELF replay observes the live gauge at its tick boundary.
core::arch::global_asm!(".hidden lion_tick");

#[derive(Default)]
#[repr(C)]
pub(super) struct Gauge {
    pub attack: u32,
    pub defense: u32,
    pub stage: usize,
    up: bool,
    pub down: bool,
    flash: u8,
}

impl Gauge {
    // Enter the top band once. Keep the same flash clock as a natural rise.
    pub fn hold_max(&mut self) -> bool {
        let rise = self.stage != 3;
        if rise {
            self.stage = 3;
            self.flash = 20;
        }
        self.attack = CAP;
        self.defense = CAP;
        self.up = false;
        self.down = false;
        rise
    }

    fn add(&mut self, attack: u32, defense: u32) {
        self.attack = CAP.min(self.attack + attack);
        self.defense = CAP.min(self.defense + defense);
        let limit = THRESHOLDS[self.stage];
        self.up |= self.stage < 3 && self.attack >= limit && self.defense >= limit;
    }

    pub fn hit(&mut self, weapon: usize, power: u16, shell: Option<usize>, cluster3: bool) {
        let mut points = ATTACK[weapon] * u32::from(power);
        if let Some(i) = shell {
            points = (points as f32 / SHELL[i]) as u32;
        }
        if cluster3 {
            points *= 5;
        }
        if matches!(weapon, 1 | 5) {
            points = points.max(1500);
        }
        self.add(points, 0);
    }

    pub fn evade(&mut self, weapon: usize, count: u32) {
        self.add(0, DODGE[weapon] * count);
    }

    pub fn guard(&mut self, weapon: usize, timed: bool, special: bool) {
        let amount = if timed && TIMED[weapon] != 0 {
            TIMED[weapon]
        } else if special {
            // GU-only guard points without a Frontier row use GS special guard.
            if SPECIAL[weapon] != 0 {
                SPECIAL[weapon]
            } else {
                SPECIAL[0]
            }
        } else {
            return;
        };
        self.add(0, amount);
    }

    // Promote first if both flags were raised before the same update. Preserve
    // the outstanding demotion until the next tick, as in 8114AD4A.
    #[inline(never)]
    #[unsafe(export_name = "lion_tick")]
    pub fn tick(&mut self, decay: bool) -> Option<bool> {
        let mut rise = false;
        if self.up || self.down {
            if self.up {
                self.up = false;
                self.stage += 1;
                self.flash = 20;
                rise = true;
            } else {
                self.down = false;
                if self.stage == 0 {
                    self.attack = 0;
                    self.defense = 0;
                    return None;
                }
                self.stage -= 1;
            }
            let lower = if self.stage == 0 {
                0
            } else {
                THRESHOLDS[self.stage - 1]
            };
            self.attack = (lower + THRESHOLDS[self.stage]) / 2;
            self.defense = self.attack;
        }
        if decay {
            self.attack = self.attack.saturating_sub(20);
        }
        if self.stage > 0 {
            let floor = THRESHOLDS[self.stage - 1];
            self.down |= self.attack < floor || self.defense < floor;
            self.flash = self.flash.saturating_sub(1);
            if self.flash == 0 {
                self.flash = 15;
                return Some(false);
            }
        }
        rise.then_some(true)
    }
}
