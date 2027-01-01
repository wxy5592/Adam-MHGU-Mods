//! Frontier blade-polish stacks and their bonus at GU's melee physical-attack lookup.
use super::{BATTLES, DEMONS};
use mhgu_sdk::{
    combat::melee,
    weapon::style::physical::{Rule, Scope},
};

#[derive(Default)]
pub(super) struct Polish {
    stacks: u8,
    bonus: bool,
    peer_sigil: bool,
    remaining: f32,
    held: f32,
}

impl Polish {
    pub fn active(&self) -> bool {
        self.remaining > 0.
    }

    pub fn add_stack(&mut self, actor: u32) {
        if self.stacks == 0 {
            self.bonus = if super::controlled(actor) { mhfz_sdk::flavor::enabled(mhfz_sdk::flavor::BLADE_POLISH) } else { self.peer_sigil };
        }
        self.stacks = (self.stacks + 1).min(4);
        // Before the first activation the event only prepares a stack.
        if self.active() {
            DEMONS.with(actor, |d| d.polish = u32::from((self.stacks + u8::from(self.bonus)).min(4)));
        }
    }

    pub(super) fn chain_bonus(&self) -> Option<bool> {
        (self.stacks != 0).then_some(self.bonus)
    }

    pub(super) fn receive(&mut self, actor: u32, action: u8, weapon: u8) {
        if weapon <= 1 {
            self.peer_sigil = weapon != 0;
        }
        // The SDK validates the action and serial before accepting this bit.
        if action <= 1 && self.stacks != 0 && self.bonus != (action != 0) {
            self.bonus = action != 0;
            if self.active() {
                DEMONS.with(actor, |d| d.polish = u32::from((self.stacks + u8::from(self.bonus)).min(4)));
            }
        }
    }

    pub fn activate(&mut self, actor: u32, duration: f32) {
        self.held = duration;
        self.remaining = duration;
        DEMONS.with(actor, |d| d.polish = u32::from((self.stacks + u8::from(self.bonus)).min(4)));
    }

    pub fn leave_action(&mut self) {
        self.held = 0.;
    }

    pub unsafe fn tick(&mut self, actor: u32, elapsed: f32, drawn: bool, in_attack_chain: bool) {
        // 81820BD4 skips the entire blade-polish update during hitstop.
        if unsafe { melee::hitstop_active(actor) } {
            return;
        }
        if drawn {
            let next = (self.remaining - elapsed).max(self.held);
            self.remaining = if next == 0. && self.active() && in_attack_chain {
                // 8182000E restores one FZ tick when the timer expires in a weapon action.
                2.
            } else {
                next
            };
        } else {
            self.held = 0.;
            self.remaining = 0.;
        }
        if self.stacks != 0 && (!drawn || !in_attack_chain) {
            self.stacks = 0;
            DEMONS.with(actor, |d| d.polish = 0);
        }
    }
}

unsafe extern "C" fn adjust(actor: u32, raw: i32) -> i32 {
    if BATTLES.owner(actor).is_none() {
        return raw;
    }
    let level = DEMONS.with(actor, |d| d.polish);
    raw * (100 + 5 * level as i32) / 100
}

pub(crate) static POWER: Rule = Rule {
    scope: Scope::BladeSlots,
    adjust,
};
