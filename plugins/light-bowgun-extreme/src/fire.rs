//! GU 1.4 light bowgun. The controller schedules an event once per action.
//! GU owns both the projectile and the chamber/inventory transaction.

use crate::{WEAPON, native, read, write};
mod rapid;
pub(crate) use rapid::Rapid;

#[derive(Clone, Copy, Default)]
#[repr(C)]
pub(crate) struct Ammo {
    pub index: u8,
    pub loaded: u8,
    pub capacity: u8,
    pub rapid: bool,
    /// 0/1/2 = small/medium/large. Values 3..5 and 6+ are special/rapid.
    pub recoil: u8,
    /// 0/1/2 = fast/standard/slow, as in 118DB40.
    pub reload: u8,
}

impl Ammo {
    pub(crate) fn eligible(self) -> bool {
        // 33 (Wyvern) has its own charge and recoil actions. The 74 sentinel
        // and art-generated shots have no standard single-shot launch.
        self.index < 74 && self.index != 33 && self.capacity > 1 && !self.rapid && self.recoil < 3
    }
}

/// 118E088 only requests the launch action. 118E534 actually fires it.
/// On this slot, phase byte +5 == 2 and +6 == 1 acknowledge the first
/// launch even when GU or a skill saved the round.
pub(crate) fn native_shot(slot: u16) -> Option<u8> {
    match slot {
        100..=102 => Some((slot - 100) as u8),
        _ => None,
    }
}

unsafe fn equipment(actor: u32, peer: bool) -> Option<u32> {
    unsafe {
        if actor == 0 || (read::<u32>(actor, 5068) & 1 != 0) == peer {
            return None;
        }
        let eq = read::<u32>(actor, 5060);
        (eq != 0 && read::<u8>(eq, 1236) == WEAPON).then_some(eq)
    }
}

// 118DB40/118DD04 combine cBowgunShellData's load cost with the live
// E173C equipment value. Both comparisons are signed 16-bit comparisons.
unsafe fn reload_band(actor: u32, eq: u32, index: u32) -> u8 {
    unsafe {
        let shells = read::<u32>(actor, 13132);
        let row = if shells == 0 {
            0
        } else {
            native!(0x129ffc, shells, index)
        };
        let mut cost = if row == 0 { 0 } else { read::<i16>(row, 6) };
        let speed = native!(0xe173c, eq + 4, 28) as u16;
        if speed < 10 {
            cost = cost.wrapping_add(3 - speed as i16);
        }
        u8::from(cost >= 5) + u8::from(cost >= 8)
    }
}

/// Snapshot only the active hunter's effective loadout. No global weapon
/// table edits. GU's current pouch selection can differ from the chamber
/// index while switching rounds or before the first reload.
#[inline(never)]
unsafe extern "C" fn read_ammo(actor: u32, out: &mut Ammo) -> bool {
    unsafe {
        let Some(eq) = equipment(actor, false) else {
            return false;
        };
        let slot = read::<u8>(actor, 11136);
        let table = read::<u32>(eq, 1060);
        if slot == u8::MAX || table < 8 || read::<[u32; 2]>(table - 8, 0) != [12, 75] {
            return false;
        }
        let item = native!(0x2fef48, actor, u32::from(slot));
        let index = native!(
            0x2793a4,
            read::<u32>(forge::mem::text_addr(), 0x1885b58),
            item
        );
        if index >= 74 || item == 0 || item == 206 {
            return false;
        }
        let row = table + index * 12;
        let loaded = read::<u8>(actor, 11138);
        let capacity = read::<u8>(actor, 11140);
        if read::<u8>(row, 4) & 1 == 0
            || read::<u8>(row, 5) == 0
            || capacity == 0
            || loaded > capacity
            || (loaded != 0 && native!(0x2ff984, actor) != index)
        {
            return false;
        }
        // +1112 checks the per-hunter rapid-fire bit and GU's temporary
        // Alchemy exception. 119645C also handles the current art modifiers.
        let rapid = native!(0x119884c, actor, index) != 0;
        let recoil = if native!(0x2ff984, actor) == index {
            native!(0x119645c, actor, index) as u8
        } else {
            // Empty on selection change. Only reload is available until
            // GU records the new chamber via 2FFCA0.
            u8::MAX
        };
        *out = Ammo {
            index: index as u8,
            loaded,
            capacity,
            rapid,
            recoil,
            reload: reload_band(actor, eq, index),
        };
        true
    }
}

pub(crate) unsafe fn ammo(actor: u32) -> Option<Ammo> {
    let mut value = Ammo::default();
    unsafe { read_ammo(actor, &mut value) }.then_some(value)
}

pub(crate) unsafe fn can_reload(actor: u32) -> bool {
    unsafe { equipment(actor, false).is_some() && native!(0x2ad534, actor, 0) == 1 }
}

/// GU +1492 (119539C) clamps against the remaining stock, refreshes the
/// selected round and honors Full House's per-ammo cache.
#[inline(never)]
pub(crate) unsafe extern "C" fn reload(actor: u32, index: u8) -> bool {
    unsafe {
        let Some(a) = ammo(actor) else { return false };
        a.index == index
            && a.loaded < a.capacity
            && can_reload(actor)
            && native!(0x119539c, actor, u32::from(a.capacity - a.loaded)) == 1
    }
}

#[derive(Clone, Copy, Default)]
#[repr(C)]
pub(crate) struct Aim {
    pub pitch: u16,
    pub yaw: u16,
    pub roll: u16,
}

/// 4703F8 delegates the shot basis to 2A740C, including slope, the
/// hunter's sight elevation and any weapon-specific elevation limits.
pub(crate) unsafe fn aim(actor: u32) -> Aim {
    let mut angles = [0u32; 3];
    unsafe { native!(0x2a740c, actor, angles.as_mut_ptr() as u32, 0) };
    Aim {
        pitch: angles[0] as u16,
        yaw: angles[1] as u16,
        roll: angles[2] as u16,
    }
}

// The Forge target uses the soft-float ABI. GU 118E834 passes the firing
// multiplier in S0, mode 0 in R2 and first shot in R3.
#[unsafe(naked)]
unsafe extern "C" fn launch(_actor: u32, _shell: u32, _power: u32, _first: u32, _target: u32) {
    core::arch::naked_asm!("vmov s0,r2", "ldr r12,[sp]", "mov r2,#0", "bx r12");
}

// 118E7DC uses projectile 0 directly. Item IDs, projectile IDs and ammo
// indices differ, notably for status, support and internal rounds.
unsafe fn projectile(actor: u32, index: u8, power: f32, first: bool) {
    unsafe {
        let base = forge::mem::text_addr();
        let shell = if index == 0 {
            0
        } else {
            read::<u32>(base, 0x16ad880 + 4 * (u32::from(index) - 1))
        };
        launch(
            actor,
            shell,
            power.to_bits(),
            u32::from(first),
            base + 0x1193ffc,
        );
    }
}

#[inline(never)]
unsafe extern "C" fn fire_round(
    actor: u32,
    index: u8,
    lock: &Aim,
    power: f32,
    horizontal: bool,
    peer: bool,
) -> bool {
    unsafe {
        if index >= 74
            || index == 33
            || !power.is_finite()
            || power <= 0.0
            || equipment(actor, peer).is_none()
            || native!(0x2ff984, actor) != u32::from(index)
        {
            return false;
        }
        if !peer {
            let Some(a) = ammo(actor) else { return false };
            if !a.eligible()
                || a.loaded == 0
                || a.index != index
                || native!(0x2ffba0, actor, u32::from(read::<u8>(actor, 11136))) == 0
            {
                return false;
            }
        }
        let power = if matches!(index, 28..=31 | 64..=73) {
            1.0
        } else {
            power
        };
        // 48C4F0 runs the projectile's +316 setup synchronously. Override
        // only the inputs to 1195E38 / 2A740C during that call. The hunter's
        // movement, cursor and next ordinary shot retain the live angles.
        let old_yaw = read::<u32>(actor, 5280);
        let old_sight = read::<u32>(actor, 5304);
        let old_basis = read::<[u32; 3]>(actor, 12000);
        let pitch = if horizontal { 0 } else { lock.pitch };
        let roll = if horizontal { 0 } else { lock.roll };
        let yaw = u32::from(lock.yaw);
        let basis = [
            u32::from(pitch.wrapping_add(read(actor, 11994))),
            yaw,
            u32::from(roll.wrapping_add(read(actor, 11996))),
        ];
        write(actor, 5280, yaw);
        write(actor, 5304, 0u32);
        write(actor, 12000, basis);
        projectile(actor, index, power, true);
        write(actor, 12000, old_basis);
        write(actor, 5304, old_sight);
        write(actor, 5280, old_yaw);
        if !peer {
            // Preserve the 119447C / 11944D0 caller identities used by
            // Frontier ammo conservation. Native GU 139 still runs here.
            native!(0x1194458, actor, u32::MAX);
        }
        true
    }
}

pub(crate) unsafe fn shoot(actor: u32, index: u8, lock: Aim, power: f32, horizontal: bool) -> bool {
    unsafe { fire_round(actor, index, &lock, power, horizontal, false) }
}

pub(crate) unsafe fn peer_shoot(
    actor: u32,
    index: u8,
    lock: Aim,
    power: f32,
    horizontal: bool,
) -> bool {
    unsafe { fire_round(actor, index, &lock, power, horizontal, true) }
}
