//! Native w01 wave triggers. 07 lends its existing HDP and expansion hooks.
//! Standard SDK 16ABAC invokes our registered collision pass even for Guild.
use crate::{collision, read};
use mhgu_sdk::{
    service,
    sync::Shared,
    weapon::style::{
        self, action, hunter,
        remote::{PLAYER_COUNT, Roster},
    },
};

#[repr(C)]
struct Host {
    enabled: extern "C" fn() -> bool,
}
#[repr(C)]
struct Bridge {
    arm: unsafe extern "C" fn(u32, u32),
    expand: unsafe extern "C" fn(u32, u32) -> u32,
    receive: unsafe extern "C" fn(u32, u32),
    leave: unsafe extern "C" fn(u32),
    native: unsafe extern "C" fn(u32) -> bool,
}
static BRIDGE: Bridge = Bridge {
    arm,
    expand: collision::expand,
    receive,
    leave,
    native,
};

pub(super) unsafe fn publish() {
    if !unsafe {
        service::publish(
            c"frontier::SnsWaveV1",
            u32::from_le_bytes(*b"SNW1"),
            &BRIDGE,
        )
    } {
        forge::log::prelude::warn!("Native SnS wave bridge unavailable");
    }
}

fn host() -> Option<&'static Host> {
    unsafe { service::find_on_game_thread(c"frontier::SnsHostV1", u32::from_le_bytes(*b"SNH1")) }
}

#[derive(Clone, Copy, PartialEq)]
struct Owner {
    actor: u32,
    equipment: u32,
    area: u8,
}

#[derive(Clone, Copy)]
struct Pending {
    slot: u16,
    hit: u32,
    serial: u16,
}

#[derive(Clone, Copy)]
struct State {
    owner: Owner,
    pending: Option<Pending>,
    // Peers expire without another periodic position packet.
    remaining: f32,
}
static STATES: Shared<[Option<State>; 1 + PLAYER_COUNT]> = Shared::new([None; 1 + PLAYER_COUNT]);

unsafe fn owner(actor: u32, roster: &Roster) -> Option<Owner> {
    unsafe {
        if actor == 0
            || !hunter::is_quest(actor)
            || hunter::equipped_weapon(actor) != Some(crate::WEAPON)
            || !hunter::is_alive(actor)
            || !hunter::visible_to(actor, roster.local())
        {
            return None;
        }
        Some(Owner {
            actor,
            equipment: read(actor, 5060),
            area: hunter::area(actor),
        })
    }
}

// This is a local-style query. Remote eligibility comes from the sender.
unsafe extern "C" fn native(actor: u32) -> bool {
    unsafe {
        hunter::local() == Some(actor)
            && hunter::is_quest(actor)
            && hunter::equipped_weapon(actor) == Some(crate::WEAPON)
            && style::selected(crate::WEAPON).is_none()
    }
}

fn clear(index: usize) {
    if STATES.with(|s| s[index].take().is_some()) {
        collision::clear(index, true);
    }
}

pub(super) unsafe extern "C" fn leave(actor: u32) {
    for index in 0..=PLAYER_COUNT {
        if live(index, actor) {
            clear(index);
        }
    }
}

pub(super) fn live(index: usize, actor: u32) -> bool {
    STATES.with(|s| s[index].is_some_and(|st| st.owner.actor == actor))
}

unsafe fn refresh(index: usize, owner: Owner) {
    if STATES.with(|s| s[index].map(|st| st.owner)) != Some(owner) {
        clear(index);
        unsafe { collision::preload_wave() };
        STATES.with(|s| {
            s[index] = Some(State {
                owner,
                pending: None,
                remaining: 240.,
            })
        });
    } else {
        STATES.with(|s| {
            if let Some(st) = &mut s[index] {
                st.remaining = 240.;
            }
        });
    }
}

unsafe extern "C" fn receive(actor: u32, on: u32) {
    unsafe {
        let Some(roster) = Roster::current() else {
            return;
        };
        let Some(index) = roster.peer_index(actor).map(|i| i + 1) else {
            return;
        };
        if on == 1
            && let Some(peer) = owner(actor, &roster)
        {
            refresh(index, peer);
        } else {
            clear(index);
        }
    }
}

unsafe fn local(roster: &Roster, host: &Host) -> Option<Owner> {
    unsafe {
        let actor = roster.local();
        if !native(actor) || !(host.enabled)() {
            return None;
        }
        owner(actor, roster)
    }
}

pub(super) unsafe fn eligible(actor: u32) -> Option<usize> {
    unsafe {
        let host = host()?;
        let roster = Roster::current()?;
        if actor == roster.local() {
            refresh(0, local(&roster, host)?);
            Some(0)
        } else {
            let index = roster.peer_index(actor)? + 1;
            let peer = owner(actor, &roster)?;
            STATES.with(|s| s[index].filter(|st| st.owner == peer).map(|_| index))
        }
    }
}

unsafe extern "C" fn arm(actor: u32, hit: u32) {
    unsafe {
        // 1169A7C -> 116A83C -> 2A8D10. The three spin rows use the same
        // clip 5105 and HDP 13 at 16AC198. GU creates the blade at frame zero.
        let (group, slot) = action::current(actor);
        if group != action::GROUP || !matches!(slot, 15 | 62 | 63) {
            return;
        }
        let Some(index) = eligible(actor) else { return };
        let pending = Pending {
            slot,
            hit,
            serial: read(hit, 52),
        };
        STATES.with(|s| {
            if let Some(st) = &mut s[index] {
                st.pending = Some(pending);
            }
        });
    }
}

pub(super) unsafe fn pass() {
    unsafe {
        let Some((host, roster)) = host().zip(Roster::current()) else {
            for index in 0..=PLAYER_COUNT {
                clear(index);
            }
            return;
        };
        if let Some(current) = local(&roster, host) {
            refresh(0, current);
        } else {
            clear(0);
        }
        let clock = read::<u32>(forge::mem::text_addr(), 0x2126764);
        if clock == 0 {
            return;
        }
        let dt = read::<f32>(clock, 104).max(0.);
        for index in 0..=PLAYER_COUNT {
            let Some(st) = STATES.with(|s| s[index]) else {
                continue;
            };
            let actor = st.owner.actor;
            if index != 0 {
                if roster.peer(index - 1) != Some(actor)
                    || owner(actor, &roster) != Some(st.owner)
                    || st.remaining <= dt
                {
                    clear(index);
                    continue;
                }
                STATES.with(|s| {
                    if let Some(st) = &mut s[index] {
                        st.remaining -= dt;
                    }
                });
            }
            let Some(p) = st.pending else { continue };
            let current = action::current(actor) == (action::GROUP, p.slot)
                && read::<u16>(p.hit, 52) == p.serial
                && read::<u32>(p.hit, 12) == actor;
            // FZ state 2 event 13 occurs at 30. This lies inside GU's HDP 13
            // window [26,32). Use the motion playhead so hitstop cannot double-fire.
            if current && (dt == 0. || read::<f32>(actor, 1280) < 30.) {
                continue;
            }
            STATES.with(|s| {
                if let Some(st) = &mut s[index] {
                    st.pending = None;
                }
            });
            if current {
                collision::launch_native(actor, index);
            }
        }
    }
}
