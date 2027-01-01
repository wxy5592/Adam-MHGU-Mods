//! One entry per E. Slots are permanent on the wire and in FSK1.
//! No peer-supplied joint number, pointer or resource path may reach GU.
use crate::skills::{MENU, kougeki, kouryu, katsu, futai, garou, lion, makunashi, moushin, reflect, shifuku, thunder};
use mhgu_sdk::weapon::style::movement;

pub(super) struct State {
    pub read: unsafe fn(u32) -> usize,
    pub play: unsafe fn(u32, usize, bool),
    pub first: [f32; 3],
    pub period: [f32; 3],
}
pub(super) struct Point {
    pub code: u8,
    pub play: unsafe fn(u32, &[f32; 3]),
}
pub(super) struct Pulse {
    pub variants: u16,
    pub play: unsafe fn(u32, u16),
}
pub(super) struct Entry {
    pub effect: u16,
    pub slot: u8,
    pub hud: bool,
    pub state: Option<State>,
    pub points: &'static [Point],
    pub joint: Option<Pulse>,
    pub flash: Option<Pulse>,
}
impl Entry {
    const fn new(effect: u16, slot: u8) -> Self {
        Self {
            effect,
            slot,
            hud: false,
            state: None,
            points: &[],
            joint: None,
            flash: None,
        }
    }
}

pub(super) const ENTRIES: &[Entry] = &[
    Entry {
        state: Some(State {
            read: crate::skills::hiden::axe::level,
            play: |a, _, _| unsafe { crate::skills::hiden::axe::play(a, 1) },
            first: [26.; 3],
            period: [26.; 3],
        }),
        joint: Some(Pulse { variants: 1, play: crate::skills::hiden::axe::play }),
        ..Entry::new(506, 8)
    },
    Entry {
        joint: Some(Pulse { variants: 1, play: crate::skills::hiden::magnet::play }),
        ..Entry::new(530, 9)
    },
    Entry {
        joint: Some(Pulse { variants: 1, play: crate::skills::hiden::great::play }),
        ..Entry::new(313, 10)
    },
    Entry {
        joint: Some(Pulse { variants: 1, play: crate::skills::hiden::hammer::play }),
        ..Entry::new(321, 11)
    },
    Entry {
        joint: Some(Pulse { variants: 1, play: crate::skills::hiden::lance::play }),
        ..Entry::new(329, 12)
    },
    Entry {
        state: Some(State {
            read: kougeki::level,
            // A separate pulse carries every success, even if already capped.
            play: |a, stage, rise| if !rise && stage <= 2 {
                unsafe { kougeki::play(a, if stage == 2 { 3 } else { 1 }) }
            },
            first: [2.; 3],
            period: [10.; 3],
        }),
        joint: Some(Pulse { variants: 3, play: |a, v| if v != 1 {unsafe{kougeki::play(a,v)}} }),
        ..Entry::new(502, 13)
    },
    Entry {
        joint: Some(Pulse { variants: 1, play: kouryu::restore_fx }),
        points: &[
            Point { code: 6, play: kouryu::burst },
            Point { code: 7, play: |a,p| unsafe {reflect::fx::impact(a,p)} },
        ],
        ..Entry::new(480, 14)
    },
    Entry {
        points: &[Point { code: 8, play: crate::skills::adapt::impact }],
        ..Entry::new(463, 15)
    },
    Entry {
        state: Some(State {
            read: shifuku::level,
            play: |a, _, _| unsafe { shifuku::fx::play(a, 4) },
            first: [60.; 3],
            period: [60.; 3],
        }),
        joint: Some(Pulse { variants: 4, play: shifuku::fx::play }),
        flash: Some(Pulse { variants: 5, play: shifuku::fx::restore }),
        ..Entry::new(514, 16)
    },
    Entry {
        state: Some(State {
            read: makunashi::stage,
            play: makunashi::play,
            first: [32., 42., 32.],
            period: [32., 42., 32.],
        }),
        points: &[Point { code: 9, play: |a, p| unsafe { garou::impact(a, p) } }],
        ..Entry::new(520, 17)
    },
    Entry {
        joint: Some(Pulse { variants: 2, play: crate::skills::vampire::play }),
        ..Entry::new(461, 18)
    },
    Entry {
        joint: Some(Pulse { variants: 1, play: crate::skills::ranged_fx::blue }),
        ..Entry::new(454, 19)
    },
    Entry {
        state: Some(State {
            read: |a| crate::skills::gap::active_for(a) as usize,
            play: |a, stage, rise| if stage == 1 { unsafe { crate::skills::ranged_fx::gap(a, rise) } },
            first: [58.; 3],
            period: [60.; 3],
        }),
        points: &[Point { code: 10, play: crate::skills::ranged_fx::peer_impact }],
        ..Entry::new(523, 20)
    },
    // HUD uses the gameplay snapshot, never a second visual packet.
    Entry { hud: true, ..Entry::new(517, 7) },
    Entry {
        joint: Some(Pulse { variants: 5, play: katsu::fx::play }),
        ..Entry::new(459, 6)
    },
    Entry {
        points: &[Point {
            code: 3,
            play: |a, p| unsafe { garou::impact(a, p) },
        }],
        ..Entry::new(garou::SKILL.effect_id, 0)
    },
    Entry {
        points: &[
            Point {
                code: 1,
                play: |a, p| unsafe { reflect::fx::emit(a, p, movement::yaw(a)) },
            },
            Point {
                code: 5,
                play: |a, p| unsafe { reflect::fx::setsuna(a, p, movement::yaw(a)) },
            },
            Point {
                code: 2,
                play: |a, p| unsafe { reflect::fx::impact(a, p) },
            },
        ],
        ..Entry::new(reflect::SKILL.effect_id, 1)
    },
    Entry {
        points: &[Point {
            code: 4,
            play: |a, p| unsafe { garou::impact(a, p) },
        }],
        ..Entry::new(futai::SKILL.effect_id, 3)
    },
    Entry {
        state: Some(State {
            read: thunder::level,
            play: |a, v, rise| unsafe { thunder::fx::emit(a, v, rise) },
            first: [8.; 3],
            period: [8.; 3],
        }),
        ..Entry::new(thunder::SKILL.effect_id, 4)
    },
    Entry {
        state: Some(State {
            read: moushin::level,
            play: |a, v, rise| unsafe { moushin::fx::emit(a, v, rise) },
            first: [60., 40., 40.],
            period: [60., 40., 40.],
        }),
        ..Entry::new(moushin::SKILL.effect_id, 5)
    },
    Entry {
        state: Some(State {
            read: lion::level,
            play: |a, v, rise| unsafe { lion::fx::emit(a, v, rise) },
            first: [38.; 3],
            period: [30.; 3],
        }),
        ..Entry::new(lion::SKILL.effect_id, 2)
    },
];

const _: () = {
    let mut ids = [false; 1024];
    let mut slots = [false; 256];
    let mut points = [false; 68];
    let mut i = 0;
    while i < ENTRIES.len() {
        let e = &ENTRIES[i];
        assert!(
            e.effect > 0 && e.effect < 1024 && !ids[e.effect as usize],
            "invalid FX effect"
        );
        assert!(!slots[e.slot as usize], "duplicate FX slot");
        ids[e.effect as usize] = true;
        slots[e.slot as usize] = true;
        let mut k = 0;
        while k < MENU.len() && MENU[k].effect_id != e.effect {
            k += 1;
        }
        let mut weapon = false;
        if matches!(e.effect, 313 | 321 | 329 | 506 | 530) {
            let mut h = 0;
            while h < crate::skills::HIDDEN.len() {
                if crate::skills::HIDDEN[h].effect_id == e.effect {
                    weapon = true;
                    break;
                }
                h += 1;
            }
        }
        assert!(k < MENU.len() || weapon, "FX owner must have a menu setting");
        if let Some(s) = &e.state {
            let mut j = 0;
            while j < 3 {
                assert!(s.first[j] > 0. && s.first[j].is_finite() && s.period[j] > 0. && s.period[j].is_finite());
                j += 1;
            }
        }
        if let Some(p) = &e.joint {
            assert!(p.variants > 0 && p.variants <= 4096);
        }
        if let Some(p) = &e.flash {
            assert!(p.variants > 0 && p.variants <= 4096);
        }
        assert!(
            e.hud || e.state.is_some() || e.joint.is_some() || e.flash.is_some() || !e.points.is_empty()
        );
        let mut j = 0;
        while j < e.points.len() {
            let c = e.points[j].code as usize;
            assert!(
                c > 0 && c < points.len() && !points[c],
                "invalid FX point code"
            );
            points[c] = true;
            j += 1;
        }
        i += 1;
    }
};
