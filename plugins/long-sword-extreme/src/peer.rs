//! Long-sword state and persistent contacts for each receiving hunter.
use crate::battle::Battle;
use mhgu_sdk::weapon::style::{
    action, hunter,
    remote::{self, PLAYER_COUNT, PeerStates, Playback, Roster},
};

pub(super) static PLAYBACK: Playback = Playback {
    tick,
    observe: Some(observe),
    // GU long sword has no spare action-state bits in the standard SDK.
    action_state: None,
};

// Send only the weapon-day buff. Legacy or absent data must retain the
// previous peer damage path. A lost final packet cannot leave a permanent buff.
const STEP: f32 = crate::program::FULL_DURATION / 3.;
static DAY: PeerStates<f32> = PeerStates::new();

unsafe extern "C" fn observe(_local: u32) {
    unsafe {
        DAY.visit_live(crate::WEAPON, |_, actor, left| {
            *left = (*left - crate::read::<f32>(actor, 28).max(0.)).max(0.);
            if crate::read::<i16>(actor, 5078) <= 0 {
                *left = 0.;
            }
        });
    }
}

pub(super) unsafe fn full_day(actor: u32) -> bool {
    let Some(roster) = (unsafe { Roster::current() }) else { return false };
    let Some(index) = roster.peer_index(actor) else { return false };
    if unsafe { DAY.live(index, &roster, crate::WEAPON) } != Some(actor) {
        return false;
    }
    let mut active = false;
    DAY.update(index, actor, |left, _| active = left.is_some_and(|t| t > 0.));
    active
}

unsafe extern "C" fn position(actor: u32) -> remote::PositionSample {
    remote::PositionSample {
        action: crate::battle::sigil_state(actor),
        weapon: libm::ceilf(crate::battle::full_day(actor) / STEP) as u8,
    }
}

unsafe extern "C" fn receive(actor: u32, sample: remote::PositionSample) {
    // SDK position bits 25..26 may carry 07's Azure level. Keep the bit-24
    // action flag independent. Missing or stale samples still report 0xff.
    if sample.action <= 7
        && let Some(index) = (unsafe { Roster::current() }).and_then(|r| r.peer_index(actor))
    {
        PEERS.update(index, actor, |saved, changed| {
            let slot = Slot(index + 1);
            if changed {
                slot.reset_contacts();
            }
            saved.get_or_insert_with(|| Battle::peer(slot)).receive_sigil(actor, sample.action & 1 != 0);
        });
    }
    if sample.weapon <= 3
        && let Some(index) = (unsafe { Roster::current() }).and_then(|r| r.peer_index(actor))
    {
        DAY.update(index, actor, |left, _| {
            *left = (sample.weapon > 0).then_some(f32::from(sample.weapon) * STEP);
        });
    }
}

pub(super) static POSITION: remote::PositionState = remote::PositionState {
    encode: position,
    decode: receive,
};

static PEERS: PeerStates<Battle> = PeerStates::new();

#[derive(Clone, Copy, Default, PartialEq, Eq)]
pub(super) struct Slot(pub usize);
pub(super) const LOCAL: Slot = Slot(0);
pub(super) const COUNT: usize = 1 + PLAYER_COUNT;

impl Slot {
    pub(super) fn of(actor: u32) -> Self {
        unsafe {
            Roster::current()
                .and_then(|roster| {
                    let index = roster.peer_index(actor)?;
                    PEERS.live(index, &roster, crate::WEAPON)?;
                    Some(Self(index + 1))
                })
                .unwrap_or(LOCAL)
        }
    }

    pub(super) fn live(self) -> Option<u32> {
        let Some(index) = self.0.checked_sub(1) else {
            return crate::local_actor();
        };
        unsafe { PEERS.live(index, &Roster::current()?, crate::WEAPON) }
    }

    fn reset_contacts(self) {
        crate::instant::reset(self);
        crate::discharge::reset(self);
        crate::release::reset(self);
    }
}

unsafe extern "C" fn tick(actor: u32, state: u8) {
    unsafe {
        let Some(index) = Roster::current().and_then(|roster| roster.peer_index(actor)) else {
            return;
        };
        if hunter::equipped_weapon(actor) != Some(crate::WEAPON) {
            return;
        }
        let slot = Slot(index + 1);
        PEERS.update(index, actor, |playback, changed| {
            if changed {
                slot.reset_contacts();
            }
            playback
                .get_or_insert_with(|| Battle::peer(slot))
                .play_received(actor, state);
        });
    }
}

pub(super) unsafe fn collision_pass(slot: Slot) {
    let actor = slot.live();
    let Some(index) = slot.0.checked_sub(1) else {
        if let Some(actor) = actor {
            unsafe { crate::battle::submit_local_counter(actor) };
        }
        return;
    };
    // Native recoil and arts never call the style's peer action handler.
    let actor = actor.unwrap_or(0);
    PEERS.update(index, actor, |playback, changed| {
        if changed {
            slot.reset_contacts();
        }
        if let Some(battle) = playback {
            unsafe { battle.submit_counter_strike(actor) };
            let (group, index) = unsafe { action::current(actor) };
            if !unsafe { hunter::in_displayed_area(actor) } || !matches!(action::custom_id(group, index), Some(48..=53 | 71 | 72)) {
                battle.clear_action_effects();
            }
        }
    });
}
