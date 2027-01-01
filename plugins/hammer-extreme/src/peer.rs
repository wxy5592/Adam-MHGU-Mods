//! The accepted slot embeds spin strength and the two move-sigil flags.
//! No position bits, local controller state or input reads on a remote.
use crate::{WEAPON, battle::Animation, program::ACTIONS, write};
use mhgu_sdk::weapon::style::{
    action, hunter, movement,
    remote::{PeerStates, Playback, Roster},
};

pub static PLAYBACK: Playback = Playback {
    tick,
    observe: Some(observe),
    action_state: None,
};
static PEERS: PeerStates<Remote> = PeerStates::new();
#[derive(Default)]
struct Remote {
    animation: Animation,
    area: u8,
    accepted: Option<u8>,
}
unsafe extern "C" fn observe(_: u32) {
    unsafe {
        PEERS.visit_live(WEAPON, |_, a, r| {
            let (g, s) = action::current(a);
            if !action::custom(g, s) || hunter::area(a) != r.area || !hunter::is_alive(a) {
                r.animation.clear();
                r.accepted = None;
            }
        })
    }
}
unsafe extern "C" fn tick(a: u32, id: u8) {
    unsafe {
        let Some(index) = Roster::current().and_then(|r| r.peer_index(a)) else {
            return;
        };
        if hunter::equipped_weapon(a) != Some(WEAPON)
            || !ACTIONS.contains(id)
            || !hunter::is_alive(a)
        {
            return;
        }
        PEERS.update(index, a, |slot, _| {
            let r = slot.get_or_insert_with(Remote::default);
            if r.area != hunter::area(a) {
                r.animation.clear();
                r.accepted = None;
                r.area = hunter::area(a);
            }
            if action::waiting_to_start(a) {
                if r.accepted == Some(id) {
                    write(a, 5, 1u8);
                    return;
                }
                r.accepted = Some(id);
                if !r.animation.start(a, id, index + 1) {
                    r.animation.clear();
                }
            } else if r.animation.id() == Some(id)
                && r.animation
                    .sample(
                        a,
                        action::MotionFrame::sample(a),
                        movement::scene_frames(a).max(0.),
                    )
                    .is_some()
            {
                r.animation.clear();
            }
        })
    }
}
