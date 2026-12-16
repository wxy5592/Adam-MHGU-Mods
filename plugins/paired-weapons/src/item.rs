//! Optional local equipment callbacks. All pointers are borrowed for one call.

#[repr(C)]
#[derive(Clone, Copy, Default, PartialEq, Eq)]
pub struct Item {
    pub kind: u32,
    pub slot: u32,
    pub instance: u32,
    pub catalogue: u32,
    pub attack: i32,
    pub affinity: i32,
    pub rank: u32,
    pub curve: [u16; 7],
    pub upgrade: u16,
    pub elements: [u32; 2],
    pub values: [u32; 2],
}
pub type Lookup = unsafe extern "C" fn(u32, *mut Item) -> bool;
pub const PASS: u32 = 0;
pub const HOLD: u32 = 1;
pub const CANCEL: u32 = 2;
pub const GRID: u32 = 3;
pub const REJECT: u32 = 4;
