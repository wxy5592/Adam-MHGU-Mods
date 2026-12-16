//! GU 1.4. Each signature ends with the two displaced ARM instructions.
//! Earlier words check the surrounding branch without patching it.
use super::{Source, guard, ailment, blade, contact, hunter, player, stats};
use core::ffi::c_void;

unsafe extern "C" {
    fn skills_bow_charge();
    fn skills_bow_coating();
    static mut skills_bow_coating_resume: *const c_void;
    fn skills_melody_threshold();
    static mut skills_melody_resume: *const c_void;
    fn skills_guard_angle();
    fn skills_wyvern();
    fn skills_health();
    static mut skills_angle_resume: *const c_void;
    static mut skills_wyvern_resume: *const c_void;
    fn skills_resistance();
    fn skills_threshold();
    fn skills_stamina();
    fn skills_slash();
    fn skills_great_charge();
    static mut skills_great_charge_resume: *const c_void;
    static mut skills_slash_resume: *const c_void;
    static mut skills_stamina_resume: *const c_void;
    fn skills_critical();
    static mut skills_critical_resume: *const c_void;
    fn skills_rate();
    static mut skills_rate_resume: *const c_void;
    fn skills_send_stats();
    static mut skills_send_resume: *const c_void;
    fn skills_enter_guard();
    fn skills_guard_cost();
    static mut skills_cost_resume: *const c_void;
    fn skills_enter_valor();
    static mut skills_resume_guard: *const c_void;
    static mut skills_resume_valor: *const c_void;
    fn skills_body();
    static mut skills_body_resume: *const c_void;
    fn skills_adept();
    static mut skills_adept_resume: *const c_void;
}

struct Hook {
    source: Source,
    site: u32,
    signature: &'static [u32],
    entry: *const c_void,
    resume: *mut *const c_void,
}

pub(super) unsafe fn install() -> u64 {
    let sites = [
        Hook {
            source: Source::Contact,
            site: 0x176ad0,
            signature: &[0xe92d4ff0, 0xe24dd004],
            entry: contact::hunter_hit as *const _,
            resume: &raw mut contact::RESUME,
        },
        // After 2F0670 accepts a guard. Preserve GU's Just Guard branch.
        Hook {
            source: Source::Guard,
            site: 0x2ee5b8,
            signature: &[0xeb00082f, 0xe3500001, 0x1a00004b, 0xe5dd001b, 0xe3500000],
            entry: skills_enter_guard as *const _,
            resume: &raw mut skills_resume_guard,
        },
        // Command 71, vtable+1784 separates dual blades from sheathing.
        Hook {
            source: Source::Valor,
            site: 0x2ee9c4,
            signature: &[0xe59016f8, 0xe1a00009, 0xe12fff31, 0xe3a05000, 0xe3500000],
            entry: skills_enter_valor as *const _,
            resume: &raw mut skills_resume_valor,
        },
        Hook {
            source: Source::CollisionEnd,
            site: 0x17c11c,
            signature: &[0xe92d4830, 0xe3021850],
            entry: hunter::collision_end as *const _,
            resume: &raw mut hunter::END,
        },
        Hook {
            source: Source::CollisionStart,
            site: 0x17260c,
            signature: &[0xe92d4ff0, 0xe24dd0e4],
            entry: hunter::collision as *const _,
            resume: &raw mut hunter::PASS,
        },
        Hook {
            source: Source::Incoming,
            site: 0x16bea0,
            signature: &[0xeb003317, 0xe5d80001, 0xe3a01902],
            entry: skills_body as *const _,
            resume: &raw mut skills_body_resume,
        },
        Hook {
            source: Source::Unguarded,
            site: 0x2f0f04,
            signature: &[0xe92d4ff0, 0xe24dd00c],
            entry: hunter::hurt as *const _,
            resume: &raw mut hunter::HURT,
        },
        Hook {
            source: Source::Roar,
            site: 0x2f1918,
            signature: &[0xe92d48f0, 0xe24dd008],
            entry: hunter::roar as *const _,
            resume: &raw mut hunter::ROAR,
        },
        // GU skill lookup. The trampoline continues at 2864CC, before the
        // add r0,#4 and tail branch to E0DA0. Keep 2864D4 (food) untouched.
        Hook {
            source: Source::Resistance,
            site: 0x2864c4,
            signature: &[0xe30123c4, 0xe7900002],
            entry: skills_resistance as *const _,
            resume: &raw mut hunter::RESISTANCE,
        },
        Hook {
            source: Source::Adept,
            site: 0x2eecc4,
            signature: &[0xebfffc1b, 0xe3500001, 0x1afffec1, 0xe5990000, 0xe5901168],
            entry: skills_adept as *const _,
            resume: &raw mut skills_adept_resume,
        },
        Hook {
            source: Source::HandAttack,
            site: 0x2b76cc,
            signature: &[0xe92d4ff0, 0xe24dd01c],
            entry: player::attack as *const _,
            resume: &raw mut player::ATTACK,
        },
        Hook {
            source: Source::SendStats,
            site: 0x203c44,
            signature: &[0xe1c620f0, 0xe28d2008, 0xe3a03010],
            entry: skills_send_stats as *const _,
            resume: &raw mut skills_send_resume,
        },
        Hook {
            source: Source::ReceiveStats,
            site: 0x203c68,
            signature: &[0xe92d4070, 0xe1a05001],
            entry: player::receive as *const _,
            resume: &raw mut player::RECEIVE,
        },
        Hook {
            source: Source::MotionRate,
            site: 0x29bf34,
            signature: &[0xe30104b0, 0xe0840000],
            entry: skills_rate as *const _,
            resume: &raw mut skills_rate_resume,
        },
        Hook {
            source: Source::Health,
            site: 0x2f0c9c,
            signature: &[0xe92d47f0, 0xe1a07002],
            entry: skills_health as *const _,
            resume: &raw mut hunter::HEALTH,
        },
        Hook {
            source: Source::Equipment,
            site: 0xe0da0,
            signature: &[0xe5900188, 0xe3500000],
            entry: blade::skills_equipment as *const _,
            resume: &raw mut blade::EQUIPMENT,
        },
        Hook {
            source: Source::Sharpness,
            site: 0x2ad2d8,
            signature: &[0xe1a00004, 0xe3a01059],
            entry: blade::skills_wear as *const _,
            resume: &raw mut blade::skills_wear_resume,
        },
        Hook {
            source: Source::AttributeRoll,
            site: 0x2acfb8,
            signature: &[0xe92d47f0, 0xe59d9020],
            entry: ailment::roll as *const _,
            resume: &raw mut ailment::ROLL,
        },
        Hook {
            source: Source::PhysicalRow,
            site: 0x16dc80,
            signature: &[0xe1a05001, 0xe5d20000, 0xe5d21001, 0xeeb08a40, 0xeeb09a60],
            entry: ailment::skills_row as *const _,
            resume: &raw mut ailment::skills_row_resume,
        },
        Hook {
            source: Source::DamageTotal,
            site: 0x177554,
            signature: &[0xe3011051, 0xe6bfb070],
            entry: ailment::skills_damage as *const _,
            resume: &raw mut ailment::skills_damage_resume,
        },
        Hook {
            source: Source::ShotRow,
            site: 0x1786a4,
            signature: &[0xe5d00002, 0xe59d9028, 0xee000a10],
            entry: ailment::skills_shot as *const _,
            resume: &raw mut ailment::skills_shot_resume,
        },
        // After GU has committed all part deltas. Leave 9D6F8 to observers.
        Hook {
            source: Source::PartReport,
            site: 0x9d89c,
            signature: &[0xe6bf0076, 0xecbd8b02],
            entry: ailment::skills_report as *const _,
            resume: &raw mut ailment::skills_report_resume,
        },
        // 178A68 branches to 178AEC. Keep both the alternate 2x path and SDK entry intact.
        Hook {
            source: Source::Critical,
            site: 0x178af4,
            signature: &[0xed868a00, 0xe3a00002, 0xe5c40054, 0xecbd8b02, 0xe8bd81f0],
            entry: skills_critical as *const _,
            resume: &raw mut skills_critical_resume,
        },
        // GU passes the BDD row to 17885C in r3. Preserve both stacked arguments.
        Hook {
            source: Source::DamageRoll,
            site: 0x1770ac,
            signature: &[0xe1a02009, 0xe1a0300b, 0xe58d5000, 0xe58d0004],
            entry: ailment::skills_damage_roll as *const _,
            resume: &raw mut ailment::skills_damage_roll_resume,
        },
        // GU 2A5CBC: vmov s2,r1; movw r2,#5088. Preserve the float
        // comparison and its result via the original trampoline.
        Hook {
            source: Source::EvadeThreshold,
            site: 0x2a5cbc,
            signature: &[0xee011a10, 0xe30123e0],
            entry: skills_threshold as *const _,
            resume: &raw mut hunter::THRESHOLD,
        },
        // GU's complete two-word elemental hitzone accessor. The hook
        // implements the identity return itself when no adjustment applies.
        Hook {
            source: Source::ElementRow,
            site: 0x173944,
            signature: &[0xe1a00002, 0xe12fff1e],
            entry: ailment::skills_element as *const _,
            resume: &raw mut ailment::ELEMENT,
        },
        // Native gate, policy and command 77 have already run. Intercept
        // only the remaining recoil/cost path, before virtual +1424.
        Hook {
            source: Source::GuardCost,
            site: 0x2f0888,
            signature: &[0xe3580002, 0x32888001, 0xe3030214, 0xe1a01008],
            entry: skills_guard_cost as *const _,
            resume: &raw mut skills_cost_resume,
        },
        Hook {
            source: Source::StaminaLoss,
            site: 0x2a3e50,
            signature: &[0xe1a00004, 0xe8bd8830, 0xe92d4830, 0xed2d8b02],
            entry: skills_stamina as *const _,
            resume: &raw mut skills_stamina_resume,
        },
        Hook {
            source: Source::GuardAngle,
            site: 0x2f2d68,
            signature: &[0xe3500001, 0x1a000035, 0xe5d60000, 0xe3100040],
            entry: skills_guard_angle as *const _,
            resume: &raw mut skills_angle_resume,
        },
        Hook {
            source: Source::GuardPower,
            site: 0x2f4a2c,
            signature: &[0xe92d4830, 0xe24dd008],
            entry: guard::power as *const _,
            resume: &raw mut guard::POWER,
        },
        Hook {
            source: Source::Wyvern,
            site: 0x11b0a44,
            signature: &[0xee200a01, 0xed850a00, 0xe303032c, 0xe1a01004],
            entry: skills_wyvern as *const _,
            resume: &raw mut skills_wyvern_resume,
        },
        Hook {
            source: Source::Stun,
            site: 0x2f42d0,
            signature: &[0xe92d4070, 0xed2d8b02],
            entry: hunter::skills_stun as *const _,
            resume: &raw mut hunter::skills_stun_resume,
        },
        Hook {
            source: Source::SlashGauge,
            site: 0x11a7968,
            signature: &[0xe92d4010, 0xed2d8b02],
            entry: skills_slash as *const _,
            resume: &raw mut skills_slash_resume,
        },
        Hook {
            source: Source::GreatCharge,
            site: 0x11681dc,
            signature: &[0xe92d4830, 0xed2d8b02],
            entry: skills_great_charge as *const _,
            resume: &raw mut skills_great_charge_resume,
        },
        Hook {
            source: Source::SpiritThreshold,
            site: 0x2a3054,
            signature: &[0xe92d4800, 0xe1a0e000],
            entry: hunter::spirit_threshold as *const _,
            resume: &raw mut hunter::SPIRIT_THRESHOLD,
        },
        Hook {
            source: Source::SpiritLoss,
            site: 0x2a309c,
            signature: &[0xe92d4070, 0xe1a04000],
            entry: hunter::spirit_change as *const _,
            resume: &raw mut hunter::SPIRIT_CHANGE,
        },
        Hook {
            source: Source::LanceStep,
            site: 0x1177160,
            signature: &[0xe3510002, 0xc12fff1e],
            entry: hunter::lance_step as *const _,
            resume: &raw mut hunter::LANCE_STEP,
        },
        Hook {
            source: Source::BowCharge,
            site: 0x11b88cc,
            signature: &[0xe92d4830, 0xed2d8b02],
            entry: skills_bow_charge as *const _,
            resume: &raw mut super::bow::CHARGE,
        },
        Hook {
            source: Source::BowCoating,
            site: 0x11b7c24,
            signature: &[0xe1a07004, 0xe5b71048],
            entry: skills_bow_coating as *const _,
            resume: &raw mut skills_bow_coating_resume,
        },
        // GU has already loaded the actual countdown and the 90.0 threshold.
        // Replay vcmpe s0,s2 and vmrs APSR_nzcv,FPSCR for the original BHI.
        Hook {
            source: Source::MelodyThreshold,
            site: 0x11c4d70,
            signature: &[0xed980a00, 0xed9f1afe, 0xeeb40ac1, 0xeef1fa10],
            entry: skills_melody_threshold as *const _,
            resume: &raw mut skills_melody_resume,
        },
    ];
    let base = forge::mem::text_addr();
    let requested = super::requested(u64::MAX);
    let mut valid = 0;
    for hook in &sites {
        if requested & hook.source.bit() == 0 {
            continue;
        }
        let len = hook.signature.len();
        let start = base + hook.site - (len as u32 - 2) * 4;
        if unsafe { core::slice::from_raw_parts(start as *const u32, len) } == hook.signature {
            valid |= hook.source.bit();
        } else {
            forge::log::prelude::warn!("skills: GU event signature mismatch at {:x}", hook.site);
        }
    }

    // Adam owns E3FF8. Never install a second detour when balance registered first.
    let stats_bit = Source::Stats.bit();
    let mut ready = 0;
    if super::requested(valid | stats_bit) & stats_bit != 0 {
        if adam_sdk::stats::register_skill(stats::stats) {
            valid |= stats_bit;
            ready |= stats_bit;
        } else {
            forge::log::prelude::warn!("skills: Adam Stats unavailable at E3FF8");
        }
    }
    let mut needed = super::requested(valid);
    for hook in sites {
        let bit = hook.source.bit();
        if needed & bit == 0 {
            continue;
        }
        unsafe {
            forge::sys::hook::forge_hook_create(
                (base + hook.site) as *const _,
                hook.entry,
                hook.resume,
            );
            if hook.resume.read().is_null() {
                forge::log::prelude::warn!("skills: GU event hook failed at {:x}", hook.site);
                valid &= !bit;
                needed = super::requested(valid);
            } else {
                ready |= bit;
            }
        }
        trace!("event hook site={:x} ready={}", hook.site, ready & bit != 0);
    }
    // The weapon host can own the same trampoline. An unavailable travel
    // service only drops the optional positional effect, never the E494 timer.
    let travel = Source::DrawnTravel.bit();
    if super::requested(ready | travel) & travel != 0 {
        if unsafe { mhfz_sdk::flavor::travel::subscribe(Some(super::rates::drawn_travel), None) } {
            ready |= travel;
        } else {
            forge::log::prelude::warn!("skills: shared travel unavailable at 281F00");
        }
    }
    ready
}
