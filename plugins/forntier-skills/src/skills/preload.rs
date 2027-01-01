//! Retain media for the process. Recheck eligibility on hunter/settings changes.
use super::{
    adapt, buildup::Owner, events::party, futai, garou, hiden, katsu, kougeki, kouryu, lion,
    vampire, makunashi, moushin, reflect, shifuku, shuren, thunder,
};
use mhgu_sdk::{
    sync::Shared,
    weapon::style::{hunter, remote::Roster},
};

static PREPARED: Shared<Option<Owner>> = Shared::new(None);
static PARTY: Shared<Option<Owner>> = Shared::new(None);

pub(crate) fn invalidate() {
    PREPARED.with(|last| *last = None);
    PARTY.with(|last| *last = None);
}

// Forge can see a live roster before the first collision pass or FX packet.
// Keep the collision fallback for a local hunter created later in that frame.
pub(crate) unsafe fn update() {
    let current = unsafe { hunter::local().and_then(|actor| Owner::current(actor)) };
    if !crate::jewel_only() {
        unsafe { local(current) };
    }
    let party = current.filter(|_| unsafe {
        Roster::current().is_some_and(|r| {
            (0..4).any(|i| {
                r.peer(i)
                    .is_some_and(|a| party::is_hunter(a) && hunter::is_quest(a))
            })
        })
    });
    if PARTY.with(|last| core::mem::replace(last, party)) != party
        && let Some(owner) = party
    {
        unsafe { peers(owner.actor) };
    }
}

pub(super) unsafe fn prepare() {
    unsafe { local(hunter::local().and_then(|actor| Owner::current(actor))) };
}

unsafe fn local(current: Option<Owner>) {
    if PREPARED.with(|last| core::mem::replace(last, current)) == current {
        return;
    }
    let Some(owner) = current else { return };
    // Use effective grants (including promoted and composite skills). Setsuna
    // shares the reflect bank but observes its own weapon settings separately.
    unsafe {
        let counter = kouryu::SKILL.enabled();
        if reflect::rank() != 0 || counter {
            reflect::fx::BANK.preload();
        }
        if shifuku::SKILL.enabled() && shifuku::eligible() {
            shifuku::fx::BANK.preload();
            hiden::BANK.preload();
        }
        if super::ammo_save::SKILLS.iter().any(|s| s.enabled()) {
            super::ranged_fx::AMMO.preload();
        }
        if super::gap::SKILL.enabled() {
            super::ranged_fx::preload(owner.raw);
        }
        if vampire::ONE.enabled() || vampire::TWO.enabled() {
            vampire::BANK.preload();
        }
        if makunashi::SKILL.enabled() {
            makunashi::preload();
        }
        if lion::SKILL.enabled() {
            lion::fx::BANK.preload();
        }
        if thunder::SKILL.enabled() {
            thunder::fx::BANK.preload();
        }
        if moushin::SKILL.enabled() {
            moushin::fx::BANK.preload();
            moushin::fx::RISE.preload();
        }
        if counter {
            kouryu::BANK.preload();
        }
        if kougeki::SKILL.enabled() {
            kougeki::BANK.preload();
        }
        if adapt::ONE.enabled() || adapt::TWO.enabled() {
            adapt::BANK.preload();
        }
        let blue = katsu::BLUE.enabled();
        if blue || katsu::RED.enabled() {
            katsu::fx::BANK.preload();
        }
        if blue {
            katsu::fx::GUARD.preload();
        }
        if shuren::MARTIAL_KING.enabled() {
            shuren::kick::KICKS.preload(0, 0);
        }
        if matches!(owner.raw, 0 | 2 | 3) && hiden::rank(owner.raw) == 4 {
            hiden::BANK.preload();
        }
        // Garou/Futai, Setsuna and the weapon controllers also observe
        // visibility, jewel ranks or style initialization independently.
    }
}

unsafe fn peers(actor: u32) {
    use crate::menu::show_peer;
    unsafe {
        let counter = show_peer(kouryu::SKILL.effect_id);
        if show_peer(reflect::SKILL.effect_id) || counter {
            reflect::fx::BANK.preload();
        }
        if crate::jewel_only() {
            return;
        }
        // A kick changes a peer's action and a gift appears on the local
        // hunter. Neither depends on displaying the sender's optional FX.
        if !shuren::MARTIAL_KING.enabled() {
            shuren::kick::KICKS.preload(0, 0);
        }
        katsu::fx::BANK.preload();
        if show_peer(garou::SKILL.effect_id) || show_peer(futai::SKILL.effect_id) {
            garou::BANK.preload();
        }
        if show_peer(shifuku::SKILL.effect_id) {
            shifuku::fx::BANK.preload();
            hiden::BANK.preload();
        }
        if show_peer(454) {
            super::ranged_fx::AMMO.preload();
        }
        if show_peer(523) {
            super::ranged_fx::GAP.preload();
        }
        if show_peer(461) {
            vampire::BANK.preload();
        }
        if show_peer(makunashi::SKILL.effect_id) {
            makunashi::preload();
        }
        if show_peer(lion::SKILL.effect_id) {
            lion::fx::BANK.preload();
        }
        if show_peer(thunder::SKILL.effect_id) {
            thunder::fx::BANK.preload();
        }
        if show_peer(moushin::SKILL.effect_id) {
            moushin::fx::BANK.preload();
        }
        if counter {
            kouryu::BANK.preload();
        }
        if show_peer(kougeki::SKILL.effect_id) {
            kougeki::BANK.preload();
        }
        if show_peer(adapt::TWO.effect_id) {
            adapt::BANK.preload();
        }
        if [313, 321, 329].into_iter().any(show_peer) {
            hiden::BANK.preload();
        }
        if show_peer(506) {
            hiden::axe::fx(actor, 0);
        }
        if show_peer(530)
            && let Some(api) = mhfz_sdk::flavor::hiden::MagnetStar::find()
        {
            (api.emit)(actor, 0);
        }
    }
}
