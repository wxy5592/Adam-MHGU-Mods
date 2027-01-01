//! Expand E -> E edges at compile time. The runtime keeps only the grants and
//! required hooks per menu row. Neither depth nor the number of paths affects dispatch.
use super::{CHILD_STATES, NODES, index, levels::ROOTS as MENU};
use mhgu_sdk::weapon::style::{action, hunter};

#[derive(Clone, Copy)]
pub(super) enum Stance {
    // Sheathed/drawn × Thunder × hot area × Gap. Each timed grant has its own axis.
    Sheathed = 0x5555,
    Drawn = 0xaaaa,
    Hot = 0xf0f0,
}

const BOTH: u16 = Stance::Sheathed as u16 | Stance::Drawn as u16;

// 2A6B4C asks about the map before drinks, armor or other protection.
// The ambient heat also grants E027 when E136 has prevented the HP drain.
unsafe fn hot() -> bool {
    unsafe {
        let Some(a) = hunter::local().filter(|&a| super::components::local(a)) else {
            return false;
        };
        let base = forge::mem::text_addr();
        let stage = *((base + 0x18977a0) as *const u32);
        let area = u32::from(*((a + 4180) as *const u8));
        let climate: unsafe extern "C" fn(u32, u32) -> u32 = core::mem::transmute(base + 0x500818);
        stage != 0 && area != 255 && matches!(climate(stage, area), 1 | 2)
    }
}

// Only passive local skills can be conditional. Never poll stance at hook
// installation, or cache a previous hunter across equipment and quest changes.
pub(super) fn matches_stance(states: u16) -> bool {
    if states == BOTH {
        return true;
    }
    let states = if states as u8 != (states >> 8) as u8 && super::gap::charged() {
        (states >> 8) as u8
    } else {
        states as u8
    };
    let states = if states & 15 != states >> 4 && unsafe { hot() } {
        states >> 4
    } else {
        states & 15
    };
    let live = if states & 3 == states >> 2 {
        states & 3
    } else if super::TIMED_PARENT.is_some_and(|(_, active)| active()) {
        states >> 2
    } else {
        states & 3
    };
    match live {
        0 => false,
        3 => true,
        _ => unsafe {
            hunter::local().is_some_and(|actor| {
                hunter::is_quest(actor) && action::weapon_drawn(actor) == (live == 2)
            })
        },
    }
}

const N: usize = NODES.len();
const M: usize = MENU.len() + super::HIDDEN.len();

pub(super) const fn root(i: usize) -> u16 {
    if i < MENU.len() {
        MENU[i].effect_id
    } else {
        super::HIDDEN[i - MENU.len()].effect_id
    }
}

pub(super) struct Graph {
    pub(super) provides: [[u16; N]; M],
    pub(super) required: [u64; M],
    pub(super) promoted: [[u16; N]; M],
    pub(super) next: [[u16; M + 1]; N],
}

pub(super) static GRAPH: Graph = build();

const fn build() -> Graph {
    let mut grants = [[0u16; N]; N];
    let mut restrictions = [[BOTH; N]; N];
    let mut r = 0;
    while r < CHILD_STATES.len() {
        let (parent, child, stance) = CHILD_STATES[r];
        let (a, b) = (index(parent), index(child));
        let mut j = 0;
        while j < NODES[a].children.len() && NODES[a].children[j] != child {
            j += 1;
        }
        assert!(
            j < NODES[a].children.len(),
            "condition on missing direct edge"
        );
        assert!(restrictions[a][b] == BOTH, "duplicate child condition");
        restrictions[a][b] = stance as u16;
        r += 1;
    }
    let mut masks = [0; N];
    let mut done = [false; N];
    let mut remaining = N;
    // Resolve leaves first. A pass without progress means a cycle, including
    // self-references and cycles in skills currently hidden from the menu.
    while remaining > 0 {
        let before = remaining;
        let mut i = 0;
        while i < N {
            if !done[i] {
                let skill = &NODES[i];
                let mut seen = [false; N];
                let mut j = 0;
                while j < skill.children.len() {
                    let child = index(skill.children[j]);
                    assert!(!seen[child], "duplicate child effect ID");
                    seen[child] = true;
                    if !done[child] {
                        break;
                    }
                    masks[i] |= masks[child];
                    let mut allowed = restrictions[i][child];
                    if let Some((parent, _)) = super::TIMED_PARENT
                        && skill.effect_id == parent
                    {
                        allowed &= 0xcccc;
                    }
                    if skill.effect_id == 523 {
                        allowed &= 0xff00;
                    }
                    let mut k = 0;
                    while k < N {
                        // Intersect restrictions down a path, union alternative paths.
                        grants[i][k] |= grants[child][k] & allowed;
                        k += 1;
                    }
                    j += 1;
                }
                if j == skill.children.len() {
                    // Conditional descendants must not retain state that would
                    // require cleanup as the weapon moves between stances.
                    let mut k = 0;
                    while k < N {
                        if grants[i][k] != 0 && grants[i][k] != BOTH {
                            let target = &NODES[k];
                            assert!(
                                target.changed.is_none() && target.install.is_none(),
                                "stateful stance child"
                            );
                            if let Some(sub) = &target.events {
                                assert!(sub.active_only, "stance child must use active events");
                            }
                        }
                        k += 1;
                    }
                    grants[i][i] = BOTH;
                    if let Some(sub) = &skill.events {
                        masks[i] |= sub.required;
                    }
                    done[i] = true;
                    remaining -= 1;
                }
            }
            i += 1;
        }
        assert!(remaining < before, "cyclic skill reference");
    }
    let mut graph = Graph {
        provides: [[0; N]; M],
        required: [0; M],
        promoted: [[0; N]; M],
        next: [[0; M + 1]; N],
    };
    let mut i = 0;
    while i < M {
        let node = index(root(i));
        graph.provides[i] = grants[node];
        graph.required[i] = masks[node];
        let mut j = 0;
        while j < N {
            if grants[node][j] != 0 {
                let mut e = NODES[j].effect_id;
                while let Some((_, next)) = super::levels::upgrade(e) {
                    let mut k = 0;
                    while k < N && NODES[k].effect_id != next {
                        k += 1;
                    }
                    if k == N {
                        break;
                    }
                    graph.promoted[i][k] = (j + 1) as u16;
                    e = next;
                }
            }
            j += 1;
        }
        i += 1;
    }
    // Per-node chains skip ranks which cannot provide this E.
    assert!(N < u16::MAX as usize && M < u16::MAX as usize);
    let mut node = 0;
    while node < N {
        let mut last = 0;
        let mut row = 0;
        while row < M {
            if graph.provides[row][node] != 0 || graph.promoted[row][node] != 0 {
                graph.next[node][last] = (row + 1) as u16;
                last = row + 1;
            }
            row += 1;
        }
        node += 1;
    }
    graph
}
