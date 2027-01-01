//! PC effect.bin[18]. Four guard pulses plus a two-layer 3013:12 aura.
use crate::skills::{events::party::visuals, hiden};
use mhgu_sdk::weapon::style::{
    hunter,
    particle::{self, Anchor, Bank},
};

pub(in crate::skills) static BANK: Bank = Bank::new_async(
    cr"effect\frontier_shifuku\particles",
    include_bytes!("../../../target/skills-fx/shifuku.bin"),
);

pub(in crate::skills) unsafe fn play(actor: u32, variant: u16) {
    if variant <= 4
        && unsafe { hunter::in_displayed_area(actor) }
        && let Some(parent) = unsafe { particle::parent(actor) }
    {
        // 81146E1A and 81149AFE set the vertical offset to 100. The
        // 811470C0 idle route uses the root matrix without this offset.
        unsafe {
            BANK.emit(
                variant as usize,
                Anchor::Joint {
                    parent,
                    joint: -1,
                    offset: (variant != 4).then_some([0., 100., 0.]),
                },
            );
        }
    }
}

pub(super) unsafe fn guard(actor: u32, variant: u16) {
    unsafe {
        play(actor, variant);
        visuals::pulse(actor, 514, true, variant);
    }
}

pub(super) unsafe fn sharpen(actor: u32, row: usize) {
    let variant = match row {
        0 | 7 => 0,
        3 | 9 => 1,
        4 => 2,
        6 => 3,
        _ => 4,
    };
    unsafe {
        restore(actor, variant);
        visuals::pulse(actor, 514, false, variant);
    }
}

pub(in crate::skills) unsafe fn restore(actor: u32, variant: u16) {
    if !unsafe { hunter::in_displayed_area(actor) } {
        return;
    }
    // 81F96C06 type 21. Native joints 2 and 18 map to GU 0 and 12.
    let (joint, offset) = match variant {
        0 => return unsafe { hiden::great::play(actor, 0) },
        1 => (0, [-7.8, -10., 220.]),
        2 => (0, [-4.9, -0.7, 90.]),
        3 => (12, [-4.9, -0.7, 90.]),
        4 => (12, [0.; 3]),
        _ => return,
    };
    unsafe {
        if let Some(matrix) = particle::joint_matrix(actor, joint) {
            let matrix = (matrix as *const [f32; 16]).read_unaligned();
            let point = particle::transform_offset(&matrix, offset);
            if point.iter().all(|v| v.is_finite()) {
                let roll = particle::random_u32() as u16;
                hiden::BANK.emit(0, Anchor::RotatedWorld(point, [0, 0, roll]));
            }
        }
    }
}
