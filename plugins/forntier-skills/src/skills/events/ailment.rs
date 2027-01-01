//! GU 1.4. Scope the requests to exactly one native contact, including re-entry.
use super::super::adapt::{Conversion, Rule};
use super::{Event, Protection, Source, emit};
use core::{cell::Cell, ffi::c_void};
use mhgu_sdk::combat::hit::extensions::{PhysicalInput, Resolution};
use mhgu_sdk::sync::Shared;

pub(super) static mut ROLL: *const c_void = core::ptr::null();

pub(super) unsafe extern "C" fn roll(
    actor: u32,
    bits: u32,
    amount: u32,
    slot: u32,
    explicit: u32,
    row: u32,
    col: u32,
) -> u64 {
    unsafe {
        let original: unsafe extern "C" fn(u32, u32, u32, u32, u32, u32, u32) -> u64 =
            core::mem::transmute(ROLL);
        let grant = Protection::default();
        emit(Event::AttributeRoll {
            actor,
            grant: &grant,
        });
        if grant.granted() && slot <= 1 {
            // 302208 checks this 3x10 table only for status. Never patch the global
            // table, consume an extra random number or fabricate a missing attribute.
            let table = (forge::mem::text_addr() + 0x1629cd0) as *const u8;
            if let Some(i) = (0..30u32).find(|i| table.add(*i as usize).read() != 0) {
                return original(actor, bits, amount, slot, 1, i / 10, i % 10);
            }
        }
        original(actor, bits, amount, slot, explicit, row, col)
    }
}

#[derive(Clone, Copy)]
pub(in crate::skills) struct Hit {
    pub contact: u32,
    pub target: u32,
    pub percent: u16,
}

#[derive(Clone, Copy)]
struct Request {
    hit: Hit,
    body: u32,
    adapt: Option<Rule>,
    converted: Option<Conversion>,
    added: u32,
    row: u8,
    element: u8,
    arrow: [u8; 3],
    precise: bool,
    shot_attack: i32,
    damage: u16,
    observed: Option<u16>,
    body_copy: u32,
    view: Option<View>,
}

#[derive(Clone, Copy)]
struct View {
    event: super::utilities::Damage,
    element: f32,
    status: u32,
    base: u32,
    total: u32,
    extra: u32,
}
static CURRENT: Shared<Option<Request>> = Shared::new(None);

#[repr(C)]
struct TrioArrowV1 {
    rates: unsafe extern "C" fn(contact: u32) -> u32,
}

// HXR1 also owns projectiles that bypass the SDK's per-weapon HEL1 session.
// The provider alone verifies the equipment, arrow and supported bridge build.
unsafe fn arrow_rates(contact: u32) -> [u8; 3] {
    if !Source::ElementRow.ready()
        || unsafe { *((contact + 16) as *const u8) } != 2
        || unsafe { *((contact + 72) as *const u32) } & 0x202f7 != 0x10
        || !mhgu_sdk::combat::hit::extensions::resolver_available()
    {
        return [0; 3];
    }
    let Some(api) = (unsafe {
        mhgu_sdk::service::find_on_game_thread::<TrioArrowV1>(
            c"adam::TrioArrowV1", u32::from_le_bytes(*b"TAR1"),
        )
    }) else {
        return [0; 3];
    };
    match unsafe { (api.rates)(contact) }.to_le_bytes() {
        [70, 0, 70, 0] => [70, 0, 70],
        [80, 80, 40, 0] => [80, 80, 40],
        _ => [0; 3],
    }
}

// 176AD0 -> vtable +1036, channel 15 (9D8B4). Read the actual addition
// to this monster's queue, including GU's rounding. Each dispatch has its
// own before value, including a second sword hit and a second target.
unsafe fn track_blast(contact: u32, target: u32, dispatch: impl FnOnce() -> u32) -> u32 {
    unsafe {
        if target == 0 || *((contact + 72) as *const u32) & 0x2002_0000 != 0x20000 {
            return dispatch();
        }
        let state = *((target + 5160) as *const u32);
        if state == 0 { return dispatch(); }
        let queued = (state + 1232) as *const i16;
        let prior = queued.read();
        let result = dispatch();
        if *((target + 5160) as *const u32) == state && queued.read() > prior
            && *((contact + 176) as *const u32) == target
        {
            emit(Event::BlastHit { contact, target, prior });
        }
        result
    }
}

pub(super) unsafe fn during(
    contact: u32,
    target: u32,
    body: u32,
    percent: u16,
    numbers: &mut super::utilities::ContactNumbers,
    dispatch: impl FnOnce() -> u32,
) -> u32 {
    let dispatch = || unsafe { track_blast(contact, target, dispatch) };
    let arrow = unsafe { arrow_rates(contact) };
    if arrow[0] == 0 && !Source::PhysicalRow.ready() && !Source::DamageTotal.ready() && !Source::ShotRow.ready() {
        return dispatch();
    }
    // Sample the monster before GU queues this attack's buildup or wakes it.
    let hit = Hit {
        contact,
        target,
        percent,
    };
    let adapt = Cell::new(None);
    let row = Cell::new(0);
    let element = Cell::new(0);
    let precise = Protection::default();
    let damage = Cell::new(0);
    let observe = Protection::default();
    // E071 and E529 have already applied their joint multiplier. Expose the
    // converted buildup to both pursuit and GU, only for this contact.
    let amount = (contact + 80) as *mut u16;
    let saved = unsafe { amount.read() };
    let attack = Cell::new(0);
    let value = Cell::new(saved as i16);
    unsafe {
        if saved != 0 && saved <= 400 && *((contact + 16) as *const u8) == 2 {
            emit(Event::ShotValue {
                hit,
                value: &value,
                attack: &attack,
            });
            if value.get() as u16 != saved {
                amount.write(value.get() as u16);
            }
        }
        emit(Event::PhysicalRow {
            adapt: &adapt,
            hit,
            bonus: &row,
            precise: &precise,
        });
        emit(Event::ElementRow {
            hit,
            bonus: &element,
        });
        emit(Event::DamageTotal {
            observe: &observe,
            hit,
            bonus: &damage,
        });
    }
    let mut scratch = core::mem::MaybeUninit::<[u32; 11]>::uninit();
    // A merged follow-up needs the first amount even without a pursuit.
    // Capture it explicitly so HDM2 won't also emit an automatic first hit.
    let custom = percent != 100
        || row.get() != 0
        || adapt.get().is_some()
        || damage.get() != 0
        || numbers.merge;
    let explicit = custom
        && Source::DamageTotal.ready()
        && Source::PartReport.ready()
        && Source::DamageRoll.ready();
    let request = (observe.granted() || custom || element.get() != 0 || attack.get() != 0 || arrow[0] != 0)
        .then_some(Request {
            hit,
            body,
            adapt: adapt.get(),
            converted: None,
            added: 0,
            row: row.get(),
            element: element.get(),
            arrow,
            precise: precise.granted(),
            shot_attack: attack.get(),
            damage: damage.get(),
            observed: observe.granted().then_some(0),
            body_copy: if explicit {
                scratch.as_mut_ptr() as u32
            } else {
                0
            },
            view: None,
        });
    let previous = CURRENT.with(|v| core::mem::replace(v, request));
    let flags = (contact + 72) as *mut u32;
    let extra = match arrow {
        [70, 0, 70] => 0x80,
        [80, 80, 40] => 0x280,
        _ => 0,
    };
    if extra != 0 {
        unsafe { flags.write(flags.read() | extra) };
    }
    let result = dispatch();
    if extra != 0 {
        unsafe { flags.write(flags.read() & !extra) };
    }
    if value.get() as u16 != saved {
        unsafe { amount.write(saved) };
    }
    core::hint::black_box(&scratch);
    let finished = CURRENT.with(|v| core::mem::replace(v, previous));
    if let Some(r) = finished {
        unsafe {
            if r.added != 0 {
                let flags = (contact + 64) as *mut u32;
                flags.write(flags.read() & !r.added);
            }
            // Read 177554 only after GU has accepted this target. This does
            // not enable custom damage numbers or alter a native hit.
            if let Some(amount @ 1..) = r.observed
                && mhgu_sdk::combat::collision::Contact::from_raw(contact)
                    .is_some_and(|c| c.struck_monster())
                && *((contact + 176) as *const u32) == target
            {
                emit(Event::Dealt { hit: r.hit, amount });
            }
            #[cfg(skill_fx)]
            if let Some(rule) = r.adapt
                && r.converted.is_some()
                && mhgu_sdk::combat::collision::Contact::from_raw(contact)
                    .is_some_and(|c| c.struck_monster())
                && *((contact + 176) as *const u32) == target
            {
                rule.flash(contact);
            }
        }
    }
    if let Some(view) = finished.and_then(|r| r.view) {
        numbers.record(view.event, view.extra);
    }
    result
}

pub(super) static mut ELEMENT: *const c_void = core::ptr::null();

unsafe extern "C" {
    pub(super) fn skills_element();
}

// Unlike a regular C call, the original identity accessor preserves all
// floating point registers and r1-r3. GU keeps live intermediates in them.
core::arch::global_asm!(
    r#"
    .syntax unified
    .arm
    .text
    .align 2
    .global skills_element
    .hidden skills_element
    .hidden skills_adjust_element
skills_element:
    push {r1-r3,ip,lr}
    sub sp,sp,#4
    vpush {d0-d7}
    mov r3,lr
    bl skills_adjust_element
    vpop {d0-d7}
    add sp,sp,#4
    pop {r1-r3,ip,pc}
"#,
    options(raw)
);

#[unsafe(no_mangle)]
extern "C" fn skills_adjust_element(actor: u32, target: u32, value: u32, lr: u32) -> u32 {
    let caller = lr.wrapping_sub(forge::mem::text_addr());
    let adjusted = if matches!(
        caller,
        0x176f50 | 0x176f98 | 0x176fe0 | 0x177028 | 0x17706c
    ) && let Some(r) = CURRENT.with(|v| *v)
        && r.hit.target == target
    {
        let zone = value + u32::from(r.element);
        let rate = match caller {
            0x176f50 => r.arrow[0],
            0x176fe0 => r.arrow[1],
            0x17706c => r.arrow[2],
            _ => 0,
        };
        if rate != 0 {
            (zone * u32::from(rate) + 50) / 100
        } else {
            zone
        }
    } else {
        value
    };
    // GU returns r2 unchanged. Both supported gear handlers consume the
    // incoming hitzone before applying their own per-element weights.
    let original: unsafe extern "C" fn(u32, u32, u32) -> u32 =
        unsafe { core::mem::transmute(ELEMENT) };
    unsafe { original(actor, target, adjusted) }
}

// 176E10 saves the attack multiplier in s16. 178664 stacks d8 before
// using s16 for shot hitzones, then restores it before 177424. Adjust
// only the saved multiplier for this projectile. No live cEquip writes.
#[unsafe(no_mangle)]
unsafe extern "C" fn skills_adjust_shot(
    zone: u32,
    contact: u32,
    target: u32,
    saved: *mut f32,
) -> u32 {
    if let Some(r) = CURRENT.with(|v| *v)
        && r.hit.contact == contact
        && r.hit.target == target
    {
        if r.shot_attack > 0 {
            let scale = unsafe { saved.read() };
            if scale > 0. && scale < 16. {
                let raw = (scale * 100. + 0.5) as i32;
                unsafe { saved.write((raw + r.shot_attack).min(1600) as f32 / 100.) };
            }
        }
        // Vita 816FDA94: an input of 29..34 gains another five when
        // both softening and a qualifying distance band are present.
        let mut before = zone + u32::from(r.row);
        if let Some(rule) = r.adapt.filter(|a| a.is_shot)
            && let Some([cut, blunt, _]) = unsafe { r.zones() }
            && let Some(converted) = rule.shot([cut, blunt, before])
        {
            before = u32::from(converted.zone);
            record(converted);
        }
        let extra = if !r.precise {
            0
        } else if (29..=34).contains(&before) {
            10
        } else {
            5
        };
        if extra != 0 {
            CURRENT.with(|slot| {
                if let Some(req) = slot {
                    req.row += extra;
                    if let Some(c) = &mut req.converted {
                        c.zone = c.zone.saturating_add(extra);
                    }
                }
            });
        }
        return before + u32::from(extra);
    }
    zone
}

impl Request {
    // A short-tonfa projection need only contain two bytes. Get the third
    // from the original BDD, never from beyond a temporary pair.
    unsafe fn zones(self) -> Option<[u32; 3]> {
        if self.body == 0 {
            return None;
        }
        let index = unsafe { *((self.body + 6) as *const u8) };
        unsafe { super::utilities::zones(self.hit.target, index) }
            .map(|row| row.map(|v| u32::from(v) + u32::from(self.row)))
    }
}

fn record(result: Conversion) {
    CURRENT.with(|slot| {
        if let Some(r) = slot {
            r.converted = Some(result);
        }
    });
}

// Both transports consume the same scoped request. An unrelated physical
// query (including a private counter's zone lookup) has no matching request.
pub(super) unsafe extern "C" fn physical(resolution: &Resolution, input: &mut PhysicalInput) {
    let ctx = resolution.context;
    unsafe { adjust_row(Some(ctx.hit), ctx.actor, ctx.target, input) };
}

unsafe fn adjust_row(contact: Option<u32>, actor: u32, target: u32, input: &mut PhysicalInput) {
    if let Some(r) = CURRENT.with(|v| *v)
        && (r.row != 0 || r.adapt.is_some())
        && contact.is_none_or(|hit| hit == r.hit.contact)
        && target == r.hit.target
        && actor != 0
        && unsafe { ((r.hit.contact + 12) as *const u32).read() } == actor
    {
        let bonus = u32::from(r.row);
        input.cut = input.cut.saturating_add(bonus);
        input.blunt = input.blunt.saturating_add(bonus);
        if let Some(rule) = r.adapt.filter(|a| !a.is_shot)
            && let Some([_, _, shot]) = unsafe { r.zones() }
        {
            let flags = unsafe { *((r.hit.contact + 64) as *const u32) };
            let mut weights = [input.cut_weight, input.blunt_weight];
            if let Some(([a, b], result)) =
                rule.melee([input.cut, input.blunt, shot], &mut weights, flags)
            {
                record(result);
                input.cut = a;
                input.blunt = b;
                [input.cut_weight, input.blunt_weight] = weights;
            }
        }
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn skills_adjust_row(cut: u32, impact: u32, target: u32, frame: *mut u32) -> u64 {
    let actor = unsafe { frame.add(22).read() };
    let weights = unsafe { &mut *frame.cast::<[f32; 2]>() };
    let mut input = PhysicalInput {
        cut,
        blunt: impact,
        cut_weight: weights[0],
        blunt_weight: weights[1],
    };
    unsafe { adjust_row(None, actor, target, &mut input) };
    *weights = [input.cut_weight, input.blunt_weight];
    u64::from(input.cut) | (u64::from(input.blunt) << 32)
}

// 1770AC, just before GU calls 17885C. An explicit report replaces only
// the automatic HDM2 notification. Preserve the real BDD for HXR1 so that
// accepted hits still reach HIT1 and HXE1. Only the legacy path substitutes
// a scoped copy for the read-only affinity query.
// Saved d8..d15, d0..d7, r0..r3, ip, lr precede the native stack.
#[unsafe(no_mangle)]
unsafe extern "C" fn skills_capture_roll(
    actor: u32,
    contact: u32,
    target: u32,
    frame: *const u32,
) -> u32 {
    unsafe {
        let body = frame.add(35).read();
        let Some(r) = CURRENT.with(|v| *v) else {
            return body;
        };
        if r.body_copy == 0
            || r.hit.contact != contact
            || r.hit.target != target
            || body == 0
            || *((contact + 172) as *const u32) != body
        {
            return body;
        }
        let Some(mut event) = super::utilities::Damage::capture(
            actor,
            contact,
            target,
            body,
            r.row,
            r.hit.percent != 100,
        ) else {
            return body;
        };
        if let Some(c) = r.converted {
            event.hitzone = c.zone;
        }
        let s = |i: usize| f32::from_bits(frame.add(i - 16).read());
        let element = s(30) * (s(18) + (s(28) + (s(26) + (s(24) + s(20)))));
        let status = frame.add(38 + 0x34 / 4).read();
        CURRENT.with(|v| {
            if let Some(req) = v {
                req.view = Some(View {
                    event,
                    element,
                    status,
                    base: 0,
                    total: 0,
                    extra: 0,
                });
            }
        });
        if mhgu_sdk::combat::hit::extensions::replace_display(
            super::contact::hunter_hit, contact, target, body,
        ) {
            body
        } else {
            core::ptr::copy_nonoverlapping(body as *const u8, r.body_copy as *mut u8, 44);
            r.body_copy
        }
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn skills_adjust_damage(
    raw: u32,
    contact: u32,
    target: u32,
    frame: *const u32,
) -> u32 {
    CURRENT.with(|v| {
        let Some(r) = v else { return raw };
        if contact != r.hit.contact || target != r.hit.target || raw > i16::MAX as u32 {
            return raw;
        }
        // 177780..17785C consumes these bits once per part through vtable
        // +1036. Keep GU's single HP/stagger debit and all native flags.
        if let Some(c) = r.converted
            && raw != 0
            && r.added == 0
        {
            unsafe {
                let flags = (contact + 64) as *mut u32;
                r.added = c.flags & !flags.read();
                flags.write(flags.read() | r.added);
            }
        }
        let total = (raw + u32::from(r.damage)).min(i16::MAX as u32);
        if let Some(value) = &mut r.observed {
            *value = total as u16;
        }
        if let Some(view) = &mut r.view {
            view.base = raw;
            view.total = total;
            unsafe {
                // d10, d0..d7 and four words precede GU's native slots.
                let stack = frame.add(22);
                let affinity = f32::from_bits(stack.add(0x4c / 4).read());
                if affinity.is_finite() && affinity > 0. {
                    view.event.affinity = affinity;
                }
                view.event.elemental_crit = affinity > 1.
                    && view.element > 0.
                    && f32::from_bits(frame.read()) > view.element;
                view.event.status_crit = affinity > 1.
                    && view.status > 0
                    && stack.add(0x34 / 4).read() > view.status
                    && *((contact + 72) as *const u32) & 0x2000_0000 == 0;
            }
        }
        total
    })
}

// 9D89C, after all part deltas. Never change the value seen by GU or DPS.
#[unsafe(no_mangle)]
extern "C" fn skills_part_result(
    amount: u32,
    part: u32,
    target: u32,
    scale: u32,
    mode: u32,
) -> u32 {
    CURRENT.with(|slot| {
        let Some(r) = slot else { return };
        let Some(view) = &mut r.view else { return };
        if target != r.hit.target
            || part != u32::from(view.event.part)
            || part >= 8
            || mode == 2
            || !(1..=32767).contains(&amount)
            || view.event.amount != 0
            || view.total == 0
        {
            return;
        }
        view.event.amount = amount;
        let factor = f32::from_bits(scale);
        if view.base > 0 && view.total > view.base && (view.total as f32 * factor) as u32 == amount
        {
            let main = ((view.base as f32 * factor) as u32).max(1);
            view.extra = amount.saturating_sub(main);
        }
    });
    amount
}

unsafe extern "C" {
    pub(super) fn skills_damage_roll();
    pub(super) static mut skills_damage_roll_resume: *const c_void;
    pub(super) fn skills_shot();
    pub(super) static mut skills_shot_resume: *const c_void;
    pub(super) fn skills_report();
    pub(super) static mut skills_report_resume: *const c_void;
    pub(super) fn skills_row();
    pub(super) fn skills_damage();
    pub(super) static mut skills_row_resume: *const c_void;
    pub(super) static mut skills_damage_resume: *const c_void;
}

// 16DC80: GU has loaded the two bytes into r0/r1. Keep the input row
// unchanged, including a projected short tonfa row. The 56-byte GU frame
// plus our 32 bytes put the actor at sp+88. Expose saved s0/s1 to the
// callback. The trampoline copies them to s16/s18.
// 177554 consumes r0 via sxth fp,r0 before both 9DD40 and 9D6F8.
core::arch::global_asm!(
    r#"
    .syntax unified
    .arm
    .text
    .align 2
    .global skills_shot
    .hidden skills_shot
    .hidden skills_adjust_shot
skills_shot:
    mov r1,r4
    mov r2,r6
    mov r3,sp
    push {ip,lr}
    bl skills_adjust_shot
    pop {ip,lr}
    ldr ip,8f
7:  ldr pc,[pc,ip]
8:  .word skills_shot_resume - (7b + 8)

    .global skills_row
    .hidden skills_row
    .hidden skills_adjust_row
skills_row:
    push {r2,r3,ip,lr}
    vpush {d0,d1}
    mov r2,r5
    mov r3,sp
    bl skills_adjust_row
    vpop {d0,d1}
    pop {r2,r3,ip,lr}
    ldr ip,2f
1:  ldr pc,[pc,ip]
2:  .word skills_row_resume - (1b + 8)

    .global skills_damage_roll
    .hidden skills_damage_roll
    .hidden skills_capture_roll
skills_damage_roll:
    push {r0-r3,ip,lr}
    vpush {d0-d7}
    vpush {d8-d15}
    mov r0,r5
    mov r3,sp
    bl skills_capture_roll
    str r0,[sp,#140]
    vpop {d8-d15}
    vpop {d0-d7}
    pop {r0-r3,ip,lr}
    ldr ip,10f
9:  ldr pc,[pc,ip]
10: .word skills_damage_roll_resume - (9b + 8)

    .global skills_damage
    .hidden skills_damage
    .hidden skills_adjust_damage
skills_damage:
    push {r1-r3,lr}
    vpush {d0-d7}
    mov r1,r6
    mov r2,r9
    vpush {d10}
    mov r3,sp
    bl skills_adjust_damage
    vpop {d10}
    vpop {d0-d7}
    pop {r1-r3,lr}
    ldr ip,4f
3:  ldr pc,[pc,ip]
4:  .word skills_damage_resume - (3b + 8)

    .global skills_report
    .hidden skills_report
    .hidden skills_part_result
skills_report:
    mov r0,r6
    mov r1,r4
    mov r2,r5
    vmov r3,s16
    push {r8,ip}
    bl skills_part_result
    add sp,sp,#8
    mov r6,r0
    ldr ip,6f
5:  ldr pc,[pc,ip]
6:  .word skills_report_resume - (5b + 8)

    .pushsection .data
    .align 2
    .global skills_shot_resume
    .hidden skills_shot_resume
skills_shot_resume: .word 0
    .global skills_report_resume
    .hidden skills_report_resume
skills_report_resume: .word 0
    .global skills_row_resume
    .hidden skills_row_resume
skills_row_resume: .word 0
    .global skills_damage_roll_resume
    .hidden skills_damage_roll_resume
skills_damage_roll_resume: .word 0
    .global skills_damage_resume
    .hidden skills_damage_resume
skills_damage_resume: .word 0
    .popsection
"#,
    options(raw)
);
