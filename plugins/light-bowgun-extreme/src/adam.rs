//! Read only while updating the local extreme controller. Peer playback
//! consumes the accepted shot, never the viewer's switches or skill timer.
use mhfz_sdk::flavor;

pub fn super_rapid(index: u8, chain: u8) -> Option<(u8, f32)> {
    flavor::light::super_rapid(index, chain)
}

/// Playback uses the shooter's accepted chain, without local WFL1 settings.
pub fn rapid_recipe(index: u8, chain: u8) -> Option<(u8, f32)> {
    flavor::light::rapid_recipe(index, chain).map(|(_, count, scale)| (count, scale))
}

pub fn just() -> bool {
    flavor::enabled(flavor::LBG_JUST)
}

pub fn perfect() -> bool {
    flavor::hiden::rank(6) == 4
}

pub fn gap() -> bool {
    flavor::light::Gap::charged()
}
