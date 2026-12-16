//! Local quest identity and contact serials shared by the buildup skills.
use super::equipment;
use mhgu_sdk::weapon::style::{action, hunter};

unsafe fn read<T: Copy>(base: u32, offset: u32) -> T {
    unsafe { ((base + offset) as *const T).read() }
}

use super::equipment::frontier_row as weapon;

#[derive(Clone, Copy, PartialEq, Eq)]
pub(super) struct Owner {
    pub(super) actor: u32,
    equipment: u32,
    quest: u32,
    slot: usize,
    pub(super) raw: u8,
    pub(super) weapon: usize,
}

impl Owner {
    pub(super) unsafe fn current(actor: u32) -> Option<Self> {
        unsafe {
            if actor == 0
                || hunter::local() != Some(actor)
                || !hunter::is_quest(actor)
                || !hunter::is_alive(actor)
                || read::<u8>(actor, 4) == 0
                || read::<u8>(actor, 5068) & 4 != 0
            // 27C6F8, Prowler
            {
                return None;
            }
            let quest = read::<u32>(forge::mem::text_addr(), 0x188ad90);
            if quest == 0 || read::<u32>(quest, 164) == 0 {
                return None;
            }
            let raw = equipment::local_kind(actor)?;
            Some(Self {
                actor,
                equipment: read(actor, 5060),
                quest: read(quest, 164),
                slot: crate::menu::slot()?,
                raw,
                weapon: weapon(raw)?,
            })
        }
    }
}

#[derive(Default)]
pub(super) struct Serials {
    ids: [u16; 32],
    pub(super) len: usize,
}

impl Serials {
    pub(super) fn insert(&mut self, id: u16) -> bool {
        if self.ids[..self.len].contains(&id) {
            return false;
        }
        if self.len == self.ids.len() {
            return false;
        }
        self.ids[self.len] = id;
        self.len += 1;
        true
    }

    pub(super) fn retain(&mut self, mut keep: impl FnMut(u16) -> bool) {
        let mut live = 0;
        for i in 0..self.len {
            let id = self.ids[i];
            if keep(id) {
                self.ids[live] = id;
                live += 1;
            }
        }
        self.len = live;
    }
}

pub(super) unsafe fn attacker(contact: u32) -> Option<u32> {
    unsafe {
        if read::<u8>(contact, 109) != 1 || read::<u8>(contact, 58) == 66 {
            return None;
        }
        if read::<u8>(contact, 16) == 0 {
            Some(read(contact, 12))
        } else if read::<u8>(contact, 110) == 0 {
            Some(read(contact, 112))
        } else {
            None
        }
    }
}

// SDK prepare_fixed_damage creates an actor-owned type 38 world contact.
pub(super) unsafe fn imported_shell(actor: u32, contact: u32) -> Option<u8> {
    unsafe {
        if read::<u8>(contact, 16) != 0
            || read::<u32>(contact, 48) != 0x0200_0000
            || read::<u8>(contact, 58) != 2
            || read::<u8>(contact, 60) != 50
        {
            return None;
        }
        let (group, slot) = action::current(actor);
        action::custom_id(group, slot)
    }
}

pub(in crate::skills) unsafe fn shell(actor: u32, contact: u32) -> bool {
    unsafe {
        hunter::equipped_weapon(actor) == Some(9)
            && (equipment::setup(actor, contact, 48).is_some()
                || imported_shell(actor, contact).is_some())
    }
}

// E494 and E516 share the Vita 82590920 shell correction.
const SHELL: [f32; 9] = [
    0.5, 0.5, 0.5, 0.3846154, 0.29411763, 0.25, 0.21739131, 0.18518518, 0.16666667,
];

pub(super) unsafe fn hit_power(actor: u32, contact: u32) -> u32 {
    unsafe {
        let power = *((contact + 56) as *const i16);
        if power <= 0 {
            return 0;
        }
        let mut input = power as u32;
        if shell(actor, contact) {
            let query: unsafe extern "C" fn(u32, u32) -> u32 =
                core::mem::transmute(forge::mem::text_addr() + 0x27c708);
            input = (power as f32 * SHELL[query(actor, 28).clamp(1, 9) as usize - 1]) as u32;
        }
        input
    }
}
