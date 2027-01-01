//! FZ w05. All clip times below are authored MOT samples, not render ticks.
use mhfz_sdk::action::{BranchRules, Cursor, Step};
use mhgu_sdk::weapon::style::action::Actions;

const DATA: &[u8] = include_bytes!("../target/assets/light_bowgun.flbg");
const JUST: &[u8; 2056] = include_bytes!("../target/assets/just.bin");
const fn half(b: &[u8], p: usize) -> u16 {
    u16::from_le_bytes([b[p], b[p + 1]])
}
const fn word(b: &[u8], p: usize) -> usize {
    u32::from_le_bytes([b[p], b[p + 1], b[p + 2], b[p + 3]]) as usize
}
const fn power(p: usize) -> f32 {
    f32::from_bits(word(JUST, p) as u32)
}

pub const LOAD: u8 = 5;
pub const EMPTY: u8 = 8;
pub const BASH: u8 = 9;
// These are private GU slots. FZ's J side steps are common 153/154,
// then 165/166, not the unrelated w05 records numbered 42/43.
pub const LEFT: u8 = 42;
pub const RIGHT: u8 = 43;
pub const DASH_LOAD: u8 = 44;
pub const BACK: u8 = 45;
pub const SLIDE: u8 = 47;
pub const LONG_SLIDE: u8 = 48;
pub const FINISH: u8 = 49;
pub const DODGE: u8 = 50;
pub const RECOVERY: u8 = 52;
pub const SPRINT: u8 = 66;
pub const BRAKE: u8 = 67;
// Unique private action identifiers preserve shot type and perfect status on
// remote playback, without using GU's four w06 chamber bits.
pub const PERFECT: u8 = 68;
pub const SECOND: u8 = 74;
pub const ACTIONS: Actions = {
    assert!(word(DATA, 0) == u32::from_le_bytes(*b"FLBG") as usize);
    assert!(half(DATA, 4) == 2 && half(DATA, 6) == 66);
    let mut a = Actions::new(3);
    let mut n = 3;
    while n <= 127 {
        if matches!(n,5|8|9|17|18|25..=27|42..=45|47..=52|66..=127) {
            a = a.with(n)
        }
        n += 1;
    }
    a
};

pub fn source(id: u8) -> u8 {
    match id {
        68..=70 => 25 + (id - 68),
        71..=73 => 49 + (id - 71),
        74..=75 => LEFT + (id - SECOND),
        76..=81 => 25 + (id - 76) % 3,
        _ => id,
    }
}
pub fn perfect(id: u8) -> bool {
    (PERFECT..SECOND).contains(&id) || (79..=81).contains(&id)
}
pub fn next_slot(current: u8, next: u8) -> u8 {
    match next {
        25..=27 if current == next => 76 + next - 25,
        68..=70 if current == next => 79 + next - 68,
        _ => next,
    }
}
pub fn firing(id: u8) -> bool {
    matches!(source(id),25..=27|49..=51)
}
pub fn recoil(id: u8) -> Option<u8> {
    match source(id) {
        v @ 0..=2 => Some(v),
        v @ 25..=27 => Some(v - 25),
        _ => None,
    }
}
// GU 118E534 orders small, medium, large. Vita 824EA16C puts the quick
// 50-frame shot (1405) between 1401 and the longest recoil (1408).
pub fn opening(gu: u8) -> u8 {
    match gu {
        0 => 1,
        1 => 0,
        _ => 2,
    }
}
pub fn shot_power(id: u8) -> f32 {
    let just = power(1920 + if perfect(id) { 64 + 8 } else { 8 });
    match source(id) {
        FINISH => just * power(2048),
        50 | 51 => just * power(2052),
        25..=27 => just,
        _ => 1.,
    }
}

fn rows(state: u8, field: usize, width: usize) -> &'static [u8] {
    if state >= 66 {
        return &[];
    }
    let p = 16 + 24 * usize::from(state) + 8 * field;
    let start = word(DATA, p + 4);
    &DATA[start..start + width * word(DATA, p)]
}
pub fn step(state: u8, index: u8) -> Option<Step> {
    let state = source(state);
    let clip = match state {
        LEFT => 1437,
        RIGHT => 1438,
        BACK => 1436,
        SPRINT => 1030,
        BRAKE => 1031,
        0..=2 | 25..=27 => half(JUST, 320 * usize::from(recoil(state)?) + 6),
        _ => return Step::read(rows(state, 0, 12), index).filter(|s| matches!(s.op, 3..=5)),
    };
    (index == 0).then_some(Step {
        op: if state == SPRINT { 5 } else { 3 },
        clip,
        start: 0,
        blend: if matches!(state, SPRINT | BRAKE) {
            2
        } else {
            0
        },
        until: 0,
        loops: 1,
    })
}
pub fn cursor(state: u8) -> Cursor {
    static RULES: BranchRules = BranchRules {
        order: &[0, 1, 2],
        combo_override: None,
        art_commands: 1,
    };
    let id = source(state);
    if matches!(id, LEFT | RIGHT | BACK) {
        return Cursor::new(state, &[], &[], &RULES);
    }
    Cursor::new(state, rows(id, 1, 40), rows(id, 2, 12), &RULES)
}
pub fn strike(id: u16) -> Option<(u16, u16, u16, u8)> {
    if !matches!(id, 130 | 135 | 137) || usize::from(id) >= word(DATA, 8) {
        return None;
    }
    let p = word(DATA, 12) + 40 * usize::from(id);
    (half(DATA, p + 16) == 8).then(|| {
        (
            half(DATA, p),
            half(DATA, p + 2),
            half(DATA, p + 4),
            DATA[p + 29],
        )
    })
}

#[derive(Clone, Copy, Default, PartialEq, Eq, Debug)]
pub enum Key {
    #[default]
    None,
    Shoot,
    Reload,
    Chord,
    Evade,
}
#[derive(Clone, Copy, Default)]
pub struct Press {
    pub key: Key,
    // None is neutral. Some(0) is an intentional forward command.
    pub angle: Option<u16>,
    pub frame: f32,
}
impl Press {
    pub fn side(self) -> Option<u8> {
        match self.angle? {
            0x2000..=0x6000 => Some(1),
            0xa000..=0xe000 => Some(0),
            _ => None,
        }
    }
    fn evade(self) -> Option<u8> {
        match self.angle {
            // GU adaptation: a single back step on neutral or backward.
            // The four diagonals stay in the inclusive FZ side sectors.
            None | Some(0x6001..=0x9fff) => Some(BACK),
            _ => self.side().map(|side| LEFT + side),
        }
    }
}

#[derive(Clone, Copy, Debug, Default)]
pub struct Gauge {
    pub tick: u8,
    pub extended: bool,
    pub perfect: bool,
    pub gap: bool,
}
impl Gauge {
    fn hit(self) -> bool {
        let p = 1920 + 2 * 32;
        let start = word(JUST, p + 16);
        let end = start + word(JUST, p + 20);
        let bonus = if self.gap { 2 } else { 0 };
        self.perfect && (start - bonus..end + bonus).contains(&usize::from(self.tick))
    }
}

#[derive(Clone, Copy, Default)]
pub struct Window {
    pub recoil: u8,
    pub extended: bool,
    pub expert: bool,
    pub gap: bool,
}
impl Window {
    fn row(self, which: usize) -> usize {
        usize::from(self.extended) * 960 + usize::from(self.recoil) * 320 + 40 * which
    }
    pub fn bounds(self, key: Key) -> (f32, f32) {
        let at = self.row(match key {
            Key::Shoot => 2,
            Key::Reload => 5,
            Key::Chord => 7,
            _ => 0,
        });
        (
            f32::from(half(JUST, at + 10)),
            f32::from(half(JUST, at + 18)),
        )
    }
    // 8175CA40 stores motion - (first - lead + 2) at HUD +464. A negative
    // playhead still has full alpha (+470); hold the cursor at the left edge.
    pub fn gauge(self, frame: f32) -> Option<Gauge> {
        let p = 1920 + if self.extended { 3 * 32 } else { 0 };
        let lead = word(JUST, p + 16);
        let count = lead + word(JUST, p + 20) + word(JUST, p + 24);
        let t = frame - self.bounds(Key::Shoot).0 + lead as f32 - 2.;
        (frame >= 0. && t < count as f32 + 1.).then_some(Gauge {
            tick: t.max(0.) as u8,
            extended: self.extended,
            perfect: self.expert,
            gap: self.gap,
        })
    }
    pub fn decide(self, press: Press, loaded: bool) -> Option<u8> {
        let (start, end) = self.bounds(press.key);
        if !(start..end).contains(&press.frame) {
            return None;
        }
        let id = match press.key {
            Key::None => return None,
            Key::Reload => return Some(LOAD),
            Key::Evade => return press.evade(),
            _ if !loaded => return Some(EMPTY),
            Key::Chord => FINISH,
            Key::Shoot => press.side().map_or(25 + self.recoil, |s| DODGE + s),
        };
        Some(if self.gauge(press.frame).is_some_and(Gauge::hit) {
            if id < FINISH {
                PERFECT + self.recoil
            } else {
                71 + id - FINISH
            }
        } else {
            id
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn slot_aliases() {
        for id in [BASH, DASH_LOAD, SLIDE, LONG_SLIDE, RECOVERY] {
            assert!(ACTIONS.contains(id) && !firing(id));
        }
        for id in [25, 26, 27, 68, 69, 70] {
            let alternate = next_slot(id, id);
            assert_ne!(alternate, id);
            assert!(ACTIONS.contains(alternate) && firing(alternate));
            assert_eq!(next_slot(alternate, id), id);
            assert_eq!(shot_power(id), shot_power(alternate));
        }
        for gu in 0..=2 {
            let r = opening(gu);
            let w = Window {
                recoil: r,
                extended: true,
                ..Window::default()
            };
            assert!(w.gauge(w.bounds(Key::Shoot).0).unwrap().extended);
        }
    }
    #[test]
    fn visible_before_cursor_moves() {
        for (recoil, first) in [50., 24., 80.].into_iter().enumerate() {
            for extended in [false, true] {
                let w = Window {
                    recoil: recoil as u8,
                    extended,
                    expert: true,
                    gap: true,
                };
                for rate in [30, 60, 90] {
                    for step in 0..(rate * 2) {
                        let frame = (step * 60) as f32 / rate as f32;
                        let tick = frame - first + 12.;
                        let gauge = w.gauge(frame);
                        if tick >= 37. {
                            assert!(gauge.is_none());
                            continue;
                        }
                        let g = gauge.unwrap();
                        assert_eq!(g.tick, tick.max(0.) as u8);
                        assert_eq!(g.hit(), (14.0..22.0).contains(&tick));
                        assert_eq!(g.extended, extended);
                        assert!(g.perfect && g.gap);
                    }
                }
                assert!(w.gauge(-1.).is_none());
                assert!(w.gauge(f32::NAN).is_none());
            }
        }
    }
    #[test]
    fn rows_and_edges() {
        for (r, start) in [50., 24., 80.].into_iter().enumerate() {
            for extended in [false, true] {
                let w = Window {
                    recoil: r as u8,
                    extended,
                    ..Window::default()
                };
                let end = start + if extended { 24. } else { 16. };
                for (key, angle, want) in [
                    (Key::Shoot, 0, 25 + r as u8),
                    (Key::Shoot, 0x2000, 51),
                    (Key::Shoot, 0xe000, 50),
                    (Key::Chord, 0x4000, FINISH),
                    (Key::Reload, 0, LOAD),
                    (Key::Evade, 0xa000, LEFT),
                    (Key::Evade, 0x6000, RIGHT),
                    (Key::Evade, 0x8000, BACK),
                ] {
                    for (frame, ok) in [
                        (start - 1., false),
                        (start, true),
                        (end - 1., true),
                        (end, false),
                    ] {
                        assert_eq!(
                            w.decide(
                                Press {
                                    key,
                                    angle: Some(angle),
                                    frame
                                },
                                true
                            ),
                            ok.then_some(want)
                        )
                    }
                }
                assert_eq!(
                    w.decide(
                        Press {
                            key: Key::Shoot,
                            angle: None,
                            frame: start
                        },
                        false
                    ),
                    Some(EMPTY)
                );
            }
        }
    }
    #[test]
    fn perfect_counts_and_power() {
        for extended in [false, true] {
            for expert in [false, true] {
                for gap in [false, true] {
                    let w = Window {
                        recoil: 1,
                        extended,
                        expert,
                        gap,
                    };
                    for n in -1..39 {
                        let frame = 24. - 12. + n as f32;
                        assert_eq!(
                            w.gauge(frame).is_some_and(Gauge::hit),
                            expert
                                && if gap {
                                    (14..22).contains(&n)
                                } else {
                                    (16..20).contains(&n)
                                }
                        );
                    }
                }
            }
        }
        for (id, expected) in [
            (25, 1.3),
            (68, 1.4),
            (49, 2.6),
            (71, 2.8),
            (50, 0.78),
            (73, 0.84),
        ] {
            assert!((shot_power(id) - expected).abs() < 0.00001)
        }
    }
    #[test]
    fn all_registered_actions_have_steps_and_single_fire() {
        for n in 0..=255 {
            if !ACTIONS.contains(n) {
                continue;
            }
            // Super rapid groups keep GU's w06 shot motions.
            if n >= 82 {
                assert!(n <= 127 && step(n, 0).is_none());
                continue;
            }
            let s = step(n, 0).unwrap();
            assert!((1000..=1459).contains(&s.clip));
            let mut c = cursor(n);
            let mut shots = 0;
            for frame in 0..200 {
                c.time.frame = frame as f32;
                while let Some((op, _, _)) = c.next_event() {
                    shots += usize::from(op == 10)
                }
            }
            assert_eq!(shots, usize::from(matches!(source(n), 49..=51)));
        }
        assert_eq!(step(48, 1).unwrap().loops, 3);
        assert_eq!(strike(137).unwrap().2, 10);
    }
}
