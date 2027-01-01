#![no_std]
extern crate alloc;
use mhfz_sdk::flavor;
use mhgu_sdk::{sync::Shared, weapon::registry};
mod item;
mod menu;
mod persistence;
use item::*;
mod azure;
mod combat;
mod components;
mod day_icon;
mod light_day;
mod equipment;
mod inversion;
mod modifier;
mod rules;
mod sigil_crystal;
mod sigil_cut_arc;
mod sigil_drill;
mod sigil_fade;
mod sigil_loadout;
mod sigil_shells;
mod sigil_sonic;
mod sigils;
mod sns_wave;
use rules::*;

#[derive(Clone, Copy)]
struct Pair {
    character: Option<usize>,
    main: Item,
    other: Item,
    main_hand: u32,
}
static PAIR: Shared<Option<Pair>> = Shared::new(None);

fn active_pair() -> Option<Pair> {
    let pair = PAIR.with(|p| *p)?;
    (pair.character == menu::slot() && menu::enabled(flavor::PAIR as usize)).then_some(pair)
}

extern "C" fn enabled(index: u32) -> bool {
    if index == flavor::HAS_SNS_VACUUM_FX {
        return components::active(flavor::component::SIGILS);
    }
    if index == flavor::HAS_SNS_VACUUM {
        return menu::registered(flavor::SNS_VACUUM as usize);
    }
    menu::enabled(index as usize)
}

fn pairing_changed() {
    persistence::remember([0; 7]);
    // Never rehydrate a previous offhand by flipping the switch back on.
    reset();
}
#[derive(Clone, Copy)]
struct Dialog {
    owner: u32,
    first: Item,
    display_slot: u32,
    choice: u32,
    grid: bool,
}
static BOX: Shared<Option<Dialog>> = Shared::new(None);

#[forge::entry]
fn main() {
    forge::log::prelude::info!(concat!("paired-weapons v", env!("CARGO_PKG_VERSION")));
    adam_sdk::when_ready(components::initialize);
}
extern "C" fn reset() {
    BOX.with(|v| *v = None);
    PAIR.with(|v| *v = None);
    equipment::forget();
    combat::clear();
}
#[inline(never)]
#[unsafe(export_name = "paired_menu")]
unsafe extern "C" fn menu(
    owner: u32,
    item: *const Item,
    key: u32,
    slot: u32,
    lookup: Lookup,
) -> u32 {
    let Some(&first) = (unsafe { item.as_ref() }) else {
        return PASS;
    };
    if first.kind != DB || !enabled(flavor::PAIR) {
        reset();
        return PASS;
    }
    let current = BOX.with(|s| *s);
    let Some(mut d) = current.filter(|d| d.owner == owner && d.first == first) else {
        BOX.with(|s| {
            *s = Some(Dialog {
                owner,
                first,
                display_slot: slot,
                choice: 0,
                grid: false,
            })
        });
        return HOLD;
    };
    if key & 0x4000 != 0 {
        BOX.with(|s| *s = None);
        return CANCEL;
    }
    let accept = key & 0x2000 != 0;
    if d.grid {
        if !accept {
            return GRID;
        }
        // During the second step the caller passes the actual cursor slot.
        let mut other = Item::default();
        if slot == d.display_slot
            || !unsafe { lookup(slot, &mut other) }
            || other.slot == first.slot
            || other.kind != first.kind
            || (first.instance != 0 && other.instance == first.instance)
        {
            return REJECT;
        }
        let main_hand = if d.choice == 1 { LEFT } else { RIGHT };
        reset();
        let pair = Pair {
            character: menu::slot(),
            main: first,
            other,
            main_hand,
        };
        menu::new_pair(&persistence::fields(pair));
        persistence::remember(persistence::fields(pair));
        PAIR.with(|s| *s = Some(pair));
        equipment::prepare();
        return PASS;
    }
    if accept {
        if d.choice == 0 {
            menu::new_pair(&[0; 7]);
            persistence::remember([0; 7]);
            reset();
            return PASS;
        }
        d.grid = true;
    } else if key & 0xf0 != 0 {
        d.choice = (d.choice + if key & 0x90 != 0 { 2 } else { 1 }) % 3;
    }
    BOX.with(|s| *s = Some(d));
    if d.grid { GRID } else { HOLD }
}

// Only the in-quest gauge uses the overlay. All box UI belongs to GU.
#[forge::imgui_free_render]
fn draw() {
    combat::hud()
}
