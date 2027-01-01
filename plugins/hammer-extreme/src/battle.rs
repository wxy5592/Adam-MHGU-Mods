//! GU drives motion and collisions. Only the owner branches, consumes stamina
//! and queries local skill settings. Peers replay the accepted private slot.
use crate::{media, motion, native, program::*, read, write};
use core::sync::atomic::{AtomicU32, Ordering::Relaxed};
use mhfz_sdk::{
    action::{Cursor, Step},
    combat,
    flavor::{self, hammer::Snapshot},
    sprint::{self, STICK_DEADZONE, Sprint},
};
use mhgu_sdk::{
    sync::Shared,
    weapon::{
        controller::ExitReason,
        style::{
            ActionRequest, Input, NATIVE_ACTION, PASS,
            action::{self, MotionFrame, command::CommandSet},
            hunter,
            input::{self, Pad, PadButton},
            movement,
        },
    },
};

const COST: f32 = 150.;
static OWNER: AtomicU32 = AtomicU32::new(0);
static VIEW: AtomicU32 = AtomicU32::new(0);
// 1 + serial for the final 259 contact, zero when inactive. Unlike the
// transient SDT row this flag is readable during GU's delayed settlement.
pub(super) static FINISHER: AtomicU32 = AtomicU32::new(0);
pub(super) static SNAPSHOT: Snapshot = Snapshot(query);
// Called synchronously within STA1. Do not try to reborrow LOCAL here.
extern "C" fn query(actor: u32) -> u32 {
    if actor != 0 && OWNER.load(Relaxed) == actor {
        let view = VIEW.load(Relaxed);
        let serial = FINISHER.load(Relaxed);
        if serial != 0 {
            let hit = actor + action::melee::BLADE_CONTACT_OFFSETS[0];
            if unsafe {
                read::<u32>(hit, 12) == actor
                    && u32::from(read::<u16>(hit, 52)) + 1 == serial
                    && read::<u8>(hit, 86) == 127
                    && action::current(actor) == (action::GROUP, action::slot(144))
            } {
                return view | (1 << 10);
            }
        }
        view
    } else {
        0
    }
}
pub(super) fn row(id: u16) {
    VIEW.store(
        (VIEW.load(Relaxed) & 65535) | (u32::from(id) << 16),
        Relaxed,
    );
}
fn snapshot(a: u32, id: u8, instant: bool) {
    FINISHER.store(0, Relaxed);
    VIEW.store(
        (u32::from(source(id)) + 1)
            | (u32::from(instant) << 8)
            | (u32::from(matches!(id, 4 | 49)) << 9),
        Relaxed,
    );
    OWNER.store(a, Relaxed);
}
fn clear_view() {
    FINISHER.store(0, Relaxed);
    OWNER.store(0, Relaxed);
    VIEW.store(0, Relaxed);
}

#[derive(Default)]
pub(crate) struct Animation {
    cursor: Option<Cursor>,
    packed: u16,
    media: media::Playback,
    slot: usize,
    active: bool,
    charge: f32,
    interval: u32,
    turns: i8,
    spin_release: bool,
    glow: f32,
    poise: bool,
}
impl Animation {
    pub fn id(&self) -> Option<u8> {
        self.cursor.as_ref().map(|c| c.state)
    }
    pub fn clear(&mut self) {
        if self.active {
            media::stop(self.slot);
        }
        if self.slot == 0 && self.id().is_some() {
            clear_view();
        }
        *self = Self::default();
    }
    unsafe fn play(&mut self, a: u32, s: Step) -> bool {
        unsafe {
            let Some(packed) = motion::play(a, s.clip, s.start, s.blend) else {
                return false;
            };
            self.packed = packed;
            let c = self.cursor.as_mut().unwrap();
            c.time.cycles = 0;
            c.time.frame = f32::from(s.start);
            c.time.blend = mhfz_sdk::action::blend_ticks(s.blend);
            self.media.seek(a, s.clip, c.time.frame);
            self.events(a);
            true
        }
    }
    pub unsafe fn start(&mut self, a: u32, id: u8, slot: usize) -> bool {
        let Some(s) = step(id, 0) else { return false };
        let carried = matches!(id, 4 | 12) && self.active;
        if self.active && !carried {
            media::stop(self.slot);
        }
        self.slot = slot;
        self.active = carried;
        self.poise = false;
        self.cursor = Some(cursor(id));
        self.turns = -1;
        self.spin_release = false;
        self.glow = 0.;
        unsafe {
            if !carried {
                self.charge = 0.;
                self.interval = if charging(id) && slot == 0 {
                    match action::ChargeSkill::equipped(a) {
                        action::ChargeSkill::Focus => 24,
                        action::ChargeSkill::Slow => 36,
                        _ => 30,
                    }
                } else {
                    30
                };
            }
            if running(id) {
                native!(0x282fd8, a, 0, 0, 0);
                write(a, 5, 1u8);
            } else {
                action::start_weapon_state(a);
                if id == BRAKE {
                    movement::keep_upright(a)
                }
            }
            if !action::weapon_drawn(a) {
                native!(0x2a264c, a, 1);
            }
            action::set_weapon_drawn(a, true);
            if id == 42 {
                media::sound(a, 12);
            }
            if id == 4 && !carried {
                self.active = true;
                media::charge(a, slot, 0);
            }
            self.play(a, s)
        }
    }
    unsafe fn events(&mut self, a: u32) {
        let c = self.cursor.as_mut().unwrap();
        let local = self.slot == 0;
        unsafe {
            while let Some((event, param, late)) = c.next_event() {
                match event {
                    4 => {
                        let t = (f32::from(param) * 2. - late).max(0.);
                        write(a, 10288, t.max(read::<f32>(a, 10288)));
                    }
                    5 => self.poise = true,
                    6 => movement::grant_evade_invulnerability(
                        a,
                        (f32::from(param) * 2. - late).max(0.),
                    ),
                    9 if local => movement::spend_stamina(a, COST, 300.),
                    10 | 11 => {
                        let id = if event == 11 {
                            spin_hit(c.state)
                        } else {
                            param
                        };
                        if !local && matches!((c.state, id), (108, 34) | (131, 139)) {
                            flavor::sigil_flash(a);
                        }
                        media::strike(a, id, c.time.frame, late, self.slot);
                    }
                    12 if local => mhfz_sdk::feedback::camera(a, param),
                    13 if local => media::PAD.play(a, param),
                    16 if !self.active => {
                        self.active = true;
                        media::charge(a, self.slot, 0);
                    }
                    _ => {}
                }
            }
        }
    }
    fn ticks(&self) -> u32 {
        (self.charge * 0.5) as u32
    }
    fn level(&self) -> u8 {
        level(self.ticks(), self.interval)
    }
    // 811E3B66 is not part of the PC action table. Its markers repeat
    // once per revolution, independently of the one-shot FHMA events.
    unsafe fn spin(&mut self, a: u32, prev: f32, frame: f32, wrapped: bool) -> bool {
        let crosses = |t: f32| {
            if wrapped {
                t > prev || t <= frame
            } else {
                t > prev && t <= frame
            }
        };
        unsafe {
            if self.id() == Some(42) {
                if crosses(54.) {
                    media::strike(a, 213, frame, (frame - 54.).max(0.), self.slot);
                    media::impact(a, 5, if self.turns >= 2 { 11 } else { 12 });
                    if self.turns >= 2 {
                        media::impact(a, 6, 0);
                        media::impact(a, 6, 1);
                    }
                }
                if crosses(56.) {
                    media::impact(a, 6, 1);
                }
                if crosses(60.) {
                    if self.turns < 2 {
                        self.turns += 1;
                        media::sound(a, 14);
                        if self.turns == 1 {
                            media::sound(a, 13);
                        } else if self.turns == 2 {
                            media::sound(a, 0);
                        }
                    }
                    if self.turns > 0 {
                        media::impact(a, 6, 1);
                        media::impact(a, 6, if self.turns == 2 { 5 } else { 8 });
                    }
                }
                if self.turns > 0 {
                    if crosses(66.) {
                        media::impact(a, 6, 1);
                    }
                    if crosses(72.) {
                        media::impact(a, 6, 1);
                    }
                }
                return self.spin_release && crosses(78.);
            }
            if self.id().is_some_and(|id| source(id) == 43) {
                for (t, k, v) in [
                    (16., 5, 11),
                    (34., 5, 12),
                    (78., 5, 10),
                    (84., 6, 2),
                    (86., 5, 0),
                    (92., 5, 11),
                ] {
                    if crosses(t) {
                        media::impact(a, k, v);
                    }
                }
                if self.id() == Some(144) {
                    for t in [16., 26., 34.] {
                        if crosses(t) {
                            media::impact(a, 6, 0);
                        }
                    }
                    if crosses(20.) {
                        media::impact(a, 6, 1);
                    }
                    for t in [78., 82.] {
                        if crosses(t) {
                            media::impact(a, 6, 4);
                        }
                    }
                }
            }
            false
        }
    }
    pub unsafe fn sample(&mut self, a: u32, sample: MotionFrame, dt: f32) -> Option<u16> {
        let c = self.cursor.as_mut()?;
        let s = step(c.state, c.time.step)?;
        if unsafe { action::packed_motion(a) } != self.packed {
            return Some(0);
        }
        let prev = c.time.frame;
        let wrapped = c.time.observe(sample.frame, sample.blend * 0.5);
        let done = s.complete(c.time, sample, wrapped);
        let id = c.state;
        unsafe {
            self.media.tick(a, Some(s.clip), sample);
            self.events(a);
            if self.active || self.poise {
                write(a, 10288, 4f32.max(read::<f32>(a, 10288)));
            }
            if self.active {
                let before = self.level();
                self.charge += dt;
                if self.level() > before {
                    media::charge(a, self.slot, self.level());
                }
                if self.slot == 0 {
                    movement::stamina(a, -dt * 0.5, true);
                    movement::defer_stamina_recovery(a);
                }
            }
            if id == 42 {
                self.charge += dt;
                if self.turns >= 2 {
                    self.glow -= dt;
                    if self.glow <= 0. {
                        media::impact(a, 6, 7);
                        self.glow = 12.;
                    }
                }
            }
            if self.spin(a, prev, sample.frame, wrapped) {
                return Some(u16::from(spin_finish(self.turns.max(0) as u8)));
            }
            if !done {
                return None;
            }
            let c = self.cursor.as_mut().unwrap();
            c.time.step += 1;
            let Some(next) = step(id, c.time.step) else {
                return Some(0);
            };
            if next.op == 2 {
                return Some(next.clip);
            }
            if next.op == 0 || !self.play(a, next) {
                return Some(0);
            }
            None
        }
    }
}

#[derive(Default)]
struct Battle {
    actor: u32,
    equipment: u32,
    area: u8,
    animation: Animation,
    sprint: Sprint,
    instant: bool,
    roll: Option<u8>,
}
impl Battle {
    fn clear(&mut self) {
        self.animation.clear();
        self.instant = false;
    }
    unsafe fn enter(&mut self, a: u32, id: u8) -> bool {
        unsafe {
            let id = match id {
                8 if flavor::enabled(flavor::HAMMER_RISE) => 108,
                31 if flavor::enabled(flavor::HAMMER_SWING) => 131,
                _ => id,
            };
            if !ACTIONS.contains(id) || !action::accept_custom_start(a, id) {
                return false;
            }
            self.instant = match source(id) {
                43 => id == 144,
                21 | 22 | 44 | 45 | 31 => self.instant,
                7 | 20 | 25 | 27 | 28 | 46 | 53..=56 if self.animation.active => {
                    instant(self.animation.ticks(), self.animation.interval)
                }
                _ => false,
            };
            snapshot(a, id, self.instant);
            self.sprint.set_resume(false);
            if !self.animation.start(a, id, 0) {
                self.clear();
                action::abort_weapon_motion(a);
                return true;
            }
            if running(id) {
                movement::bind_drawn_ground(a);
                if id == SPRINT {
                    movement::set_facing(a, mhfz_sdk::weapon::ground_facing(a));
                }
            }
            true
        }
    }
    unsafe fn branch(&mut self, a: u32, next: u16, moving: bool) -> bool {
        unsafe {
            let id = match next {
                57 | 58 => {
                    let yaw = movement::relative_stick_yaw(a).unwrap_or(0);
                    if movement::has_evade_stamina(a, COST) && action::transition_to(a, 1, 6) {
                        motion::ROLL.remember(a, yaw);
                        self.clear();
                        return true;
                    }
                    return false;
                }
                59 => SPRINT,
                60 | 63 => release(self.animation.level(), moving, next == 63),
                61 => {
                    if moving {
                        28
                    } else {
                        27
                    }
                }
                62 => 31,
                _ => next as u8,
            };
            if matches!(next, 62 | 43 | 143 | 144)
                && let Some(yaw) = movement::attack_turn_yaw(a)
            {
                let cap = if next == 62 { 4096 } else { 5120 };
                movement::turn(a, (-(yaw as i16).clamp(-cap, cap)) as u16);
            }
            self.enter(a, id)
        }
    }
    unsafe fn tick(&mut self, a: u32, input: &Input) -> bool {
        unsafe {
            let current = action::current(a);
            let custom = action::custom_id(current.0, current.1);
            let drawn = action::weapon_drawn(a);
            if current != (1, 6) {
                self.roll = None;
                motion::ROLL.clear_for(a);
            }
            let ground = movement::ground_idle(current);
            let dt = movement::scene_frames(a).max(0.);
            let moving = input.stick_strength >= STICK_DEADZONE;
            let enabled = input::commands_enabled(a) && !input::item_selector_active(a);
            let pad = Pad::sample(a);
            let x = enabled && pad.pressed(PadButton::X);
            let y = enabled && input.command(13);
            let side = enabled && pad.pressed(PadButton::A);
            let roll = enabled && input.command(3);
            let held = input.command(27);
            let press = enabled && input.command(70);
            let art = input.command(64) || input.command(65) || input.command(66);
            let enough = movement::has_stamina(a);
            let flick =
                drawn && enabled && (ground || custom.is_some()) && self.sprint.update(input, dt);
            if let Some(id) = custom {
                if action::waiting_to_start(a) {
                    return self.enter(a, id);
                }
                if self.animation.id() != Some(id) {
                    self.clear();
                    action::abort_weapon_motion(a);
                    return true;
                }
                if action::melee::take_deflection(a) {
                    action::melee::clear_hitstop(a);
                    return self.enter(a, 10);
                }
                let sample = MotionFrame::sample(a);
                // 811E3B66 latches R release, never exhaustion. The separate
                // 811E39E4 charge loop below does consume and test stamina.
                if id == 42 && !held && self.animation.ticks() >= 10 {
                    self.animation.spin_release = true;
                }
                let done = self.animation.sample(a, sample, dt);
                if running(id) {
                    movement::steer(a);
                    if y && action::transition_to(a, 1, 2) {
                        self.clear();
                        return true;
                    }
                    if id == SPRINT {
                        movement::drain_running_stamina(a);
                        if roll && self.branch(a, 57, moving) {
                            return true;
                        }
                        if held && enough && self.enter(a, 49) {
                            return true;
                        }
                        if x && self.enter(a, 50) {
                            return true;
                        }
                    }
                    if (!moving || !enough)
                        && id == SPRINT
                        && sprint::can_brake(
                            sample.frame,
                            self.animation.cursor.as_ref().unwrap().time.cycles,
                        )
                    {
                        return self.enter(a, BRAKE);
                    }
                }
                if id == 4 {
                    movement::steer(a);
                }
                if matches!(id, 4 | 49) && moving {
                    // 1005 and 1445 carry their own root travel. 811E1D50
                    // adds only the optional movement bonus to that travel.
                    let bonus = Snapshot::movement(a) - 1.;
                    if bonus > 0. && bonus.is_finite() {
                        movement::displace_forward(a, 14.62 * dt * 0.5 * bonus);
                    }
                }
                if art
                    && (running(id) || self.animation.cursor.as_ref().unwrap().art_window(|_| true))
                    && action::activate_hunter_art(a)
                {
                    self.clear();
                    return true;
                }
                let mask = u32::from(roll)
                    | (u32::from(flick && enough) << 1)
                    | (u32::from(x) << 2)
                    | (u32::from(side) << 3)
                    | (u32::from(!pad.held(PadButton::A)) << 4)
                    | (u32::from(held && enough) << 5)
                    | (u32::from(!held || !enough) << 6);
                let c = self.animation.cursor.as_mut().unwrap();
                if let Some(target) = c.branch(mask, |cond| {
                    cond == 0
                        || cond == 1 && enough
                        || cond == 2 && movement::has_evade_stamina(a, COST)
                }) && self.branch(a, target, moving)
                {
                    return true;
                }
                if let Some(target) = done {
                    if target != 0 && self.branch(a, target, moving) {
                        return true;
                    }
                    self.clear();
                    action::finish_weapon_state(a);
                    return true;
                }
                if self.animation.active {
                    if !enough {
                        return self.branch(a, if id == 49 { 63 } else { 60 }, moving);
                    }
                    if id == 49 && !moving {
                        return self.enter(a, BRAKE);
                    }
                    if id == 4 && !moving {
                        return self.enter(a, 12);
                    }
                    if !matches!(id, 4 | 49) && moving {
                        return self.enter(a, 4);
                    }
                }
                if id == BRAKE && flick && sprint::can_restart(a) {
                    return self.enter(a, SPRINT);
                }
                return true;
            }
            let was_running = self.animation.id().is_some_and(running);
            if self.animation.id().is_some() {
                self.clear();
            }
            let clip = motion::source_clip(a, action::packed_motion(a));
            self.animation.media.tick(a, clip, MotionFrame::sample(a));
            if let Some(id) = combat::knockback_recovery(a, current, drawn, input, [47, 48]) {
                return self.enter(a, id);
            }
            self.sprint
                .on_native(a, current, ground, drawn, was_running);
            if !enabled || art || action::forced(a) {
                return false;
            }
            if drawn && current == (1, 6) && !action::waiting_to_start(a) {
                // 811E4CC4 / 811E4FDC. X/A buffer at 10..48, execute
                // forward at 40, sideways at 42. Forward also accepts R.
                let offset = match clip {
                    Some(1012) => 1,
                    Some(1013) => 2,
                    _ => 0,
                };
                let frame = MotionFrame::sample(a).frame;
                if self.roll.is_none() && (10. ..48.).contains(&frame) && (x || side) {
                    self.roll = Some(if x { 36 + offset } else { 39 + offset });
                }
                if frame >= if offset == 0 { 40. } else { 42. } {
                    if let Some(id) = self.roll {
                        return self.enter(a, id);
                    }
                    if offset == 0 && held && (!moving || enough) {
                        return self.enter(a, if moving { 3 } else { 42 });
                    }
                }
                return false;
            }
            if !drawn {
                if x && moving && (ground || movement::sheathed_movement(current)) {
                    return self.enter(a, if held && enough { 3 } else { 8 });
                }
                return false;
            }
            if !ground {
                return false;
            }
            if x || side || press {
                movement::set_facing(a, mhfz_sdk::weapon::ground_facing(a));
                if press && (!moving || enough) {
                    return self.enter(a, if moving { 3 } else { 42 });
                }
                if x || side {
                    return self.enter(a, if x { 1 } else { 0 });
                }
            }
            if (flick || self.sprint.resume_pending() && self.sprint.ready(moving, enough))
                && enough
            {
                return self.enter(a, SPRINT);
            }
            false
        }
    }
}
static LOCAL: Shared<Option<Battle>> = Shared::new(None);
pub unsafe extern "C" fn update(actor: u32, input: &Input) -> u32 {
    LOCAL
        .try_with(|state| unsafe {
            let equipment = read(actor, 5060);
            let area = hunter::area(actor);
            if state
                .as_ref()
                .is_none_or(|b| b.actor != actor || b.equipment != equipment || b.area != area)
            {
                if let Some(b) = state {
                    b.clear();
                }
                *state = Some(Battle {
                    actor,
                    equipment,
                    area,
                    ..Default::default()
                });
            }
            if state.as_mut().unwrap().tick(actor, input) {
                0
            } else {
                PASS
            }
        })
        .unwrap_or(PASS)
}
pub unsafe extern "C" fn suspend(a: u32) {
    motion::ROLL.clear_for(a);
    LOCAL.try_with(|state| {
        if let Some(mut b) = state.take() {
            b.clear();
        }
    });
}
pub unsafe extern "C" fn exit(a: u32, _: ExitReason) {
    unsafe { suspend(a) }
}
pub unsafe extern "C" fn request(_: u32, raw: *const ActionRequest) -> u32 {
    let Some(req) = (unsafe { raw.as_ref() }) else {
        return PASS;
    };
    if req.draw_route {
        return PASS;
    }
    NATIVE_ACTION
}
pub unsafe extern "C" fn bind_commands(actor: u32, table: u32) -> *const CommandSet {
    let (g, s) = unsafe { action::current(actor) };
    if action::custom_id(g, s).is_some_and(running) {
        movement::climb_commands(table)
    } else {
        core::ptr::null()
    }
}
