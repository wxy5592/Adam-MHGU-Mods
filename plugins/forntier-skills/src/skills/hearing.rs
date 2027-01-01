//! Optional raw levels. Consumers decide how to use them.
use super::{NODES, components, events, grant_path};
use core::cell::OnceCell;

#[repr(C)]
struct HearingRanks {
    ranks: extern "C" fn(actor: u32) -> u32,
}

extern "C" fn ranks(actor: u32) -> u32 {
    if !unsafe { components::local(actor) && mhgu_sdk::weapon::style::hunter::is_alive(actor) }
        || crate::menu::slot().is_none()
    {
        return 0;
    }
    // Report the strongest base effect, never its promoted equivalent.
    // Z007 is a separate selection even with no current earplug source.
    let mut base = 0;
    let selected = OnceCell::new();
    let ready = events::ready();
    for (node, skill) in NODES.iter().enumerate() {
        let rank = match skill.effect_id {
            92 => 1,
            93 => 2,
            288 => 3,
            _ => continue,
        };
        if rank > base && grant_path::<false>(node, ready, true, &selected) {
            base = rank;
        }
    }
    base | (crate::menu::boost(7) << 8)
}

pub(super) unsafe fn publish() {
    static API: HearingRanks = HearingRanks { ranks };
    if !unsafe {
        mhgu_sdk::service::publish(c"adam::HearingRanksV1", u32::from_le_bytes(*b"HRK1"), &API)
    } {
        forge::log::prelude::warn!("skills: duplicate HearingRanksV1 service");
    }
}
