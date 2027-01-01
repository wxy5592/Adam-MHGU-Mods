//! FZ 811DCCA0 groups on top of GU 118E534's rapid-fire motion and clock.
//! Each private action is one group. Only its first projectile spends ammo.
use super::{ammo, equipment, projectile};
use crate::{adam, native, pierce::Tail, read, write};
use mhgu_sdk::weapon::style::{Input, action, input, movement};

const FIRST: u8 = 82;
const PERIOD: u8 = 45;
const PIERCE_ONE: u8 = 3;
const FOURTH: u8 = 3; // Zero-based chain.
const MAX_WAIT: f32 = 12.; // Covers GU's usual >8 scene-frame position period.

// 82 starts a new chain. 83..127 distinguish later groups, including those
// with identical recoil. A long chain can wrap without restarting its count.
fn slot(chain: u8) -> u8 {
    if chain == 0 {
        FIRST
    } else {
        FIRST + 1 + (chain - 1) % PERIOD
    }
}

#[unsafe(naked)]
unsafe extern "C" fn at_launch(_actor: u32, _clock: u32) -> u32 {
    core::arch::naked_asm!("vmov.f32 s0,#4.0", "bx r1");
}

#[derive(Default)]
pub(crate) struct Rapid {
    active: bool,
    chain: u8,
    index: u8,
    mode: u8,
    power: f32,
    extend: bool,
    phase: [u8; 3],
    tail: Tail,
    waiting: f32,
}

impl Rapid {
    pub(crate) fn owns(id: u8) -> bool {
        (FIRST..=FIRST + PERIOD).contains(&id)
    }

    pub(crate) unsafe fn pierce_action(a: u32, id: u8) -> bool {
        id == FIRST + FOURTH && unsafe { read::<u32>(a, 11128) } == u32::from(PIERCE_ONE)
    }

    pub(crate) fn sample(&self) -> Tail {
        if self.active && self.chain == FOURTH && self.index == PIERCE_ONE {
            self.tail
        } else {
            Tail::Unknown
        }
    }

    pub(crate) fn receive(&mut self, value: u8) {
        self.tail.receive(value);
    }

    unsafe fn begin(&mut self, a: u32, index: u8, mode: u8, chain: u8, recipe: (u8, f32)) {
        unsafe {
            // Same setup as GU slots 103..106. Replace the total after
            // 1193F38 so the regular skill's extra projectile cannot leak in.
            write(a, 5, 0u8);
            native!(0x118e534, a, 0, u32::from(mode));
            let phase = [1, 0, recipe.0 - 1];
            write(a, 5, phase);
            *self = Self {
                active: true,
                chain,
                index,
                mode,
                power: recipe.1,
                extend: false,
                phase,
                ..Self::default()
            };
        }
    }

    unsafe fn available(&self, a: u32) -> bool {
        unsafe {
            ammo(a).is_some_and(|m| m.rapid && m.index == self.index && m.loaded > 0)
                && native!(0x2ffba0, a, u32::from(read::<u8>(a, 11136))) != 0
        }
    }

    pub(crate) unsafe fn local(&mut self, a: u32, current: (u16, u16), buttons: &Input) -> bool {
        unsafe {
            if let Some(id) = action::custom_id(current.0, current.1).filter(|&id| Self::owns(id)) {
                // Do not restart a projectile after suspension or replacement.
                if !self.active || id != slot(self.chain) || action::waiting_to_start(a) {
                    self.active = false;
                    action::finish_weapon_state(a);
                    return true;
                }
                let press = (buttons.weapon_command(4) || buttons.weapon_command(20))
                    && input::commands_enabled(a)
                    && !input::item_selector_active(a);
                self.advance(a, false, press);
                return true;
            }
            self.active = false;
            if current.0 != action::GROUP
                || !matches!(current.1, 103..=106)
                || !action::waiting_to_start(a)
            {
                return false;
            }
            let Some(m) = ammo(a).filter(|m| m.rapid && m.loaded > 0) else {
                return false;
            };
            let Some(recipe) = adam::super_rapid(m.index, 0) else {
                return false;
            };
            if !action::accept_custom_start(a, FIRST) {
                return false;
            }
            self.begin(a, m.index, (current.1 - 102) as u8, 0, recipe);
            true
        }
    }

    pub(crate) unsafe fn peer(&mut self, a: u32, id: u8) {
        unsafe {
            if equipment(a, true).is_none() {
                return;
            }
            if action::waiting_to_start(a) {
                if self.active && slot(self.chain) == id {
                    // A retransmission resets phase 0. Restore the last
                    // committed clock state without advancing the shot.
                    write(a, 5, self.phase);
                    return;
                }
                let index = read::<u32>(a, 11128);
                if index >= 74 {
                    return;
                }
                let index = index as u8;
                let next = self.chain.wrapping_add(1);
                let chain = if self.active && self.index == index && slot(next) == id {
                    next
                } else {
                    id - FIRST
                };
                let Some(recipe) = adam::rapid_recipe(index, chain) else {
                    return;
                };
                let mode = if matches!(index, 6 | 9) { 2 } else { 1 };
                // A stamped sample can beat the first peer dispatch. Long
                // chains reuse slot 85, but only chain 3 has a row change.
                let tail = self.tail;
                self.begin(a, index, mode, chain, recipe);
                if chain == FOURTH && index == PIERCE_ONE {
                    self.tail = tail;
                }
            } else if self.active && slot(self.chain) == id {
                self.advance(a, true, false)
            }
        }
    }

    unsafe fn advance(&mut self, a: u32, peer: bool, press: bool) {
        unsafe {
            let first = read::<u8>(a, 6) == 0;
            if native!(0x2ff984, a) != u32::from(self.index)
                || (!peer && first && !self.available(a))
            {
                self.active = false;
                if !peer {
                    action::finish_weapon_state(a)
                }
                return;
            }
            if action::phase(a) == 1
                && (self.waiting > 0. || at_launch(a, forge::mem::text_addr() + 0x280e4c) == 1)
            {
                let left = read::<u8>(a, 7);
                let tail = self.sample();
                // Hold the pending launch past frame 4. Don't let 118E534
                // fire on its own while waiting for the next GU position.
                // A committed launch always leaves phase 1.
                if peer && tail.pending(left) && self.waiting < MAX_WAIT {
                    self.waiting += movement::scene_frames(a).max(0.);
                    return;
                }
                self.waiting = 0.;
                let power = if peer && tail.next_row(left) {
                    adam::rapid_recipe(self.index, self.chain + 1)
                        .map_or(self.power, |(_, scale)| scale)
                } else {
                    self.power
                };
                // GU would divide an integer percentage by 100. Keep the
                // authored 0.375 in S0 and preserve the first-shot flag.
                write(a, 5, 2u8);
                if !peer {
                    native!(
                        0x191c8,
                        read::<u32>(forge::mem::text_addr(), 0x184d750),
                        a,
                        1
                    );
                }
                projectile(a, self.index, power, first);
                if first {
                    write(a, 6, 1u8);
                    if !peer {
                        native!(0x1194458, a, u32::MAX);
                    }
                }
            }
            let left = read::<u8>(a, 7);
            if press
                && !self.extend
                && action::phase(a) == 2
                && matches!(left, 1 | 2)
                && self.available(a)
                && let Some((_, power)) = adam::super_rapid(self.index, self.chain.wrapping_add(1))
            {
                // Append a transition, not another free projectile. GU will
                // rotate its spread seed and restart the motion at the normal
                // rapid-fire interval. The current group's last shot remains.
                write(a, 7, left + 1);
                self.extend = true;
                // 811DCCA0 increments the multiplier row on acceptance,
                // ahead of the next group's ammo debit (pierce row four).
                self.power = power;
                self.tail.accepted(left);
            }
            native!(0x118e534, a, 0, u32::from(self.mode));
            self.phase = read(a, 5);
            if !peer {
                self.tail.queued(self.phase);
            }
            if self.extend && self.phase == [1, 1, 0] {
                let chain = self.chain.wrapping_add(1);
                if self.available(a)
                    && let Some(recipe) = adam::super_rapid(self.index, chain)
                    && action::accept_custom_start(a, slot(chain))
                {
                    self.begin(a, self.index, self.mode, chain, recipe);
                    if chain == FOURTH && self.index == PIERCE_ONE {
                        self.tail = Tail::Open;
                    }
                } else {
                    self.active = false;
                    action::finish_weapon_state(a);
                }
            }
        }
    }
}
