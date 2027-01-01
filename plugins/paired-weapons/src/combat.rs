use super::*;

pub(super) unsafe fn get<T: Copy>(p: u32, n: u32) -> T {
    unsafe { ((p + n) as *const T).read_unaligned() }
}
pub(super) unsafe fn put<T>(p: u32, n: u32, v: T) {
    unsafe { ((p + n) as *mut T).write_unaligned(v) }
}
macro_rules! native {
    ($offset:expr,$($a:expr),+) => {{
        let f:unsafe extern "C" fn($(native!(@arg $a)),+)->u32=core::mem::transmute(forge::mem::text_addr()+$offset);
        f($($a),+)
    }};
    (@arg $a:expr)=>{u32}
}

#[derive(Clone, Copy)]
struct Gauge {
    actor: u32,
    eq: u32,
    points: i32,
    max: i32,
    main: i32,
    main_max: i32,
    clipped_loss: i32,
}
static GAUGE: Shared<Option<Gauge>> = Shared::new(None);
pub fn clear() {
    GAUGE.with(|g| *g = None);
    FRAMES.with(|stack| stack.clear());
    BUILT.with(|s| *s = [None; 2]);
}
#[inline(never)]
#[unsafe(export_name = "paired_leave")]
pub extern "C" fn leave(actor: u32) {
    GAUGE.with(|g| {
        g.take_if(|g| g.actor == actor);
    });
}
pub(super) unsafe fn native_row(w: Item) -> Option<u32> {
    unsafe {
        let base = forge::mem::text_addr();
        let save = get::<u32>(base, 0x1856fe8);
        if save == 0 || w.slot >= 2000 {
            return None;
        }
        let row = save + 28 + 44 * w.slot;
        let header = get::<u16>(row, 4);
        if !(7..=21).contains(&(header & 31))
            || native!(0xdaea4, u32::from(header & 31)) != w.kind
            || u32::from(get::<u16>(row, 6)) != w.catalogue
            || (header >> 5) & 31 != w.upgrade
        {
            return None;
        }
        Some(row)
    }
}
// E0B54 reads these seven base fields in cEquip+4, before skill modifiers.
pub(super) unsafe fn project_base(copy: u32, w: Item) {
    unsafe {
        put(
            copy,
            336,
            [
                w.attack as i16,
                w.affinity as i16,
                w.rank as i16,
                w.elements[0] as i16,
                w.elements[1] as i16,
                w.values[0] as i16,
                w.values[1] as i16,
            ],
        );
    }
}

pub(super) unsafe fn model_id(w: Item) -> Option<u32> {
    unsafe {
        let row = native_row(w)?;
        let tables = get::<u32>(forge::mem::text_addr(), 0x1856b18);
        if tables == 0 {
            return None;
        }
        let base = native!(0x13f03c, tables, row);
        if base == 0 {
            return None;
        }
        let model: unsafe extern "C" fn(u32) -> u32 =
            core::mem::transmute(get::<u32>(get(base, 0), 48));
        Some(model(base))
    }
}
#[inline(never)]
#[unsafe(export_name = "paired_native_model")]
pub extern "C" fn native_model(kind: u32, part: u32, number: u32) -> u32 {
    if kind != DB || part > 1 {
        return number;
    }
    if let Some(p) = active_pair().filter(|p| p.main.kind == kind)
        && p.main_hand != [LEFT, RIGHT][part as usize]
        && unsafe { model_id(p.main) } == Some(number)
    {
        return unsafe { model_id(p.other) }.unwrap_or(number);
    }
    number
}
unsafe fn handicraft(eq: u32) -> u32 {
    let skill = |id| unsafe { native!(0x26fe08, eq, id) != 0 };
    if [83, 277, 295].into_iter().any(skill) {
        2
    } else {
        u32::from([84, 281, 299, 309].into_iter().any(skill))
    }
}

#[inline(never)]
#[unsafe(export_name = "paired_start")]
pub unsafe extern "C" fn start(actor: u32, kind: u32) {
    clear();
    let Some(pair) = active_pair().filter(|p| p.main.kind == kind) else {
        return;
    };
    unsafe {
        let eq = get::<u32>(actor, 5060);
        if kind != DB
            || eq == 0
            || native_row(pair.main).is_none()
            || native_row(pair.other).is_none()
            || native!(0xe100c, eq + 4, 0) != pair.main.slot
        {
            return;
        }
        let max = capacity(pair.other.rank, handicraft(eq));
        let main_max = get(actor, 10104);
        GAUGE.with(|g| {
            *g = Some(Gauge {
                actor,
                eq,
                points: max,
                max,
                main: get(actor, 10100),
                main_max,
                clipped_loss: 0,
            })
        });
    }
}
#[inline(never)]
#[unsafe(export_name = "paired_wear")]
pub unsafe extern "C" fn wear(actor: u32, kind: u32, amount: i32, _: u32) -> bool {
    // GU still performs its own Razor Sharp check on every surviving debit.
    saves_sharpness(kind)
        && enabled(if kind == DB {
            flavor::DUAL_WEAR
        } else {
            flavor::TONFA_WEAR
        })
        && amount < 0
        && !FRAMES.with(|stack| {
            stack
                .last()
                .is_some_and(|f| f.actor == actor && f.native_roll)
        })
        && unsafe {
            let rng: unsafe extern "C" fn() -> u32 =
                core::mem::transmute(forge::mem::text_addr() + 0x27c8f8);
            rng() & 1 != 0
        }
}
// GU stores only the primary points at hunter+0x2774. Extra-hit mods
// may refund them directly after 2AD288, without another debit callback.
// Compare to the last accounted value on the game thread, not in ImGui.
pub(super) fn reconcile(actor: u32, now: i32) -> bool {
    GAUGE.with(|slot| {
        let Some(g) = slot.as_mut().filter(|g| g.actor == actor) else {
            return false;
        };
        // Only undo what was actually debited. A secondary at zero can
        // absorb less than the primary on the immediately preceding hit.
        if now == g.main || !(0..=g.main_max).contains(&now) {
            return false;
        }
        let clipped = core::mem::take(&mut g.clipped_loss);
        let refund_gap = (now - g.main).clamp(0, clipped);
        g.points = sync(g.points, g.max, g.main, now - refund_gap);
        g.main = now;
        true
    })
}

#[inline(never)]
#[unsafe(export_name = "paired_changed")]
pub unsafe extern "C" fn changed(actor: u32, kind: u32, _before: i32, after: i32, requested: i32) {
    if kind != DB {
        return;
    }
    GAUGE.with(|g| {
        if let Some(g) = g.as_mut().filter(|g| g.actor == actor) {
            // A nested debit may already be reflected in both gauges. Carry
            // forward only the outstanding delta when the outer call returns.
            let before = g.main;
            if before == after && requested <= 0 {
                return;
            }
            g.clipped_loss = (before - after - g.points).max(0);
            g.main = after;
            g.points = if requested > 0 && after == g.main_max {
                (g.points.saturating_add(requested)).min(g.max)
            } else {
                sync(g.points, g.max, before, after)
            };
        }
    })
}

unsafe fn other_grade(w: Item, points: i32) -> Option<u32> {
    unsafe {
        let base = forge::mem::text_addr();
        let tables = get::<u32>(base, 0x1856b18);
        if tables == 0 {
            return None;
        }
        let row = native_row(w)?;
        let header = get::<u16>(row, 4);
        let weapon = native!(0x13f03c, tables, row);
        if weapon == 0 {
            return None;
        }
        let resolve: unsafe extern "C" fn(u32, u32) -> u32 =
            core::mem::transmute(get::<u32>(get(weapon, 0), 216));
        let level = resolve(weapon, u32::from((header >> 5) & 31));
        if level == 0 {
            return None;
        }
        let grade: unsafe extern "C" fn(u32, i32) -> u32 =
            core::mem::transmute(get::<u32>(get(level, 0), 132));
        Some(grade(level, points).min(6))
    }
}

// GU 1696FC traverses the selected group. The slot address is not a hand.
unsafe fn side(hit: u32) -> u32 {
    let mut mask = 0;
    if let Some(contact) = unsafe { mhgu_sdk::combat::collision::Contact::from_raw(hit) } {
        contact.selected_joints(|id| {
            mask |= match id {
                8 => RIGHT,
                12 => LEFT,
                _ => 0,
            };
        });
    }
    mask
}

#[derive(Clone, Copy)]
struct Bundle {
    serial: u16,
    mask: u32,
    channels: Channels,
}

// On joint hits the two passes read [other 0, main 0], [other 1, main 1].
// Single-hand hits read the two attributes of that weapon in one pass.
unsafe fn roll_channels(
    actor: u32,
    eq: u32,
    kinds: [i16; 4],
    amounts: [i16; 4],
    both: bool,
) -> Channels {
    let mut result = Channels {
        both,
        ..Channels::default()
    };
    let mut status_seen = false;
    unsafe {
        for i in 0..4 {
            if kinds[i] == 0 || amounts[i] <= 0 {
                continue;
            }
            let slot = i % 2;
            if i >= 2 {
                put(eq, 834 + slot as u32 * 2, kinds[i]);
                put(eq, 804 + slot as u32 * 2, amounts[i]);
            }
            let status = matches!(kinds[i], 6..=9);
            // 302208 indexes the native 3x10 table. Keep the first native
            // check, pass an independent table position for each extra one.
            let extra = status && status_seen;
            status_seen |= status;
            let pos = if extra {
                let rng: unsafe extern "C" fn() -> u32 =
                    core::mem::transmute(forge::mem::text_addr() + 0x27c8f8);
                (rng() * 30) >> 16
            } else {
                0
            };
            let mut bits = 0u64;
            let mut n = 0u16;
            native!(
                0x2acfb8,
                actor,
                core::ptr::addr_of_mut!(bits) as u32,
                core::ptr::addr_of_mut!(n) as u32,
                slot as u32,
                u32::from(extra),
                pos / 10,
                pos % 10
            );
            result.flags[i] = bits as u32;
            result.values[i] = n;
            if i >= 2 {
                put(eq, 834 + slot as u32 * 2, kinds[slot]);
                put(eq, 804 + slot as u32 * 2, amounts[slot]);
            }
        }
    }
    result
}

static BUILT: Shared<[Option<Bundle>; 2]> = Shared::new([None; 2]);
#[derive(Clone, Copy)]
struct Restore {
    weight: f32,
    other_grade: u32,
    other_raw: i32,
    both: bool,
    active_grade: u32,
    queued: bool,
    mask: u32,
    channels: Option<Channels>,
    original: Panel,
    points: i32,
}

#[derive(Clone, Copy)]
struct Panel {
    eq: u32,
    grade: u32,
    stats: [i16; 4],
    elements: [i16; 2],
    flags: u32,
    value: u16,
    stun: i8,
}

impl Panel {
    unsafe fn read(actor: u32, hit: u32, eq: u32) -> Self {
        unsafe {
            Self {
                eq,
                grade: get(actor, 5104),
                stats: get(eq, 800),
                elements: get(eq, 834),
                flags: get(hit, 72),
                value: get(hit, 80),
                stun: get(hit, 86),
            }
        }
    }

    unsafe fn apply(self, frame: &Frame, nested: bool) {
        unsafe {
            if get::<u32>(frame.actor, 5060) != self.eq {
                return;
            }
            put(self.eq, 800, self.stats);
            put(self.eq, 834, self.elements);
            put(frame.actor, 5104, self.grade);
            if get::<u16>(frame.hit, 52) == frame.serial {
                put(frame.hit, 72, self.flags);
                put(frame.hit, 80, self.value);
                // with_stun owns final rollback. Suspend only its live adjustment.
                if nested {
                    put(frame.hit, 86, self.stun);
                }
            }
        }
    }
}

// One frame per call, including bypasses. Keep durable points and the two
// serial caches outside it. No native call runs under the stack lock.
#[derive(Clone, Copy)]
struct Frame {
    actor: u32,
    hit: u32,
    serial: u16,
    native_roll: bool,
    saved: Option<Restore>,
    paused: Option<(Panel, Option<usize>)>,
}
static FRAMES: Shared<alloc::vec::Vec<Frame>> = Shared::new(alloc::vec::Vec::new());

unsafe fn current(actor: u32, hit: u32) -> Option<Restore> {
    let frame = FRAMES.with(|s| s.last().copied())?;
    let saved = frame.saved?;
    unsafe {
        (frame.actor == actor
            && frame.hit == hit
            && frame.serial == get::<u16>(hit, 52)
            && get::<u32>(actor, 5060) == saved.original.eq)
            .then_some(saved)
    }
}

fn update(f: impl FnOnce(&mut Restore)) {
    FRAMES.with(|s| {
        if let Some(saved) = s.last_mut().and_then(|f| f.saved.as_mut()) {
            f(saved);
        }
    });
}

unsafe fn restore_main(frame: &Frame, s: Restore, nested: bool) {
    unsafe {
        let mut original = s.original;
        let now = get::<i32>(frame.actor, 10100);
        if now != s.points && get::<u32>(frame.actor, 5060) == original.eq {
            original.grade = native!(0x29cdfc, frame.actor, now as u32);
        }
        original.apply(frame, nested);
    }
}

unsafe fn begin(actor: u32, hit: u32, native_roll: bool) {
    unsafe {
        let parent = FRAMES.with(|s| s.last().copied());
        let mut frame = Frame {
            actor,
            hit,
            serial: get(hit, 52),
            native_roll,
            saved: None,
            paused: None,
        };
        if let Some(parent) = parent
            && let Some(prev) = parent.saved
            && get::<u32>(parent.actor, 5060) == prev.original.eq
        {
            let live = Panel::read(parent.actor, parent.hit, prev.original.eq);
            frame.paused = Some((live, super::azure::suspend_cost(live.eq)));
            restore_main(&parent, prev, true);
        }
        FRAMES.with(|s| s.push(frame));
    }
}

unsafe fn finish(actor: u32, hit: u32, external: bool) {
    let Some((frame, parent)) = FRAMES.with(|s| {
        let top = s.last()?;
        if top.actor != actor || top.hit != hit {
            return None;
        }
        Some((s.pop()?, s.last().copied()))
    }) else {
        return;
    };
    unsafe {
        if let Some(saved) = frame.saved {
            restore_main(&frame, saved, false);
        } else if external {
            put(
                actor,
                5104,
                native!(0x29cdfc, actor, get::<u32>(actor, 10100)),
            );
        }
        if let (Some((live, cost)), Some(parent)) = (frame.paused, parent) {
            live.apply(&parent, true);
            // A same-slot nested group must not evict the outer roll when
            // it is reused on the next monster in this pass.
            if parent.hit == hit
                && parent.serial == get::<u16>(hit, 52)
                && let Some(prev) = parent.saved
                && let Some(channels) = prev.channels
            {
                let i = usize::from(parent.hit - parent.actor == 12504);
                BUILT.with(|cache| {
                    cache[i] = Some(Bundle {
                        serial: parent.serial,
                        mask: prev.mask,
                        channels,
                    })
                });
            }
            if let Some(index) = cost {
                super::azure::resume_cost(live.eq, index);
            }
        }
    }
}

// Game-thread notification after a local equipment recalculation. A capped
// primary can stay at 450 while the secondary gains or loses two ranks.
#[repr(C)]
struct SharpnessV1 {
    refresh: unsafe extern "C" fn(u32, i32),
    is_detail: extern "C" fn(u32) -> bool,
}

unsafe extern "C" fn refresh(actor: u32, before: i32) {
    let Some(pair) = active_pair() else { return };
    if !GAUGE.with(|g| g.is_some_and(|g| g.actor == actor)) {
        return;
    }
    unsafe {
        let eq = get::<u32>(actor, 5060);
        if eq == 0 || native!(0xe100c, eq + 4, 0) != pair.main.slot {
            return;
        }
        let max = capacity(pair.other.rank, handicraft(eq));
        // Settle any direct refund at the old cap. The subsequent change
        // in capacity is neither a debit nor a sharpening event.
        reconcile(actor, before);
        GAUGE.with(|slot| {
            if let Some(g) = slot.as_mut().filter(|g| g.actor == actor) {
                // Remove only the unused part of the unlocked segment.
                if g.points > 0 {
                    g.points = (g.points + (max - g.max).max(0)).min(max);
                }
                g.max = max;
                g.main = get(actor, 10100);
                g.main_max = get(actor, 10104);
            }
        });
    }
}

// Only the first status fits GU's contact. Optional synchronous readers can
// inspect the other rolled channels while the native contact is on the stack.
#[repr(C)]
struct StatusV1 {
    amounts: unsafe extern "C" fn(u32, u32, *mut [u16; 3]) -> bool,
}

#[repr(C)]
struct OffhandV1 {
    active: extern "C" fn(u32, u32) -> bool,
}
static PROJECTED: Shared<Option<(u32, u32)>> = Shared::new(None);
extern "C" fn projected(actor: u32, calc: u32) -> bool {
    PROJECTED.with(|x| *x == Some((actor, calc)))
}

pub(super) fn publish_services() {
    static HANDS: ElementHandsV1 = ElementHandsV1 {
        query: element_hands,
    };
    unsafe {
        mhgu_sdk::service::publish(
            c"paired::ElementHandsV1",
            u32::from_le_bytes(*b"PEH1"),
            &HANDS,
        );
    }
    static HAND: OffhandV1 = OffhandV1 { active: projected };
    unsafe {
        mhgu_sdk::service::publish(c"paired::OffhandV1", u32::from_le_bytes(*b"OFF1"), &HAND);
    }
    static API: StatusV1 = StatusV1 { amounts };
    static SHARPNESS: SharpnessV1 = SharpnessV1 {
        refresh,
        is_detail: equipment::detail::is_detail,
    };
    unsafe {
        mhgu_sdk::service::publish(c"paired::StatusV1", u32::from_le_bytes(*b"PST1"), &API);
        mhgu_sdk::service::publish(
            c"paired::SharpnessV1",
            u32::from_le_bytes(*b"PSH1"),
            &SHARPNESS,
        );
    }
}

unsafe extern "C" fn amounts(actor: u32, hit: u32, out: *mut [u16; 3]) -> bool {
    if out.is_null() {
        return false;
    }
    unsafe {
        let Some(channels) = current(actor, hit).and_then(|s| s.channels) else {
            return false;
        };
        out.write([1, 2, 4].map(|flag| channels.status_value(flag)));
    }
    true
}

#[repr(C)]
struct ElementHandsV1 {
    query: unsafe extern "C" fn(u32, u32, *mut [Hand; 2]) -> bool,
}

#[repr(C)]
#[derive(Clone, Copy, Default)]
struct Hand {
    id: u32,
    upgrade: u32,
    flags: [u32; 2],
    values: [u16; 2],
    scale: f32,
}

// Borrow the already rolled channels. Never use the two GU contact slots
// as hand IDs, and never draw another status roll on a repeated query.
unsafe extern "C" fn element_hands(actor: u32, hit: u32, out: *mut [Hand; 2]) -> bool {
    unsafe {
        let (Some(s), Some(pair)) = (current(actor, hit), active_pair()) else {
            return false;
        };
        if out.is_null()
            || s.active_grade > 6
            || s.original.grade > 6
            || get::<u32>(hit, 12) != actor
            || get::<u8>(hit, 16) != 0
            || !GAUGE.with(|g| g.is_some_and(|g| g.actor == actor && g.eq == s.original.eq))
        {
            return false;
        }
        let make = |item: Item, flags, values, scale| Hand {
            id: item.catalogue,
            upgrade: u32::from(item.upgrade),
            flags,
            values,
            scale,
        };
        let mut hands = [Hand::default(); 2];
        if let Some(ch) = s.channels {
            if s.both {
                let base = forge::mem::text_addr();
                let coeff = |g| get::<f32>(base, 0x1624b68 + 4 * g);
                let denom = 2. * coeff(s.active_grade);
                if denom <= 0. {
                    return false;
                }
                for (i, (item, grade)) in
                    [(pair.other, s.other_grade), (pair.main, s.original.grade)]
                        .into_iter()
                        .enumerate()
                {
                    hands[i] = make(
                        item,
                        [ch.flags[i], ch.flags[i + 2]],
                        [ch.values[i], ch.values[i + 2]],
                        coeff(grade) / denom,
                    );
                }
            } else {
                let item = if s.mask == pair.main_hand {
                    pair.main
                } else {
                    pair.other
                };
                hands[0] = make(
                    item,
                    [ch.flags[0], ch.flags[1]],
                    [ch.values[0], ch.values[1]],
                    1.,
                );
            }
        } else if s.mask == pair.main_hand && pair.main.elements[1] == 0 {
            hands[0] = make(pair.main, [s.original.flags, 0], [s.original.value, 0], 1.);
        } else {
            return false;
        }
        out.write(hands);
        true
    }
}

#[inline(never)]
#[unsafe(export_name = "paired_contact")]
pub unsafe extern "C" fn contact(actor: u32, kind: u32, hit: u32, enter: bool) {
    if !saves_sharpness(kind) || hit == 0 {
        return;
    }
    unsafe {
        let valid = matches!(hit.wrapping_sub(actor), 12320 | 12504);
        let external = kind == DB && valid && reconcile(actor, get(actor, 10100));
        if !enter {
            finish(actor, hit, external);
            return;
        }
        // GU 178030 already tested the native 0x1000 exemption.
        begin(actor, hit, valid && get::<u32>(hit, 48) & 0x1000 != 0);
        if !valid || kind != DB {
            return;
        }
        let index = usize::from(hit - actor == 12504);
        let Some(p) = active_pair().filter(|p| p.main.kind == kind) else {
            return;
        };
        let eq = get::<u32>(actor, 5060);
        let Some(g) = GAUGE
            .with(|g| *g)
            .filter(|g| g.actor == actor && g.eq == eq)
        else {
            return;
        };
        if native_row(p.main).is_none() || native!(0xe100c, eq + 4, 0) != p.main.slot {
            return;
        }
        let mask = side(hit);

        let primary = mask == p.main_hand;
        let both = mask == 0 || mask == 3;
        let main_grade = get::<u32>(actor, 5104);
        let other_grade = if primary {
            main_grade
        } else {
            let Some(n) = other_grade(p.other, g.points) else {
                return;
            };
            n
        };
        let mut old = Restore {
            weight: 0.,
            other_grade,
            other_raw: 0,
            both,
            active_grade: grade(mask, p.main_hand, main_grade, other_grade),
            queued: false,
            mask,
            channels: None,
            original: Panel::read(actor, hit, eq),
            points: get(actor, 10100),
        };
        let attached = FRAMES.with(|s| {
            let Some(top) = s.last_mut().filter(|f| f.actor == actor && f.hit == hit) else {
                return false;
            };
            top.saved = Some(old);
            true
        });
        if !attached || (primary && p.main.elements[1] == 0) {
            return;
        }
        let mut kinds = [old.original.elements[0], old.original.elements[1], 0, 0];
        let mut amounts = [old.original.stats[2], old.original.stats[3], 0, 0];
        let mut live = old.original.stats;
        if !primary {
            // Recalculate on a temporary cEquip, keeping the primary armor, skills
            // and jewels. Only project the live offensive fields for this GU call.
            let mut view = get::<[u32; 344]>(eq, 0);
            let copy = view.as_mut_ptr() as u32;
            let w = p.other;
            project_base(copy, w);
            let ctx = get::<u32>(eq, 1296);
            let saved = PROJECTED.with(|x| x.replace((actor, copy + 4)));
            native!(0xe23c8, copy + 4, actor, ctx, 0);
            native!(0xe2db4, copy + 4, actor, ctx);
            native!(0xe3ff8, copy + 4, actor);
            PROJECTED.with(|x| *x = saved);
            let calc = get::<[i16; 6]>(copy, 830);
            live[0] = hand(
                mask,
                p.main_hand,
                old.original.stats[0].into(),
                calc[0].into(),
            ) as i16;
            old.other_raw = calc[0].into();
            live[1] = calc[1];
            if both {
                kinds = [
                    calc[2],
                    old.original.elements[0],
                    calc[3],
                    old.original.elements[1],
                ];
                amounts = [
                    calc[4],
                    old.original.stats[2],
                    calc[5],
                    old.original.stats[3],
                ];
            } else {
                kinds = [calc[2], calc[3], 0, 0];
                amounts = [calc[4], calc[5], 0, 0];
            }
        }
        live[2] = amounts[0];
        live[3] = amounts[1];
        if current(actor, hit).is_none() {
            return;
        }
        update(|s| s.other_raw = old.other_raw);
        put(eq, 800, live);
        put(eq, 834, [kinds[0], kinds[1]]);
        let serial = get::<u16>(hit, 52);
        let cached = BUILT
            .with(|s| s[index])
            .filter(|b| b.serial == serial && b.mask == mask)
            .map(|b| b.channels)
            .or_else(|| {
                FRAMES.with(|s| {
                    s.iter().rev().skip(1).find_map(|f| {
                        let old = f.saved?;
                        (f.actor == actor && f.hit == hit && f.serial == serial && old.mask == mask)
                            .then_some(old.channels)
                            .flatten()
                    })
                })
            });
        let channels = cached.unwrap_or_else(|| roll_channels(actor, eq, kinds, amounts, both));
        BUILT.with(|s| {
            s[index] = Some(Bundle {
                serial,
                mask,
                channels,
            })
        });
        update(|f| f.channels = Some(channels));
        let (flags, value) = channels.native();
        put(hit, 72, flags);
        put(hit, 80, value);
        put(actor, 5104, old.active_grade);
    }
}

pub fn hud() {
    use forge::{
        imgui::*,
        sys::imgui::{ImGuiCond, ImGuiWindowFlags as Flags, ImVec2},
    };
    let Some(g) = GAUGE.with(|s| *s) else { return };
    let Some(pair) = PAIR.with(|s| *s) else {
        return;
    };
    set_next_window_pos(
        ImVec2 { x: 22., y: 155. },
        ImGuiCond::Always,
        ImVec2 { x: 0., y: 0. },
    );
    if begin(
        c"##pairedSharpness",
        None,
        Flags::AlwaysAutoResize | Flags::NoDecoration | Flags::NoInputs,
    ) {
        for (name, side) in [("左手", LEFT), ("右手", RIGHT)] {
            let (n, m) = if side == pair.main_hand {
                (g.main, g.main_max)
            } else {
                (g.points, g.max)
            };
            text(&alloc::format!("{}  斩味 {}/{}", name, n, m));
            progress_bar(
                n as f32 / m.max(1) as f32,
                ImVec2 { x: 155., y: 7. },
                Some(c""),
            );
        }
    }
    end();
}

#[inline(never)]
#[unsafe(export_name = "paired_factors")]
pub unsafe extern "C" fn factors(
    actor: u32,
    hit: u32,
    target: u32,
    part: u32,
    point: u32,
    physical: *mut f32,
    element: *mut f32,
) {
    let Some(s) = (unsafe { current(actor, hit) }) else {
        return;
    };
    let Some(channels) = s.channels else { return };
    if physical.is_null()
        || element.is_null()
        || part == 0
        || target == 0
        || point == 0
        || s.original.grade > 6
        || s.active_grade > 6
    {
        return;
    }
    unsafe {
        let base = forge::mem::text_addr();
        let top = s.active_grade;
        if s.both {
            let column = match native!(0x1694ec, hit) {
                2 => {
                    if get::<u16>(point, 6) == 1 {
                        4
                    } else {
                        3
                    }
                }
                1 => 0,
                _ => 2,
            };
            let scale = |g| {
                get::<f32>(base, 0x1624b4c + 4 * g)
                    * get::<f32>(base, 0x1624a8c + 4 * (6 * g + column))
            };

            let raw = f32::from(get::<i16>(s.original.eq, 800));
            let denom = 2. * raw * scale(top);
            let first = super::azure::paired_raw(s.original.eq, s.original.stats[0].into())
                * scale(s.original.grade);
            let second =
                super::azure::paired_raw(s.original.eq, s.other_raw) * scale(s.other_grade);
            if first + second > 0. {
                update(|current| current.weight = first / (first + second));
            }
            if denom > 0. && *physical != 0.1 {
                *physical *= (first + second) / denom;
            }
        }
        let (native_flags, _) = channels.native();
        // 176AD0 queues the first ailment. Queue only distinct additional
        // ailments with the same buildup rule, once per collision.
        if !s.queued && get::<u8>(target, 29728) != 0 && get::<u8>(part, 8) < 8 {
            update(|current| current.queued = true);
            for (flag, channel) in AILMENTS {
                if native_flags & flag != 0 {
                    continue;
                }
                let n = channels.status_value(flag);
                if n == 0 {
                    continue;
                }
                let amount = if get::<u8>(hit, 109) == 1 {
                    ((f32::from(n) * get::<f32>(hit, 148)) as u32).max(1)
                } else {
                    u32::from(n)
                };
                let queue: unsafe extern "C" fn(u32, u32, u32, u32, u32, u32) =
                    core::mem::transmute(get::<u32>(get(target, 0), 1036));
                queue(
                    target,
                    u32::from(get::<u8>(part, 8)),
                    channel,
                    0,
                    amount,
                    u32::from(get::<u32>(hit, 48) & 0x200400 != 0),
                );
            }
        }
        if native_flags & ELEMENTS != 0 && !mhgu_sdk::combat::elements::active(actor, hit, target) {
            let row = native!(0xbab60, target, u32::from(get::<u8>(part, 6)));
            if row == 0 {
                return;
            }
            let coeff = |g| get::<f32>(base, 0x1624b68 + 4 * g);
            *element *= channels.element_ratio(
                get(row, 3),
                if s.both {
                    [coeff(s.other_grade), coeff(s.original.grade)]
                } else {
                    [coeff(top); 2]
                },
                coeff(top),
            );
        }
    }
}

#[inline(never)]
#[unsafe(export_name = "paired_affinity")]
pub unsafe extern "C" fn affinity(actor: u32, hit: u32, scratch: u32) -> f32 {
    let Some(s) = (unsafe { current(actor, hit) }).filter(|s| s.weight > 0.) else {
        return 0.;
    };
    unsafe {
        let delta = s.original.stats[1] - get::<i16>(s.original.eq, 802);
        let rate = get::<i16>(scratch, 144).saturating_add(delta);
        put(scratch, 144, rate);
        let rng: unsafe extern "C" fn() -> u32 =
            core::mem::transmute(forge::mem::text_addr() + 0x27c8f8);
        put(scratch, 146, rng() as u16);
        s.weight
    }
}
