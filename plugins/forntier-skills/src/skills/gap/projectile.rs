//! Use the shot itself, never the hunter's current selection. Derive the
//! narrower band from the live GU window without editing the projectile.
use super::Owner;
use crate::skills::{buildup::attacker, equipment};

unsafe fn read<T: Copy>(addr: u32, offset: u32) -> T {
    unsafe { ((addr + offset) as *const T).read() }
}

unsafe fn extended(actor: u32) -> bool {
    let lookup: unsafe extern "C" fn(u32, u32) -> u32 =
        unsafe { core::mem::transmute(forge::mem::text_addr() + 0x2864c4) };
    [136, 277, 295]
        .into_iter()
        .any(|id| unsafe { lookup(actor, id) != 0 })
}

// GU returns shot parameters in s0. Pass the bits across the soft-float ABI.
#[unsafe(naked)]
unsafe extern "C" fn param(_shot: u32, _key: u32, _row: i32, _query: u32) -> u32 {
    core::arch::naked_asm!(
        "push {{r4,lr}}",
        "mov r4,#0",
        "vmov s0,r4",
        "blx r3",
        "vmov r0,s0",
        "pop {{r4,pc}}",
    )
}

// Each (length, total) is (boundary[1]-boundary[0], boundary[3]-boundary[0]).
// PC 0xA70 +20 HBG, +8 LBG. Row order: normal, pierce, sticky, impact.
const HEAVY: [(u8, u8); 10] = [
    (5, 13),
    (6, 15),
    (7, 17),
    (3, 9),
    (4, 11),
    (6, 14),
    (1, 5),
    (2, 6),
    (2, 7),
    (3, 7),
];
const LIGHT: [(u8, u8); 10] = [
    (6, 9),
    (8, 11),
    (10, 13),
    (4, 6),
    (6, 8),
    (10, 12),
    (2, 3),
    (3, 4),
    (4, 5),
    (4, 7),
];

pub(super) struct Shot {
    pub(super) owner: Owner,
    pub(super) precise: bool,
    shell: u32,
    power: u16,
    scale: f32,
}

impl Shot {
    // 8114A5B8 first multiplies the hit's physical power by the weapon
    // coefficient, then multiplies by a single-precision correction and truncates.
    pub(super) fn points(&self) -> u32 {
        if !self.precise {
            return 0;
        }
        let weapon = if self.owner.raw == 10 { 4 } else { 3 };
        ((u32::from(self.power) * weapon) as f32 * self.scale) as u32
    }

    pub(super) unsafe fn extra(&self) -> u16 {
        // On an extreme LBG day, replace the normal day band with the
        // precise day band. Both use the same pre-rounding power.
        if self.owner.raw == 6
            && let Some(power) = mhfz_sdk::flavor::light::DayBand::precise(self.shell, self.power)
        {
            return power.saturating_sub(self.power);
        }
        // 46C724 / 4793CC round down after the distance multiplier. Retain
        // fractions here: an ordinary 13 power shot rounds to 19 before E523
        // but (13 * 1.50) * (1.60 / 1.50) = 20.8 before final truncation.
        let original = unsafe {
            if self.owner.raw == 10 {
                let actor = self.owner.actor;
                let check: unsafe extern "C" fn(u32, u32, u32, u32) -> u32 =
                    core::mem::transmute(read::<u32>(read(actor, 0), 432));
                let rate = if check(actor, 0, 0, 512) == 1 {
                    1.75
                } else if check(actor, 0, 0x4000, 0) == 1 {
                    1.70
                } else {
                    1.50
                };
                f32::from(read::<i16>(self.shell, 5632)) * rate
            } else {
                let rate = if read::<u8>(self.shell, 5613) & 0x20 != 0 {
                    1.75
                } else if read::<u8>(self.shell, 5611) & 0x40 != 0 {
                    1.70
                } else {
                    1.50
                };
                read::<f32>(self.shell, 5556) * rate
            }
        };
        // Preserve HXE1 edits and pierce falloff if the live motion differs.
        let current = if original as u16 == self.power {
            original
        } else {
            f32::from(self.power)
        };
        let ratio = if self.owner.raw == 4 {
            2.14 / 2.00
        } else {
            1.60 / 1.50
        };
        ((current * ratio) as u16)
            .min(700)
            .saturating_sub(self.power)
    }

    unsafe fn gun(&mut self, setup: u32, id: u8, age: f32) -> Option<()> {
        let row = match id {
            0..=5 => id,
            6..=8 => 9,
            9..=11 => id - 3,
            43 | 67 => 0,
            45 | 46 => 2,
            84..=86 => id - 84,
            _ => return None,
        };
        let query: unsafe extern "C" fn(u32, u32, i32) -> i32 =
            unsafe { core::mem::transmute(forge::mem::text_addr() + 0x4a30dc) };
        let value = |key| unsafe { query(self.shell, key, -1) as i16 };
        let mut start = value(6);
        let mut width = value(7);
        if start < 0 || width <= 0 {
            return None;
        }
        // 84/2 keeps GU IDs 6–8. Only the paired-weapons conversion supplies
        // this critical window. Never turn ordinary pellets into impact shots.
        if row == 9 && (start != 0 || width != 14 || unsafe { read::<u32>(setup, 16) } != 0) {
            return None;
        }
        if unsafe { extended(self.owner.actor) } {
            width = width.saturating_add(value(11).max(0));
        }
        if unsafe { read::<u8>(setup, 44) } & 2 != 0 {
            width = width.saturating_add(start);
            start = 0;
        }
        let heavy = self.owner.raw == 4;
        let (n, d) = if heavy { HEAVY } else { LIGHT }[usize::from(row)];
        let elapsed = age - f32::from(start);
        // GU 4706B8 advances at >= (unlike 47B34C's strict >).
        self.precise = elapsed >= 0. && elapsed * f32::from(d) < f32::from(width) * f32::from(n);
        self.scale = match id {
            3..=5 if heavy => [0.40, 0.35, 0.35][usize::from(id - 3)],
            3..=5 => [0.35, 0.30, 0.25][usize::from(id - 3)],
            6..=8 if heavy => [0.45, 0.40, 0.40][usize::from(id - 6)],
            6..=8 => [0.40, 0.30, 0.30][usize::from(id - 6)],
            _ => 1.,
        };
        Some(())
    }

    unsafe fn arrow(&mut self, setup: u32, id: u8, age: f32) -> Option<()> {
        // PC 0x660 +332. GU w10 uses seven rapid, three spread and five
        // piercing projectile rows. Match arrow families rather than raw IDs.
        let (n, d) = match id {
            0..=6 => (3., 5.),
            7..=9 => (5., 7.),
            10..=14 => (6., 8.),
            _ => return None,
        };
        let base = forge::mem::text_addr();
        let value = |key| unsafe { f32::from_bits(param(self.shell, key, -1, base + 0x4a3164)) };
        let (mut start, mut end) = (value(6), value(7));
        if unsafe { extended(self.owner.actor) } {
            start += value(12);
            end += value(11);
        }
        if unsafe { read::<u8>(setup, 18) } & 2 != 0 {
            start = 0.;
        }
        if unsafe { read::<u8>(setup, 16) } == 2 {
            let speed = f32::from_bits(unsafe { param(self.shell, 3, -1, base + 0x4a2ed0) });
            if !(speed > 0. && speed.is_finite()) {
                return None;
            }
            start /= speed;
            end /= speed;
        }
        if !(start >= 0. && end.is_finite() && end > start) {
            return None;
        }
        self.precise = age > start && (age - start) * d <= (end - start) * n;
        self.scale = match id {
            10 | 11 => 0.50,
            12..=14 => 0.45,
            _ => 1.,
        };
        Some(())
    }
}

pub(super) unsafe fn shot(contact: u32) -> Option<Shot> {
    unsafe {
        if read::<u8>(contact, 16) != 2
            || read::<u8>(contact, 58) == 29
            || read::<u32>(contact, 48) & 0x18000 != 0
        {
            return None;
        }
        let owner = super::owner(attacker(contact)?)?;
        let arrow = owner.raw == 10;
        let setup = equipment::setup(owner.actor, contact, if arrow { 52 } else { 42 })?;
        let shell = read::<u32>(contact, 12);
        let power = read::<i16>(contact, 56);
        let age = read::<f32>(shell, 4984);
        if power <= 0 || !age.is_finite() || age < 0. {
            return None;
        }
        let mut shot = Shot {
            owner,
            precise: false,
            shell,
            power: power as u16,
            scale: 1.,
        };
        let id = read::<u8>(setup, 8);
        if arrow {
            shot.arrow(setup, id, age)?;
        } else {
            shot.gun(setup, id, age)?;
        }
        shot.precise &= read::<u8>(contact, 82) == 12;
        Some(shot)
    }
}
