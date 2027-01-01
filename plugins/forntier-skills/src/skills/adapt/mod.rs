//! T184. E462/E463 are distinct roots. Only promotion overflow grants Q021.
use super::{
    MenuEntry, Skill, components, equipment,
    events::{Event, Source, Subscription},
};
use mhgu_sdk::weapon::style::hunter;

pub(super) const MENU: MenuEntry = MenuEntry {
    effect_id: 463,
    bit: 34,
    name: c"适应击",
    help: c"体力100以上时，比较斩、打、弹肉质。\r\n转换更有利时提高物理伤害，\r\n并追加对应的部位破坏类型。",
    sections: sections!(
        "原类型与折算后的其他肉质取高。\r\n保留原破坏类型，可追加切断。",
        "当前体力至少100，每次命中单独判断。\r\n低于100立即失效，回复后可再次发动。",
        "只影响自己的武器物理命中。\r\n固定伤害、属性和气绝值不变。"
    ),
};

const fn node<const E: u16>() -> Skill {
    Skill {
        system_id: 184,
        effect_id: E,
        children: &[],
        install: None,
        changed: None,
        events: Some(
            Subscription::active(
                &[
                    Source::Contact,
                    Source::PhysicalRow,
                    Source::ShotRow,
                    Source::DamageTotal,
                ],
                request::<E>,
            )
            .with_optional(Source::DamageRoll)
            .with_optional(Source::PartReport),
        ),
    }
}
pub(super) const ONE: Skill = node::<462>();
pub(super) const TWO: Skill = node::<463>();

#[derive(Clone, Copy)]
pub(super) struct Rule {
    actor: u32,
    weapon: usize,
    factor: f32,
    pub is_shot: bool,
}

unsafe fn request<const E: u16>(event: Event<'_>) {
    let Event::PhysicalRow { hit, adapt, .. } = event else {
        return;
    };
    unsafe {
        let c = hit.contact;
        let byte = |offset: u32| *((c + offset) as *const u8);
        let flags = *((c + 48) as *const u32);
        if byte(109) != 1 || matches!(byte(58), 29 | 66) || *((c + 56) as *const i16) <= 0 {
            return;
        }
        let (actor, is_shot) = match byte(16) {
            0 if flags & 0x20 != 0 => (*((c + 12) as *const u32), false),
            2 if byte(110) == 0 && flags & 0x18001 == 1 => (*((c + 112) as *const u32), true),
            _ => return,
        };
        if !components::local(actor)
            || !hunter::is_alive(actor)
            || (*((actor + 5078) as *const i16) < 100 && !super::direct::active(MENU.effect_id))
        {
            return;
        }
        let Some(weapon) = equipment::local_kind(actor).and_then(equipment::frontier_row) else {
            return;
        };
        if is_shot
            && !match weapon {
                1 | 5 => equipment::setup(actor, c, 42).is_some(),
                10 => equipment::setup(actor, c, 52)
                    .or_else(|| equipment::setup(actor, c, 53))
                    .is_some(),
                _ => false,
            }
        {
            return;
        }
        let col = if E == 462 {
            0
        } else if crate::menu::selected_rank(&MENU) + crate::menu::boost(18) > 2 {
            2
        } else {
            1
        };
        // PC 0x7A4 -> C7A6E0, three bytes per Frontier weapon.
        let rates = if matches!(weapon, 1 | 5 | 10) {
            [64, 72, 81]
        } else {
            [72, 81, 90]
        };
        adapt.set(Some(Rule {
            actor,
            weapon,
            factor: rates[col] as f32 / 100.,
            is_shot,
        }));
    }
}

// GU contact+64 flags are 2 cut, 1 blunt, 8 shot. The engine already
// credits the original type. Extra flags are scoped to one accepted strike.
#[derive(Clone, Copy)]
pub(super) struct Conversion {
    pub flags: u32,
    pub zone: u8,
}

impl Rule {
    // 816FCD00. Keep the original damage lane even when adding break types.
    // Route the selected row and its weight through GU's own 16DC6C.
    pub fn melee(
        self,
        zones: [u32; 3],
        weights: &mut [f32; 2],
        flags: u32,
    ) -> Option<([u32; 2], Conversion)> {
        let [cut, blunt, shot] = zones;
        let [a, b] = *weights;
        if !a.is_finite() || !b.is_finite() || a.max(b) <= 0. {
            return None;
        }
        let impact = b > a || (a == b && flags & 3 == 1 && self.weapon != 3);
        let (own, other, extra, channel) = if impact {
            (blunt, cut, 2, 1)
        } else {
            (cut, blunt, 1, 0)
        };
        let base = a.max(b);
        let native = own as f32 / 100. * (base / 100.);
        // 816FCD98..A2 applies the SnS modifier to blunt and shot, never cut.
        let multiplier = if self.weapon == 4 { 1.25 } else { 1. };
        // Lance's native secondary blunt coefficient becomes 100 before
        // the alternative-type penalty. Do not reduce an existing GU hit.
        let other_weight = if impact {
            1.
        } else if self.weapon == 3 {
            b.max(100.) / 100.
        } else {
            multiplier
        };
        let candidate = other as f32 / 100. * other_weight * self.factor;
        let projectile = shot as f32 / 100. * multiplier * self.factor;
        let best = candidate.max(projectile);
        if best < native {
            return None;
        }
        // 816FCE8C takes blunt only on a strict win over cut. 816FCEA2
        // and 816FD796 include shot on a tie with either winner.
        let mut added = if projectile == best { 8 } else { 0 };
        if candidate == best && (impact || candidate > native) {
            added |= extra;
        }
        if added == 0 {
            return None;
        }
        let conversion = Conversion {
            flags: added,
            zone: (best * 100.) as u8,
        };
        if best == native {
            return Some(([cut, blunt], conversion));
        }
        let (zone, weight) = if candidate >= projectile {
            (other, other_weight)
        } else {
            (shot, multiplier)
        };
        // Preserve the original lane. GU 178434 clears the native blunt
        // break flag when 16DC6C reports cut. Add the extra type later.
        *weights = [0.; 2];
        weights[channel] = weight * self.factor * 100.;
        let mut pair = [cut, blunt];
        pair[channel] = zone;
        Some((pair, conversion))
    }

    // 816FD98E compares before truncation. Tied alternatives both count.
    pub fn shot(self, zones: [u32; 3]) -> Option<Conversion> {
        let [cut, blunt, shot] = zones;
        let best = cut.max(blunt);
        let value = best as f32 * self.factor;
        (value > shot as f32).then_some(Conversion {
            flags: if cut == blunt {
                3
            } else if cut > blunt {
                2
            } else {
                1
            },
            zone: value as u8,
        })
    }

    #[cfg(skill_fx)]
    pub unsafe fn flash(self, hit: u32) {
        unsafe {
            let point = *((hit + 32) as *const [f32; 3]);
            impact(self.actor, &point);
            super::events::party::visuals::point(self.actor, 463, 8, point);
        }
    }
}

#[cfg(skill_fx)]
pub(super) static BANK: mhgu_sdk::weapon::style::particle::Bank =
    mhgu_sdk::weapon::style::particle::Bank::new_async(
        cr"effect\frontier_adapt\particles",
        include_bytes!("../../../target/skills-fx/adapt.bin"),
    );

#[cfg(skill_fx)]
pub(super) unsafe fn impact(actor: u32, point: &[f32; 3]) {
    use mhgu_sdk::weapon::style::particle;
    unsafe {
        if hunter::in_displayed_area(actor) && point.iter().all(|x| x.is_finite()) {
            BANK.emit(0, particle::Anchor::World(*point, 0));
        }
    }
}
