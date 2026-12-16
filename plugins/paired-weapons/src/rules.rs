pub const DB: u32 = 11;
pub const TONFA: u32 = 0x10011;
pub const LEFT: u32 = 1;
pub const RIGHT: u32 = 2;
pub extern "C" fn saves_sharpness(kind: u32) -> bool {
    matches!(kind, DB | TONFA)
}
pub fn capacity(rank: u32, bonus: u32) -> i32 {
    150 + 25 * (rank + bonus).min(12) as i32
}
pub fn sync(points: i32, limit: i32, before: i32, after: i32) -> i32 {
    (points + (after - before)).clamp(0, limit)
}
pub fn hand(mask: u32, primary: u32, main: i32, other: i32) -> i32 {
    if mask == primary {
        main
    } else if mask == LEFT || mask == RIGHT {
        other
    } else {
        (main + other) / 2
    }
}
pub fn grade(mask: u32, primary: u32, a: u32, b: u32) -> u32 {
    if mask == primary {
        a
    } else if mask == LEFT || mask == RIGHT {
        b
    } else {
        a.max(b)
    }
}

pub const ELEMENTS: u32 = 0x2f0;
pub const STATUS: u32 = 0x20007;
// Native GU uses one shared magnitude for all damage flags. Keep each
// weapon's values until the contacted part and sharpness grades are known.
pub const AILMENTS: [(u32, u32); 4] = [(1, 11), (2, 12), (4, 13), (0x20000, 15)];

#[derive(Clone, Copy, Default)]
pub struct Channels {
    pub flags: [u32; 4],
    pub values: [u16; 4],
    pub both: bool,
}

impl Channels {
    fn element_divisor(&self) -> u16 {
        if self.both { 2 } else { 1 }
    }

    pub fn status_value(&self, flag: u32) -> u16 {
        let mut n = 0u16;
        for i in 0..4 {
            if self.flags[i] & flag != 0 {
                n = n.saturating_add(self.values[i]);
            }
        }
        // Sum successful rolls of the same type first, then truncate once.
        if self.both {
            (u32::from(n) * 7 / 10) as u16
        } else {
            n
        }
    }

    pub fn native(&self) -> (u32, u16) {
        let elements = self.flags.iter().fold(0, |a, b| a | b) & ELEMENTS;
        for bits in self.flags {
            let flag = bits & STATUS;
            if flag != 0 {
                let n = self.status_value(flag);
                if n != 0 {
                    return (elements | flag, n);
                }
            }
        }
        let n = if elements == 0 {
            0
        } else {
            *self.values.iter().max().unwrap_or(&0)
        };
        (elements, n)
    }

    pub fn element_ratio(&self, zones: [u8; 5], sharp: [f32; 2], base: f32) -> f32 {
        let (mask, n) = self.native();
        let zone = |bits: u32| {
            [16, 32, 512, 64, 128]
                .iter()
                .zip(zones)
                .filter(|(bit, _)| bits & **bit != 0)
                .map(|(_, v)| f32::from(v))
                .sum::<f32>()
        };
        let normal = zone(mask) * f32::from(n) * base;
        if normal <= 0. {
            return 0.;
        }
        let mut total = 0.;
        for i in 0..4 {
            total += zone(self.flags[i]) * f32::from(self.values[i]) * sharp[i % 2];
        }
        total / (f32::from(self.element_divisor()) * normal)
    }
}
