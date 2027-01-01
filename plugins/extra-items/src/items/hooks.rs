//! GU 1.4 item shop, action selection and item-specific continuations.
use super::{battle_return, potion_g2, premium_whetstone, yellow_drug};
use core::ffi::c_void;
use core::sync::atomic::{AtomicBool, Ordering};
use mhgu_sdk::item::ItemRegistry;
use mhgu_sdk::weapon::style::{hunter, remote::Roster};

pub(super) fn base() -> u32 {
    forge::mem::text_addr()
}
pub(super) fn read<T: Copy>(p: u32, off: u32) -> T {
    unsafe { ((p + off) as *const T).read_unaligned() }
}
pub(super) fn write<T>(p: u32, off: u32, value: T) {
    unsafe { ((p + off) as *mut T).write_unaligned(value) }
}

pub(super) fn registered_row(id: u16) -> Option<u32> {
    if !ItemRegistry::current().is_some_and(|api| api.is_registered(id)) {
        return None;
    }
    let manager = read::<u32>(base(), 0x18583a8);
    if manager == 0 {
        return None;
    }
    let lookup: extern "C" fn(u32, u32) -> u32 = unsafe { core::mem::transmute(base() + 0x194228) };
    let row = lookup(manager, id.into());
    (row != 0 && read::<u32>(row, 8) == id as u32).then_some(row)
}

pub(super) fn local_alive(actor: u32) -> bool {
    unsafe { Roster::current() }.is_some_and(|r| r.local() == actor)
        && unsafe { hunter::is_alive(actor) }
        && read::<u16>(actor, 9478) != 256
}

pub(super) fn quantity(actor: u32, id: u16) -> i32 {
    let count: extern "C" fn(u32, u32) -> i32 = unsafe { core::mem::transmute(base() + 0x28813c) };
    count(actor, id.into())
}

pub(super) fn consume_one(actor: u32, id: u16) -> bool {
    let before = quantity(actor, id);
    if before < 1 {
        return false;
    }
    let vt = read::<u32>(actor, 0);
    let remove: extern "C" fn(u32, u32, i32, u32, u32) -> u32 =
        unsafe { core::mem::transmute(read::<u32>(vt, 864)) };
    remove(actor, id.into(), -1, 0, 0);
    quantity(actor, id) == before - 1
}

static DRINKS_READY: AtomicBool = AtomicBool::new(false);

pub(super) fn drinks_ready() -> bool {
    DRINKS_READY.load(Ordering::Acquire)
}

// Shared by drinks at GU's commit event, after item and owner checks.
pub(super) fn consume_drink(actor: u32, id: u16) -> bool {
    if read::<u32>(base(), 0x188ad90) == 0 {
        return false;
    }
    // 2FB018..2FB070: Free Meal uses the action's existing random value.
    let skill: extern "C" fn(u32, u32) -> u32 = unsafe { core::mem::transmute(base() + 0x2864c4) };
    if skill(actor, 230) == 1 && read::<u16>(actor, 9506) % 100 < 25 {
        if quantity(actor, id) < 1 {
            return false;
        }
        let vt = read::<u32>(actor, 0);
        let notify: extern "C" fn(u32, u32, u32) =
            unsafe { core::mem::transmute(read::<u32>(vt, 940)) };
        notify(actor, 1, 92);
        return true;
    }
    consume_one(actor, id)
}

// The two GU item-shop controllers each have 256 slots. Append before GU
// calculates its pages. Indices 252..255 are outside the 73 retail unlock records.
#[unsafe(no_mangle)]
extern "C" fn extra_shop(shop: u32, mut n: u32) -> u32 {
    for (id, flag, available) in [
        (
            battle_return::ID,
            255u16,
            battle_return::available as fn() -> bool,
        ),
        (potion_g2::ID, 254, potion_g2::available),
        (premium_whetstone::ID, 253, premium_whetstone::available),
        (yellow_drug::ID, 252, yellow_drug::available),
    ] {
        if n < 256 && available() && !(0..n).any(|i| read::<u16>(shop, 174 + 2 * i) == id) {
            write(shop, 174 + 2 * n, id);
            write(shop, 686 + 2 * n, flag);
            n += 1;
        }
    }
    n
}

#[unsafe(no_mangle)]
static mut item_cont: [u32; 17] = [0; 17];
core::arch::global_asm!(
    r#"
.syntax unified
.arm
.text
.hidden item_cont
.hidden extra_shop
.hidden ball_finish
.hidden ball_allowed
.macro item_resume offset
    ldr ip, 2f
1:  add ip, pc, ip
    ldr pc, [ip, #\offset]
2:  .word item_cont-(1b+8)
.endm

.global extra_shop_bridge
.hidden extra_shop_bridge
extra_shop_bridge:
    mov r0,r4
    uxth r1,r7
    bl extra_shop
    mov r1,r0
    mov r0,r6
    item_resume 0

.global extra_info_bridge
.hidden extra_info_bridge
extra_info_bridge:
    movw ip,#{yellow}
    cmp r5,ip
    bne 7f
    mov r0,r6
    bl yellow_allowed
    cmp r0,#0
    beq 4f
    mov r5,#15
    b 3f
7:
    movw ip,#{stone}
    cmp r5,ip
    bne 6f
    mov r0,r6
    bl stone_allowed
    cmp r0,#0
    beq 4f
    mov r5,#56
    b 3f
6:  movw ip,#{g2}
    cmp r5,ip
    bne 5f
    mov r0,r6
    bl potion_allowed
    cmp r0,#0
    beq 4f
    mov r5,#10
    b 3f
5:
    movw ip,#{ball}
    cmp r5,ip
    bne 3f
    mov r0,r6
    bl ball_allowed
    cmp r0,#0
    beq 4f
    mov r5,#77
3:  ldr r10,[sp,#0x34]
    ldr r4,[sp,#0x28]
    item_resume 4
4:  mov r4,#0
    item_resume 8

.global ball_smoke_bridge
.hidden ball_smoke_bridge
ball_smoke_bridge:
    ldr r0,[r4]
    ldrh r1,[r7]
    movw ip,#{ball}
    cmp r1,ip
    bne 3f
    cmp r5,#2
    bne 3f
    mov r0,#77
    item_resume 16
3:  item_resume 12

.global ball_finish_bridge
.hidden ball_finish_bridge
ball_finish_bridge:
    mov r0,r4
    bl ball_finish
    item_resume 20

.hidden yellow_allowed
.hidden yellow_consume
.hidden potion_allowed
.hidden potion_consume
.global extra_check_bridge
.hidden extra_check_bridge
extra_check_bridge:
    mov r6,r2
    movw ip,#{yellow}
    cmp r7,ip
    bne 6f
    mov r4,r0
    bl yellow_allowed
    cmp r0,#0
    beq 4f
    mov r0,r4
    mov r7,#15
    b 3f
6:
    movw ip,#{stone}
    cmp r7,ip
    bne 5f
    mov r4,r0
    bl stone_allowed
    cmp r0,#0
    beq 4f
    mov r0,r4
    mov r7,#56
    b 3f
5:  movw ip,#{g2}
    cmp r7,ip
    bne 3f
    mov r4,r0
    bl potion_allowed
    cmp r0,#0
    beq 4f
    mov r0,r4
    mov r7,#10
3:  mov r1,#0
    item_resume 24
4:  mov r5,#0
    item_resume 28

.global potion_use_bridge
.hidden potion_use_bridge
potion_use_bridge:
    movw r0,#0x2520
    mov r4,r7
    ldrh r1,[r4,r0]
    movw ip,#{yellow}
    cmp r1,ip
    bne 5f
    mov r0,r7
    bl yellow_consume
    cmp r0,#0
    beq 4f
    item_resume 64
5:  movw ip,#{g2}
    cmp r1,ip
    beq 3f
    item_resume 32
3:  mov r0,r7
    bl potion_consume
    cmp r0,#0
    beq 4f
    mov r0,r7
    mov r1,#200
    item_resume 36
4:  item_resume 40

.hidden stone_allowed
.hidden stone_consume
.global stone_speed_bridge
.hidden stone_speed_bridge
stone_speed_bridge:
    movw r0,#0x2520
    ldrh r1,[r4,r0]
    movw ip,#{stone}
    cmp r1,ip
    bne 3f
    mov r0,r4
    bl stone_allowed
    cmp r0,#0
    beq 3f
    item_resume 48
3:  mov r0,r4
    movw r1,#0x115
    item_resume 44

.global stone_commit_bridge
.hidden stone_commit_bridge
stone_commit_bridge:
    @ GU already set r5 = actor and r0 = 0x2520. Keep both for the writeback load.
    ldrh r1,[r5,r0]
    movw ip,#{stone}
    cmp r1,ip
    beq 3f
    mvn r2,#0
    mov r3,#0
    item_resume 52
3:  mov r0,r4
    bl stone_consume
    cmp r0,#0
    beq 4f
    mov r1,r0
    item_resume 56
4:  item_resume 60
"#,
    ball = const battle_return::ID,
    stone = const premium_whetstone::ID,
    yellow = const yellow_drug::ID,
    g2 = const potion_g2::ID
);

pub(super) fn install() {
    unsafe extern "C" {
        fn extra_shop_bridge();
        fn extra_info_bridge();
        fn ball_smoke_bridge();
        fn ball_finish_bridge();
        fn extra_check_bridge();
        fn potion_use_bridge();
        fn stone_speed_bridge();
        fn stone_commit_bridge();
    }
    let sites: [(u32, u64, unsafe extern "C" fn()); 4] = [
        (0x2d4008, 0xebfe9f2fe1a00004, ball_finish_bridge),
        (0x2d38a0, 0xe1d710b0e5940000, ball_smoke_bridge),
        (0x2f815c, 0xe59d4028e59da034, extra_info_bridge),
        (0x72f100, 0xe1a00006e6ff1077, extra_shop_bridge),
    ];
    let use_sites: [(u32, u64, unsafe extern "C" fn()); 2] = [
        (0x2fafe4, 0xe1a04007e3020520, potion_use_bridge),
        (0x2f9240, 0xe1a06002e3a01000, extra_check_bridge),
    ];
    let stone_sites: [(u32, u64, unsafe extern "C" fn()); 2] = [
        // Leave the two Wystone branches alone. Skill 81 and speed mods at
        // 2D6708 can already take the same fast path without this second check.
        (0x2d67b0, 0xe3a03000e3e02000, stone_commit_bridge),
        (0x2d6714, 0xe3001115e1a00004, stone_speed_bridge),
    ];
    if sites
        .iter()
        .any(|&(pc, sig, _)| read::<u64>(base(), pc) != sig)
    {
        forge::log::prelude::error!("[extra-items] incompatible shop or quest hooks");
        return;
    }
    unsafe {
        item_cont = [
            0x72f108, 0x2f8164, 0x2f9020, 0x2d38a8, 0x2d38c8, 0x2d4010, 0x2f9248, 0x2f925c,
            0x2fafec, 0x2fb768, 0x2fb0d0, 0x2d671c, 0x2d674c, 0x2d67b8, 0x2d6860, 0x2d68b8,
            0x2fbbf4,
        ]
        .map(|x| base() + x);
    }
    if !install_sites(sites.into_iter().chain(use_sites)) {
        return;
    }
    DRINKS_READY.store(true, Ordering::Release);
    if install_sites(stone_sites) {
        premium_whetstone::enable();
        forge::log::prelude::info!(
            "[extra-items] F1537, F1548, F4358 and F4750 shop and quest hooks ready"
        );
    }
}

fn install_sites(sites: impl IntoIterator<Item = (u32, u64, unsafe extern "C" fn())>) -> bool {
    for (pc, sig, handler) in sites {
        if read::<u64>(base(), pc) != sig {
            forge::log::prelude::error!("[extra-items] incompatible GU hook at {:x}", pc);
            return false;
        }
        let mut next: *const c_void = core::ptr::null();
        unsafe {
            forge::sys::hook::forge_hook_create(
                (base() + pc) as *const _,
                handler as *const _,
                &raw mut next,
            );
        }
        if next.is_null() {
            forge::log::prelude::error!("[extra-items] hook failed at {:x}", pc);
            return false;
        }
    }
    true
}
