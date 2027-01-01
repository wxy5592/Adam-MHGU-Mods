//! One immutable subscriber snapshot per normal hunter resolution. HDM2
//! already owns the enclosing 170968 invocation and the accepted queue.
use super::{CURRENT, HunterDamage, on_game_thread};
use crate::gu::{read, set};
use alloc::{sync::Arc, vec::Vec};
use mhgu_sdk::{
    combat::hit::{
        HitContext,
        extensions::{
            self, AttackInput, PhysicalInput, Resolution, Resolve, ResolverService, Service,
            Subscriber,
        },
    },
    sync::Shared,
};

const LIMIT: usize = 16;
const ELEMENTS: u32 = 0x3ff;
static LIST: Shared<Option<Arc<[Subscriber]>>> = Shared::new(None);
static OWNER: Shared<Option<Resolve>> = Shared::new(None);

pub(super) fn publish() {
    static SERVICE: Service = Service { subscribe };
    static RESOLVER: ResolverService = ResolverService {
        claim,
        replace_display,
    };
    unsafe { extensions::publish(&SERVICE) };
    unsafe { extensions::publish_resolver(&RESOLVER) };
    static ATTRIBUTES: extensions::AttributeService = extensions::AttributeService { exchange };
    unsafe { extensions::publish_attributes(&ATTRIBUTES) };
}

pub(super) fn owner_matches(owner: Resolve) -> bool {
    OWNER.with(|o| o.is_some_and(|f| core::ptr::fn_addr_eq(f, owner)))
}

extern "C" fn exchange(
    owner: Resolve,
    hit: u32,
    target: u32,
    part: u32,
    value: Option<&u16>,
) -> u32 {
    if !on_game_thread() || !owner_matches(owner) {
        return 0;
    }
    // Check all untrusted addresses against the active GU invocation before reading.
    if !CURRENT.with(|s| {
        s.as_ref()
            .is_some_and(|c| c.owned && (c.hit, c.target, c.part) == (hit, target, part))
    }) {
        return 0;
    }
    let actor = unsafe { read::<u32>(hit, 12) };
    if super::element_terms(actor, hit, target).is_some() {
        return 0;
    }
    let serial = unsafe { read::<u16>(hit, 52) };
    let Some(base) =
        (unsafe { crate::weapon::style::attack::attributes::supplemental(actor, hit, target) })
    else {
        return 0;
    };
    let previous = super::extra_element(hit, target).unwrap_or(base);
    if let Some(&value) = value {
        CURRENT.with(|s| {
            if let Some(c) = s {
                c.extra = Some((serial, value));
            }
        });
    }
    u32::from(previous) + 1
}

extern "C" fn replace_display(owner: Resolve, hit: u32, target: u32, part: u32) -> bool {
    if !on_game_thread() || !owner_matches(owner) {
        return false;
    }
    CURRENT.with(|slot| {
        let Some(c) = slot else { return false };
        if !c.owned || (c.hit, c.target, c.part) != (hit, target, part) {
            return false;
        }
        c.replace_next = true;
        true
    })
}

// Both services share the same branch. Install once, regardless of which
// type of consumer arrives first. A subscriber never replaces the owner.
fn enable_normal(base: u32) -> bool {
    if OWNER.with(|o| o.is_some()) || LIST.with(|l| l.is_some()) {
        return true;
    }
    if unsafe { read::<[u32; 2]>(base, 0x170a98) } != [0xe1a00007, 0xe1a01006] {
        return false;
    }
    super::enable();
    unsafe {
        forge::sys::hook::forge_hook_create(
            (base + 0x170a98) as _,
            normal as _,
            core::ptr::null_mut(),
        );
    }
    true
}

unsafe extern "C" fn claim(handler: Resolve) -> Option<Resolve> {
    if !on_game_thread() || OWNER.with(|o| o.is_some()) {
        return None;
    }
    let base = forge::mem::text_addr();
    // Never skip a third-party bridge or hand out an already detoured
    // continuation. The owner replaces only the verified tail branch.
    if unsafe { read::<[u32; 5]>(base, 0x170aa0) }
        != [0xe1a02005, 0xe1a03008, 0xe28dd010, 0xe8bd41f0, 0xea001806]
        || unsafe { read::<[u32; 2]>(base, 0x176ad0) } != [0xe92d4ff0, 0xe24dd004]
        || !enable_normal(base)
    {
        return None;
    }
    OWNER.with(|o| *o = Some(handler));
    Some(unsafe { core::mem::transmute::<u32, Resolve>(base + 0x176ad0) })
}

extern "C" fn subscribe(sub: &Subscriber) -> bool {
    if !on_game_thread()
        || sub.id == 0
        || (sub.before.is_none() && sub.physical.is_none() && sub.after.is_none())
    {
        return false;
    }
    let mut next = LIST.with(|list| Vec::from(list.as_deref().unwrap_or_default()));
    if next.len() == LIMIT || next.iter().any(|old| old.id == sub.id) {
        return false;
    }
    let physical = sub.physical.is_some() && !next.iter().any(|old| old.physical.is_some());
    let base = forge::mem::text_addr();
    // Verify both pairs before making *any* change on first registration.
    if (physical && unsafe { read::<[u32; 2]>(base, 0x16dc78) } != [0xe5d20000, 0xe5d21001])
        || !enable_normal(base)
    {
        return false;
    }
    if physical {
        unsafe {
            forge::sys::hook::forge_hook_create(
                (base + 0x16dc78) as _,
                zone as _,
                core::ptr::null_mut(),
            );
        }
    }
    next.push(*sub);
    next.sort_unstable_by_key(|s| (s.priority, s.id));
    LIST.with(|list| *list = Some(next.into()));
    true
}

pub(super) struct Session {
    resolution: Resolution,
    listeners: Arc<[Subscriber]>,
    words: [u32; LIMIT],
    saved: AttackInput,
    applied: AttackInput,
}

fn current(ctx: &HitContext) -> bool {
    unsafe { read::<u32>(ctx.hit, 12) == ctx.actor && read::<u16>(ctx.hit, 52) == ctx.serial }
}

// Only write fields the subscribers actually changed. On the way back
// preserve any unrelated bits GU set while processing this contact.
unsafe fn change(hit: u32, from: AttackInput, to: AttackInput) {
    unsafe {
        let mask = (from.elements ^ to.elements) & ELEMENTS;
        if mask != 0 {
            set(
                hit,
                72,
                (read::<u32>(hit, 72) & !mask) | (to.elements & mask),
            );
        }
        if from.motion != to.motion {
            set(hit, 56, to.motion);
        }
        if from.amount != to.amount {
            set(hit, 80, to.amount);
        }
        if from.stun != to.stun {
            set(hit, 86, to.stun);
        }
        if from.exhaust != to.exhaust {
            set(hit, 89, to.exhaust);
        }
    }
}

impl Session {
    pub(super) fn finish(self, result: u32, event: Option<&HunterDamage>) {
        let ctx = &self.resolution.context;
        if !current(ctx) {
            return;
        }
        unsafe { change(ctx.hit, self.applied, self.saved) };
        for (sub, token) in self.listeners.iter().zip(self.words) {
            if let Some(after) = sub.after {
                if !current(ctx) {
                    return;
                }
                unsafe { after(&self.resolution, token, result, event) };
            }
        }
    }
}

// 170968 has selected 176AD0. Its 40-byte frame is still intact. Pass a
// pointer to the original four stack arguments. R1:R0 returns the route
// and destination. Without an owner GU finishes the tail call. Otherwise
// reproduce 170AA0..170AAC before branching to the owner with GU's LR.
#[unsafe(naked)]
unsafe extern "C" fn normal() {
    core::arch::naked_asm!(
        "add ip,sp,#40",
        "push {{ip,lr}}",
        "mov r0,r7",
        "mov r1,r6",
        "mov r2,r5",
        "mov r3,r8",
        "bl {route}",
        "cmp r1,#0",
        "mov ip,r0",
        "pop {{r1,lr}}",
        "mov r0,r7",
        "mov r1,r6",
        "bxeq ip",
        "mov r2,r5",
        "mov r3,r8",
        "add sp,sp,#16",
        "pop {{r4-r8,lr}}",
        "bx ip",
        route = sym route,
    );
}

unsafe extern "C" fn route(
    manager: u32,
    hit: u32,
    target: u32,
    point: u32,
    args: &[u32; 4],
) -> u64 {
    if on_game_thread() {
        // Snapshot before subscribers run, just like the listener list.
        let owner = OWNER.with(|owner| *owner);
        unsafe { prepare(manager, hit, target, point, args) };
        if let Some(handler) = owner {
            CURRENT.with(|slot| {
                if let Some(c) = slot {
                    c.owned = true;
                }
            });
            return (1 << 32) | u64::from(handler as usize as u32);
        }
    }
    u64::from(forge::mem::text_addr() + 0x170aa0)
}

unsafe fn prepare(manager: u32, hit: u32, target: u32, point: u32, args: &[u32; 4]) {
    let [from, to, part, flags] = *args;
    if target == 0
        || !CURRENT.with(|c| {
            c.as_ref().is_some_and(|c| {
                (c.hit, c.target, c.part) == (hit, target, part) && c.session.is_none()
            })
        })
        || unsafe { read::<u8>(hit, 16) != 0 || read::<u8>(hit, 58) == 66 }
    {
        return;
    }
    let actor = unsafe { read::<u32>(hit, 12) };
    let Some(listeners) = LIST.with(|list| list.clone()) else {
        return;
    };
    if actor == 0 {
        return;
    }
    let context = unsafe { crate::weapon::style::attack::receipt(actor, hit, target) }
        .map(|r| r.context())
        .unwrap_or(HitContext {
            actor,
            hit,
            target,
            serial: unsafe { read(hit, 52) },
            tag: 0,
        });
    let resolution = Resolution {
        context,
        manager,
        part,
        point,
        from,
        to,
        flags,
    };
    let saved = unsafe {
        AttackInput {
            elements: read::<u32>(hit, 72) & ELEMENTS,
            motion: read(hit, 56),
            amount: read(hit, 80),
            stun: read(hit, 86),
            exhaust: read(hit, 89),
        }
    };
    CURRENT.with(|s| {
        if let Some(c) = s { c.preparing = true; }
    });
    let mut applied = saved;
    let mut words = [0; LIMIT];
    for (sub, token) in listeners.iter().zip(&mut words) {
        if let Some(before) = sub.before {
            *token = unsafe { before(&resolution, &mut applied) };
            if !current(&context) {
                return;
            }
            applied.elements &= ELEMENTS;
            if applied.stun != saved.stun {
                applied.stun = applied.stun.min(127);
            }
            if applied.exhaust != saved.exhaust {
                applied.exhaust = applied.exhaust.min(127);
            }
        }
    }
    let terms = CURRENT.with(|s| {
        let c = s.as_mut()?;
        c.preparing = false;
        c.terms
    });
    if let Some(input) = terms {
        applied.elements = (applied.elements & !super::terms::MASK) | input.mask;
        // GU keeps the original status and buildup even for blast (bit 17).
        // With no proc, use a real nonzero element as the common denominator.
        if applied.elements & 7 == 0 && unsafe { read::<u32>(hit, 72) } & 0x20000 == 0 {
            applied.amount = input.terms.values.into_iter().max().unwrap_or(0);
        }
    }
    unsafe { change(hit, saved, applied) };
    CURRENT.with(|slot| {
        if let Some(c) = slot {
            c.session = Some(Session {
                resolution,
                listeners,
                words,
                saved,
                applied,
            });
        }
    });
}

// 16DC6C has saved r4,r5,fp,lr and d8-d12. r4 still holds 178030's
// contact, r5 the target. Keep r2/r3, LR and the VFP arguments live.
// The 16-byte PhysicalInput sits immediately below the saved d0-d7.
#[unsafe(naked)]
unsafe extern "C" fn zone() {
    core::arch::naked_asm!(
        "push {{r2,r3,ip,lr}}",
        "vpush {{d0-d7}}",
        "sub sp,sp,#16",
        "ldrb r0,[r2]",
        "ldrb r1,[r2,#1]",
        "stmia sp,{{r0,r1}}",
        "vstr s0,[sp,#8]",
        "vstr s1,[sp,#12]",
        "mov r0,r4",
        "mov r1,r5",
        "mov r2,lr",
        "mov r3,sp",
        "bl {physical}",
        "str r0,[sp,#88]",
        "ldmia sp,{{r0,r1}}",
        "ldr ip,[sp,#8]",
        "str ip,[sp,#16]",
        "ldr ip,[sp,#12]",
        "str ip,[sp,#20]",
        "add sp,sp,#16",
        "vpop {{d0-d7}}",
        "pop {{r2,r3,ip,lr}}",
        "bx ip",
        physical = sym physical,
    );
}

extern "C" fn physical(hit: u32, target: u32, caller: u32, input: &mut PhysicalInput) -> u32 {
    let base = forge::mem::text_addr();
    let resume = base + 0x16dc80;
    if caller != base + 0x1781f8 || !on_game_thread() {
        return resume;
    }
    let Some((session, part, args)) = CURRENT.with(|slot| {
        let c = slot.as_ref()?;
        ((c.hit, c.target) == (hit, target)).then(|| {
            (
                c.session
                    .as_ref()
                    .map(|s| (s.resolution, s.listeners.clone())),
                c.part,
                c.args,
            )
        })
    }) else {
        return resume;
    };
    let (resolution, listeners) = if let Some(active) = session {
        active
    } else {
        // 170ADC -> 171180 reaches the same physical helper without
        // entering 176AD0. Keep it physical-only, with no accepted event
        // or stat edits. Unscoped calls never reach this branch.
        if unsafe { read::<u8>(hit, 16) != 0 || read::<u8>(hit, 58) == 66 } {
            return resume;
        }
        let actor = unsafe { read::<u32>(hit, 12) };
        if actor == 0 || target == 0 {
            return resume;
        }
        let Some(listeners) = LIST.with(|list| list.clone()) else {
            return resume;
        };
        let [manager, point, from, to, flags] = args;
        let context = unsafe { crate::weapon::style::attack::receipt(actor, hit, target) }
            .map(|r| r.context())
            .unwrap_or(HitContext {
                actor,
                hit,
                target,
                serial: unsafe { read(hit, 52) },
                tag: 0,
            });
        (
            Resolution {
                context,
                manager,
                part,
                point,
                from,
                to,
                flags,
            },
            listeners,
        )
    };
    for sub in listeners.iter() {
        if let Some(edit) = sub.physical {
            if !current(&resolution.context) {
                break;
            }
            let previous = *input;
            unsafe { edit(&resolution, input) };
            if ![input.cut_weight, input.blunt_weight]
                .iter()
                .all(|w| w.is_finite() && *w >= 0.)
            {
                *input = previous;
            }
        }
    }
    resume
}
