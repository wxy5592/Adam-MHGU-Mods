//! GU 1FED90 and 1FF308 own packet +16 bits 16..19 (chamber) and +106
//! (selected shell). The remote path never consumes ammo or reads local bonuses.
use crate::{
    WEAPON,
    battle::{self, Animation},
    fire, media, native,
    program::*,
    read, write,
};
use mhgu_sdk::weapon::style::{
    action, hunter,
    remote::{PeerStates, Playback, PositionSample, PositionState, Roster},
};

pub static PLAYBACK: Playback = Playback {
    tick,
    observe: Some(observe),
    action_state: None,
};
pub(super) static POSITION: PositionState = PositionState { encode, decode };
static PEERS: PeerStates<Remote> = PeerStates::new();
#[derive(Default)]
struct Remote {
    animation: Animation,
    rapid: fire::Rapid,
    accepted: Option<u8>,
    aim: Option<fire::Aim>,
    pending_aim: Option<(u8, u16, u16)>,
    area: u8,
}

// A periodic position may arrive after the peer's next launch. Send
// one ordinary stamped GU position on each decision. Keep the periodic
// copy for loss recovery, without modifying GU's position timer.
pub(crate) unsafe fn announce_tail(actor: u32) {
    unsafe {
        let (group, slot) = action::current(actor);
        if !action::custom_id(group, slot).is_some_and(|id| fire::Rapid::pierce_action(actor, id))
            || read::<u32>(actor, 5068) & 1 == 0
            || read::<u32>(actor, 5232) != 0
            || read::<i32>(actor, 10560) > 0
            || read::<u8>(actor, 9493) & 0x80 != 0
            || !hunter::is_alive(actor)
            || hunter::local() != Some(actor)
            || !hunter::in_displayed_area(actor)
        {
            return;
        }
        // Same quest process and availability checks as GU 29C368.
        let network = read::<u32>(forge::mem::text_addr(), 0x18843f0);
        if network == 0 {
            return;
        }
        let process = native!(0x227b3c, network, 6);
        if process != 0 && read::<u8>(process, 16) != 0 && read::<u32>(process, 36) != 0 {
            native!(0x200438, process, actor);
        }
    }
}

// 1FED90 carries yaw at +50 and truncates the live sight (+5304) at +12.
// It does not carry the original shot's combined slope and sight pitch.
// Keeping the weapon field absent gives a stamped action seven bits. Encode
// -90..90 degrees with 0, +/-90 exact, at most 0.715 degrees of rounding.
unsafe extern "C" fn encode(actor: u32) -> PositionSample {
    let (group, slot) = unsafe { action::current(actor) };
    let id = action::custom_id(group, slot);
    // The same seven bits encode different data under different action
    // stamps. Never interpret a J pitch as a pierce decision or vice versa.
    let action = if id.is_some_and(|id| unsafe { fire::Rapid::pierce_action(actor, id) }) {
        battle::rapid_sample(actor) as u8
    } else if id.is_some_and(|id| recoil(id).is_some() || firing(id)) {
        battle::locked_aim(actor).map_or(u8::MAX, |aim| {
            let pitch = i32::from(aim.pitch as i16).clamp(-0x4000, 0x4000);
            let magnitude = (pitch.abs() * 63 + 0x2000) / 0x4000;
            (63 + pitch.signum() * magnitude) as u8
        })
    } else {
        u8::MAX
    };
    PositionSample {
        action,
        weapon: u8::MAX,
    }
}

// The SDK verifies the private action, serial and hunter before decoding.
// A sample can precede its first animation tick. Late samples only correct
// subsequent shots, never replay an earlier projectile or muzzle effect.
unsafe extern "C" fn decode(actor: u32, sample: PositionSample) {
    unsafe {
        if sample.weapon != u8::MAX || sample.action > 126 || !hunter::is_alive(actor) {
            return;
        }
        let Some(roster) = Roster::current() else {
            return;
        };
        let Some(index) = roster.peer_index(actor) else {
            return;
        };
        let (group, slot) = action::current(actor);
        let Some(id) = action::custom_id(group, slot) else {
            return;
        };
        if fire::Rapid::pierce_action(actor, id) {
            if hunter::equipped_weapon(actor) == Some(WEAPON)
                && hunter::visible_to(actor, roster.local())
            {
                PEERS.update(index, actor, |slot, _| {
                    let r = slot.get_or_insert_with(Remote::default);
                    r.enter_area(hunter::area(actor));
                    r.rapid.receive(sample.action);
                });
            }
            return;
        }
        if recoil(id).is_none() && !firing(id) {
            return;
        }
        let value = i32::from(sample.action) - 63;
        let pitch = (value.signum() * ((value.abs() * 0x4000 + 31) / 63)) as u16;
        PEERS.update(index, actor, |slot, _| {
            let r = slot.get_or_insert_with(Remote::default);
            r.enter_area(hunter::area(actor));
            if r.accepted == Some(id) {
                if let Some(lock) = &mut r.aim {
                    lock.pitch = pitch
                }
            } else {
                // 1FFFF4 has already replaced +5280 by the sender's current
                // facing. 1FF308 also wrote the accepted shot yaw to +4076.
                r.pending_aim = Some((id, pitch, read(actor, 4076)));
            }
        });
    }
}

impl Remote {
    fn enter_area(&mut self, area: u8) {
        if area != self.area {
            *self = Self {
                area,
                ..Default::default()
            }
        }
    }
}

unsafe extern "C" fn observe(_: u32) {
    unsafe {
        PEERS.visit_live(WEAPON, |_, actor, r| {
            let (group, slot) = action::current(actor);
            if !action::custom(group, slot)
                || hunter::area(actor) != r.area
                || !hunter::is_alive(actor)
            {
                *r = Remote::default();
            }
        });
    }
}
unsafe extern "C" fn tick(actor: u32, id: u8) {
    unsafe {
        let Some(index) = Roster::current().and_then(|r| r.peer_index(actor)) else {
            return;
        };
        if hunter::equipped_weapon(actor) != Some(WEAPON)
            || !ACTIONS.contains(id)
            || !hunter::is_alive(actor)
        {
            return;
        }
        PEERS.update(index, actor, |slot, _| {
            let r = slot.get_or_insert_with(Remote::default);
            r.enter_area(hunter::area(actor));
            if fire::Rapid::owns(id) {
                r.accepted = None;
                r.aim = None;
                r.pending_aim = None;
                r.animation.clear();
                r.rapid.peer(actor, id);
                return;
            }
            r.rapid = Default::default();
            if action::waiting_to_start(actor) {
                // A repeated action packet can reset phase 0. Successive
                // shots use alternating private slots even at the same recoil.
                if r.accepted == Some(id) {
                    write(actor, 5, 1u8);
                    return;
                }
                r.accepted = Some(id);
                if id <= 2 || (firing(id) && r.aim.is_none()) {
                    r.aim = Some(fire::aim(actor))
                }
                if let Some((_, pitch, yaw)) =
                    r.pending_aim.take().filter(|(action, ..)| *action == id)
                    && let Some(lock) = &mut r.aim
                {
                    lock.pitch = pitch;
                    if id <= 2 {
                        lock.yaw = yaw;
                    }
                }
                if !r.animation.start(actor, id) {
                    return;
                }
                if firing(id) {
                    let ammo = read::<u8>(actor, 11128);
                    let lock = r.aim.unwrap_or_else(|| fire::aim(actor));
                    if fire::peer_shoot(
                        actor,
                        ammo,
                        lock,
                        shot_power(id),
                        matches!(source(id), 50 | 51),
                    ) {
                        media::muzzle(actor, perfect(id))
                    }
                }
                if recoil(id).is_none() {
                    r.aim = None
                }
            } else if r.animation.id() == Some(id)
                && r.animation
                    .sample(actor, action::MotionFrame::sample(actor))
            {
                r.animation.clear();
            }
        })
    }
}
