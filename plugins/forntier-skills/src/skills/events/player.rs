//! GU 1.4 native hand attacks and the player stat packet.
use super::{Event, Protection, emit};
use core::ffi::c_void;
use mhgu_sdk::{
    sync::Shared,
    weapon::style::{action::melee::BLADE_CONTACT_OFFSETS, hunter},
};

pub(super) static mut ATTACK: *const c_void = core::ptr::null();
pub(super) static mut RECEIVE: *const c_void = core::ptr::null();

// GU and the imported style use the same two melee contacts. The constructor
// flags do not survive in contact+48. Keep only the identity of a real phial
// application, never infer one from a weapon's innate poison or paralysis.
#[derive(Clone, Copy, PartialEq)]
struct Phial {
    actor: u32,
    serial: u16,
    bits: u32,
}
static PHIALS: Shared<[Option<Phial>; 2]> = Shared::new([None; 2]);

fn hand(actor: u32, contact: u32) -> Option<usize> {
    BLADE_CONTACT_OFFSETS
        .iter()
        .position(|&off| contact.wrapping_sub(actor) == off)
}

unsafe fn phial_bits(actor: u32) -> Option<u32> {
    unsafe {
        if !hunter::is_quest(actor)
            || !hunter::is_alive(actor)
            || *((actor + 5068) as *const u8) & 13 != 1
            || super::super::equipment::local_kind(actor) != Some(8)
        {
            return None;
        }
        // 27C708 -> E173C, indices 27 and 28 (type and amount).
        let eq = *((actor + 5060) as *const u32);
        if eq == 0 || *((eq + 856) as *const i16) <= 0 {
            return None;
        }
        match *((eq + 854) as *const i16) {
            2 => Some(4),
            5 => Some(2),
            _ => None,
        }
    }
}

pub(super) unsafe fn status_phial(c: u32) -> Option<u32> {
    unsafe {
        if *((c + 16) as *const u8) != 0
            || *((c + 109) as *const u8) != 1
            || *((c + 48) as *const u32) & 0x20 == 0
            || *((c + 56) as *const i16) <= 0
            || matches!(*((c + 58) as *const u8), 29 | 66)
        {
            return None;
        }
        let actor = *((c + 12) as *const u32);
        let slot = hand(actor, c)?;
        let key = Phial {
            actor,
            serial: *((c + 52) as *const u16),
            bits: *((c + 72) as *const u32),
        };
        (PHIALS.with(|p| p[slot]) == Some(key)
            && hunter::local() == Some(actor)
            && phial_bits(actor) == Some(key.bits))
        .then_some(actor)
    }
}

pub(super) unsafe extern "C" fn attack(actor: u32, contact: u32, row: u32, flags: u32) -> u32 {
    unsafe {
        let original: unsafe extern "C" fn(u32, u32, u32, u32) -> u32 =
            core::mem::transmute(ATTACK);
        let slot = hand(actor, contact).filter(|_| actor != 0 && hunter::local() == Some(actor));
        let grant = Protection::default();
        // 2B76CC: 0x2 selects weapon attributes, 0x8 applies sword phials,
        // 0x10000 guarantees GU's own roll. Respect explicit suppression.
        let bits = if slot.is_some()
            && flags & 0xa == 0xa
            && flags & (0x40 | 0x800 | 0x20000) == 0
            && *((contact + 16) as *const u8) == 0
            && *((contact + 12) as *const u32) == actor
            && *((contact + 56) as *const i16) > 0
            && !matches!(*((contact + 58) as *const u8), 29 | 66)
        {
            phial_bits(actor)
        } else {
            None
        };
        if bits.is_some() {
            emit(Event::PhialRoll {
                actor,
                grant: &grant,
            });
        }
        let native_flags = if grant.granted() {
            flags | 0x10000
        } else {
            flags
        };
        let result = original(actor, contact, row, native_flags);
        if let Some(slot) = slot {
            let applied = bits
                .filter(|&b| *((contact + 72) as *const u32) == b)
                .map(|bits| Phial {
                    actor,
                    serial: *((contact + 52) as *const u16),
                    bits,
                });
            PHIALS.with(|p| p[slot] = applied);
        }
        // 2B72D4 and SDK world attacks pass a live HDP row here.
        if actor != 0
            && row != 0
            && contact != 0
            && *((contact + 16) as *const u8) == 0
            && *((contact + 12) as *const u32) == actor
        {
            emit(Event::WeaponAttack {
                actor,
                contact,
                row,
            });
        }
        // 162891C[2,16] and optional 2A263C flag. Exclude projectiles and style rows.
        if matches!(flags & !0x10, 0x24 | 0x44)
            && contact == actor + 12320
            && *((contact + 16) as *const u8) == 0
            && *((contact + 12) as *const u32) == actor
        {
            emit(Event::HandAttack {
                actor,
                contact,
                flags,
            });
        }
        result
    }
}

pub(super) unsafe extern "C" fn receive(manager: u32, packet: u32, slot: u32) {
    unsafe {
        let original: unsafe extern "C" fn(u32, u32, u32) = core::mem::transmute(RECEIVE);
        original(manager, packet, slot);
        if slot < 4 && packet != 0 {
            emit(Event::ReceiveStats { slot, packet });
        }
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn skills_pack_stats(actor: u32, packet: u32) {
    unsafe {
        if !super::party::is_hunter(actor) {
            return;
        }
        super::party::prepare(packet);
        emit(Event::SendStats { actor, packet });
        #[cfg(skill_fx)]
        super::party::visuals::pack(actor, packet);
    }
}

// 203C44 follows the last STRD. r5 = actor, sp+8 = packet, r0 = channel.
// Restore sp before replaying ADD r2,sp,#8 / MOV r3,#16 via Forge.
core::arch::global_asm!(
    r#"
    .syntax unified
    .arm
    .text
    .align 2
    .global skills_send_stats
    .hidden skills_send_stats
    .hidden skills_pack_stats
skills_send_stats:
    push {r0-r3,ip,lr}
    mov r0,r5
    add r1,sp,#32
    bl skills_pack_stats
    pop {r0-r3,ip,lr}
    ldr ip,2f
1:  ldr pc,[pc,ip]
2:  .word skills_send_resume - (1b + 8)
    .pushsection .data
    .align 2
    .global skills_send_resume
    .hidden skills_send_resume
skills_send_resume: .word 0
    .popsection
"#,
    options(raw)
);
