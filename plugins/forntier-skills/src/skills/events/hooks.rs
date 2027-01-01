//! GU 1.4. Each signature ends with the two displaced ARM instructions.
//! Earlier words check the surrounding branch without patching it.
use super::{Source, guard, ailment, blade, contact, hunter, player, stats};
use core::ffi::c_void;
use mhgu_sdk::combat::hit::extensions::{self, Subscriber};

unsafe extern "C" {
    fn skills_bow_charge();
    fn skills_bow_snapshot();
    static mut skills_bow_charge_resume: *const c_void;
    static mut skills_bow_snapshot_resume: *const c_void;
    fn skills_spirit_change();
    static mut skills_spirit_resume: *const c_void;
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
    fn skills_ammo_load();
    static mut skills_ammo_load_resume: *const c_void;
    fn skills_threshold();
    fn skills_stamina();
    fn skills_stamina_hud();
    static mut skills_stamina_hud_resume: *const c_void;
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

// These two queries must see the original caller. The gear plugin can
// change LR and the live register set, or return without calling GU.
// Preflight in place, then verify the final owner after all Forge inits.
fn lookup() -> Hook {
    Hook {
        source: Source::Resistance,
        site: 0x2864c4,
        signature: &[0xe30123c4, 0xe7900002],
        entry: skills_resistance as *const _,
        resume: &raw mut hunter::RESISTANCE,
    }
}

fn element() -> Hook {
    Hook {
        source: Source::ElementRow,
        site: 0x173944,
        signature: &[0xe1a00002, 0xe12fff1e],
        entry: ailment::skills_element as *const _,
        resume: &raw mut ailment::ELEMENT,
    }
}

impl Hook {
    unsafe fn check(&self, base: u32) -> bool {
        let len = self.signature.len();
        let start = base + self.site - (len as u32 - 2) * 4;
        let words = unsafe { core::slice::from_raw_parts(start as *const u32, len) };
        if words == self.signature || super::monster_compat::verified(self.site, words) {
            return true;
        }
        forge::log::prelude::warn!("skills: GU event signature mismatch at {:x}", self.site);
        false
    }

    unsafe fn attach(&self, base: u32) -> bool {
        unsafe {
            forge::sys::hook::forge_hook_create(
                (base + self.site) as *const _,
                self.entry,
                self.resume,
            );
            if self.resume.read().is_null() {
                forge::log::prelude::warn!("skills: GU event hook failed at {:x}", self.site);
                return false;
            }
        }
        true
    }
}

pub(super) unsafe fn finish(pending: u64) -> u64 {
    let base = forge::mem::text_addr();
    let mut ready = 0;
    for hook in [lookup(), element()] {
        let bit = hook.source.bit();
        if pending & bit != 0 && unsafe { hook.check(base) && hook.attach(base) } {
            ready |= bit;
        }
    }
    ready
}

pub(super) unsafe fn install() -> (u64, u64) {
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
        lookup(),
        Hook {
            source: Source::AmmoLoad,
            site: 0x2ad4f4,
            signature: &[0xe3a02dae, 0xe7b02002],
            entry: skills_ammo_load as *const _,
            resume: &raw mut skills_ammo_load_resume,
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
        element(),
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
        // 62DDE4 has already queried Dash via 2A3DC4. Only change the HUD
        // decision. The trampoline replays mov r1,#1 and cmp r0,#0 for BNE.
        Hook {
            source: Source::StaminaHud,
            site: 0x62df30,
            signature: &[0xe1a00005, 0xe1c670b0, 0xebf1d7a4, 0xe3a01001, 0xe3500000],
            entry: skills_stamina_hud as *const _,
            resume: &raw mut skills_stamina_hud_resume,
        },
        // GU 2A5C2C: push {r4,r5,fp,lr}, mov r5,r1. Signed cap delta in r1.
        Hook {
            source: Source::StaminaCap,
            site: 0x2a5c2c,
            signature: &[0xe92d4830, 0xe1a05001],
            entry: hunter::stamina_cap as *const _,
            resume: &raw mut hunter::STAMINA_CAP,
        },
        // Vtable +1284 inlines its own cap loss, bypassing 2A5C2C.
        // GU 2A59E0: push {r4-r6,lr}, vpush {d8-d9}.
        Hook {
            source: Source::Hunger,
            site: 0x2a59e0,
            signature: &[0xe92d4070, 0xed2d8b04],
            entry: hunter::hunger as *const _,
            resume: &raw mut hunter::HUNGER,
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
            // Enter only after the native prologue and its movw r0,#5060.
            // A water controller may already own the two entry words.
            site: 0x2a30a8,
            signature: &[0xe30103c4, 0xe1a05001, 0xe1a06004],
            entry: skills_spirit_change as *const _,
            resume: &raw mut skills_spirit_resume,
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
            // Ordinary arc after the first and second virtual charge queries.
            site: 0x11b4e48,
            signature: &[0xe1a00004, 0xe12fff31, 0xe1a08000, 0xe3a00024],
            entry: skills_bow_charge as *const _,
            resume: &raw mut skills_bow_charge_resume,
        },
        Hook {
            source: Source::BowSnapshot,
            site: 0x11b4ec4,
            signature: &[0xe1a00004, 0xe12fff31, 0xe5c50011, 0xe5c57012],
            entry: skills_bow_snapshot as *const _,
            resume: &raw mut skills_bow_snapshot_resume,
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
    // Each service replaces exactly one legacy site. A refused claim must
    // disable its source, never install an overlapping fallback detour.
    let mut managed = 0;
    if requested & Source::Contact.bit() != 0 && extensions::resolver_available() {
        managed |= Source::Contact.bit();
    }
    if requested & Source::PhysicalRow.bit() != 0 && extensions::available() {
        managed |= Source::PhysicalRow.bit();
    }
    let mut valid = 0;
    for hook in &sites {
        if requested & hook.source.bit() == 0 {
            continue;
        }
        if managed & hook.source.bit() != 0 {
            valid |= hook.source.bit();
            continue;
        }
        if unsafe { hook.check(base) } {
            valid |= hook.source.bit();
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
    let mut pending = 0;
    for hook in sites {
        let bit = hook.source.bit();
        if needed & bit == 0 {
            continue;
        }
        if managed & bit != 0 {
            let registered = match hook.source {
                Source::Contact => unsafe {
                    extensions::claim_resolver(contact::hunter_hit).is_some_and(|original| {
                        contact::RESUME = original as *const c_void;
                        true
                    })
                },
                Source::PhysicalRow => extensions::subscribe(&Subscriber {
                    id: u32::from_le_bytes(*b"FSK1"),
                    priority: 200,
                    physical: Some(ailment::physical),
                    ..Subscriber::default()
                }),
                _ => false,
            };
            if registered {
                ready |= bit;
            } else {
                forge::log::prelude::warn!("skills: SDK refused event for {:x}", hook.site);
                valid &= !bit;
                needed = super::requested(valid);
            }
            continue;
        }
        if matches!(hook.source, Source::Resistance | Source::ElementRow) && !crate::jewel_only() {
            pending |= bit;
            continue;
        }
        if unsafe { hook.attach(base) } {
            ready |= bit;
        } else {
            valid &= !bit;
            needed = super::requested(valid);
        }
        trace!("event hook site={:x} ready={}", hook.site, ready & bit != 0);
    }
    // The weapon host can own the same trampoline. An unavailable travel
    // service only drops the optional positional effect, never the E494 timer.
    let travel = Source::DrawnTravel.bit();
    if super::requested(ready | pending | travel) & travel != 0 {
        if unsafe { mhfz_sdk::flavor::travel::subscribe(Some(super::rates::drawn_travel), None) } {
            static WALK: mhfz_sdk::flavor::hammer::Movement =
                mhfz_sdk::flavor::hammer::Movement(super::rates::hammer_walk);
            if !unsafe { WALK.publish() } {
                forge::log::prelude::warn!("skills: duplicate HammerTravelV1");
            }
            ready |= travel;
        } else {
            forge::log::prelude::warn!("skills: shared travel unavailable at 281F00");
        }
    }
    (ready, pending & needed)
}
