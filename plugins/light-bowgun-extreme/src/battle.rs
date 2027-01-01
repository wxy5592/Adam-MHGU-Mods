//! Only the owner reads inputs or spends rounds. The matched peer drives
//! Animation with the accepted action number and its own native ammunition.
use crate::{
    adam,
    fire::{self, Aim, Ammo},
    hud, media, motion, native, peer,
    pierce::Tail,
    program::*,
    read, write,
};
use mhfz_sdk::{
    action::{Cursor, Step},
    combat,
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
            input::{self, DeferredAttack},
            movement::{self, DrawnEvade},
        },
    },
};

const COST: f32 = 150.;
fn running(id: u8) -> bool {
    matches!(id, SPRINT | DASH_LOAD)
}

// GU 2AB748 clears +5304 on an ordinary transition. In aim type 2 this
// leaves 61E5D4 -> 119621C drawing the live sight level while the opening
// round and the J chain have already committed their elevation. Use GU's
// own keep-sight flag (2B70A4) while simple aim is held. Check command 28
// directly: sprint's 0x1000 temporarily hides the reticle (2A784C) and
// checking visibility instead would lose the angle on the way to braking.
unsafe fn accept_start(a: u32, id: u8) -> bool {
    unsafe {
        let slot = action::slot(id);
        if (action::current(a) == (action::GROUP, slot) && action::waiting_to_start(a))
            || native!(0x285e2c, a, 28) == 0
            || native!(0x2a1c48, a) != 0
            || native!(0x2a1bc0) == 0
        {
            return action::accept_custom_start(a, id);
        }
        action::transition(
            a,
            action::Transition {
                group: action::GROUP,
                slot,
                flags: 1,
                condition: 0,
                parameter: 0,
                start: 0,
                end: action::command::MAX_COMMAND_FRAME,
            },
        ) && action::current(a) == (action::GROUP, slot)
    }
}

fn shot_window(recoil: u8) -> Window {
    let expert = adam::perfect();
    Window {
        recoil,
        extended: adam::just(),
        expert,
        gap: expert && adam::gap(),
    }
}
fn reload_speed(band: u8) -> f32 {
    match band {
        0 => 1.25,
        2 => 0.75,
        _ => 1.,
    }
}

#[derive(Default)]
pub(crate) struct Animation {
    cursor: Option<Cursor>,
    packed: u16,
    media: media::Playback,
}
impl Animation {
    pub fn id(&self) -> Option<u8> {
        self.cursor.as_ref().map(|c| c.state)
    }
    pub fn clear(&mut self) {
        self.cursor = None;
        self.media = Default::default();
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
            true
        }
    }

    // The caller must already have accepted the private slot in 2AB670.
    pub unsafe fn start(&mut self, a: u32, id: u8) -> bool {
        let Some(step) = step(id, 0) else {
            return false;
        };
        unsafe {
            self.clear();
            self.cursor = Some(cursor(id));
            if running(id) {
                native!(0x282fd8, a, 0, 0, 0);
                write(a, 5, 1u8);
            } else {
                action::start_weapon_state(a);
                if id == BRAKE {
                    movement::keep_upright(a)
                }
            }
            action::set_weapon_drawn(a, true);
            if !self.play(a, step) {
                self.clear();
                return false;
            }
            if matches!(id, BASH | 17 | 18) {
                action::set_motion_rate(a, 1.1)
            }
            if id == LONG_SLIDE {
                action::set_motion_rate(a, 1.25)
            }
            true
        }
    }
    // Event 8 references SDT family 0. Event 10/14 pairs in 49..51 are
    // committed together at successful entry, not on every frame or contact.
    pub unsafe fn sample(&mut self, a: u32, sample: MotionFrame) -> bool {
        let Some(c) = &mut self.cursor else {
            return true;
        };
        let Some(s) = step(c.state, c.time.step) else {
            return true;
        };
        if unsafe { action::packed_motion(a) } != self.packed {
            return true;
        }
        let wrapped = c.time.observe(sample.frame, sample.blend * 0.5);
        unsafe {
            self.media.tick(a, Some(s.clip), sample);
        }
        while let Some((event, parameter, late)) = c.next_event() {
            if event == 8 {
                unsafe { media::bash(a, parameter, c.time.frame, late) }
            }
        }
        if c.state == SPRINT {
            return false;
        }
        if !s.complete(c.time, sample, wrapped) {
            return false;
        }
        c.time.step += 1;
        let Some(next) = step(c.state, c.time.step) else {
            return true;
        };
        !unsafe { self.play(a, next) }
    }
}

#[derive(Clone, Copy, Default)]
struct Chamber {
    ammo: Ammo,
    lock: Aim,
}
#[derive(Default)]
struct Battle {
    actor: u32,
    equipment: u32,
    animation: Animation,
    rapid: fire::Rapid,
    sprint: Sprint,
    press: DeferredAttack<Press>,
    chamber: Option<Chamber>,
    pending: Option<Chamber>,
    second: Option<u8>,
    failed: bool,
}

unsafe fn press(
    actor: u32,
    input: &Input,
    frame: f32,
    deferred: &mut DeferredAttack<Press>,
) -> Press {
    unsafe {
        if !input::commands_enabled(actor) || input::item_selector_active(actor) {
            *deferred = Default::default();
            return Press::default();
        }
        // Raw input angles put forward at 0x4000. Only GU's normalized
        // directional command accounts for the hunter/camera yaw and deadzone.
        let angle = movement::command_stick_yaw(actor);
        // GU 118C920 maps both sight layouts to the two weapon banks.
        let key = if input.weapon_command(23)
            || input.weapon_command(24)
            || input::attack_chord_pressed(actor)
        {
            Key::Chord
        } else if input.command(3) {
            Key::Evade
        } else if input.weapon_command(5) || input.weapon_command(21) {
            Key::Reload
        } else if input.weapon_command(4) || input.weapon_command(20) {
            Key::Shoot
        } else {
            Key::None
        };
        let live = Press { key, angle, frame };
        let resolved = match key {
            Key::Shoot => 0x100,
            Key::Reload => 0x20,
            _ => 0,
        };
        let mut saved = deferred.sample(actor, resolved, live);
        saved.key = key;
        saved
    }
}

// GU w01_m0 0x8001:255b. Command 19 is specific to w01. Resolve
// R+Y from the common bank, then let GU dispatch the selected pouch item.
// 2AD178/282F58 use bit 14 for both the drawn whitelist and animation.
// A successful 2AB670 owns the next action's flags, including each new
// movement flag. Only restore our temporary bit on rejection.
unsafe fn drawn_item(a: u32) {
    unsafe {
        let flags = read::<u32>(a, 9488);
        write(a, 9488, flags | 0x4000);
        let selected = action::transition(
            a,
            action::Transition {
                group: 0x8001,
                slot: 255,
                flags: 12,
                condition: 0,
                parameter: 0,
                start: 0,
                end: mhgu_sdk::weapon::style::action::command::MAX_COMMAND_FRAME,
            },
        );
        if !selected {
            write(a, 9488, (read::<u32>(a, 9488) & !0x4000) | (flags & 0x4000));
        } else {
            native!(0x2a0624, a);
        }
    }
}

impl Battle {
    fn clear(&mut self) {
        self.animation.clear();
        self.press = Default::default();
        self.chamber = None;
        self.second = None;
        self.failed = false;
        hud::publish(None);
    }
    unsafe fn finish(&mut self, a: u32) {
        self.clear();
        unsafe { action::finish_weapon_state(a) }
    }
    unsafe fn enter(&mut self, a: u32, id: u8) -> bool {
        unsafe {
            let id = next_slot(self.animation.id().unwrap_or(255), id);
            if !ACTIONS.contains(id) || !accept_start(a, id) {
                return false;
            }
            self.failed = false;
            self.second = None;
            self.press = Default::default();
            self.sprint.set_resume(false);
            if !self.animation.start(a, id) {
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
            if firing(id) {
                let Some(Chamber { ammo, lock }) = self.chamber else {
                    self.finish(a);
                    return true;
                };
                if !fire::shoot(
                    a,
                    ammo.index,
                    lock,
                    shot_power(id),
                    matches!(source(id), 50 | 51),
                ) {
                    self.finish(a);
                    return true;
                }
                media::muzzle(a, perfect(id));
            }
            // 811DCB30 arms the HUD as soon as the local single is confirmed.
            // Publish once, including for consecutive shots without a blank frame.
            hud::publish(recoil(id).and_then(|r| shot_window(r).gauge(0.)));
            // w05 event 11 commits at entry. Event 19 sets playback rate.
            if matches!(id, LOAD | DASH_LOAD) {
                let Some(chamber) = self.chamber else {
                    self.finish(a);
                    return true;
                };
                if !fire::reload(a, chamber.ammo.index) {
                    self.finish(a);
                    return true;
                }
                action::set_motion_rate(a, reload_speed(chamber.ammo.reload));
            }
            let src = source(id);
            if matches!(
                src,
                LEFT | RIGHT | BACK | SLIDE | LONG_SLIDE | 50 | 51 | RECOVERY
            ) {
                // 817DB7AE: 7 logic ticks (+3/+5), not w05 event 5's 39.
                let frames = match src {
                    SLIDE | LONG_SLIDE => 2. * 14. + combat::evade_bonus_frames(a),
                    _ => 2. * 7. + combat::evade_bonus_frames(a),
                };
                movement::grant_evade_invulnerability(a, frames);
                movement::record_drawn_evade(
                    a,
                    if matches!(src, SLIDE | LONG_SLIDE) {
                        DrawnEvade::Roll
                    } else {
                        DrawnEvade::Step
                    },
                );
                if !matches!(src, 50 | 51) {
                    movement::spend_stamina(a, COST, 300.);
                }
            }
            true
        }
    }

    unsafe fn load(&mut self, a: u32, dash: bool) -> bool {
        unsafe {
            if let Some(ammo) = fire::ammo(a)
                && ammo.loaded < ammo.capacity
                && fire::can_reload(a)
            {
                self.chamber = Some(Chamber {
                    ammo,
                    lock: Aim::default(),
                });
                return self.enter(a, if dash { DASH_LOAD } else { LOAD });
            }
            false
        }
    }

    unsafe fn roll(&mut self, a: u32) -> bool {
        unsafe {
            if movement::has_evade_stamina(a, COST) && action::transition_to(a, 1, 6) {
                self.clear();
                return true;
            }
            false
        }
    }

    unsafe fn chain(&mut self, a: u32, r: u8, p: Press, frame: f32) -> bool {
        unsafe {
            let Some(ch) = self.chamber else {
                hud::publish(None);
                return false;
            };
            if self.failed {
                hud::publish(None);
                return false;
            }
            let current = fire::ammo(a);
            if current.is_some_and(|now| now.index != ch.ammo.index || !now.eligible()) {
                self.failed = true;
                hud::publish(None);
                return false;
            }
            let window = shot_window(r);
            self.animation.media.cue_just(a, window, frame);
            let gauge = window.gauge(frame);
            hud::publish(gauge);
            if p.key == Key::None {
                return false;
            }
            let loaded = current.is_some_and(|am| am.loaded != 0);
            if let Some(id) = window.decide(p, loaded) {
                if id == LOAD {
                    return self.load(a, false);
                }
                if matches!(id, LEFT | RIGHT | BACK) && !movement::has_evade_stamina(a, COST) {
                    return false;
                }
                return self.enter(a, id);
            }
            if p.key == Key::Evade {
                // While the bar is visible, a forward press or a mistimed
                // evade must not fall through into the GU forward roll.
                return gauge.is_none() && self.roll(a);
            }
            // Request 71: a miss consumes this opportunity, never buffer
            // an early press into the first successful frame.
            self.failed = true;
            hud::publish(None);
            false
        }
    }

    unsafe fn advance(&mut self, a: u32, input: &Input, id: u8, flick: bool, dt: f32) -> bool {
        unsafe {
            if self.animation.id() != Some(id) || action::waiting_to_start(a) {
                // Never recreate inventory or projectile events when a controller
                // resumes inside an old action after suspension or a gear change.
                if !action::waiting_to_start(a) || firing(id) || matches!(id, LOAD | DASH_LOAD) {
                    self.finish(a);
                    return true;
                }
                return self.enter(a, id);
            }
            let sample = MotionFrame::sample(a);
            let p = press(a, input, sample.frame, &mut self.press);
            let src = source(id);
            if (matches!(src, SPRINT | BRAKE)
                || input.command(64)
                || input.command(65)
                || input.command(66))
                && action::activate_hunter_art(a)
            {
                self.clear();
                return true;
            }
            if self.animation.packed != action::packed_motion(a) {
                self.finish(a);
                return true;
            }
            if let Some(r) = recoil(id)
                && self.chain(a, r, p, sample.frame)
            {
                return true;
            }
            if running(id) {
                let has_direction = movement::steer(a);
                if dt > 0. {
                    movement::drain_running_stamina(a);
                }
                if id == SPRINT {
                    if input.command(13) && action::transition_to(a, 1, 2) {
                        self.clear();
                        return true;
                    }
                    if p.key == Key::Evade && self.roll(a) {
                        return true;
                    }
                    let cycles = self.animation.cursor.as_ref().unwrap().time.cycles;
                    if sprint::can_brake(sample.frame, cycles) {
                        if !has_direction || !movement::has_stamina(a) {
                            return self.enter(a, BRAKE);
                        }
                        if p.key == Key::Chord && movement::has_evade_stamina(a, COST) {
                            let long = [166, 267, 285, 318]
                                .into_iter()
                                .any(|s| hunter::has_skill(a, s));
                            return self.enter(a, if long { LONG_SLIDE } else { SLIDE });
                        }
                        if p.key == Key::Reload && self.load(a, true) {
                            return true;
                        }
                        if p.key == Key::Shoot {
                            // Exit movement before handing the opening shot back to GU.
                            self.finish(a);
                            return false;
                        }
                    }
                }
            }
            if matches!(id, LEFT | RIGHT) && sample.blend <= 0. {
                // 817DBA90 / 817DBB2E: latch one lateral input in [22,44)
                // and commit from sample 30, before clip 1437/1438 ends.
                if self.second.is_none()
                    && p.key == Key::Evade
                    && (22.0..44.0).contains(&sample.frame)
                {
                    self.second = p.side();
                }
                if sample.frame >= 30.
                    && let Some(side) = self.second.take()
                    && movement::has_evade_stamina(a, COST)
                {
                    return self.enter(a, SECOND + side);
                }
            }
            if matches!(id, BASH | 17 | 18) {
                let c = self.animation.cursor.as_mut().unwrap();
                c.time.frame = sample.frame;
                c.time.blend = sample.blend * 0.5;
                let bits = match p.key {
                    Key::Chord => 4,
                    Key::Evade => 1,
                    _ if input.weapon_command(6) => 4,
                    _ => 0,
                };
                if let Some(branch) = c.branch(bits, |cond| {
                    cond == 0 || cond == 2 && movement::has_evade_stamina(a, COST)
                }) {
                    match branch {
                        17 | 18 => return self.enter(a, branch as u8),
                        72 if self.roll(a) => return true,
                        _ => {}
                    }
                }
            }
            let restart = matches!(id, SLIDE | LONG_SLIDE)
                && self
                    .animation
                    .cursor
                    .as_ref()
                    .is_some_and(|c| c.time.step == 2)
                && sample.frame >= 14.
                && input.stick_strength >= STICK_DEADZONE;
            if restart && movement::has_stamina(a) {
                return self.enter(a, SPRINT);
            }
            if self.animation.sample(a, sample) {
                if id == DASH_LOAD
                    && input.stick_strength >= STICK_DEADZONE
                    && movement::has_stamina(a)
                    && self.enter(a, SPRINT)
                {
                    return true;
                }
                self.finish(a);
                if id == BRAKE && flick && sprint::can_restart(a) {
                    self.enter(a, SPRINT);
                }
            }
            true
        }
    }

    unsafe fn tick(&mut self, a: u32, input: &Input) -> bool {
        unsafe {
            let current = action::current(a);
            let private = action::custom_id(current.0, current.1);
            if self.rapid.local(a, current, input) {
                self.pending = None;
                if self.animation.id().is_some() {
                    self.clear();
                }
                return true;
            }
            let drawn = action::weapon_drawn(a);
            let dt = movement::scene_frames(a).max(0.);
            let ground = movement::ground_idle(current);
            let flick = if drawn && (ground || private == Some(BRAKE)) {
                self.sprint.update(input, dt)
            } else {
                false
            };
            if let Some(id) = private {
                self.pending = None;
                return self.advance(a, input, id, flick, dt);
            }
            let was_running = self.animation.id().is_some_and(running);
            if self.animation.id().is_some() {
                self.clear()
            }
            let clip = motion::source_clip(a, action::packed_motion(a));
            self.animation.media.tick(a, clip, MotionFrame::sample(a));
            if current.0 == action::GROUP
                && let Some(gu) = fire::native_shot(current.1)
            {
                // The active ammo row may have been removed by last-round consumption.
                if action::phase(a) < 2 {
                    self.pending =
                        fire::ammo(a)
                            .filter(|m| m.eligible() && m.loaded > 0)
                            .map(|ammo| Chamber {
                                ammo,
                                lock: fire::aim(a),
                            });
                } else if action::phase(a) == 2 && read::<u8>(a, 6) == 1 {
                    self.chamber = self.pending.take().or_else(|| {
                        fire::ammo(a).filter(|m| m.eligible()).map(|ammo| Chamber {
                            ammo,
                            lock: fire::aim(a),
                        })
                    });
                    if self.chamber.is_some() {
                        return self.enter(a, opening(gu));
                    }
                }
                return false;
            }
            self.pending = None;
            if let Some(id) = combat::knockback_recovery(a, current, drawn, input, [RECOVERY; 2]) {
                return self.enter(a, id);
            }
            self.sprint
                .on_native(a, current, ground, drawn, was_running);
            if !ground || !drawn || !input::commands_enabled(a) || input::item_selector_active(a) {
                return false;
            }
            if input.command(64) || input.command(65) || input.command(66) {
                return false;
            }
            if input.command(0) && input.command(13) && input.command(1) && adam::perfect() {
                drawn_item(a);
                // A rejected item must not become the pending Y sheathe.
                return true;
            }
            if input.weapon_command(6)
                || input.weapon_command(23)
                || input.weapon_command(24)
                || input::attack_chord_pressed(a)
            {
                return self.enter(a, BASH);
            }
            if (flick
                || self.sprint.resume_pending()
                    && self.sprint.ready(
                        input.stick_strength >= STICK_DEADZONE,
                        movement::has_stamina(a),
                    ))
                && movement::has_stamina(a)
            {
                return self.enter(a, SPRINT);
            }
            false
        }
    }
}

static LOCAL: Shared<Option<Battle>> = Shared::new(None);
pub(crate) fn rapid_sample(actor: u32) -> Tail {
    LOCAL
        .try_with(|state| {
            state
                .as_ref()
                .filter(|b| b.actor == actor)
                .map_or(Tail::Unknown, |b| b.rapid.sample())
        })
        .unwrap_or_default()
}

pub(crate) fn locked_aim(actor: u32) -> Option<Aim> {
    LOCAL
        .try_with(|state| {
            let b = state.as_ref()?;
            (b.actor == actor
                && b.animation
                    .id()
                    .is_some_and(|id| firing(id) || recoil(id).is_some()))
            .then(|| b.chamber.map(|ch| ch.lock))
            .flatten()
        })
        .flatten()
}
pub unsafe extern "C" fn update(actor: u32, input: &Input) -> u32 {
    let (result, announce) = LOCAL
        .try_with(|state| unsafe {
            let equipment = read(actor, 5060);
            if state
                .as_ref()
                .is_none_or(|b| b.actor != actor || b.equipment != equipment)
            {
                hud::publish(None);
                *state = Some(Battle {
                    actor,
                    equipment,
                    ..Default::default()
                });
            }
            let b = state.as_mut().unwrap();
            let before = b.rapid.sample();
            let result = if b.tick(actor, input) { 0 } else { PASS };
            let after = b.rapid.sample();
            (
                result,
                before != after && !matches!(after, Tail::Unknown | Tail::Open),
            )
        })
        .unwrap_or((PASS, false));
    // The GU position sender calls our encoder synchronously. Release
    // LOCAL before sending so it can read the newly committed decision.
    if announce {
        unsafe { peer::announce_tail(actor) };
    }
    result
}
pub unsafe extern "C" fn suspend(_: u32) {
    LOCAL.try_with(|state| *state = None);
    hud::publish(None);
}
pub unsafe extern "C" fn exit(a: u32, _: ExitReason) {
    unsafe { suspend(a) }
}

// Ordinary shot, rapid fire, native reload, sights, arts and draw chains stay on w06.
pub unsafe extern "C" fn request(_: u32, raw: *const ActionRequest) -> u32 {
    if raw.is_null() || unsafe { (*raw).draw_route } {
        PASS
    } else {
        NATIVE_ACTION
    }
}
pub unsafe extern "C" fn bind_commands(actor: u32, table: u32) -> *const CommandSet {
    let (g, s) = unsafe { action::current(actor) };
    if action::custom_id(g, s).is_some_and(running) {
        movement::climb_commands(table)
    } else {
        core::ptr::null()
    }
}
