//! Received actions replay the w06 program on an independent hunter clock.
use super::*;
use mhgu_sdk::weapon::style::remote::{self, Roster};

unsafe fn with_peer(actor: u32, visit: impl FnOnce(&mut Battle)) {
    unsafe {
        let Some(index) = Roster::current().and_then(|r| r.peer_index(actor)) else {
            return;
        };
        let equipment = read(actor, 5060);
        BATTLES.update_peer(index, actor, |saved, _| {
            if saved.as_ref().is_none_or(|b| b.equipment != equipment) {
                *saved = Some(Battle::fresh(actor, equipment, true));
            }
            visit(saved.as_mut().unwrap());
        });
    }
}
unsafe extern "C" fn encode(actor: u32) -> u8 {
    if controlled(actor) {
        bits(actor)
    } else {
        u8::MAX
    }
}
unsafe extern "C" fn decode(actor: u32, value: u8) {
    if value <= 7 {
        unsafe {
            with_peer(actor, |b| {
                DEMONS.with(actor, |d| {
                    d.flame = if value & 4 != 0 {
                        program::FLAME_MAX
                    } else {
                        0
                    }
                });
                b.set_phase(actor, value & 3);
            })
        }
    } else if BATTLES.owner(actor).is_some_and(|m| !m.role.controlled()) {
        // A stock or legacy sender no longer declares an active custom mode.
        BATTLES.remove(actor);
        DEMONS.remove(actor);
    }
}
unsafe extern "C" fn tick(actor: u32, state: u8) {
    unsafe { with_peer(actor, |b| b.play_received(actor, state)) };
}
impl Battle {
    unsafe fn play_received(&mut self, actor: u32, state: u8) {
        unsafe {
            if read::<u8>(actor, 5) == 0 {
                self.begin(actor, state);
                return;
            }
            let Some(cursor) = self.cursor.as_mut().filter(|c| c.state == state) else {
                return;
            };
            if self.packed != read::<u16>(actor, 1204) {
                return;
            }
            let Some(step) = program::step(state, cursor.time.step) else {
                return;
            };
            let sample = action::MotionFrame::sample(actor);
            let wrapped = cursor.time.observe(sample.frame, sample.blend * 0.5);
            let finished = if step.op == 3 && step.until != 0 {
                step.reached_frame(sample.frame)
            } else {
                step.complete(cursor.time, sample, wrapped)
            };
            sound::update(&mut self.audio, actor, Some(step.clip), sample.frame, None);
            self.effects.motion_events(actor, step.clip, sample);
            self.events(actor);
            if program::aerial_motion(state).is_some() && step.op == 5 && sample.ended {
                self.start_step(actor);
            } else if finished {
                self.cursor.as_mut().unwrap().time.step += 1;
                self.start_step(actor);
            }
        }
    }
}
unsafe extern "C" fn observe(local: u32) {
    unsafe {
        BATTLES.visit_peers(crate::WEAPON, |_, actor, b| {
            let current = action::current(actor);
            let custom = action::custom_id(current.0, current.1);
            let drawn = native!(0x2a2444, actor) != 0;
            let dt = read::<f32>(actor, 28).max(0.);
            if custom.is_none() && b.cursor.take().is_some() {
                b.polish.leave_action();
                b.effects.clear_action();
            }
            b.polish.tick(
                actor,
                dt,
                drawn,
                current.0 == action::GROUP && !matches!(custom, Some(SPRINT | BRAKE)),
            );
            let visible = drawn && mhgu_sdk::weapon::style::hunter::visible_to(actor, local);
            b.effects.sharpen_glint(
                actor,
                visible && b.polish.active(),
                if melee::hitstop_active(actor) { 0. } else { dt },
            );
            let mode = if visible { bits(actor) } else { 0 };
            b.effects.demon(actor, mode & 3, mode & 4 != 0, dt);
        })
    }
}
pub(crate) static PLAYBACK: remote::Playback = remote::Playback {
    tick: tick,
    observe: Some(observe),
    action_state: Some(&remote::ActionState {
        encode: encode,
        decode: decode,
    }),
};

// Leave all three action-packet bits to demon phase and full flame. Periodic
// positions carry the next chain's setting plus the current chain's result.
unsafe extern "C" fn encode_polish(actor: u32) -> remote::PositionSample {
    let bonus = BATTLES
        .try_with(actor, |saved| {
            saved
                .as_ref()
                .filter(|b| b.owner == actor)?
                .polish
                .chain_bonus()
        })
        .flatten();
    remote::PositionSample {
        action: bonus.map_or(u8::MAX, u8::from),
        weapon: u8::from(flavor::enabled(flavor::BLADE_POLISH))
            | (u8::from(flavor::enabled(flavor::BLADE_SWEEP)) << 1),
    }
}

unsafe extern "C" fn decode_polish(actor: u32, sample: remote::PositionSample) {
    unsafe {
        with_peer(actor, |b| {
            let mut weapon = sample.weapon;
            if weapon <= 3 {
                b.peer_sweep = weapon & 2 != 0;
                weapon &= 1;
            }
            // GU position bits 25..26 carry Azure Dual Blades when 07 is
            // present. Keep the SDK's absent-action sentinel intact.
            let bonus = match sample.action {
                0..=7 => sample.action & 1,
                other => other,
            };
            b.polish.receive(actor, bonus, weapon);
        })
    };
}

pub(crate) static POSITION: remote::PositionState = remote::PositionState {
    encode: encode_polish,
    decode: decode_polish,
};
