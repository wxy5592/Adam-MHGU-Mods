//! Combat objects shared by different kinds of owners.
#[cfg(all(target_arch = "arm", target_endian = "little"))]
pub mod collision;
pub mod damage;
#[cfg(all(target_arch = "arm", target_endian = "little"))]
pub mod hit;
#[cfg(all(target_arch = "arm", target_endian = "little"))]
pub mod affinity;
#[cfg(all(target_arch = "arm", target_endian = "little"))]
pub mod elements;
#[cfg(all(target_arch = "arm", target_endian = "little"))]
pub mod loadout;
