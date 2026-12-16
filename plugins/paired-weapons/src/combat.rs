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
    points: i32,
    max: i32,
    main: i32,
    main_max: i32,
    clipped_loss: i32,
}
// GU 178030 tests bit 0x1000 before it reaches the debit hook.
static NATIVE_ROLL: Shared<Option<u32>> = Shared::new(None);
static GAUGE: Shared<Option<Gauge>> = Shared::new(None);
pub fn clear() {
    GAUGE.with(|g| *g = None);
    NATIVE_ROLL.with(|s| *s = None);
    SAVED.with(|s| *s = None);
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
        && !NATIVE_ROLL.with(|s| *s == Some(actor))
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
        let clipped = core::mem::take(&mut g.clipped_loss);
        if now == g.main || !(0..=g.main_max).contains(&now) {
            return false;
        }
        let refund_gap = (now - g.main).clamp(0, clipped);
        g.points = sync(g.points, g.max, g.main, now - refund_gap);
        g.main = now;
        true
    })
}

#[inline(never)]
#[unsafe(export_name = "paired_changed")]
pub unsafe extern "C" fn changed(actor: u32, kind: u32, before: i32, after: i32, requested: i32) {
    if kind != DB {
        return;
    }
    GAUGE.with(|g| {
        if let Some(g) = g.as_mut().filter(|g| g.actor == actor) {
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
        let save = get::<u32>(base, 0x1856fe8);
        let tables = get::<u32>(base, 0x1856b18);
        if save == 0 || tables == 0 || w.slot >= 2000 {
            return None;
        }
        let row = save + 28 + 44 * w.slot;
        let header = get::<u16>(row, 4);
        if !(7..=21).contains(&(header & 31))
            || native!(0xdaea4, u32::from(header & 31)) != w.kind
            || u32::from(get::<u16>(row, 6)) != w.catalogue
        {
            return None;
        }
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

// 1696FC traverses a group of joint pointers.
unsafe fn side(hit: u32) -> u32 {
    unsafe {
        let resource = get::<u32>(hit, 132);
        if resource == 0 {
            return 0;
        }
        let resolve: unsafe extern "C" fn(u32, u32) -> u32 =
            core::mem::transmute(get::<u32>(get(resource, 0), 68));
        let group = resolve(resource, get(hit, 136));
        if group == 0 {
            return 0;
        }
        let rows = get::<u32>(group, 8);
        if rows == 0 {
            return 0;
        }
        let mut mask = 0;
        for i in 0..get::<u32>(group, 4).min(64) {
            let row = get::<u32>(rows, 4 * i);
            if row != 0 {
                let id = get::<u16>(row, 0);
                mask |= match id {
                    8 => RIGHT,
                    12 => LEFT,
                    _ => 0,
                };
            }
        }
        mask
    }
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
    hit: u32,
    eq: u32,
    grade: u32,
    stats: [i16; 4],
    elements: [i16; 2],
    points: i32,
}
static SAVED: Shared<Option<Restore>> = Shared::new(None);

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
    let index = match hit.wrapping_sub(actor) {
        12320 => 0,
        12504 => 1,
        _ => return false,
    };
    if out.is_null() || !SAVED.with(|s| s.is_some_and(|r| r.hit == hit)) {
        return false;
    }
    unsafe {
        let Some(b) = BUILT
            .with(|s| s[index])
            .filter(|b| b.serial == get::<u16>(hit, 52))
        else {
            return false;
        };
        out.write([1, 2, 4].map(|flag| b.channels.status_value(flag)));
    }
    true
}

#[inline(never)]
#[unsafe(export_name = "paired_contact")]
pub unsafe extern "C" fn contact(actor: u32, kind: u32, hit: u32, enter: bool) {
    if !saves_sharpness(kind) || !matches!(hit.wrapping_sub(actor), 12320 | 12504) {
        return;
    }
    unsafe {
        let index = usize::from(hit - actor == 12504);
        NATIVE_ROLL.with(|s| *s = (enter && get::<u32>(hit, 48) & 0x1000 != 0).then_some(actor));
        if kind != DB {
            return;
        }
        let now = get::<i32>(actor, 10100);
        let external = reconcile(actor, now);
        if !enter {
            if let Some(s) = SAVED.with(|slot| slot.take_if(|s| s.hit == hit)) {
                put(s.eq, 800, s.stats);
                put(s.eq, 834, s.elements);
                put(
                    actor,
                    5104,
                    if now == s.points {
                        s.grade
                    } else {
                        native!(0x29cdfc, actor, now as u32)
                    },
                );
            } else if external {
                // Primary-only hits do not install a temporary grade.
                put(actor, 5104, native!(0x29cdfc, actor, now as u32));
            }
            return;
        }
        let Some(p) = active_pair().filter(|p| p.main.kind == kind) else {
            return;
        };
        let Some(g) = GAUGE.with(|g| *g).filter(|g| g.actor == actor) else {
            return;
        };
        let mask = side(hit);

        let primary = mask == p.main_hand;
        let both = mask == 0 || mask == 3;
        if primary && p.main.elements[1] == 0 {
            return;
        }
        let main_grade = get::<u32>(actor, 5104);
        let other_grade = if primary {
            main_grade
        } else {
            let Some(n) = other_grade(p.other, g.points) else {
                return;
            };
            n
        };
        let eq = get::<u32>(actor, 5060);
        let mut old = Restore {
            weight: 0.,
            other_grade,
            other_raw: 0,
            both,
            active_grade: grade(mask, p.main_hand, main_grade, other_grade),
            queued: false,
            hit,
            eq,
            grade: get(actor, 5104),
            stats: get(eq, 800),
            elements: get(eq, 834),
            points: get(actor, 10100),
        };
        let mut kinds = [old.elements[0], old.elements[1], 0, 0];
        let mut amounts = [old.stats[2], old.stats[3], 0, 0];
        let mut live = old.stats;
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
            live[0] = hand(mask, p.main_hand, old.stats[0].into(), calc[0].into()) as i16;
            old.other_raw = calc[0].into();
            live[1] = calc[1];
            if both {
                kinds = [calc[2], old.elements[0], calc[3], old.elements[1]];
                amounts = [calc[4], old.stats[2], calc[5], old.stats[3]];
            } else {
                kinds = [calc[2], calc[3], 0, 0];
                amounts = [calc[4], calc[5], 0, 0];
            }
        }
        live[2] = amounts[0];
        live[3] = amounts[1];
        SAVED.with(|s| *s = Some(old));
        put(eq, 800, live);
        put(eq, 834, [kinds[0], kinds[1]]);
        let serial = get::<u16>(hit, 52);
        let channels = if let Some(b) = BUILT
            .with(|s| s[index])
            .filter(|b| b.serial == serial && b.mask == mask)
        {
            b.channels
        } else {
            let channels = roll_channels(actor, eq, kinds, amounts, both);
            BUILT.with(|s| {
                s[index] = Some(Bundle {
                    serial,
                    mask,
                    channels,
                })
            });
            channels
        };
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
    let Some(s) = SAVED.with(|s| *s).filter(|s| s.hit == hit) else {
        return;
    };
    if physical.is_null()
        || element.is_null()
        || part == 0
        || target == 0
        || point == 0
        || s.grade > 6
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

            let raw = f32::from(get::<i16>(s.eq, 800));
            let denom = 2. * raw * scale(top);
            let first = super::azure::paired_raw(s.eq, s.stats[0].into()) * scale(s.grade);
            let second = super::azure::paired_raw(s.eq, s.other_raw) * scale(s.other_grade);
            if first + second > 0. {
                SAVED.with(|state| {
                    if let Some(current) = state {
                        current.weight = first / (first + second)
                    }
                });
            }
            if denom > 0. && *physical != 0.1 {
                *physical *= (first + second) / denom;
            }
        }
        let index = usize::from(hit - actor == 12504);
        let Some(b) = BUILT
            .with(|a| a[index])
            .filter(|b| b.serial == get::<u16>(hit, 52))
        else {
            return;
        };
        let channels = b.channels;
        let (native_flags, _) = channels.native();
        // 176AD0 queues the first ailment. Queue only distinct additional
        // ailments with the same buildup rule, once per collision.
        if !s.queued && get::<u8>(target, 29728) != 0 && get::<u8>(part, 8) < 8 {
            SAVED.with(|state| {
                if let Some(current) = state {
                    current.queued = true;
                }
            });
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
        if native_flags & ELEMENTS != 0 {
            let row = native!(0xbab60, target, u32::from(get::<u8>(part, 6)));
            if row == 0 {
                return;
            }
            let coeff = |g| get::<f32>(base, 0x1624b68 + 4 * g);
            *element *= channels.element_ratio(
                get(row, 3),
                if s.both {
                    [coeff(s.other_grade), coeff(s.grade)]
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
pub unsafe extern "C" fn affinity(_actor: u32, hit: u32, scratch: u32) -> f32 {
    let Some(s) = SAVED.with(|s| *s).filter(|s| s.hit == hit && s.weight > 0.) else {
        return 0.;
    };
    unsafe {
        let delta = s.stats[1] - get::<i16>(s.eq, 802);
        let rate = get::<i16>(scratch, 144).saturating_add(delta);
        put(scratch, 144, rate);
        let rng: unsafe extern "C" fn() -> u32 =
            core::mem::transmute(forge::mem::text_addr() + 0x27c8f8);
        put(scratch, 146, rng() as u16);
        s.weight
    }
}
