//! Weapon day: tint the existing quest-row icon. No replacement texture.
use super::{combat::get, enabled, flavor, sigils};
use mhgu_sdk::{
    service,
    sync::Shared,
    weapon::style::{ServiceV4, movement},
};

// 634314 is the SDK's equipment/profile refresh. Follow GU's own active
// row update at 6343B8, after that refresh. Push {r4-r8,lr}; mov r4,r0
// precede our 6343C0 trampoline (E5940050 / E3500001).
core::arch::global_asm!(
    r#"
.syntax unified
.arm
.text
.align 2
.global enter_day_icon
.hidden enter_day_icon
.hidden pair_day_icon
enter_day_icon:
    mov r0,r4
    pop {r4-r8,lr}
    b pair_day_icon
.global next_day_icon
.hidden next_day_icon
next_day_icon:
    push {r4-r8,lr}
    mov r4,r0
    ldr ip,2f
1:  ldr pc,[pc,ip]
2:  .word saved_day_icon - (1b + 8)
    .pushsection .data
    .align 2
    .global saved_day_icon
    .hidden saved_day_icon
saved_day_icon: .word 0
    .popsection
"#,
    options(raw)
);

unsafe extern "C" {
    fn next_day_icon(panel: u32) -> u32;
}

#[derive(Clone, Copy)]
struct Tint {
    panel: u32,
    sprite: u32,
    base: u32,
    shown: u32,
    frame: f32,
}
// Only one local row. Saved addresses are identity checks, never dereferenced.
static LAST: Shared<Option<Tint>> = Shared::new(None);

fn active(actor: u32) -> bool {
    // kind also verifies local ownership, quest and the equipped registry key.
    let Some(weapon) = (unsafe { sigils::kind(actor) }) else {
        return false;
    };
    let (bit, id) = match weapon {
        0 => (flavor::GS_DAY, 10),
        11 => (flavor::BLADE_DAY, 11),
        7 => (flavor::LS_DAY, 12),
        8 => (flavor::AXE_DAY, 13),
        1 => (flavor::SNS_DAY, 14),
        9 => (flavor::GL_DAY, 15),
        16 => (flavor::MAGNET_DAY, 16),
        17 => (flavor::TONFA_DAY, 17),
        6 => (flavor::LBG_DAY, 19),
        2 => (flavor::HAMMER_DAY, 20),
        _ => return false,
    };
    if !enabled(bit) || unsafe { get::<u8>(actor, 5068) } & 4 != 0 {
        return false;
    }
    // The ordinary selected(u8) wrapper cannot express 0x10010/0x10011.
    let key = u32::from(weapon) | if weapon >= 16 { 0x10000 } else { 0 };
    unsafe {
        service::find_on_game_thread::<ServiceV4>(
            c"mhgu::StyleRegistryV4",
            u32::from_le_bytes(*b"SRG4"),
        )
    }
    .is_some_and(|api| (api.selected)(key) == id)
}

// Vita 81788950, case 0 -> 817B1ABC -> 81790534. The weapon frame and
// alpha stay constant, each channel approaches white over sixteen ticks.
fn pulse(color: u32, tick: u32) -> u32 {
    let weight = (tick & 31).abs_diff(16);
    let channel = |shift: u32| {
        let c = (color >> shift) & 255;
        (c + (255 - c) * weight / 16) << shift
    };
    (color & 0xff000000) | channel(0) | channel(8) | channel(16)
}

// Follow only the native atlas-4 part from 634124. Its node survives
// equipment texture changes by the SDK. Never touch the status overlays.
unsafe fn update(panel: u32) {
    unsafe {
        let text = forge::mem::text_addr();
        let layout = get::<u32>(panel, 36);
        let row = get::<u32>(panel, 84);
        let group = get::<u32>(panel, 88);
        if row > 1 || layout == 0 || group >= get::<u32>(layout, 664) {
            return;
        }
        let groups = get::<u32>(layout, 248);
        if groups == 0 {
            return;
        }
        let node = get::<u32>(groups, 4 * group);
        if node == 0 {
            return;
        }
        let nodes = get::<u32>(node, 216);
        if nodes == 0 {
            return;
        }
        let part = get::<u32>(text, 0x189fe2c + 32 * row);
        let sprite = get::<u32>(nodes, 4 * part);
        if sprite == 0 {
            return;
        }
        let current = get::<u32>(sprite, 164);
        let previous = LAST.with(|s| s.take_if(|v| v.panel == panel));
        if [168, 172, 176]
            .into_iter()
            .any(|at| get::<u32>(sprite, at) != current)
        {
            return;
        }
        let owned = previous.filter(|v| v.sprite == sprite && v.shown == current);
        let base = owned.map_or(current, |v| v.base);
        let manager = get::<u32>(text, 0x1885b58);
        let slot = get::<u32>(panel, 76);
        let actor = if manager != 0 && slot < 4 && get::<u32>(panel, 80) == 0 {
            get::<u32>(manager, 28 + 4 * slot)
        } else {
            0
        };
        let mut shown = base;
        if actor != 0 && active(actor) {
            let frame = owned.map_or(0., |v| v.frame);
            shown = pulse(base, (frame * 0.5) as u32);
            let frame = (frame + movement::scene_frames(actor).max(0.)) % 64.;
            LAST.with(|s| {
                *s = Some(Tint {
                    panel,
                    sprite,
                    base,
                    shown,
                    frame,
                })
            });
        }
        if shown != current {
            let tint: unsafe extern "C" fn(u32, u32, u32, u32) -> u32 =
                core::mem::transmute(text + 0x56e6fc);
            tint(panel, group, part, shown);
        }
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn pair_day_icon(panel: u32) -> u32 {
    unsafe {
        let result = next_day_icon(panel);
        if get::<u32>(panel, 108) == 2 {
            update(panel);
        }
        result
    }
}
