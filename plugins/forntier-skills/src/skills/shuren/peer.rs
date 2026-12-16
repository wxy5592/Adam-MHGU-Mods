use super::{SKILL, local, read};
use crate::skills::events::party::SHUREN;
use mhgu_sdk::{
    sync::Shared,
    weapon::style::{hunter, remote::Roster},
};

static PENDING: Shared<Option<(u32, u32, u8)>> = Shared::new(None);

pub(super) fn changed() {
    SHUREN.changed();
}

pub(super) unsafe fn send(actor: u32, packet: u32) {
    unsafe { SHUREN.send(actor, packet, SKILL.enabled() && local(actor)) }
}

pub(super) unsafe fn receive(slot: usize, packet: u32) {
    unsafe { SHUREN.receive(slot, packet) }
}

pub(super) unsafe fn enabled(actor: u32) -> bool {
    unsafe { SHUREN.enabled(actor) }
}

pub(super) unsafe fn tick(roster: Option<&Roster>) {
    PENDING.with(|pending| *pending = None);
    unsafe {
        let active = SKILL.enabled() && roster.is_some_and(|r| local(r.local()));
        SHUREN.tick(roster, active);
    }
}

// 178B00 has already chosen the source. A 0xffff monster id alone is
// ambiguous (bombs, terrain, etc.). Require a live typed peer as well.
pub(super) unsafe fn remember(actor: u32, contact: u32, kind: u8) {
    unsafe {
        if hunter::local() != Some(actor) {
            return;
        }
        let mut next = None;
        if read::<u8>(contact, 109) == 1 && kind != 66 {
            let source = if read::<u8>(contact, 16) == 0 {
                read(contact, 12)
            } else if read::<u8>(contact, 110) == 0 {
                read(contact, 112)
            } else {
                0
            };
            if source != 0 && enabled(source) {
                next = Some((actor, source, kind));
            }
        }
        PENDING.with(|pending| *pending = next);
    }
}

pub(super) unsafe fn consume(actor: u32, kind: u8) -> bool {
    unsafe {
        if hunter::local() != Some(actor) {
            return false;
        }
        let Some((victim, source, recorded)) = PENDING.with(Option::take) else {
            return false;
        };
        victim == actor
            && recorded == kind
            && read::<u16>(actor, 12826) == 0xffff
            && read::<u8>(actor, 12886) == 1
            && enabled(source)
            && hunter::area(actor) == hunter::area(source)
            && !hunter::is_restrained(actor)
    }
}
