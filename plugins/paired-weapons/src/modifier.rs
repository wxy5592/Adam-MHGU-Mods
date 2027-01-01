//! Independent GU hooks. Never patch an SDK, load a second runtime or
//! require a particular NRO address. The weapon registry is queried only on the game thread.
use super::*;
use combat::{get, put};
use core::ffi::c_void;
use core::sync::atomic::{AtomicBool, Ordering};
use mhgu_sdk::combat::hit::extensions::{self, PhysicalInput, Resolution, Subscriber};
use mhgu_sdk::weapon::{EquippedWeapon, style::hunter};
core::arch::global_asm!(
    include_str!("bridges.S"),
    include_str!("physical_input.S"),
    options(raw)
);
static HUNT: Shared<Option<(u32, u32, u32)>> = Shared::new(None);

// Only the first two ARM words are needed. Do not treat the rest of
// a V9 table as the V8 Service, or retain pointers across game threads.
#[repr(C)]
struct RegistryV9Prefix {
    _register: usize,
    equipped: Option<extern "C" fn() -> u32>,
}

unsafe fn identify(eq: u32) -> Option<u32> {
    if eq == 0 {
        return None;
    }
    unsafe {
        // Expanded hunters may own a private copy with a Great Sword
        // category, so the character registry must be checked at quest start.
        let raw = get::<u8>(eq, 1236);
        if raw == 0 || get::<u32>(forge::mem::text_addr(), 0x1885b58) + 124 == eq {
            if let Some(reg) = mhgu_sdk::service::find_on_game_thread::<RegistryV9Prefix>(
                c"mhgu::WeaponRegistryV9",
                u32::from_le_bytes(*b"WPN9"),
            ) {
                let kind = (reg.equipped?)();
                if (0x10010..=0x1ffff).contains(&kind) {
                    return (kind == TONFA).then_some(TONFA);
                }
            } else if let Some(reg) = registry::WeaponRegistry::current() {
                if let Some(EquippedWeapon::Custom(id)) = reg.equipped() {
                    return (id.get() == 17).then_some(TONFA);
                }
            } else if !mhgu_sdk::service::on_game_thread() {
                return None;
            }
        }
        (raw == DB as u8).then_some(DB)
    }
}
unsafe fn local(actor: u32) -> Option<u32> {
    unsafe {
        if actor == 0 || hunter::local() != Some(actor) || !hunter::is_quest(actor) {
            return None;
        }
        let eq = get(actor, 5060);
        if let Some((_, _, kind)) = HUNT.with(|h| *h).filter(|&(a, e, _)| a == actor && e == eq) {
            return Some(kind);
        }
        identify(eq)
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn pair_start(actor: u32) {
    unsafe {
        if hunter::local() != Some(actor) {
            return;
        }
        HUNT.with(|h| *h = None);
        combat::clear();
        // 29B8D4 follows GU's equipment rebuild. Do not wait for movement.
        if hunter::equipped_weapon(actor) == Some(9) && hunter::is_quest(actor) {
            sigil_loadout::update(actor, Some(9));
        }
        if let Some(kind) = local(actor) {
            HUNT.with(|h| *h = Some((actor, get(actor, 5060), kind)));
            combat::start(actor, kind);
        }
    }
}
#[unsafe(no_mangle)]
extern "C" fn pair_leave(actor: u32) {
    HUNT.with(|h| {
        h.take_if(|v| v.0 == actor);
    });
    sigils::leave(actor);
    combat::leave(actor);
}

unsafe extern "C" {
    fn next_grid(panel: u32) -> u32;
    fn next_confirm(owner: u32) -> u32;
    fn next_debit(actor: u32, amount: i32, fixed: u32) -> u32;
    fn next_collide(manager: u32, hit: u32, target: u32) -> u32;
    fn next_critical(m: u32, h: u32, t: u32, p: u32, a: u32, out: *mut f32) -> u32;
    fn next_primary(
        m: u32,
        h: u32,
        t: u32,
        p: u32,
        q: u32,
        a: u32,
        f: *mut f32,
        e: *mut f32,
    ) -> u32;
    fn next_alternate(
        m: u32,
        h: u32,
        t: u32,
        p: u32,
        q: u32,
        a: u32,
        f: *mut f32,
        e: *mut f32,
    ) -> u32;
    fn next_details(panel: u32, record: u32, other: u32) -> u32;
    fn next_mesh(part: u32, args: *const [u32; 10]) -> u32;
    fn mhgu_modifier_physical();
}
#[unsafe(no_mangle)]
unsafe extern "C" fn pair_debit(actor: u32, amount: i32, fixed: u32) -> u32 {
    unsafe {
        let Some(kind) = local(actor) else {
            return next_debit(actor, amount, fixed);
        };
        let before = get(actor, 10100);
        if kind == DB {
            combat::reconcile(actor, before);
        }
        if combat::wear(actor, kind, amount, fixed) {
            return 0;
        }
        let result = next_debit(actor, amount, fixed);
        combat::changed(actor, kind, before, get(actor, 10100), amount);
        result
    }
}
unsafe fn contact(hit: u32, f: impl FnOnce() -> u32) -> u32 {
    unsafe {
        if hit == 0 || get::<u8>(hit, 16) != 0 {
            return f();
        }
        let actor = get(hit, 12);
        let Some(kind) = local(actor) else {
            return sigils::with_stun(actor, hit, f);
        };
        combat::contact(actor, kind, hit, true);
        let result = sigils::with_stun(actor, hit, f);
        combat::contact(actor, kind, hit, false);
        result
    }
}
#[unsafe(no_mangle)]
unsafe extern "C" fn pair_collide(m: u32, h: u32, t: u32) -> u32 {
    unsafe {
        if h != 0 && t != 0 && get::<u8>(h, 16) == 2 {
            return light_day::with_shot(h, || next_collide(m, h, t));
        }
        contact(h, || {
            if h == 0 || get::<u8>(h, 16) != 0 {
                return next_collide(m, h, t);
            }
            azure::with_cost(get(h, 12), h, || {
                sigil_drill::with_hit(m, h, t, || next_collide(m, h, t))
            })
        })
    }
}
#[unsafe(no_mangle)]
unsafe extern "C" fn pair_critical(m: u32, h: u32, t: u32, p: u32, a: u32, out: *mut f32) -> u32 {
    unsafe {
        let result = next_critical(m, h, t, p, a, out);
        if h != 0 && !out.is_null() && local(a) == Some(DB) {
            let mut copy = get::<[u32; 46]>(h, 0);
            let scratch = copy.as_mut_ptr() as u32;
            let w = combat::affinity(a, h, scratch);
            if w > 0. && w <= 1. {
                let mut extra = 1.;
                next_critical(m, scratch, t, p, a, &mut extra);
                *out += w * (extra - *out);
            }
        }
        result
    }
}
macro_rules! factor {
    ($name:ident,$next:ident) => {
        #[unsafe(no_mangle)]
        unsafe extern "C" fn $name(
            m: u32,
            h: u32,
            t: u32,
            p: u32,
            q: u32,
            a: u32,
            f: *mut f32,
            e: *mut f32,
        ) -> u32 {
            unsafe {
                super::sigil_crystal::snapshot(a, h);
                let result = $next(m, h, t, p, q, a, f, e);
                if local(a) == Some(DB) {
                    combat::factors(a, h, t, p, q, f, e);
                }
                result
            }
        }
    };
}
factor!(pair_primary, next_primary);
factor!(pair_alternate, next_alternate);
#[unsafe(no_mangle)]
unsafe extern "C" fn pair_details(panel: u32, record: u32, other: u32) -> u32 {
    unsafe { equipment::detail::draw(panel, record, other, next_details) }
}
#[unsafe(no_mangle)]
unsafe extern "C" fn pair_mesh(part: u32, args: *const [u32; 10]) -> u32 {
    unsafe {
        if part != 0 && !args.is_null() {
            let actor = get::<u32>(part, 48);
            if hunter::local() == Some(actor)
                && get::<u32>(actor, 5064) <= 1
                && let Some(mesh) = equipment::mesh(part, (*args)[0], (*args)[4])
            {
                let mut copy = *args;
                copy[4] = mesh;
                return next_mesh(part, &copy);
            }
        }
        next_mesh(part, args)
    }
}
#[unsafe(no_mangle)]
unsafe extern "C" fn pair_grid(panel: u32) -> u32 {
    unsafe {
        let result = next_grid(panel);
        equipment::shade(panel);
        result
    }
}
#[unsafe(no_mangle)]
unsafe extern "C" fn pair_confirm(owner: u32) -> u32 {
    if unsafe { equipment::intercept(owner) } {
        return 1;
    }
    unsafe { next_confirm(owner) }
}
// The dispatcher supplies the monster directly. Match the native DTT gate
// used by Monster::part_has_cut_break without scanning unrelated roster slots.
unsafe fn accepts_cut(target: u32, part: u8) -> bool {
    unsafe {
        let status = get::<u32>(target, 5160);
        let tune = get::<u32>(target, 30188);
        if status == 0 || tune == 0 || part >= 8 {
            return false;
        }
        let rows = get::<u32>(tune, 104);
        if rows == 0 {
            return false;
        }
        let row = rows + 10 * u32::from(part);
        let stage = get::<u8>(status, 957 + 12 * u32::from(part));
        get::<u16>(row, 0) != 0
            && get::<u16>(row, 2) > u16::from(stage)
            && (get::<u8>(row, 4) == 1 || get::<u8>(row, 5) == 1)
    }
}
enum PhysicalChange {
    CutBonus(u8),
    Inverted(u8),
}

// Both SDK generations use the same local, weapon, HTS and DTT checks.
unsafe fn physical_change(
    scene: u32,
    hit: u32,
    target: u32,
    part: u32,
    actor: u32,
) -> Option<PhysicalChange> {
    unsafe {
        if [scene, hit, target, part, actor].contains(&0) {
            return None;
        }
        // Vita 816FA248 adds parameter 46 only to the slash hitzone.
        // MCU1 checks the controller's day flag, including remote attacks.
        if components::active(flavor::component::DAY)
            && matches!(hit.wrapping_sub(actor), 12320 | 12504)
            && get::<u32>(hit, 12) == actor
            && get::<u8>(hit, 16) == 0
            && get::<u32>(hit, 64) & 3 == 2
            && get::<u8>(part, 8) < 8
        {
            let bonus = flavor::magnet_cut(actor, get(hit, 132));
            if bonus != 0 && accepts_cut(target, get(part, 8)) {
                return Some(PhysicalChange::CutBonus(bonus.min(255) as u8));
            }
        }
        if !enabled(flavor::INVERSION) || local(actor) != Some(TONFA) {
            return None;
        }
        inversion::blunt(scene, hit, target, part, actor).map(PhysicalChange::Inverted)
    }
}

unsafe extern "C" fn physical(resolution: &Resolution, input: &mut PhysicalInput) {
    let ctx = resolution.context;
    let change = unsafe {
        physical_change(
            resolution.manager,
            ctx.hit,
            ctx.target,
            resolution.part,
            ctx.actor,
        )
    };
    match change {
        Some(PhysicalChange::CutBonus(bonus)) => {
            input.cut += u32::from(bonus).min(255u32.saturating_sub(input.cut));
        }
        Some(PhysicalChange::Inverted(value)) => {
            input.blunt = u32::from(value);
            input.blunt_weight = input.cut_weight.max(input.blunt_weight);
            input.cut_weight = 0.;
        }
        None => (),
    }
}

// Only a ready standard SDK without HXE1 uses the old ARM bridge. Register
// once for both features even when their NROs arrive before the SDK.
fn request_physical() {
    static QUEUED: AtomicBool = AtomicBool::new(false);
    if !QUEUED.swap(true, Ordering::Relaxed) {
        mhgu_sdk::scene::when_ready(install_physical);
    }
}

extern "C" fn install_physical() {
    if extensions::available() {
        if !extensions::subscribe(&Subscriber {
            id: u32::from_le_bytes(*b"AWPH"),
            priority: 100,
            physical: Some(physical),
            ..Subscriber::default()
        }) {
            forge::log::prelude::warn!("paired-weapons: HXE1 subscription rejected");
        }
        return;
    }
    unsafe {
        let base = forge::mem::text_addr();
        if matches(0x1781e4, [0xe5d80006, 0xe58d5000]) && get::<u32>(base, 0x1781f4) == 0xebffd69c {
            forge::sys::hook::forge_hook_create(
                (base + 0x1781e4) as *const _,
                mhgu_modifier_physical as *const _,
                &raw mut RESUME,
            );
        }
        if RESUME.is_null() {
            forge::log::prelude::warn!("paired-weapons: legacy physical input unavailable");
        }
    }
}

static mut RESUME: *const c_void = core::ptr::null();
#[unsafe(no_mangle)]
unsafe extern "C" fn mhgu_resume_physical() -> *const c_void {
    unsafe { RESUME }
}
#[unsafe(no_mangle)]
unsafe extern "C" fn mhgu_prepare_physical(
    scene: u32,
    hit: u32,
    target: u32,
    part: u32,
    actor: u32,
    row: u32,
    out: u32,
) -> u32 {
    if row == 0 || out == 0 {
        return 0;
    }
    unsafe {
        match physical_change(scene, hit, target, part, actor) {
            Some(PhysicalChange::CutBonus(bonus)) => {
                put(
                    out,
                    0,
                    [get::<u8>(row, 0).saturating_add(bonus), get::<u8>(row, 1)],
                );
                2
            }
            Some(PhysicalChange::Inverted(value)) => {
                put(out, 0, [get::<u8>(row, 0), value]);
                1
            }
            None => 0,
        }
    }
}
fn matches(site: u32, expected: [u32; 2]) -> bool {
    unsafe { get::<[u32; 2]>(forge::mem::text_addr(), site) == expected }
}

macro_rules! group {
    ($(($site:expr,$entry:ident,$saved:ident,$a:expr,$b:expr)),+) => {'install: {
        $(unsafe extern "C" {fn $entry(); static mut $saved:*const c_void;})+
        if !($((unsafe { !$saved.is_null() } || matches($site,[$a,$b])))&&+){
            forge::log::prelude::warn!("paired-weapons: incompatible GU instruction; skipping affected hooks");
            break 'install false;
        }
        let base = forge::mem::text_addr();
        $(unsafe{
            if $saved.is_null() {
                forge::sys::hook::forge_hook_create((base+$site) as *const _,$entry as *const _,&raw mut $saved);
            }
            if $saved.is_null() {
                forge::log::prelude::warn!(concat!("paired-weapons: hook failed at ", stringify!($site)));
                break 'install false;
            }
        })+
        true
    }}
}

// Both HID1 and sigils can arrive first. Reuse the same saved trampoline.
pub(super) fn install_travel() -> bool {
    let ready = unsafe { flavor::travel::subscribe(None, Some(&sigils::TRAVEL)) };
    if !ready {
        forge::log::prelude::warn!("paired-weapons: shared travel unavailable at 281F00");
    }
    ready
}

// HXE1 before excludes projectiles. Share the existing 16C0C8 bridge
// with sigils, dual wield and tonfa, even for a day-only installation.
pub(super) fn install_light_day() -> bool {
    group!((0x16c0c8, enter_collide, saved_collide, 0xe24ddf53, 0xe7c3d01f))
        && unsafe { light_day::publish() }
}

pub(crate) fn install_details() -> bool {
    group!((
        0x57f558,
        enter_details,
        saved_details,
        0xe596004c,
        0xe3500000
    ))
}

pub fn install(index: usize) -> bool {
    use flavor::component::{DAY, DUAL, SIGILS, TONFA};
    if index == DAY {
        request_physical();
        group!((
            0x6343c0,
            enter_day_icon,
            saved_day_icon,
            0xe5940050,
            0xe3500001
        ));
        return true;
    }
    if !group!(
        (0x29b8d4, enter_start, saved_start, 0xe1a00004, 0xe3a01000),
        (0x27a864, enter_leave, saved_leave, 0xe3021384, 0xe3a05000),
        (
            0x16c0c8,
            enter_collide,
            saved_collide,
            0xe24ddf53,
            0xe7c3d01f
        )
    ) {
        return false;
    }
    if matches!(index, DUAL | TONFA)
        && !group!((0x2ad290, enter_debit, saved_debit, 0xe1a05001, 0xe1a04000))
    {
        return false;
    }
    if index == TONFA {
        request_physical();
        return true;
    }
    if !group!(
        (
            0x178038,
            enter_primary,
            saved_primary,
            0xed2d8b08,
            0xe24dd020
        ),
        (
            0x1748b0,
            enter_alternate,
            saved_alternate,
            0xed2d8b04,
            0xe24dd018
        )
    ) {
        return false;
    }
    install_details();
    if index == DUAL {
        if !group!(
            (
                0x178864,
                enter_critical,
                saved_critical,
                0xe1a04001,
                0xe5d40032
            ),
            (0x5b91e8, enter_grid, saved_grid, 0xe1a0b000, 0xe59b0058),
            (0x307f20, enter_mesh, saved_mesh, 0xe1a05001, 0xe5946030),
            (
                0x71808c,
                enter_confirm,
                saved_confirm,
                0xe3a04001,
                0xe5950058
            )
        ) {
            return false;
        }
        return true;
    }
    if index != SIGILS {
        return false;
    }
    group!((0x38aaf8, enter_reward, saved_reward, 0xe1a05000, 0xe3550000));
    group!((
        0x177508,
        enter_crystal,
        saved_crystal,
        0xeef1fa10,
        0xeeb50ac0
    ));
    if group!((
        0x47b5a0,
        enter_cut_arc,
        saved_cut_arc,
        0xe92d4bf0,
        0xed2d8b02
    )) {
        sigil_cut_arc::ready();
    }
    let sigil_ready = group!((0x2b76d4, enter_sigil, saved_sigil, 0xe1a04003, 0xe1a08002));
    if sigil_ready {
        group!((0x119aa68, enter_fade, saved_fade, 0xe1a04000, 0xe1a05001));
    }
    let travel_ready = install_travel();
    group!((0x2e0874, enter_carve, saved_carve, 0xe1a03006, 0xe58d0000));
    group!((
        0x2b8f98,
        enter_balloon,
        saved_balloon,
        0xe7f50000,
        0xe3100010
    ));
    group!((
        0x3015f0,
        enter_ballista,
        saved_ballista,
        0xe1a06001,
        0xe59d1020
    ));
    // A spread conversion needs the projectile parameters and the zone reader.
    if group!(
        (
            0x470e70,
            enter_scatter,
            saved_scatter,
            0xe92d48f0,
            0xed2d8b06
        ),
        (
            0x178684,
            enter_scatter_zone,
            saved_scatter_zone,
            0xe5d41030,
            0xe59d702c
        ),
        (
            0x4a30dc,
            enter_scatter_int,
            saved_scatter_int,
            0xe92d4830,
            0xe1a04001
        ),
        (
            0x4a3164,
            enter_scatter_float,
            saved_scatter_float,
            0xe92d4830,
            0xe1a04001
        )
    ) {
        sigil_shells::ready();
    }
    // Travel retires peer snapshots and attached flames. Never publish a
    // reach modifier that cannot expire when this callback is occupied.
    if travel_ready
        && group!(
            (0x169704, enter_azure, saved_azure, 0xe24dd040, 0xe7c3d01f),
            (
                0x200510,
                enter_azure_send,
                saved_azure_send,
                0xe5941024,
                0xe3a00d41
            ),
            (
                0x1ffffc,
                enter_azure_receive,
                saved_azure_receive,
                0xe1a04001,
                0xe3a01d52
            )
        )
    {
        azure::ready();
        if sigil_ready {
            sigil_drill::ready();
            sns_wave::publish();
        }
    }
    true
}
