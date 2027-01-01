//! T182. The two permanent effects and the two received buffs are independent.
use super::{
    Skill, equipment,
    events::{Event, Source, Subscription, party},
};
use mhgu_sdk::{
    combat::collision::scene_frames,
    sync::Shared,
    weapon::style::{hunter, remote::Roster, sound},
};
#[cfg(skill_fx)]
pub(in crate::skills) mod fx;
mod peer;

const COMMON: &[Source] = &[
    Source::Stats,
    Source::CollisionStart,
    Source::SendStats,
    Source::ReceiveStats,
    Source::Incoming,
    Source::Unguarded,
    Source::Health,
    Source::Contact,
    Source::StaminaLoss,
];

pub(super) const RED: Skill = Skill {
    system_id: 182,
    effect_id: 458,
    children: &[],
    install: None,
    events: Some(Subscription::new(COMMON, red)),
    changed: Some(changed),
};
pub(super) const BLUE: Skill = Skill {
    effect_id: 459,
    events: Some(Subscription::new(COMMON, blue)),
    ..RED
};
pub(super) const MENU: super::MenuEntry = super::MenuEntry {
    bit: 15,
    effect_id: 459,
    name: c"青魂",
    help: c"赤魂提升物攻，青魂提升防御。\r\n攻击队友可赋予对应的魂，持续120秒。\r\n喝强化对两种魂都生效。",
    sections: sections!(
        "赤魂物攻+30，青魂防御+100。\r\n喝强化后分别为+100和+200。",
        "攻击队友赋予120秒，不续时。\r\n强化后可用音爆弹，并向周围传播。",
        "赤魂受到青魂后可追加气绝值。\r\n青魂受到赤魂后有12.5%概率免伤。"
    ),
};
pub(crate) fn changed() {
    equipment::request_refresh();
    for c in [&party::RED, &party::BLUE, &party::BOOST] {
        c.changed();
    }
}
unsafe fn read<T: Copy>(base: u32, off: u32) -> T {
    unsafe { ((base + off) as *const T).read() }
}
unsafe fn live(a: u32) -> bool {
    unsafe {
        a != 0
            && hunter::local() == Some(a)
            && read::<u8>(a, 5068) & 13 == 1
            && hunter::is_quest(a)
            && hunter::is_alive(a)
            && party::is_hunter(a)
    }
}
#[derive(Clone, Copy, PartialEq)]
struct Owner(u32, u32, u32, u8);
unsafe fn owner(a: u32) -> Option<Owner> {
    unsafe {
        if !live(a) {
            return None;
        }
        let w = read::<u32>(forge::mem::text_addr(), 0x188ad90);
        if w == 0 {
            return None;
        }
        let q = read::<u32>(w, 164);
        (q != 0).then_some(Owner(a, read(a, 5060), q, hunter::area(a)))
    }
}
#[derive(Clone, Copy, Default)]
struct Soul {
    left: f32,
    strong: bool,
}
impl Soul {
    fn rank(self) -> u8 {
        if self.left > 0. {
            1 + self.strong as u8
        } else {
            0
        }
    }
    fn give(&mut self, boost: bool) -> bool {
        let was = self.rank();
        if was == 0 {
            self.left = 7200.;
        }
        self.strong |= boost;
        was != self.rank()
    }
    fn step(&mut self, dt: f32) -> bool {
        if self.left <= 0. {
            return false;
        }
        self.left -= dt;
        if self.left <= 0. {
            *self = Self::default();
            true
        } else {
            false
        }
    }
}
#[derive(Default)]
struct Run {
    gifts: [Soul; 2],
    heal: f32,
    phase: f32,
    guard: Option<(u32, u8)>,
    sonic: [Option<(u32, u16)>; 4],
}
static RUN: Shared<Option<(Owner, Run)>> = Shared::new(None);

pub(super) unsafe fn gifts(a: u32) -> [u8; 2] {
    if RUN.with(|r| r.is_none()) {
        return [0; 2];
    }
    let id = unsafe { owner(a) };
    RUN.with(|s| {
        s.as_ref()
            .filter(|(o, _)| Some(*o) == id)
            .map_or([0; 2], |(_, r)| r.gifts.map(Soul::rank))
    })
}
fn own() -> [u8; 2] {
    let level = 1 + (crate::menu::boost(24) != 0) as u8;
    [level * RED.enabled() as u8, level * BLUE.enabled() as u8]
}
// 817C65F8 clears existing conditions. Never install resistance against new hits.
unsafe fn cleanse(a: u32, strong: bool) {
    unsafe {
        let clear = |offset| {
            let f: unsafe extern "C" fn(u32) -> u32 =
                core::mem::transmute(forge::mem::text_addr() + offset);
            f(a);
        };
        if read::<i16>(a, 10380) > 0 {
            ((a + 10380) as *mut i16).write(0);
            ((a + 10384) as *mut f32).write(0.);
        }
        clear(0x2f54e0); // defense down
        clear(0x2f54f8); // stench
        clear(0x2f5760); // blast
        if strong {
            // GU 2F38F8: only the snowman variant. 2F53CC also clears unrelated binds.
            if read::<u32>(a, 10592) == 0 {
                ((a + 10560) as *mut u32).write(0);
                ((a + 10564) as *mut f32).write(0.);
            }
            // Stun, sleep, paralysis and their pending meters. Let GU finish the actions.
            for offset in [10392u32, 10396, 10400, 10404, 10408, 10412, 10416, 10420] {
                ((a + offset) as *mut u32).write(0);
            }
        }
    }
}

// Only direct transitions to an enhanced state can cause a relay.
unsafe fn give(a: u32, levels: [u8; 2], direct: bool) -> u8 {
    let Some(id) = (unsafe { owner(a) }) else {
        return 0;
    };
    let (dirty, relay, cure) = RUN.with(|s| {
        if s.as_ref().is_none_or(|(o, _)| *o != id) {
            *s = Some((id, Run::default()))
        }
        let r = &mut s.as_mut().unwrap().1;
        let mut dirty = false;
        let mut relay = 0;
        let mut cure = 0;
        for (i, l) in levels.into_iter().enumerate() {
            if l == 0 || (!direct && r.gifts[i].strong) {
                continue;
            }
            if r.gifts[i].give(l == 2) {
                dirty = true;
                if l == 2 && direct {
                    relay |= 1 << i
                }
                if i == 1 && l == 2 {
                    r.heal = 180.;
                }
            }
            if i == 1 {
                cure = r.gifts[i].rank()
            }
        }
        (dirty, relay, cure)
    });
    unsafe {
        if cure > 0 {
            cleanse(a, cure == 2)
        }
        if dirty {
            equipment::refresh(a)
        }
    }
    relay
}
unsafe fn tick(manager: u32) {
    unsafe {
        let roster = Roster::current();
        let id = roster.as_ref().and_then(|r| owner(r.local()));
        let own = if id.is_some() { own() } else { [0; 2] };
        peer::tick(roster.as_ref(), own);
        let Some(id) = id else {
            RUN.with(|r| *r = None);
            return;
        };
        let a = id.0;
        let dt = scene_frames();
        let hp = read::<i16>(a, 5078);
        let max = read::<i16>(a, 5080);
        let (refresh, heal, draw) = RUN.with(|s| {
            let mut dirty = false;
            if s.as_ref().is_none_or(|(o, _)| *o != id) {
                dirty = s
                    .as_ref()
                    .is_some_and(|(old, r)| old.0 == a && r.gifts.iter().any(|x| x.rank() > 0));
                *s = Some((id, Run::default()));
            }
            let r = &mut s.as_mut().unwrap().1;
            r.guard = None;
            for gift in &mut r.gifts {
                dirty |= gift.step(dt)
            }
            let mut heal = false;
            if r.gifts[1].strong {
                if hp < max && hp >= max / 2 && hp >= read::<i16>(a, 5082) {
                    r.heal -= dt;
                    if r.heal <= 0. {
                        heal = true;
                        r.heal += 182.;
                    }
                } else {
                    r.heal = 180.;
                }
            }
            let mut draw = None;
            if dt > 0. {
                let phase = r.phase;
                r.phase = (phase + dt) % 120.;
                for (i, start) in [0., 60.].into_iter().enumerate() {
                    let gifted = r.gifts[i].rank() != 0;
                    let next = if phase <= start { start } else { start + 120. };
                    if (gifted || own[i] != 0) && next < phase + dt {
                        draw = Some((2 - 2 * i + gifted as usize) as u16);
                    }
                }
            }
            (dirty, heal, draw)
        });
        if heal {
            let recover: unsafe extern "C" fn(u32, i32, u32) -> u32 =
                core::mem::transmute(forge::mem::text_addr() + 0x2a451c);
            recover(a, 1, 0);
        }
        if refresh {
            equipment::refresh(a)
        }
        #[cfg(skill_fx)]
        if let Some(route) = draw {
            fx::emit(a, route)
        }
        #[cfg(not(skill_fx))]
        let _ = draw;
        if let Some(roster) = roster.as_ref()
            && (0..4).any(|i| roster.peer(i).is_some())
        {
            peer::sonic(a, manager, roster);
        }
    }
}

// PC 65C, 228 bytes per weapon, +192/+194. Only the owner rolls.
const KO: [(u32, u8); 14] = [
    (90, 1),
    (40, 1),
    (100, 2),
    (50, 1),
    (40, 1),
    (20, 1),
    (20, 1),
    (50, 1),
    (100, 2),
    (50, 1),
    (20, 1),
    (20, 1),
    (90, 1),
    (90, 1),
];

// E458 handles shared transport once, even on clients with neither skill equipped.
unsafe fn red(event: Event<'_>) {
    unsafe {
        match event {
            Event::CollisionStart { manager } => tick(manager),
            Event::SendStats { actor, packet } => peer::send(actor, packet),
            Event::ReceiveStats { slot, packet } => peer::receive(slot as usize, packet),
            Event::Incoming {
                actor,
                contact,
                kind,
                ..
            } => peer::hit(actor, contact, kind),
            Event::Unguarded {
                actor,
                kind,
                protection,
                ..
            } => {
                if peer::protect(actor, kind) {
                    protection.grant()
                }
            }
            Event::Stats { actor, modifiers } if live(actor) => {
                match own()[0].max(gifts(actor)[0]) {
                    2 => modifiers.after_multipliers(100),
                    1 => modifiers.after_multipliers(30),
                    _ => {}
                }
            }
            Event::StaminaLoss {
                actor,
                dash: true,
                waive,
                ..
            } if gifts(actor)[0] == 2 => waive.grant(),
            Event::BeforeStrike {
                contact, stun_add, ..
            } if RED.enabled() => {
                if let Some(a) = peer::source(contact)
                    && (gifts(a)[1] != 0 || purple(a, RED.effect_id))
                    && read::<u8>(contact, 58) != 66
                    && let Some(w) = equipment::local_kind(a).and_then(equipment::frontier_row)
                {
                    let (chance, n) = KO[w];
                    if chance == 100 || sound::random_u32() % 100 < chance {
                        stun_add.set(stun_add.get().saturating_add(n));
                    }
                }
            }
            _ => {}
        }
    }
}
unsafe fn blue(event: Event<'_>) {
    unsafe {
        match event {
            Event::Stats { actor, modifiers } if live(actor) => {
                match own()[1].max(gifts(actor)[1]) {
                    2 => modifiers.add_defense(200),
                    1 => modifiers.add_defense(100),
                    _ => {}
                }
            }
            Event::HealthLoss {
                actor,
                route: 0 | 2 | 5,
                cancel,
            } if BLUE.enabled()
                && (gifts(actor)[0] != 0 || purple(actor, BLUE.effect_id))
                && read::<u16>(actor, 12826) != 0xffff
                && sound::random_u32() & 7 == 0 =>
            {
                cancel.grant();
                #[cfg(skill_fx)]
                fx::emit(actor, 4);
            }
            _ => {}
        }
    }
}

// Satisfy only the local combination check. Keep received souls, stats and
// network propagation untouched, even when another root also grants red.
#[inline]
unsafe fn purple(actor: u32, effect: u16) -> bool {
    super::direct::rank(MENU.effect_id) == Some(effect) && unsafe { owner(actor) }.is_some()
}
