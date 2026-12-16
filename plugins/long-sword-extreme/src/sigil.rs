//! W07 effects. The remote peer receives the result for one accepted action.
use crate::{program, read};
use mhfz_sdk::{combat::evade_bonus_frames, flavor};
use mhgu_sdk::weapon::style::movement;

pub(super) fn active(state: u8, lead: u16) -> bool {
    match state {
        48..=53 => flavor::enabled(flavor::LS_THRUST),
        10 | 20 => flavor::enabled(flavor::LS_RISE),
        19 | 30 | 31 => flavor::enabled(flavor::LS_DRAW),
        54..=56 if lead == 1447 => flavor::enabled(flavor::LS_DRAW),
        77 => flavor::enabled(flavor::LS_FLASH),
        _ => false,
    }
}

pub(super) unsafe fn fade(actor: u32, late: f32) -> bool {
    // 817C426E requires strictly more than one evade's cost, before
    // issuing the attack bonus and the event-18 protection.
    unsafe {
        if !flavor::enabled(flavor::LS_FADE)
            || !movement::has_evade_stamina(actor, 150f32.next_up())
        {
            return false;
        }
        let frames = (14. + evade_bonus_frames(actor) - late).max(0.);
        movement::grant_evade_invulnerability(actor, frames);
        movement::spend_stamina(actor, 150., 300.);
        true
    }
}

pub(super) fn power(id: u16, raw: u16) -> u16 {
    // FZ 816D82B4 adds 0.1 before truncating the scaled SDT value.
    let scale = match id {
        158..=162 => 1.35,
        74 | 75 | 57 | 69 | 79 | 203 => 1.5,
        59 | 208 => 1.2,
        _ => return raw,
    };
    (f32::from(raw) * scale + 0.1) as u16
}

// 1451, horizontal displacement already baked into the common male/female
// root by hunter.rs. The replay compares these samples to the shipped LMT.
const PATH: [[f32; 2]; 19] = [
    [0., 0.], [-0.194, 0.], [-0.7571, 80.1837], [-1.6615, 159.4118],
    [-2.8793, 237.8843], [-4.3812, 315.8012], [-6.1401, 393.4069],
    [-8.128, 470.8793], [-10.3157, 548.4406], [-12.6753, 626.313],
    [-15.1796, 704.7188], [-17.7994, 783.858], [-20.5068, 863.9529],
    [-23.2738, 945.2033], [-26.072, 1027.8094], [-28.8741, 1112.0157],
    [-31.6509, 1198.0443], [-34.3745, 1286.0508], [-37.017, 1376.3019],
];

fn at(frame: f32, axis: usize) -> f32 {
    let t = (frame - 26.).clamp(0., 18.);
    let i = (t as usize).min(17);
    PATH[i][axis] + (PATH[i + 1][axis] - PATH[i][axis]) * (t - i as f32)
}

pub(super) unsafe fn extend_instant(actor: u32, last: f32, frame: f32) {
    if frame <= last || last >= 44. || frame <= 26. || unsafe { read::<f32>(actor, 28) } <= 0. {
        return;
    }
    // 811F9796 vs 811F991C: replace only the extra root delta, keeping
    // GU movement integration, wall contact and the sampled hit path.
    let scale = (program::SIGIL_TRAVEL - program::TRAVEL) / (1. + program::TRAVEL);
    let delta = |axis| (at(frame, axis) - at(last, axis)) * scale;
    unsafe { movement::displace_horizontal(actor, delta(0), delta(1)) };
}
