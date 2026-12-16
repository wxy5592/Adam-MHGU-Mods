//! Let GU damage observers see one reflected contact at the selected body part.
//! The contact exists only for the synchronous 170968 call. Never put it in
//! GU's collision pool, call a foreign mod directly, or apply a second hit.
use super::{Pending, settle};
use crate::skills::events::{self, Dispatch};
use core::sync::atomic::{AtomicU32, Ordering};
use mhgu_sdk::combat::collision::hurt::Monster;

static ACTIVE: AtomicU32 = AtomicU32::new(0);

// Offset zero is a native GU contact. Only the game-thread callback that
// matches ACTIVE may use the Rust fields after it, and only during dispatch.
#[repr(C, align(16))]
struct Frame<'a> {
    contact: [u8; 184],
    hit: &'a Pending,
    sent: bool,
}

pub(in crate::skills::reflect) unsafe fn intercept(manager: u32, contact: u32, actor: u32) -> bool {
    unsafe {
        if contact == 0 || ACTIVE.load(Ordering::Acquire) != contact {
            return false;
        }
        let frame = &mut *(contact as *mut Frame<'_>);
        let hit = frame.hit;
        if !frame.sent && manager == hit.manager && actor == hit.target.actor {
            frame.sent = true;
            settle(hit);
        }
        true
    }
}

pub(super) unsafe fn queue(monster: &Monster<'_>, hit: &Pending) {
    unsafe {
        if !events::Source::Contact.ready() {
            return fallback(monster, hit);
        }
        let mut frame = Frame {
            contact: [0; 184],
            hit,
            sent: false,
        };
        let contact = &mut frame.contact;
        contact[12..16].copy_from_slice(&hit.owner.to_le_bytes());
        contact[112..116].copy_from_slice(&hit.owner.to_le_bytes());
        contact[109] = 1; // hunter, direct owner at +12
        contact[56..58].copy_from_slice(&hit.amount.to_le_bytes());
        contact[64] = 1; // impact
        contact[65] = 1; // 1709B4: bypass special monster reactions
        contact[85] = 255;
        // GU 176AF4: kind 66 only records the contact and returns 2 if
        // another plugin or the runtime bypasses our handler. No second hit.
        contact[58] = 66;
        contact[6] = 2;
        let [x, y, z] = hit.target.point;
        let position = [x, y, z, 0.];
        let point = position.as_ptr() as u32;
        let body = hit.target.body.as_ptr() as u32;
        let ptr = (&raw mut frame) as u32;
        if ACTIVE
            .compare_exchange(0, ptr, Ordering::AcqRel, Ordering::Acquire)
            .is_ok()
        {
            let dispatch: Dispatch = core::mem::transmute(forge::mem::text_addr() + 0x170968);
            dispatch(
                hit.manager,
                ptr,
                hit.target.actor,
                point,
                point,
                point,
                body,
                0,
            );
            ACTIVE.store(0, Ordering::Release);
        }
        trace!(
            "contact sent={} part={} point=({},{},{})",
            frame.sent, hit.target.part, x as i32, y as i32, z as i32
        );
        if !frame.sent {
            fallback(monster, hit);
        }
    }
}

// Outside 170968 a remote buffer write would never be reported. Don't
// create an unconfirmed local hit or retry a network report independently.
unsafe fn fallback(monster: &Monster<'_>, hit: &Pending) {
    if monster.locally_owned() {
        unsafe { settle(hit) };
    } else {
        trace!("cancel remote_dispatch_unavailable");
    }
}
