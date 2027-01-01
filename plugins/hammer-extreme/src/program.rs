//! w02 table. Only the two public sprint actions and network variants need extra slots.
use mhfz_sdk::action::{BranchRules, Cursor, Step};
use mhgu_sdk::weapon::style::action::Actions;

const DATA: &[u8] = include_bytes!("../target/assets/hammer.fhma");
const fn half(at: usize) -> u16 {
    u16::from_le_bytes([DATA[at], DATA[at + 1]])
}
const fn word(at: usize) -> usize {
    (half(at) as usize) | ((half(at + 2) as usize) << 16)
}

pub const SPRINT: u8 = 64;
pub const BRAKE: u8 = 65;
pub const ACTIONS: Actions = {
    assert!(word(0) == u32::from_le_bytes(*b"FHMA") as usize);
    assert!(half(4) == 2 && half(6) == 57 && word(8) == 271);
    let mut a = Actions::new(1);
    let mut i = 1;
    while i < 57 {
        if i != 5 && i != 9 {
            a = a.with(i);
        }
        i += 1;
    }
    a.with(SPRINT)
        .with(BRAKE)
        .with(108)
        .with(131)
        .with(143)
        .with(144)
};
pub const fn source(id: u8) -> u8 {
    match id {
        108 => 8,
        131 => 31,
        143 | 144 => 43,
        _ => id,
    }
}
pub fn rows(state: u8, field: usize, width: usize) -> &'static [u8] {
    let id = source(state);
    if id >= 57 {
        return &[];
    }
    let p = 16 + 24 * usize::from(id) + field * 8;
    let start = word(p + 4);
    &DATA[start..start + word(p) * width]
}
pub fn step(state: u8, index: u8) -> Option<Step> {
    if matches!(state, SPRINT | BRAKE) {
        return (index == 0).then_some(Step {
            op: if state == SPRINT { 5 } else { 3 },
            clip: if state == SPRINT { 1030 } else { 1031 },
            start: 0,
            blend: 2,
            until: 0,
            loops: 1,
        });
    }
    Step::read(rows(state, 0, 12), index)
}
pub fn cursor(id: u8) -> Cursor {
    // 811E12CE evaluates evade, sprint, primary, secondary, release-secondary,
    // held-charge and release-charge in this order.
    static RULES: BranchRules = BranchRules {
        order: &[0, 1, 2, 3, 4, 5, 6],
        combo_override: None,
        art_commands: 1,
    };
    Cursor::new(id, rows(id, 1, 40), rows(id, 2, 12), &RULES)
}
pub const fn charging(state: u8) -> bool {
    matches!(state, 3 | 4 | 12 | 13 | 14 | 29 | 30 | 33 | 49)
}
pub const fn running(state: u8) -> bool {
    matches!(state, SPRINT | 49)
}

/// 811E1698 (standing/walking) and 811E15D4 (running).
/// The fifth interval returns to the first, it never cycles back up.
pub fn level(ticks: u32, interval: u32) -> u8 {
    match ticks / interval {
        n @ 0..=4 => n as u8,
        _ => 1,
    }
}
pub fn instant(ticks: u32, interval: u32) -> bool {
    level(ticks, interval) >= 2 && ticks % interval <= 6
}
pub fn release(level: u8, moving: bool, sprint: bool) -> u8 {
    if sprint {
        return [51, 52, 53, 54, 55][usize::from(level)];
    }
    if moving {
        [16, 17, 20, 25, 46][usize::from(level)]
    } else {
        [15, 6, 7, 25, 46][usize::from(level)]
    }
}
pub fn spin_finish(turns: u8) -> u8 {
    [43, 143, 144][usize::from(turns.min(2))]
}
pub fn spin_hit(id: u8) -> u16 {
    match id {
        143 => 258,
        144 => 259,
        _ => 216,
    }
}

#[derive(Debug)]
pub struct Hit {
    pub start: u16,
    pub length: u16,
    pub power: u16,
    pub shape: u8,
    pub stop: u8,
    pub stun: u8,
}
pub fn hit(id: u16) -> Option<Hit> {
    if id == 0 || usize::from(id) >= word(8) {
        return None;
    }
    let p = word(12) + 40 * usize::from(id);
    let shape = DATA[p + 16];
    matches!(shape, 3 | 4 | 26 | 37).then(|| Hit {
        start: half(p),
        length: half(p + 2),
        power: half(p + 4),
        shape,
        stop: DATA[p + 29],
        stun: DATA[p + 33],
    })
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn release_boundaries() {
        for d in [24, 27, 30, 36] {
            for t in 0..=d * 7 {
                let n = level(t, d);
                assert_eq!(n, if t < 5 * d { (t / d) as u8 } else { 1 });
                assert_eq!(
                    instant(t, d),
                    (2..=4).any(|i| (d * i..=d * i + 6).contains(&t))
                );
                for state in [
                    release(n, false, false),
                    release(n, true, false),
                    release(n, true, true),
                ] {
                    assert!(ACTIONS.contains(state));
                    assert!(step(state, 0).is_some());
                }
            }
        }
    }
    #[test]
    fn profile() {
        for i in 0..=255 {
            if !ACTIONS.contains(i) {
                continue;
            }
            assert!(step(i, 0).is_some());
            for e in rows(i, 2, 12).chunks_exact(12) {
                let arg = u16::from_le_bytes([e[10], e[11]]);
                if e[8] == 10 && arg != 0 {
                    let hit = hit(arg).unwrap();
                    assert!(hit.length > 0 && hit.power > 0);
                    assert!(hit.start <= 54 && [3, 4, 26, 37].contains(&hit.shape));
                    assert!(hit.stop <= 3 && hit.stun > 0 && hit.stun <= 127);
                }
            }
        }
        assert_eq!(hit(259).unwrap().stun, 130);
        for (i, power) in [10, 70, 160].into_iter().enumerate() {
            assert_eq!(hit(spin_hit(spin_finish(i as u8))).unwrap().power, power);
        }
    }
    #[test]
    fn buffered_branch_and_charge_gate() {
        let mut c = cursor(1);
        c.time.observe(30., 0.);
        assert_eq!(c.branch(4, |_| true), None);
        assert_eq!(c.pending_action(), Some(2));
        c.time.observe(80., 0.);
        assert_eq!(c.branch(0, |_| true), Some(2));
        c.consume_branch();
        assert_eq!(c.branch(0, |_| true), None);
        let mut c = cursor(3);
        assert_eq!(c.branch(64, |_| true), None);
        c.time.step = 1;
        assert_eq!(c.branch(64, |_| true), Some(60));
        assert!(charging(49) && running(49));
    }
}
