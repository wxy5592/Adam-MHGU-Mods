//! Skill definitions, activation sources and stable FSK1 bits are independent.
use core::ffi::CStr;

mod components;
mod equipment;
pub(crate) use equipment::can_promote_guard;
mod events;

#[cfg(skill_fx)]
pub(crate) fn peer_slot(effect: u16) -> Option<usize> {
    events::party::visuals::slot(effect)
}
#[cfg(not(skill_fx))]
pub(crate) fn peer_slot(_: u16) -> Option<usize> {
    None
}

// Garou, Reflect and Lion share the model service independently of their hook checks.
// The SDK publishes ParticleModelV1 before this queue.
#[cfg(skill_fx)]
extern "C" fn bind_models() {
    mhfz_sdk::effects::model::install();
}

pub(crate) const SAVE_WORDS: usize = 32;

#[derive(Clone, Copy)]
struct Skill {
    system_id: u16,
    effect_id: u16,
    children: &'static [u16],
    install: Option<unsafe fn()>,
    events: Option<events::Subscription>,
    changed: Option<fn()>,
}

impl Skill {
    // Convenience for skills with only an active event handler.
    const fn passive(
        system_id: u16,
        effect_id: u16,
        sources: &[events::Source],
        apply: unsafe fn(events::Event<'_>),
    ) -> Self {
        Self {
            system_id,
            effect_id,
            children: &[],
            install: None,
            changed: None,
            events: Some(events::Subscription::active(sources, apply)),
        }
    }

    fn enabled(&self) -> bool {
        provided(index(self.effect_id), events::ready(), true)
    }
}

#[derive(Clone, Copy)]
pub(crate) struct MenuEntry {
    pub(crate) effect_id: u16,
    pub(crate) bit: usize,
    pub(crate) name: &'static CStr,
    pub(crate) help: &'static CStr,
    pub(crate) sections: [&'static CStr; 3],
}

// The lower-left Three_line frame fits one heading and two lines of text.
const fn section(text: &'static str) -> &'static CStr {
    match CStr::from_bytes_with_nul(text.as_bytes()) {
        Ok(message) => message,
        Err(_) => panic!("invalid skill detail"),
    }
}

macro_rules! sections {
    ($effect:literal, $condition:literal, $scope:literal $(,)?) => {
        [
            crate::skills::section(concat!("技能效果：\r\n", $effect, "\0")),
            crate::skills::section(concat!("发动条件：\r\n", $condition, "\0")),
            crate::skills::section(concat!("影响范围：\r\n", $scope, "\0")),
        ]
    };
}

// Keep GU table indices distinct from MHF-Z T/E numbers (GU 156 is
// Constitution +2, while Frontier E156 is a different skill). Graph only.
const fn gu_id(id: u16) -> u16 {
    assert!(id != 0 && id < 0x8000);
    0x8000 | id
}

pub(crate) mod levels;
pub(crate) mod encourage;
pub(crate) mod hiden;
// Skill registry
mod batsunou;
mod charge_power;

// Optional state restrictions on direct parent -> child grants.
const CHILD_STATES: &[(u16, u16, graph::Stance)] = batsunou::STATES;
mod buildup;
mod futai;
mod garou;
mod gouhou;
mod immunity;
mod kaiki;
mod kenshin;
mod lion;
pub(crate) mod moushin;
mod thunder;

// A conditional parent gates its descendants only. Its own events still run to charge it.
const TIMED_PARENT: Option<(u16, fn() -> bool)> = Some((494, thunder::charged));
pub(crate) mod katsu;
mod reflect;
mod setsuna;
mod shuren;
mod udeki;
mod zetsurin;
mod fortress;

use components::*;

// Register every E exactly once. A menu entry is an optional source of activation.
const COMMON: &[Skill] = &[
    encourage::FIRST,
    encourage::SECOND,
    encourage::LIMIT,
    encourage::HALF,
    encourage::IMMUNE,
    encourage::MAESTRO,
    fortress::FIRST,
    fortress::SECOND,
    fortress::GUARD_ONE,
    fortress::GUARD_TWO,
    katsu::RED,
    katsu::BLUE,
    reflect::SKILL,
    reflect::lower(402),
    reflect::lower(403),
    reflect::lower(404),
    garou::FIRST,
    charge_power::FIRST,
    immunity::HALF,
    HALF_POISON,
    HALF_SLEEP,
    HALF_PARALYSIS,
    gouhou::FIRST,
    gouhou::SECOND,
    EARPLUGS,
    HIGH_EARPLUGS,
    TREMOR_RESISTANCE,
    LARGE_WIND,
    DRAGON_WIND,
    kenshin::FIRST,
    kenshin::SECOND,
    kenshin::RAZOR_ONE,
    kenshin::SWORD_ONE,
    batsunou::FIRST,
    batsunou::RUN,
    batsunou::EVADE,
    batsunou::HP,
    batsunou::STAMINA,
    shuren::FIRST,
    shuren::FOCUS_ONE,
    shuren::MARTIAL,
    lion::SKILL,
    moushin::SKILL,
    thunder::SKILL,
    thunder::DISTANCE,
    immunity::NORMAL,
    garou::SKILL,
    futai::SKILL,
    futai::HEROICS,
    gouhou::SKILL,
    immunity::SKILL,
    shuren::SKILL,
    udeki::SKILL,
    zetsurin::SKILL,
    RUNNER,
    CONSTITUTION_2,
    batsunou::SKILL,
    batsunou::EVASION,
    batsunou::RECOVERY,
    batsunou::STAMINA_RECOVERY,
    kaiki::SKILL,
    kaiki::EXPERT,
    kaiki::BOOST,
    kaiki::PURSUIT,
    charge_power::SKILL,
    kenshin::SKILL,
    kenshin::HANDICRAFT,
    kenshin::RAZOR,
    kenshin::SWORD,
    kenshin::SPEED,
    FAST_EATING,
    MOVEMENT_SPEED_2,
    WEAPON_HANDLING,
    TRUE_GUTS,
    SUPER_EARPLUGS,
    TREMOR_RESISTANCE_2,
    STORM_WIND,
    POISON,
    PARALYSIS,
    SLEEP,
    SNOW,
    DEODORANT,
    IRON_SKIN,
    BLAST_RESISTANCE,
    shuren::FOCUS,
    shuren::MARTIAL_KING,
];
const HIDDEN: &[Skill] = &hiden::nodes();
const NODES: &[Skill] = &ordered(hiden::combine::<{ COMMON.len() + HIDDEN.len() }>(COMMON, HIDDEN));

pub(crate) const MENU: &[MenuEntry] = &menu_order([
    encourage::MENU,
    fortress::MENU,
    katsu::MENU,
    reflect::MENU,
    lion::MENU,
    moushin::MENU,
    thunder::MENU,
    garou::MENU,
    futai::MENU,
    gouhou::MENU,
    immunity::MENU,
    shuren::MENU,
    udeki::MENU,
    batsunou::MENU,
    kaiki::MENU,
    charge_power::MENU,
    kenshin::MENU,
]);

const fn ordered<const N: usize>(mut skills: [Skill; N]) -> [Skill; N] {
    let mut i = 0;
    while i < N {
        let skill = &skills[i];
        assert!(skill.system_id != 0, "missing skill system ID");
        assert!(skill.effect_id != 0, "missing skill effect ID");
        let mut j = 0;
        while j < i {
            assert!(
                skills[j].effect_id != skill.effect_id,
                "duplicate skill effect ID"
            );
            j += 1;
        }
        while j > 0 {
            let (a, b) = (&skills[j - 1], &skills[j]);
            if a.system_id < b.system_id
                || (a.system_id == b.system_id && a.effect_id < b.effect_id)
            {
                break;
            }
            skills.swap(j - 1, j);
            j -= 1;
        }
        i += 1;
    }
    skills
}

const fn index(effect: u16) -> usize {
    let mut i = 0;
    while i < NODES.len() {
        if NODES[i].effect_id == effect {
            return i;
        }
        i += 1;
    }
    panic!("unknown skill effect ID")
}

const fn check_help(message: &CStr) {
    let text = message.to_bytes();
    assert!(
        !text.is_empty() && text.len() < 512,
        "invalid skill help length"
    );
    let mut lines = 1;
    let mut j = 0;
    while j < text.len() {
        if text[j] == b'\r' {
            j += 1;
            assert!(j < text.len() && text[j] == b'\n', "use CRLF in skill help");
            lines += 1;
        } else {
            assert!(text[j] != b'\n', "use CRLF in skill help");
        }
        j += 1;
    }
    assert!(lines <= 3, "skill help exceeds three lines");
}

const fn menu_order<const N: usize>(mut rows: [MenuEntry; N]) -> [MenuEntry; N] {
    let mut i = 0;
    let mut used = [false; SAVE_WORDS * u32::BITS as usize];
    let mut visible = [false; NODES.len()];
    while i < N {
        let skill = &rows[i];
        let node = index(skill.effect_id);
        assert!(!visible[node], "duplicate menu effect ID");
        visible[node] = true;
        assert!(skill.bit < levels::START, "skill bit outside FSK1");
        assert!(skill.bit < crate::menu::HIDEN_FIELDS && !matches!(skill.bit, 18..=31), "reserved hiden bit");
        assert!(!used[skill.bit], "duplicate skill bit");
        used[skill.bit] = true;
        assert!(!skill.name.to_bytes().is_empty(), "empty skill name");
        check_help(skill.help);
        let mut page = 0;
        while page < skill.sections.len() {
            let section = skill.sections[page];
            assert!(
                section.to_bytes().len() > "技能效果：\r\n".len(),
                "empty skill detail"
            );
            check_help(section);
            page += 1;
        }

        let mut j = i;
        while j > 0 && index(rows[j - 1].effect_id) > node {
            rows.swap(j - 1, j);
            j -= 1;
        }
        i += 1;
    }
    rows
}

mod graph;
use graph::GRAPH;

// Lifecycle listeners still receive cleanup and remote events while off.
fn provided(node: usize, ready: u64, active_only: bool) -> bool {
    provided_with(node, ready, active_only, &core::cell::OnceCell::new())
}

fn provided_with(
    node: usize, ready: u64, active_only: bool, selected: &core::cell::OnceCell<Option<usize>>,
) -> bool {
    // E518 owns pending attacks for both effects. Grant its lifecycle
    // listener only, never the reflect skill itself or a saved rank.
    if crate::jewel_only() {
        return !active_only && NODES[node].effect_id == 518 &&
            setsuna::EVENTS.required & !ready == 0;
    }
    let mut cursor = 0;
    loop {
        cursor = GRAPH.next[node][cursor] as usize;
        if cursor == 0 {
            return false;
        }
        let i = cursor - 1;
        // A hunter can equip at most one of the 56 hidden roots. All ordinary
        // sources precede these in the graph, including shared grants.
        if active_only && i >= levels::ROOTS.len() {
            let Some(row) = *selected.get_or_init(|| hiden::selected(ready)) else { return false };
            return GRAPH.provides[row][node] != 0 && hiden::grants(row, NODES[node].effect_id);
        }
        if GRAPH.required[i] & !ready != 0 {
            continue;
        }
        if !active_only {
            return true;
        }
        // A party grant is a source of descendants only. It never enables a
        // parent, writes FSK1, or retransmits another hunter's skill.
        let root = &levels::ROOTS[i];
        if !crate::menu::current_enabled(root)
            && !encourage::grants(root.effect_id, NODES[node].effect_id)
        {
            continue;
        }
        if graph::matches_stance(GRAPH.provides[i][node]) {
            return true;
        }
        let parent = GRAPH.promoted[i][node] as usize;
        if parent != 0 && graph::matches_stance(GRAPH.provides[i][parent - 1]) {
            let mut e = NODES[parent - 1].effect_id;
            let Some((z, _)) = levels::upgrade(e) else {
                continue;
            };
            for _ in 0..crate::menu::boost(z) {
                let Some((_, next)) = levels::upgrade(e) else {
                    break;
                };
                if next == NODES[node].effect_id {
                    return true;
                }
                e = next;
            }
        }
    }
}

impl MenuEntry {
    // Gate each menu source, never a shared child or a character's saved bit.
    // E522 can still enhance status rounds and coatings on ranged weapons.
    pub(crate) fn restriction(&self) -> Option<&'static CStr> {
        if matches!(self.effect_id, 455 | 456) && !equipment::can_charge() {
            return Some(c"仅限有对应蓄力攻击的武器。\r\n灰色表示当前无法发动，保留原设置。");
        }
        if matches!(self.effect_id, 402..=404 | 518 | 492 | 493 | 525) && !equipment::local_blade()
        {
            Some(c"仅限有斩味的近战武器。\r\n灰色表示当前无法发动，保留原设置。")
        } else {
            None
        }
    }
}

// Compare the effective grants, including shared children and conditional paths.
// Changing ranks must not reset a child that remains supplied.
pub(crate) fn refresh_status() {
    equipment::request_refresh();
}
pub(crate) fn active_states() -> [bool; NODES.len()] {
    let selected = core::cell::OnceCell::new();
    core::array::from_fn(|i| NODES[i].changed.is_some() && provided_with(i, events::ready(), true, &selected))
}

pub(crate) fn changed(before: [bool; NODES.len()]) {
    let after = active_states();
    for (i, skill) in NODES.iter().enumerate() {
        if before[i] != after[i]
            && let Some(change) = skill.changed
        {
            change();
        }
    }
    hiden::observe();
    equipment::finish_changes();
}

pub(crate) unsafe fn install() {
    unsafe { events::install() };
    #[cfg(skill_fx)]
    mhgu_sdk::equipment_effect::when_ready(bind_models);
    if crate::jewel_only() { return; }
    unsafe { hiden::publish() };
    for (node, skill) in NODES.iter().enumerate() {
        if let Some(init) = skill.install
            && provided(node, events::ready(), false)
        {
            unsafe { init() };
        }
    }
}
