use super::read;
use mhgu_sdk::{
    combat::collision::{Contact, scene_frames},
    weapon::style::{
        action::{self, MotionBanks, MotionFrame},
        hunter, movement,
    },
};

pub(in crate::skills) static KICKS: MotionBanks<1> = MotionBanks::new([cr"player\mot\frontier_shuren\kicks"]);

// 53A06C normally takes a logical request and encodes it via vtable+188.
// MotionBanks already supplied a packed slot. Enter the identical layer setter
// with s0 = blend, s1 = first frame, s2 = speed, r1 = layer, r3 = flags.
core::arch::global_asm!(
    ".syntax unified",
    ".arm",
    ".fpu vfpv3",
    ".text",
    ".align 2",
    ".global shuren_play",
    ".hidden shuren_play",
    "shuren_play:",
    "mov ip,r2",
    "mov r2,r1",
    "mov r1,#0",
    "mov r3,#0",
    "vmov.f32 s0,#4.0",
    "vmov s1,r1",
    "vmov.f32 s2,#1.0",
    "bx ip",
);

unsafe extern "C" {
    fn shuren_play(actor: u32, packed: u32, entry: u32) -> u32;
}

pub(super) unsafe fn start(actor: u32, address: u32, flags: u32) {
    unsafe {
        if read::<u8>(actor, 5068) & 4 != 0 {
            return;
        }
        let power = (address + 56) as *mut i16;
        if flags & 0x40 != 0 {
            // 2B9484: two fists, four contact records. Leave other actions alone.
            if read::<u32>(address, 116) == 2207 {
                power.write(10);
            }
            return;
        }
        if action::weapon_drawn(actor) {
            if hunter::equipped_weapon(actor) == Some(0) {
                power.write(10);
            }
            return;
        }
        if action::current(actor) != (16, 800) || read::<u32>(actor, 240) == 0 {
            return;
        }
        let flying = matches!(action::previous(actor), (2, 2 | 13..=15));
        if !KICKS.is_preloaded(0) {
            return;
        }
        let Some(packed) = KICKS.encode(actor, 0, flying as u8) else {
            return;
        };
        let base = forge::mem::text_addr();
        if shuren_play(actor, packed.into(), base + 0x954640) == 0 {
            return;
        }
        // Rebind the native kick's motion guard to the clip that is now playing.
        // The caller retains GU's single serial, foot shape and normal recovery.
        let logical: unsafe extern "C" fn(u32) -> u32 = core::mem::transmute(base + 0x53a058);
        ((address + 116) as *mut u32).write(logical(actor));
        let contact = Contact::from_raw(address).unwrap();
        let (delay, duration, value) = if flying {
            (48., 30., 25)
        } else {
            (28., 20., 15)
        };
        contact.set_window(delay, duration);
        power.write(value);
        *((address + 58) as *mut u8) = 2;
        if flying {
            *((address + 86) as *mut u8) = 5;
        }
        trace!("shuren kick packed={} power={}", packed, value);
    }
}

pub(super) unsafe fn tick(actor: u32) {
    unsafe {
        if action::current(actor) != (16, 800) {
            return;
        }
        let packed = action::packed_motion(actor);
        if packed & 127 != 1 || KICKS.group(actor, packed) != Some(0) {
            return;
        }
        let motion = MotionFrame::sample(actor);
        if !motion.ended && (76.0..234.0).contains(&motion.frame) {
            movement::grant_evade_invulnerability(actor, scene_frames().min(2.));
        }
    }
}

pub(super) unsafe fn ordinary(actor: u32, address: u32, flags: u32) {
    unsafe {
        let fist = flags & 0x40 != 0 && read::<u32>(address, 116) == 2207;
        let drawn = action::weapon_drawn(actor);
        if fist
            || (flags & 0x40 == 0
                && ((drawn && hunter::equipped_weapon(actor) == Some(0))
                    || (!drawn && action::current(actor) == (16, 800))))
        {
            ((address + 56) as *mut i16).write(10);
        }
    }
}
