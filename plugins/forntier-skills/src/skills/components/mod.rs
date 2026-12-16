//! Shared skills also available to other parents or directly in the menu.
use super::{
    Skill,
    events::{Event, Source},
};
use mhgu_sdk::weapon::style::{action, hunter};

mod ailments;
mod constitution;
mod fast_eating;
mod movement_speed;
mod reactions;
mod runner;
mod true_guts;
mod weapon_handling;

pub(super) use ailments::{
    BLAST_RESISTANCE, DEODORANT, HALF_PARALYSIS, HALF_POISON, HALF_SLEEP, IRON_SKIN, PARALYSIS,
    POISON, SLEEP, SNOW,
};
pub(super) use constitution::CONSTITUTION_2;
pub(super) use fast_eating::FAST_EATING;
pub(super) use movement_speed::MOVEMENT_SPEED_2;
pub(super) use reactions::{
    DRAGON_WIND, EARPLUGS, HIGH_EARPLUGS, LARGE_WIND, STORM_WIND, SUPER_EARPLUGS,
    TREMOR_RESISTANCE, TREMOR_RESISTANCE_2,
};
pub(super) use runner::RUNNER;
pub(super) use true_guts::TRUE_GUTS;
pub(super) use weapon_handling::WEAPON_HANDLING;

// E519 and E289 additionally exclude bit 2 from the E401/E491 owner mask.
pub(super) unsafe fn local(actor: u32) -> bool {
    unsafe { local_defender(actor) && *((actor + 5068) as *const u8) & 4 == 0 }
}

unsafe fn local_defender(actor: u32) -> bool {
    unsafe {
        actor != 0
            && hunter::local() == Some(actor)
            && *((actor + 5068) as *const u8) & 9 == 1
            && hunter::is_quest(actor)
    }
}
