//! One optional set of independent GU elemental terms per normal resolution.
use super::{CURRENT, extensions::owner_matches, on_game_thread};
use crate::gu::read;
use mhgu_sdk::combat::{
    elements::{self, Elements},
    hit::extensions::{Resolution, Resolve},
};

pub(super) const MASK: u32 = 0x2f0;
const FLAGS: [u32; 5] = [16, 32, 64, 128, 512];

pub(super) fn publish() {
    static API: elements::Service = elements::Service {
        submit,
        active,
        exchange,
    };
    let base = forge::mem::text_addr();
    if unsafe { read::<[u32; 3]>(base, 0x177094) } == [0xe1a01006, 0xebffdab2, 0xe28d004c] {
        unsafe { elements::publish(&API) };
    }
}

#[derive(Clone, Copy)]
pub(super) struct Input {
    pub actor: u32,
    pub serial: u16,
    pub mask: u32,
    pub terms: Elements,
}

extern "C" fn submit(r: &Resolution, values: &Elements) -> bool {
    if !on_game_thread() {
        return false;
    }
    let mut mask = 0;
    for (i, &flag) in FLAGS.iter().enumerate() {
        let w = values.weights[i];
        if !w.is_finite() || !(0.0..=16.0).contains(&w) {
            return false;
        }
        if values.values[i] != 0 {
            if w == 0.0 {
                return false;
            }
            mask |= flag;
        }
    }
    if mask == 0 {
        return false;
    }
    CURRENT.with(|slot| {
        let Some(c) = slot else { return false };
        let ctx = r.context;
        if !c.preparing
            || c.terms.is_some()
            || (ctx.hit, ctx.target, r.part) != (c.hit, c.target, c.part)
            || unsafe { read::<u32>(c.hit, 12) } != ctx.actor
            || unsafe { read::<u16>(c.hit, 52) } != ctx.serial
        {
            return false;
        }
        c.terms = Some(Input {
            actor: ctx.actor,
            serial: ctx.serial,
            mask,
            terms: *values,
        });
        true
    })
}

fn matches(c: &super::Contact, hit: u32, target: u32) -> bool {
    (c.hit, c.target) == (hit, target)
        && c.session.is_some()
        && c.terms.is_some_and(|v| unsafe {
            read::<u16>(hit, 52) == v.serial
                && read::<u32>(hit, 12) == v.actor
                && read::<u32>(hit, 72) & MASK == v.mask
        })
}

pub(crate) fn current(actor: u32, hit: u32, target: u32) -> Option<Elements> {
    CURRENT.with(|s| {
        let c = s.as_ref()?;
        let v = c.terms?;
        (v.actor == actor && matches(c, hit, target)).then_some(v.terms)
    })
}

extern "C" fn active(actor: u32, hit: u32, target: u32) -> bool {
    on_game_thread() && current(actor, hit, target).is_some()
}

extern "C" fn exchange(
    owner: Resolve,
    hit: u32,
    target: u32,
    part: u32,
    next: Option<&[u16; 5]>,
    prev: &mut [u16; 5],
) -> bool {
    if !on_game_thread() || !owner_matches(owner) {
        return false;
    }
    CURRENT.with(|s| {
        let Some(c) = s else { return false };
        if !c.owned || c.part != part || !matches(c, hit, target) {
            return false;
        }
        let Some(input) = &mut c.terms else {
            return false;
        };
        *prev = input.terms.values;
        if let Some(new) = next {
            if FLAGS
                .iter()
                .enumerate()
                .any(|(i, f)| input.mask & f == 0 && new[i] != 0)
            {
                return false;
            }
            input.terms.values = *new;
        }
        true
    })
}
