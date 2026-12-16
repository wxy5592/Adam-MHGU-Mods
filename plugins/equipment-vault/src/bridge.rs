//! Leave SDK prologues and item-vault's 3E643C intact.
//! Undo and replay exactly two prologue words for each +8 entry. GU calls
//! therefore return through the original SDK handlers with the logical index.
use super::*;
use core::ffi::c_void;
core::arch::global_asm!(
    r#"
.syntax unified
.arm
.text
.macro indirect target
    ldr ip, 2f
1:  ldr pc,[pc,ip]
2:  .word \target-(1b+8)
.endm
.macro loadword reg,target
    ldr ip, 2f
1:  ldr \reg,[pc,ip]
    b 3f
2:  .word \target-(1b+8)
3:
.endm
.hidden STORE_PC
.hidden STORE_LITERAL
.hidden SAVE_PC
.hidden SAVE_TABLE
.hidden APPLY_NEXT
.hidden SWAP_NEXT
.hidden DELETE_NEXT
.hidden SORT_NEXT
.hidden MOVE_NEXT
.hidden ev_store
.hidden ev_apply
.hidden ev_delete
.hidden ev_swap
.hidden ev_sort
.hidden ev_move
.global ev_store_enter
.hidden ev_store_enter
ev_store_enter:
    add sp,sp,#0x14
    pop {r4-r10,fp,lr}
    b ev_store
.global ev_store_next
.hidden ev_store_next
ev_store_next:
    push {r4-r10,fp,lr}
    sub sp,sp,#0x14
    str r0,[sp,#0x10]
    loadword r0,STORE_LITERAL
    indirect STORE_PC
.global ev_apply_enter
.hidden ev_apply_enter
ev_apply_enter:
    add sp,sp,#0x1bc
    pop {r4-r10,fp,lr}
    b ev_apply
.global ev_apply_next
.hidden ev_apply_next
ev_apply_next:
    push {r4-r10,fp,lr}
    sub sp,sp,#0x1bc
    indirect APPLY_NEXT
.global ev_delete_enter
.hidden ev_delete_enter
ev_delete_enter:
    pop {r4-r6,lr}
    b ev_delete
.global ev_delete_next
.hidden ev_delete_next
ev_delete_next:
    push {r4-r6,lr}
    mov r5,r1
    indirect DELETE_NEXT
.global ev_swap_enter
.hidden ev_swap_enter
ev_swap_enter:
    add sp,sp,#0x110
    pop {r4-r9,fp,lr}
    b ev_swap
.global ev_swap_next
.hidden ev_swap_next
ev_swap_next:
    push {r4-r9,fp,lr}
    sub sp,sp,#0x110
    indirect SWAP_NEXT
.global ev_sort_enter
.hidden ev_sort_enter
ev_sort_enter:
    add sp,sp,#12
    pop {r4-r10,fp,lr}
    b ev_sort
.global ev_sort_next
.hidden ev_sort_next
ev_sort_next:
    push {r4-r10,fp,lr}
    sub sp,sp,#12
    indirect SORT_NEXT
.global ev_move_enter
.hidden ev_move_enter
ev_move_enter:
    pop {r4-r7,fp,lr}
    b ev_move
.global ev_move_next
.hidden ev_move_next
ev_move_next:
    push {r4-r7,fp,lr}
    mov r4,r3
    indirect MOVE_NEXT
.global ev_save_next
.hidden ev_save_next
ev_save_next:
    lsl r1,r1,#2
    loadword r2,SAVE_TABLE
    indirect SAVE_PC
"#,
    options(raw)
);
macro_rules! word {($($id:ident),+)=>{$(#[unsafe(no_mangle)] static mut $id:u32=0;)+}}
word!(
    SAVE_PC,
    SAVE_TABLE,
    STORE_PC,
    STORE_LITERAL,
    APPLY_NEXT,
    SWAP_NEXT,
    DELETE_NEXT,
    STORE_NEXT,
    SAVE_NEXT,
    SORT_NEXT,
    MOVE_NEXT
);
unsafe extern "C" {
    fn ev_store_enter();
    fn ev_apply_enter();
    fn ev_delete_enter();
    fn ev_swap_enter();
    fn ev_move_enter();
    fn ev_sort_enter();
    fn ev_store_next(s: u32, k: u32) -> u32;
    fn ev_apply_next(s: u32, k: u32) -> u32;
    fn ev_delete_next(s: u32, k: u32) -> u32;
    fn ev_swap_next(s: u32, kind: u32, a: u32, b: u32) -> u32;
    fn ev_move_next(s: u32, kind: u32, a: u32, b: u32) -> u32;
    fn ev_sort_next(s: u32, kind: u32) -> u32;
    fn ev_save_next(m: u32, mode: u32) -> u32;
}
extern "C" fn ev_save(m: u32, mode: u32) -> u32 {
    let before = read(m, 60);
    let r = unsafe { ev_save_next(m, mode) };
    if READY.load(Relaxed) {
        save::transition(m, mode, before, read(m, 60))
    }
    r
}
#[unsafe(no_mangle)]
extern "C" fn ev_store(s: u32, k: u32) -> u32 {
    let result = pages::native(s, k, true, |n| unsafe { ev_store_next(s, n) });
    if k >= 40 && result == 1 {
        pages::capture(k)
    }
    result
}
#[unsafe(no_mangle)]
extern "C" fn ev_apply(s: u32, k: u32) -> u32 {
    if k >= 40 && !pages::can_apply(k) {
        return 0;
    }
    pages::native(s, k, false, |n| unsafe { ev_apply_next(s, n) })
}
#[unsafe(no_mangle)]
extern "C" fn ev_delete(s: u32, k: u32) -> u32 {
    if k < 40 {
        return unsafe { ev_delete_next(s, k) };
    }
    save::CHARACTER.with(|p| {
        p.sets.remove(&k);
    });
    0
}
#[unsafe(no_mangle)]
extern "C" fn ev_swap(s: u32, kind: u32, a: u32, b: u32) -> u32 {
    if kind != 0 || a.max(b) < 40 {
        return unsafe { ev_swap_next(s, kind, a, b) };
    }
    pages::exchange(s, a, b)
}
#[unsafe(no_mangle)]
extern "C" fn ev_move(s: u32, kind: u32, a: u32, b: u32) -> u32 {
    let r = unsafe { ev_move_next(s, kind, a, b) };
    if kind == 0 && r == 1 && a.max(b) < 2000 && s == owner() && save::character_loaded() {
        pages::remap(|x| {
            if x == a {
                b
            } else if x == b {
                a
            } else {
                x
            }
        });
    }
    r
}
#[unsafe(no_mangle)]
extern "C" fn ev_sort(s: u32, kind: u32) -> u32 {
    if kind != 0 || s != owner() || !save::character_loaded() {
        return unsafe { ev_sort_next(s, kind) };
    }
    let n = gu!(0x1418e0, s, 0).min(2000);
    let mut map: alloc::vec::Vec<u32> = (0..n).collect();
    for dst in 0..n {
        let src = read::<u32>(s, 0x35b80 + 8 * dst);
        if src < n {
            map[src as usize] = dst
        }
    }
    let r = unsafe { ev_sort_next(s, kind) };
    pages::remap(|x| map.get(x as usize).copied().unwrap_or(x));
    r
}
const CHECK: &[(u32, u64)] = &[
    (0x146408, 0xe3510028e0812201),
    (0x146424, 0xe24dd00ce92d4ff0),
    (0x1474fc, 0xe24dd0fce92d4ff0),
    (0x146ba0, 0xe30fcfffe1a03000),
    (0x147f94, 0xe1a06002e92d4070),
    (0x148044, 0xe3510000e92d4010),
    (0x147e10, 0xe30fefffe92d4800),
    (0x147ed8, 0xe3510000e92d48f0),
    (0x7182f4, 0xe1a05000e92d48f0),
    (0x146cc0, 0xe59f03c0e58d0010),
    (0x147258, 0xe3550027e1a04000),
    (0x1480bc, 0xe3510000e1a06003),
    (0x146568, 0xe3510027e24ddb01),
    (0x3e6448, 0xe28f2004e1a01101),
    (0x143a1c, 0xe1a07000e1a06002),
    (0x1424f4, 0xe1a09001e1a0a000),
    (0x1436c0, 0xe1a06001e92d48f0),
];
pub fn validate(b: u32) -> bool {
    for &(offset, expected) in CHECK {
        if read::<u64>(b, offset) != expected {
            forge::log::prelude::error!("[equipment-vault] incompatible main+{offset:x}");
            return false;
        }
    }
    true
}
pub fn install(b: u32) -> bool {
    unsafe {
        STORE_PC = b + 0x146cc8;
        STORE_LITERAL = read(b, 0x14708c);
        SAVE_PC = b + 0x3e6450;
        SAVE_TABLE = b + 0x3e6458;
        for (offset, func, dst) in [
            (0x146cc0, ev_store_enter as *const (), &raw mut STORE_NEXT),
            (0x146568, ev_apply_enter as *const (), &raw mut APPLY_NEXT),
            (0x147258, ev_delete_enter as *const (), &raw mut DELETE_NEXT),
            (0x1480bc, ev_swap_enter as *const (), &raw mut SWAP_NEXT),
            (0x143a1c, ev_move_enter as *const (), &raw mut MOVE_NEXT),
            (0x1424f4, ev_sort_enter as *const (), &raw mut SORT_NEXT),
            (0x3e6448, ev_save as *const (), &raw mut SAVE_NEXT),
        ] {
            forge::sys::hook::forge_hook_create(
                (b + offset) as *const c_void,
                func.cast(),
                dst.cast(),
            );
            if *dst == 0 {
                return false;
            }
        }
    }
    true
}
