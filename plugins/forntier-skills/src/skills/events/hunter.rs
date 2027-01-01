//! GU 1.4. Capture attack power before player defence, but only spend it
//! on the unguarded branch. Keep damage settlement separate from reaction protection.
use super::{Event, Protection, Source, emit};
use core::ffi::c_void;

pub(super) static mut HURT: *const c_void = core::ptr::null();
pub(super) static mut PASS: *const c_void = core::ptr::null();
pub(super) static mut SPIRIT_THRESHOLD: *const c_void = core::ptr::null();
pub(super) static mut LANCE_STEP: *const c_void = core::ptr::null();

// GU w12 first performance and encore use the same countdown. The actor's
// +7 flag already suppresses repeat commits. Leave all timer writes to GU.
core::arch::global_asm!(
    r#"
    .syntax unified
    .arm
    .text
    .align 2
    .global skills_melody_threshold
    .hidden skills_melody_threshold
    .hidden skills_melody_limit
skills_melody_threshold:
    ldrb ip, [r4, #7]
    cmp ip, #0
    bne 3f
    push {r0-r3,ip,lr}
    vpush {d0-d7}
    mov r0, r4
    vmov r1, s2
    bl skills_melody_limit
    str r0, [sp, #8]
    vpop {d0-d7}
    pop {r0-r3,ip,lr}
3:  ldr ip, 2f
1:  ldr pc, [pc,ip]
2:  .word skills_melody_resume - (1b + 8)
    .pushsection .data
    .align 2
    .global skills_melody_resume
    .hidden skills_melody_resume
skills_melody_resume: .word 0
    .popsection
"#,
    options(raw)
);

#[unsafe(no_mangle)]
unsafe extern "C" fn skills_melody_limit(actor: u32, bits: u32) -> u32 {
    let remaining = core::cell::Cell::new(f32::from_bits(bits));
    unsafe { emit(Event::MelodyThreshold { actor, remaining: &remaining }) };
    remaining.get().to_bits()
}

// 2DFF34 -> w03 +1620. Direction selects the row, stage the column.
pub(super) unsafe extern "C" fn lance_step(actor: u32, stage: u32, special: u32, direction: u32) {
    unsafe {
        let original: unsafe extern "C" fn(u32, u32, u32, u32) = core::mem::transmute(LANCE_STEP);
        let stage = core::cell::Cell::new(stage);
        emit(Event::LanceStep { actor, stage: &stage, special, direction });
        original(actor, stage.get(), special, direction);
    }
}

unsafe fn spirit(actor: u32, value: i32, source: Source) -> i32 {
    let amount = core::cell::Cell::new(value);
    unsafe { emit(Event::Spirit { actor, source, amount: &amount }) };
    amount.get()
}

// GU vtable +470/+474. All retail w07 debits pass -1 in r2. The Extreme
// controller uses 0 for its own costs and for a full discharge reset.
pub(super) unsafe extern "C" fn spirit_threshold(actor: u32, value: i32) -> u32 {
    unsafe {
        let original: unsafe extern "C" fn(u32, i32) -> u32 = core::mem::transmute(SPIRIT_THRESHOLD);
        original(actor, spirit(actor, value, Source::SpiritThreshold))
    }
}

// 2A30A8: native push {r4-r6,lr} is still on the stack, r4 is the
// hunter and r0 is the +5060 equipment offset. Replay mov r5,r1 and
// mov r6,r4 with the adjusted cost. The native epilogue owns the pop.
core::arch::global_asm!(
    r#"
    .syntax unified
    .arm
    .text
    .align 2
    .global skills_spirit_change
    .hidden skills_spirit_change
    .hidden skills_spirit_cost
skills_spirit_change:
    cmn r2, #1
    bne 3f
    cmp r1, #0
    bge 3f
    push {r0-r3,ip,lr}
    mov r0, r4
    bl skills_spirit_cost
    str r0, [sp, #4]
    pop {r0-r3,ip,lr}
3:  ldr ip, 2f
1:  ldr pc, [pc,ip]
2:  .word skills_spirit_resume - (1b + 8)
    .pushsection .data
    .align 2
    .global skills_spirit_resume
    .hidden skills_spirit_resume
skills_spirit_resume: .word 0
    .popsection
"#,
    options(raw)
);

#[unsafe(no_mangle)]
unsafe extern "C" fn skills_spirit_cost(actor: u32, delta: i32) -> i32 {
    unsafe {
        spirit(actor, delta, Source::SpiritLoss)
    }
}

// The SDK installs its own 178B00 wrapper lazily on monster registration.
// This is the sole human-player call in 16BB38, after the whole SDK chain.
#[unsafe(no_mangle)]
unsafe extern "C" fn skills_incoming(actor: u32, hit: u32) {
    unsafe {
        let power = *((hit + 56) as *const i16);
        let kind = *((hit + 58) as *const u8);
        let serial = *((hit + 52) as *const u16);
        if kind != 65 && *((actor + 12768) as *const u8) != 0 {
            emit(Event::Incoming {
                contact: hit,
                actor,
                kind,
                power,
                serial,
            });
        }
    }
}

pub(super) unsafe extern "C" fn hurt(actor: u32, damage: i32, out: u32) -> u32 {
    unsafe {
        let original: unsafe extern "C" fn(u32, i32, u32) -> u32 = core::mem::transmute(HURT);
        let protection = Protection::default();
        let kind = *((actor + 12822) as *const u8);
        let poison = (actor + 12834) as *mut i16;
        let deadly_poison = Protection::default();
        emit(Event::Unguarded {
            deadly_poison: (poison.read() > 0).then_some(&deadly_poison),
            actor,
            damage,
            kind,
            protection: &protection,
        });
        // 2EEA90: always settle HP and status once. Only a zero result would
        // continue into reaction selection. Keep all native early exits.
        // The fourth argument of 2F4448 bypasses ordinary poison immunity.
        // 2F38F8 reads this signed halfword only through this damage call.
        let mask = core::cell::Cell::new(0);
        emit(Event::Mitigate { actor, mask: &mask });
        let fields = [(12830, 1), (12832, 1), (12834, 1), (12836, 2), (12840, 4)];
        let mut doses = [0i16; 5];
        for (i, (offset, bit)) in fields.iter().enumerate() {
            if mask.get() & bit != 0 {
                let p = (actor + offset) as *mut i16;
                if p.read() > 1 {
                    doses[i] = p.read();
                    p.write(doses[i] / 2);
                }
            }
        }
        let saved = deadly_poison.granted().then(|| poison.replace(0));
        let life = (actor + 5078) as *const i16;
        let before = life.read();
        let result = original(actor, damage, out);
        if let Some(value) = saved
            && poison.read() == 0
        {
            // Leave any new input supplied by a nested handler intact.
            poison.write(value);
        }
        for (i, (offset, _)) in fields.iter().enumerate() {
            let p = (actor + offset) as *mut i16;
            if doses[i] > 0 && p.read() == doses[i] / 2 {
                p.write(doses[i]);
            }
        }
        let protected = protection.granted();
        emit(Event::DamageSettled {
            lost_hp: life.read() < before,
            actor,
            kind,
            protected,
        });
        if result == 0 && protected { 1 } else { result }
    }
}

// 2A3E50 takes the amount in s0, not an integer argument. Preserve the
// original stack and tail-call the Forge trampoline even when waived.
core::arch::global_asm!(
    r#"
    .syntax unified
    .arm
    .text
    .align 2
    .global skills_stamina
    .hidden skills_stamina
    .hidden skills_stamina_amount
skills_stamina:
    push {r0-r3,ip,lr}
    vmov r2,s0
    mov r3,lr
    bl skills_stamina_amount
    vmov s0,r0
    pop {r0-r3,ip,lr}
    ldr ip,2f
1:  ldr pc,[pc,ip]
2:  .word skills_stamina_resume - (1b + 8)
    .pushsection .data
    .align 2
    .global skills_stamina_resume
    .hidden skills_stamina_resume
skills_stamina_resume: .word 0
    .popsection
    .global skills_stamina_hud
    .hidden skills_stamina_hud
    .hidden skills_hud_dash
skills_stamina_hud:
    cmp r0,#0
    bne 3f
    mov r0,r5
    bl skills_hud_dash
3:  ldr ip,2f
1:  ldr pc,[pc,ip]
2:  .word skills_stamina_hud_resume - (1b + 8)
    .pushsection .data
    .align 2
    .global skills_stamina_hud_resume
    .hidden skills_stamina_hud_resume
skills_stamina_hud_resume: .word 0
    .popsection
    .global skills_slash
    .hidden skills_slash
    .hidden skills_slash_amount
skills_slash:
    push {r0-r3,ip,lr}
    vmov r1,s0
    mov r2,lr
    bl skills_slash_amount
    vmov s0,r0
    pop {r0-r3,ip,lr}
    ldr ip,2f
1:  ldr pc,[pc,ip]
2:  .word skills_slash_resume - (1b + 8)
    .pushsection .data
    .align 2
    .global skills_slash_resume
    .hidden skills_slash_resume
skills_slash_resume: .word 0
    .popsection
    "#,
    options(raw)
);

// Great sword virtual +0x7fc receives/returns a threshold in s0. Run GU's
// style, Focus and Slow Charge rules first. Only r0 and s0 are arguments.
core::arch::global_asm!(
    r#"
    .syntax unified
    .arm
    .text
    .align 2
    .global skills_great_charge
    .hidden skills_great_charge
    .hidden skills_charge_threshold
skills_great_charge:
    push {r4,lr}
    mov r4,r0
    ldr ip,2f
1:  ldr ip,[pc,ip]
    blx ip
    vmov r1,s0
    mov r0,r4
    bl skills_charge_threshold
    vmov s0,r0
    pop {r4,pc}
2:  .word skills_great_charge_resume - (1b + 8)
    .pushsection .data
    .align 2
    .global skills_great_charge_resume
    .hidden skills_great_charge_resume
skills_great_charge_resume: .word 0
    .popsection
    "#,
    options(raw)
);

#[unsafe(no_mangle)]
unsafe extern "C" fn skills_charge_threshold(actor: u32, bits: u32) -> u32 {
    let threshold = core::cell::Cell::new(f32::from_bits(bits));
    if actor != 0 && (0.0..9999.0).contains(&threshold.get()) {
        unsafe {
            emit(Event::GreatCharge {
                actor,
                threshold: &threshold,
            })
        };
    }
    threshold.get().to_bits()
}

// 11A7968 takes signed gauge changes in s0. Preserve GU's own focus and clamp
// path on gains, including when a listener grants an extra hit recovery.
#[unsafe(no_mangle)]
unsafe extern "C" fn skills_slash_amount(actor: u32, amount: u32, lr: u32) -> u32 {
    let delta = core::cell::Cell::new(f32::from_bits(amount));
    if actor != 0 && delta.get() < 0. {
        unsafe {
            emit(Event::SlashGauge {
                actor,
                delta: &delta,
                caller: lr.wrapping_sub(forge::mem::text_addr()),
            })
        };
    }
    delta.get().to_bits()
}

#[unsafe(no_mangle)]
unsafe extern "C" fn skills_stamina_amount(actor: u32, mode: u32, amount: u32, lr: u32) -> u32 {
    if f32::from_bits(amount) < 0. && actor != 0 {
        // 2A25A8 sets the running latch. Imported styles charge running
        // through 2A5CE4 as well as other actions such as demon mode.
        let running = mode == 0
            && lr.wrapping_sub(forge::mem::text_addr()) == 0x2a5e24
            && unsafe { *((actor + 10057) as *const u8) } & 2 != 0;
        let waive = Protection::default();
        // 2A60EC also charges the native dash at its own call site.
        let dash = running || (mode == 0 && lr.wrapping_sub(forge::mem::text_addr()) == 0x2a6228);
        let halve = Protection::default();
        unsafe {
            emit(Event::StaminaLoss {
                actor,
                caller: lr.wrapping_sub(forge::mem::text_addr()),
                halve: &halve,
                running,
                dash,
                waive: &waive,
            })
        };
        if waive.granted() {
            return 0;
        }
        if halve.granted() {
            return (f32::from_bits(amount) * 0.5).to_bits();
        }
    }
    amount
}

// 62DF30 follows a BL. Only r0 is live among caller-saved registers.
// r5 holds the hunter, r8 the current stamina pointer. GU saved LR on entry.
#[unsafe(no_mangle)]
unsafe extern "C" fn skills_hud_dash(actor: u32) -> u32 {
    // Vita 8177930A gives the low-stamina warning priority at <= 25.
    if actor == 0 || unsafe { *((actor + 5088) as *const f32) } <= 150. {
        return 0;
    }
    let dash = Protection::default();
    unsafe { emit(Event::StaminaHud { actor, dash: &dash }) };
    dash.granted() as u32
}

pub(super) static mut STAMINA_CAP: *const c_void = core::ptr::null();
pub(super) static mut HUNGER: *const c_void = core::ptr::null();

unsafe fn protect_stamina_cap(actor: u32, source: Source) -> bool {
    use mhgu_sdk::weapon::style::hunter;
    unsafe {
        if actor == 0
            || hunter::local() != Some(actor)
            || *((actor + 5068) as *const u8) & 13 != 1
            || !hunter::is_alive(actor)
            || !hunter::is_quest(actor)
        {
            return false;
        }
        // Native Dash and its melody work independently of the E516 switch.
        if *((actor + 10500) as *const f32) > 0. || *((actor + 10768) as *const f32) > 0. {
            return true;
        }
        let waive = Protection::default();
        emit(Event::StaminaCapLoss { actor, source, waive: &waive });
        waive.granted()
    }
}

pub(super) unsafe extern "C" fn stamina_cap(actor: u32, delta: i32) -> u32 {
    unsafe {
        let original: unsafe extern "C" fn(u32, i32) -> u32 = core::mem::transmute(STAMINA_CAP);
        let protected = delta < 0 && protect_stamina_cap(actor, Source::StaminaCap);
        original(actor, if protected { 0 } else { delta })
    }
}

pub(super) unsafe extern "C" fn hunger(actor: u32) -> u32 {
    unsafe {
        // Like GU Dash, pause the countdown as well as the inline -150.
        if protect_stamina_cap(actor, Source::Hunger) {
            return 0;
        }
        let original: unsafe extern "C" fn(u32) -> u32 = core::mem::transmute(HUNGER);
        original(actor)
    }
}

pub(super) static mut THRESHOLD: *const c_void = core::ptr::null();

// 2E9D54 evaluates the copied rPlBaseCmd at sp+DC. Conditions 1, 61,
// 68 and 97 share 2EC750. Condition 124 checks the same cost at 2ECA20.
// Other callers include guard, terrain and sprint. Never relax those.
#[unsafe(no_mangle)]
unsafe extern "C" fn skills_check_threshold(actor: u32, amount: i32, lr: u32, stack: u32) -> u32 {
    let original: unsafe extern "C" fn(u32, i32) -> u32 =
        unsafe { core::mem::transmute(THRESHOLD) };
    if amount == 150
        && matches!(
            lr.wrapping_sub(forge::mem::text_addr()),
            0x2ec754 | 0x2eca24
        )
    {
        let cmd = unsafe { &*((stack + 0xdc) as *const [u16; 6]) };
        // Check the action, not just the stamina predicate. In particular,
        // group 16 also has non-evade weapon commands using condition 1.
        let evade = match cmd[0] {
            1 => matches!(cmd[1], 6 | 7 | 13 | 14 | 27 | 55..=66 | 158..=160 |
                196 | 232 | 283..=285 | 314 | 382..=384),
            16 => cmd[3] & 0xff == 6 && matches!(cmd[4], 4 | 48..=50),
            _ => false,
        };
        if evade {
            let cost = core::cell::Cell::new(150);
            unsafe { emit(Event::EvadeThreshold { actor, cost: &cost }) };
            let cost = cost.get();
            let debit = if cost == 112 && unsafe { runner_at_cap(actor) } {
                75
            } else {
                cost
            };
            return unsafe { original(actor, i32::from(debit)) };
        }
    }
    unsafe { original(actor, amount) }
}

pub(super) static mut RESISTANCE: *const c_void = core::ptr::null();

// E184 already supplies one level. GU caps the combined reduction at
// half, including Constitution +2 equipment or the food bonus at 2A600C.
unsafe fn runner_at_cap(actor: u32) -> bool {
    let native: unsafe extern "C" fn(u32, u32) -> u32 = unsafe { core::mem::transmute(RESISTANCE) };
    [156, 275, 293]
        .into_iter()
        .any(|s| unsafe { native(actor, s) != 0 })
        || unsafe { mhgu_sdk::weapon::style::hunter::has_food_skill(actor, 4) }
}

// skills_resistance saves these registers for 156 and projectile queries. The
// enclosing GU / style routine restores its own caller's callee-saved set.
#[repr(C)]
struct EvadeFrame {
    s16: u32,
    s17: u32,
    r2: u32,
    r4: u32,
    r5: u32,
    r8: u32,
    ip: u32,
    lr: u32,
}

unsafe fn adjust_evade(frame: *mut EvadeFrame, actor: u32, lr: u32, cost: u16) {
    let base = forge::mem::text_addr();
    let saved = unsafe { &mut *frame };
    if saved.r4 != actor {
        return;
    }
    // E184 uses the GU 0.75 branch. E289 uses 0.5. Keep the same
    // effective cost at the SDK preview and at the final debit.
    let amount = f32::from(cost) / if cost == 112 { 0.75 } else { 0.5 };
    if lr == base + 0x2a5ee8 {
        if saved.s16 != (-150f32).to_bits() {
            return;
        }
        // 2A5EBC pushes {r4-r6,lr}, then d8. Guard 2A609C tail-calls
        // the same function with -150, so require an evade call site or
        // the SDK's mhgu_style_stamina (bx r2, preserved by 27BCD0).
        let caller = unsafe { frame.add(1).cast::<u32>().add(5).read() }.wrapping_sub(base);
        if matches!(
            caller,
            0x2cfd94
                | 0x2d1330
                | 0x2d1ea0
                | 0x2dab58
                | 0x2df6c8
                | 0x2df704
                | 0x2e2d28
                | 0x116b790
                | 0x11c1f00
        ) || saved.r2 == base + 0x2a5ebc
        {
            saved.s16 = (-amount).to_bits();
        }
        return;
    }

    // has_evade_stamina is linked into each style. Validate the ARM
    // caller on the same executable page as its BLX. Unknown builds keep
    // their own check. Never write to another module or the hunter.
    if saved.r2 != base + 0x2864c4 || lr & 3 != 0 || !(32..=4084).contains(&(lr & 4095)) {
        return;
    }
    let code = unsafe { core::slice::from_raw_parts((lr - 32) as *const u32, 11) };
    let standard = 150f32.to_bits();
    // mov r5/r8,r1; bl text_addr; ...; blx r2; level = 2; cmp; bne
    if saved.r5 == standard
        && code[0] == 0xe1a05001
        && code[1] >> 24 == 0xeb
        && code[2..]
            == [
                0xe30674c4, 0xe3a0109c, 0xe3407028, 0xe0802007, 0xe1a00004, 0xe12fff32, 0xe3a06002,
                0xe3500000, 0x1a000033,
            ]
    {
        saved.r5 = amount.to_bits();
    } else if saved.r8 == standard
        && code[2] == 0xe1a08001
        && code[3] >> 24 == 0xeb
        && code[4..]
            == [
                0xe0802006, 0xe1a00004, 0xe3a0109c, 0xe12fff32, 0xe3a05002, 0xe3500000, 0x1a000051,
            ]
    {
        saved.r8 = amount.to_bits();
    }
}

// The guard recoil routines call 2A609C, which tail-calls 2A5EBC.
// The saved LR selects guard costs only, even for a 150-unit debit.
unsafe fn adjust_block(frame: *mut EvadeFrame, actor: u32, runner: bool) {
    let caller =
        unsafe { frame.add(1).cast::<u32>().add(5).read() }.wrapping_sub(forge::mem::text_addr());
    if !matches!(caller, 0x2c5360 | 0x2c54d0 | 0x2c58a4) {
        return;
    }
    let saved = unsafe { &mut *frame };
    if saved.r4 != actor {
        return;
    }
    let mut value = -f32::from_bits(saved.s16);
    if unsafe { super::guard::defense(actor, super::Source::Resistance) == 3 } {
        let facing = unsafe { *((actor + 5280) as *const u16) };
        let angle = unsafe { *((actor + 12824) as *const u16) };
        let rear = matches!(
            unsafe { mhgu_sdk::weapon::style::hunter::equipped_weapon(actor) },
            Some(3 | 9)
        ) && (facing.wrapping_sub(angle) as i16).unsigned_abs() > 21845;
        // PC 0x648 +66 / +74. One Frontier unit is two GU units.
        value = match (value as i32, rear) {
            (150, false) => 50.,
            (200, false) => 100.,
            (150, true) => 100.,
            (200, true) => 200.,
            (360, true) => 720.,
            _ => value,
        };
    } else if !runner {
        return;
    }
    // Vita 817453E4 rounds down in groups of four before multiplying by three.
    if runner {
        value = ((value as i32 / 8) * 8) as f32;
    }
    saved.s16 = (-value).to_bits();
}

// The last query is reached only after all stronger skills have failed.
// Frame: s16..19, scratch for s0, return address. Resume at GU's native
// multiply to preserve conversion, rounding and all later action checks.
#[unsafe(no_mangle)]
unsafe extern "C" fn skills_rank_lookup(
    actor: u32,
    skill: u32,
    lr: u32,
    frame: &mut [u32; 6],
) -> u32 {
    let base = forge::mem::text_addr();
    let site = lr.wrapping_sub(base);
    let grant = Protection::default();
    if skill == 317 && site == 0x29de48 {
        let native = unsafe { skills_lookup(actor, skill, lr, core::ptr::null_mut()) };
        if native != 0 {
            return native;
        }
        unsafe {
            emit(Event::RecoveryOne {
                actor,
                skill: 160,
                grant: &grant,
            })
        }
        if grant.granted() {
            frame[0] = (f32::from_bits(frame[2]) * 1.5).to_bits();
            frame[5] = base + 0x29de54;
        }
        return 0;
    }
    if skill == 153 {
        unsafe {
            emit(Event::FocusOne {
                actor,
                grant: &grant,
            })
        }
        if grant.granted() {
            let (target, scale): (u32, f32) = match site {
                0x1168398 => (0x11683b0, 0.90),
                0x1166e14 => (0x1166e2c, 0.90),
                0x2a3240 => (0x2a31a0, 1.10),
                0x11756a8 => (0x1175688, 1. / 0.90),
                0x118d31c => (0x118d260, 1.10),
                0x11b8a38 => (0x11b8980, 1.10),
                0x11c1604 => (0x11c1550, 1.10),
                0x11b7724 => {
                    frame[2] = 0.90f32.to_bits();
                    (0x11b7730, 0.90)
                }
                0x11a7a34 => {
                    frame[0] = (f32::from_bits(frame[0]) * 1.10).to_bits();
                    return 0;
                }
                0x11b3a90 | 0x11b3d58 => return 0,
                _ => return unsafe { skills_lookup(actor, skill, lr, core::ptr::null_mut()) },
            };
            frame[4] = scale.to_bits();
            frame[5] = base + target;
            return 0;
        }
    }
    unsafe { skills_lookup(actor, skill, lr, core::ptr::null_mut()) }
}

// 2864C4 is also used by crafting, menus and other plugins. Only forward
// GU 1.4 calls from known ailment checks. LR is the address after each BL.
#[unsafe(no_mangle)]
unsafe extern "C" fn skills_lookup(actor: u32, skill: u32, lr: u32, frame: *mut EvadeFrame) -> u32 {
    let original: unsafe extern "C" fn(u32, u32) -> u32 =
        unsafe { core::mem::transmute(RESISTANCE) };
    let caller = lr.wrapping_sub(forge::mem::text_addr());
    if matches!((skill, caller),
        (16, 0x2a6bdc) | (17, 0x2a56a8)
        | (178, 0x1947d0 | 0x45fea0 | 0x46034c | 0x460b80 | 0x467d54)
        | (305, 0x45feb4 | 0x460360 | 0x460b94 | 0x467d68)
        | (295, 0x45fec8 | 0x460374 | 0x460ba8 | 0x467d7c)
        | (175, 0x462e8c | 0x466d68 | 0x466ddc | 0x46fefc | 0x476454 | 0x11e0230)
        | (176, 0x46fedc | 0x476434 | 0x11e020c)
        | (287, 0x46ff10 | 0x476468)
        | (63, 0x46ff7c))
    {
        // r4 is a projectile in these callers only. Neither GU's
        // crafting menu nor its phial path receives an object.
        let object = if matches!(caller, 0x45fea0 | 0x46034c | 0x460b80 | 0x467d54 |
            0x46fedc | 0x46fefc | 0x46ff10) {
            unsafe { (*frame).r4 }
        } else { 0 };
        let result = core::cell::Cell::new(None);
        unsafe { emit(Event::HunterRule { actor, skill, caller, object, result: &result }) };
        if let Some(value) = result.get() {
            return value;
        }
    }
    // GU 11B0B04 and both CB reload motions. Imported gunlance code
    // reaches this same service from outside the GU text segment.
    let imported = caller >= 0x13f1dec;
    if (skill == 137 && (imported || matches!(caller,
        0x11b0b44 | 0x11d6e9c | 0x11d7054 | 0x11dcb84 | 0x11dcbb8)))
        || (imported && matches!(skill, 102..=104))
        || matches!((skill, lr.wrapping_sub(forge::mem::text_addr())),
        (7, 0x2f42ec) | (174, 0x2d92ec | 0x11c9ae0 | 0x11ca26c))
    {
        let grant = Protection::default();
        unsafe { emit(Event::HunterSkill { actor, skill, grant: &grant }) };
        if grant.granted() {
            return 1;
        }
    }
    // Combat-only guard skill queries. Keep equipment, crafting, ammo
    // and unrelated compound effects such as native 317 untouched.
    if matches!(skill, 168 | 169 | 171) {
        let rank = unsafe { super::guard::defense(actor, super::Source::Resistance) };
        if (skill == 169 && rank == 1) || (skill != 169 && rank >= 2) {
            return 1;
        }
    }
    // Native dodges and imported styles both use GU's Evade Extender check.
    if skill == 166 {
        let grant = Protection::default();
        unsafe {
            emit(Event::EvadeDistance {
                actor,
                grant: &grant,
            })
        };
        if grant.granted() {
            return 1;
        }
    }
    // 2A69DC is GU's Evasion level query, also used by registered styles.
    if skill == 164 && lr.wrapping_sub(forge::mem::text_addr()) == 0x2a6a54 {
        let grant = Protection::default();
        unsafe {
            emit(Event::EvasionOne {
                actor,
                grant: &grant,
            })
        };
        if grant.granted() {
            return 1;
        }
    }
    if skill == 163 && lr.wrapping_sub(forge::mem::text_addr()) == 0x2a69ec {
        let grant = Protection::default();
        unsafe {
            emit(Event::Evasion {
                actor,
                grant: &grant,
            })
        };
        if grant.granted() {
            return 1;
        }
    }
    if matches!(skill, 81 | 82 | 85 | 87 | 88 | 89) {
        let caller = lr.wrapping_sub(forge::mem::text_addr());
        let grant = Protection::default();
        unsafe {
            emit(Event::BladeSkill {
                actor,
                skill,
                caller,
                grant: &grant,
            })
        };
        if grant.granted() {
            return u32::from(!matches!(skill, 82 | 88));
        }
    }
    // GU Speed Eating +2, only at food/item animation checks (not the status UI).
    if skill == 227
        && matches!(
            lr.wrapping_sub(forge::mem::text_addr()),
            0x2a21fc | 0x2a2270 | 0x2d5e2c
        )
    {
        let fast = Protection::default();
        unsafe { emit(Event::ItemSpeed { actor, fast: &fast }) };
        if fast.granted() {
            return 1;
        }
    }
    // Natural stamina and recoverable HP only. GU multiplies all four HP
    // modifiers independently, so resolve them to a single +2 interval here.
    if matches!(
        (skill, lr.wrapping_sub(forge::mem::text_addr())),
        (160, 0x29de0c) | (214, 0x2a3ac0) | (213, 0x2a3adc) | (215, 0x2a3afc) | (216, 0x2a3b18)
    ) {
        let grant = Protection::default();
        unsafe {
            emit(Event::RecoverySkill {
                actor,
                skill,
                grant: &grant,
            })
        };
        if grant.granted() {
            return u32::from(matches!(skill, 160 | 213));
        }
        unsafe {
            emit(Event::RecoveryOne {
                actor,
                skill,
                grant: &grant,
            })
        }
        if grant.granted() {
            let native = unsafe { original(actor, skill) };
            if skill == 213 {
                return native;
            }
            if skill == 214 {
                return u32::from(unsafe { original(actor, 213) } == 0);
            }
            if skill == 160 {
                return native;
            }
            return 0;
        }
    }
    // Runner is queried by both drain paths. Constitution +2 is also queried
    // directly by style NROs before an evade, outside GU's 2A5EBC.
    if matches!(skill, 156 | 157)
        || (skill == 154
            && matches!(
                lr.wrapping_sub(forge::mem::text_addr()),
                0x2a5db8 | 0x2a614c
            ))
    {
        let grant = Protection::default();
        let evade_cost = core::cell::Cell::new(None);
        unsafe {
            emit(Event::StaminaSkill {
                actor,
                skill,
                evade_cost: &evade_cost,
                grant: &grant,
            })
        };
        if skill == 156 {
            let cost = evade_cost.get();
            let stronger = cost == Some(112) && unsafe { runner_at_cap(actor) };
            if let Some(amount) = cost.filter(|_| !stronger) {
                unsafe { adjust_evade(frame, actor, lr, amount) };
            }
            // Q020 also applies when a different composite grants only
            // E040/E041, without either of the stamina skills.
            if lr.wrapping_sub(forge::mem::text_addr()) == 0x2a5ee8 {
                unsafe { adjust_block(frame, actor, cost == Some(112) && !stronger) };
            }
        }
        if grant.granted() {
            return 1;
        }
    }
    // Stock Focus and its negative counterpart. Style NROs also call
    // 2864C4 directly, so filter by live quest actor in the subscriber.
    if matches!(skill, 152 | 153) {
        let focus = Protection::default();
        unsafe {
            emit(Event::ChargeSkill {
                actor,
                focus: &focus,
            })
        };
        // Bow only. GU has already applied its equipment group and is about
        // to check its Focus group. Let both vanilla branches run as usual.
        if skill == 152 && matches!(caller, 0x11b8938 | 0x11b76d0) && !frame.is_null() {
            let shorten = Protection::default();
            unsafe { emit(Event::BowChargeTime { actor, shorten: &shorten }) };
            if shorten.granted() {
                let native = if focus.granted() { 1 } else { unsafe { original(actor, 152) } };
                let has_focus = native != 0 || [266, 284, 293].into_iter()
                    .any(|id| unsafe { original(actor, id) != 0 });
                let both = has_focus && unsafe {
                    let vt = *(actor as *const u32);
                    let addr = *((vt + 440) as *const u32);
                    let flag: unsafe extern "C" fn(u32, u32, u32, u32) -> u32 =
                        core::mem::transmute(addr);
                    flag(actor, addr, 0x4000, 0) == 1
                };
                if !both {
                    let saved = unsafe { &mut *frame };
                    if caller == 0x11b8938 {
                        saved.r5 += saved.r5 / 4;
                    } else {
                        let ticks = f32::from_bits(saved.s16) as u32;
                        saved.s16 = ((ticks * 4).div_ceil(5) as f32).to_bits();
                    }
                }
                return native;
            }
        }
        if focus.granted() {
            return u32::from(skill == 152);
        }
    }
    if matches!(skill, 1 | 3 | 5 | 15 | 23 | 26) {
        let caller = lr.wrapping_sub(forge::mem::text_addr());
        use super::Ailment;
        let ailment = match (skill, caller) {
            (1, 0x2a58cc | 0x2f44a4) => Ailment::Poison,
            (3, 0x2f4040 | 0x2fc918) => Ailment::Paralysis,
            (5, 0x2f3ee0) => Ailment::Sleep,
            (
                15,
                0x2a4c98 | 0x2eebcc | 0x2eed48 | 0x2eedd0 | 0x2eee60 | 0x2ef710 | 0x2f20a4
                | 0x2f2160 | 0x2f3e38 | 0x2f47f0,
            ) => Ailment::Snow,
            (23, 0x2f2fc4 | 0x2f3108) => Ailment::DefenseDown,
            // 26 covers two distinct GU writes. Stench -> +10460, blast -> +10464.
            (26, 0x2f3208 | 0x2fc83c) => Ailment::Stench,
            (26, 0x2f3a64) => Ailment::Blast,
            _ => return unsafe { original(actor, skill) },
        };
        let protection = Protection::default();
        unsafe {
            emit(Event::Resistance {
                actor,
                ailment,
                protection: &protection,
            })
        };
        if protection.granted() {
            return 1;
        }
    }
    unsafe { original(actor, skill) }
}

pub(super) static mut HEALTH: *const c_void = core::ptr::null();

// 2F0C9C receives the final signed HP change after mitigation. Preserve the
// original ownership, immunity, reaction and faint paths, including its return.
core::arch::global_asm!(
    r#"
    .syntax unified
    .arm
    .text
    .align 2
    .global skills_health
    .hidden skills_health
    .hidden skills_hp_route
skills_health:
    push {ip,lr}
    str lr,[sp]
    bl skills_hp_route
    pop {ip,pc}
"#,
    options(raw)
);

#[unsafe(no_mangle)]
unsafe extern "C" fn skills_hp_route(
    actor: u32,
    mut delta: i32,
    out: *mut u32,
    route: u32,
    lr: u32,
) -> u32 {
    // GU +1424 dispatches medium and heavy chip via distinct call sites.
    // Only the accepted guard path can receive the Vita 817457C8 cap.
    let cap = match lr.wrapping_sub(forge::mem::text_addr()) {
        0x2f4bec => 13,
        0x2f4d4c => 25,
        _ => 0,
    };
    if cap != 0
        && delta < -cap
        && unsafe { super::guard::defense(actor, super::Source::Health) == 3 }
    {
        delta = -cap;
    }
    unsafe {
        let original: unsafe extern "C" fn(u32, i32, *mut u32, u32) -> u32 =
            core::mem::transmute(HEALTH);
        let life = (actor + 5078) as *const i16;
        let hp = i32::from(life.read());
        if hp > 0 && delta < 0 {
            let cancel = Protection::default();
            if cap != 0 {
                emit(Event::GuardChip { actor, cancel: &cancel });
                if cancel.granted() {
                    return original(actor, 0, out, route);
                }
            }
            emit(Event::HealthLoss {
                actor,
                route,
                cancel: &cancel,
            });
            if cancel.granted() {
                return original(actor, 0, out, route);
            }
        }
        let survive = Protection::default();
        let disable_guts = Protection::default();
        if hp > 1 && delta <= -hp {
            emit(Event::Lethal {
                actor,
                hp,
                route,
                survive: &survive,
                disable_guts: &disable_guts,
            });
        }
        // 2F0D18 checks the two one-use flags after the real HP debit.
        // Suppress both native sources and E232 for this call only. Let GU
        // run the original mitigation, reaction, faint and return paths.
        let settle = |result| {
            if cap != 0 && delta < 0 && i32::from(life.read()) < hp {
                emit(Event::ChipLost { actor });
            }
            result
        };
        if disable_guts.granted() {
            let used = (actor + 10356) as *mut [u32; 2];
            let saved = used.read();
            used.write([1, 1]);
            let result = original(actor, delta, out, route);
            used.write(saved);
            return settle(result);
        }
        if !survive.granted() {
            return settle(original(actor, delta, out, route));
        }
        let result = original(actor, 1 - hp, out, route);
        if result == 0 && life.read() == 1 {
            // GU 2F0F04 uses the out parameter when calculating recoverable HP.
            // Keep both native single-use flags untouched.
            out.write(1);
            ((actor + 5082) as *mut i16).write(1);
        }
        settle(result)
    }
}

pub(super) static mut ROAR: *const c_void = core::ptr::null();

// 2F1918 also serves the mounting gauge and HUD. Check before GU can
// consume a disposable earplug. Forward all four arguments on a miss.
pub(super) unsafe extern "C" fn roar(actor: u32, kind: u32, mode: u32, consume: u32) -> u32 {
    unsafe {
        let protection = Protection::default();
        emit(Event::Roar {
            actor,
            kind,
            protection: &protection,
        });
        if protection.granted() {
            return 1;
        }
        let original: unsafe extern "C" fn(u32, u32, u32, u32) -> u32 = core::mem::transmute(ROAR);
        original(actor, kind, mode, consume)
    }
}

// 16AB18 brackets each pass with 17260C (inside 16B15C) and 17C11C.
// Keep identities, not borrowed contacts. Reacquire live records on exit
// even if the skill or the current character changed in the meantime.
#[derive(PartialEq)]
struct Suspended {
    depth: usize,
    manager: u32,
    hit: u32,
    owner: u32,
    serial: u16,
}

static SUSPENDED: mhgu_sdk::sync::Shared<(usize, alloc::vec::Vec<Suspended>)> =
    mhgu_sdk::sync::Shared::new((0, alloc::vec::Vec::new()));

unsafe fn identity(depth: usize, manager: u32, hit: u32) -> Suspended {
    unsafe {
        Suspended {
            depth,
            manager,
            hit,
            owner: *((hit + 12) as *const u32),
            serial: *((hit + 52) as *const u16),
        }
    }
}

pub(in crate::skills) unsafe fn bypass_deflection(manager: u32, hit: u32) {
    SUSPENDED.with(|(depth, pending)| unsafe {
        let flags = (hit + 48) as *mut u8;
        if *depth != 0 && flags.read() & 4 != 0 {
            pending.push(identity(*depth, manager, hit));
            flags.write(flags.read() & !4);
        }
    });
}

unsafe fn restore_deflection(manager: u32) {
    SUSPENDED.with(|(depth, pending)| unsafe {
        let start = pending.partition_point(|p| p.depth < *depth);
        if start < pending.len() && manager != 0 {
            let mut hit = *((manager + 8224) as *const u32);
            while hit != 0 {
                if pending[start..].contains(&identity(*depth, manager, hit)) {
                    let flags = (hit + 48) as *mut u8;
                    flags.write(flags.read() | 4);
                }
                hit = *((hit + 44) as *const u32);
            }
        }
        pending.truncate(start);
        *depth = depth.saturating_sub(1);
    });
}

// 16B15C calls 17260C with the expanded manager in r0 and then starts
// testing contacts. Observe here without displacing the SDK's 16B15C hook.
pub(super) unsafe extern "C" fn collision(manager: u32) -> u32 {
    unsafe {
        let original: unsafe extern "C" fn(u32) -> u32 = core::mem::transmute(PASS);
        let result = original(manager);
        if Source::CollisionEnd.ready() {
            SUSPENDED.with(|(depth, _)| *depth += 1);
        }
        emit(Event::CollisionStart { manager });
        result
    }
}

pub(super) static mut END: *const c_void = core::ptr::null();

// 16AB18 tail-calls 17C11C after all native contacts and before monster AI.
pub(super) unsafe extern "C" fn collision_end(manager: u32) -> u32 {
    unsafe {
        let original: unsafe extern "C" fn(u32) -> u32 = core::mem::transmute(END);
        restore_deflection(manager);
        emit(Event::CollisionEnd { manager });
        original(manager)
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn skills_dodged(actor: u32) {
    unsafe { emit(Event::Adept { actor }) };
}

unsafe extern "C" {
    pub(super) fn skills_stun();
    pub(super) static mut skills_stun_resume: *const c_void;
}

#[unsafe(no_mangle)]
unsafe extern "C" fn skills_stun_amount(actor: u32, dose: i32) -> i32 {
    let halve = Protection::default();
    if dose > 0 {
        unsafe { emit(Event::Stun { actor, halve: &halve }) };
    }
    if halve.granted() { dose / 2 } else { dose }
}

// 2EECC4 follows a successful command 71 on the Adept branch, separate
// from the Valor path. r9 is the actor, sp is aligned, flags and caller VFP
// registers are dead across 2EDD2C. Replay both original loads at the old sp.
core::arch::global_asm!(
    r#"
    .syntax unified
    .arm
    .text
    .align 2
    .global skills_threshold
    .hidden skills_threshold
    .hidden skills_check_threshold
skills_threshold:
    mov r2,lr
    mov r3,sp
    b skills_check_threshold
    .global skills_resistance
    .hidden skills_resistance
    .hidden skills_lookup
    .fpu vfpv3
    // 2F42D0 consumes signed r1 and the original s0 decay parameter.
    // Tail-call the trampoline with the original stack and LR.
    .global skills_stun
    .hidden skills_stun
    .hidden skills_stun_amount
skills_stun:
    push {r0,r2,r3,lr}
    vpush {d0-d7}
    sxth r1,r1
    bl skills_stun_amount
    mov r1,r0
    vpop {d0-d7}
    pop {r0,r2,r3,lr}
    ldr ip,2f
1:  ldr pc,[pc,ip]
2:  .word skills_stun_resume - (1b + 8)
    .pushsection .data
    .align 2
    .global skills_stun_resume
    .hidden skills_stun_resume
skills_stun_resume: .word 0
    .popsection
    .hidden skills_ammo_139
skills_resistance:
    cmp r1,#139
    bne 5f
    push {r2,r4,r5,r6,r7,lr}
    mov r1,sp
    bl skills_ammo_139
    pop {r2,r4,r5,r6,r7,pc}
5:  cmp r1,#152
    beq 4f
    cmp r1,#153
    beq 3f
    movw ip,#317
    cmp r1,ip
    beq 3f
    movw ip,#287
    cmp r1,ip
    beq 4f
    cmp r1,#175
    beq 4f
    cmp r1,#176
    beq 4f
    cmp r1,#178
    beq 4f
    cmp r1,#156
    movne r2,lr
    bne skills_lookup
4:  push {r2,r4,r5,r8,ip,lr}
    vpush {d8}
    mov r2,lr
    mov r3,sp
    bl skills_lookup
    vpop {d8}
    pop {r2,r4,r5,r8,ip,pc}
3:
    push {ip,lr}
    vpush {d8,d9}
    mov r2,lr
    mov r3,sp
    bl skills_rank_lookup
    vpop {d8,d9}
    pop {ip,lr}
    vmov s0,ip
    bx lr
    .hidden skills_rank_lookup
    .global skills_body
    .hidden skills_body
    .hidden skills_incoming
skills_body:
    push {r0-r3,ip,lr}
    mov r0,r4
    mov r1,r5
    bl skills_incoming
    pop {r0-r3,ip,lr}
    ldr ip,2f
1:  ldr pc,[pc,ip]
2:  .word skills_body_resume - (1b + 8)
    .pushsection .data
    .align 2
    .global skills_body_resume
    .hidden skills_body_resume
skills_body_resume: .word 0
    .popsection
    .global skills_adept
    .hidden skills_adept
    .hidden skills_dodged
skills_adept:
    push {r0-r3,ip,lr}
    mov r0,r9
    bl skills_dodged
    pop {r0-r3,ip,lr}
    ldr ip,2f
1:  ldr pc,[pc,ip]
2:  .word skills_adept_resume - (1b + 8)
    .pushsection .data
    .align 2
    .global skills_adept_resume
    .hidden skills_adept_resume
skills_adept_resume: .word 0
    .popsection
"#,
    options(raw)
);
