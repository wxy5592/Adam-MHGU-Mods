//! Visual state is sampled from this controller, never inferred from an NRO
//! layout. The renderer remains responsible for the lifetime of every unit.
use crate::{magnet, magnet_visual as api, motion, peer};
use alloc::{boxed::Box, vec::Vec};
use core::ffi::{CStr, c_char};
use mhgu_sdk::{
    equipment_effect::{EquipmentEffectRegistry, TemplateId},
    hunter::party::Roster,
    particle::Bank,
    service,
    sync::Shared,
    weapon::style::action,
};

static SERVICE: api::Service = api::Service { state, register, preload };

pub(super) fn publish() {
    if !unsafe { api::publish(&SERVICE) } {
        forge::log::prelude::warn!("Magnet Spike: duplicate MagnetVisualV1 service");
    }
}

unsafe extern "C" fn state(actor: u32) -> u32 {
    if !service::on_game_thread() || actor == 0 {
        return 0;
    }
    unsafe {
        let Some(roster) = Roster::current() else { return 0 };
        // GU's cEquip +1236 can be the same native melee class for W16
        // and W17. HPT1 resolves the quest record, including a remote slot.
        let Some(member) = roster.find(actor) else { return 0 };
        let Some(loadout) = member.loadout() else { return 0 };
        if loadout.weapon != crate::MAGNET_SPIKE.get() || !action::weapon_drawn(actor) {
            return 0;
        }
        let (mode, bits) = if roster.local() == actor {
            let Some(bits) = magnet::visual_boosts(actor) else { return 0 };
            (motion::local_pose(actor).unwrap_or_default().mode, bits)
        } else {
            let Some(pose) = peer::pose(actor) else { return 0 };
            (pose.mode, pose.boosts)
        };
        if bits > 3 {
            return 0;
        }
        api::VALID | ((motion::active_mode(actor, mode) as u32) << 8) | u32::from(bits)
    }
}

// Boost start, two pulses and two spark routes. These indices are relative
// to a private bank. Ordinary effects still use the converter's full table.
const ROUTES: &[u8] = &[0,0,18,0, 18,0,2,0, 20,0,2,0, 22,0,6,0, 28,0,6,0];

struct Entry {
    id: TemplateId,
    matches: api::Matches,
    bank: Bank,
}

// One resident entry per registered EEF1 template. Never hold this lock
// across a resource request, equipment lookup or call into another NRO.
static BANKS: Shared<Vec<&'static Entry>> = Shared::new(Vec::new());

unsafe extern "C" fn register(raw: u32, path: *const c_char, matches: api::Matches) -> bool {
    let Some(id) = TemplateId::new(raw) else { return false };
    if !service::on_game_thread() || path.is_null() {
        return false;
    }
    let path = unsafe { CStr::from_ptr(path) };
    if path.is_empty() {
        return false;
    }
    BANKS.with(|entries| {
        if entries.iter().any(|e| e.id == id) {
            return false;
        }
        entries.push(Box::leak(Box::new(Entry {
            id,
            matches,
            bank: Bank::new(path, ROUTES),
        })));
        true
    })
}

unsafe extern "C" fn preload(raw: u32) {
    if !service::on_game_thread() {
        return;
    }
    if let Some(entry) = BANKS.with(|entries| entries.iter().copied().find(|e| e.id.get() == raw)) {
        unsafe { entry.bank.preload() };
    }
}

pub(super) unsafe fn select(actor: u32, standard: &Bank, slot: usize) -> Option<&'static Bank> {
    if actor == 0 || !service::on_game_thread() || slot >= 5 {
        return None;
    }
    let len = BANKS.with(|entries| entries.len());
    if len == 0 {
        return None;
    }
    let reg = EquipmentEffectRegistry::current()?;
    let mut selected = None;
    for index in 0..len {
        let entry = BANKS.with(|entries| entries[index]);
        let Some(handle) = (unsafe { reg.resolve_for_actor(actor, entry.id) }) else { continue };
        if unsafe { (entry.matches)(actor, handle) } {
            // Ambiguous claims must not make the result depend on load order.
            if selected.is_some() {
                return None;
            }
            selected = Some(&entry.bank);
        }
    }
    let bank = selected?;
    let base = unsafe { standard.resource() };
    if base == 0 {
        return None;
    }
    let resource = unsafe { bank.resource_async() };
    (resource != 0 && resource != base).then_some(bank)
}
