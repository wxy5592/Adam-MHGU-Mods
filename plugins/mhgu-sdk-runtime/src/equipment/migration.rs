//! Opt-in, one-hop renumbering of existing SDK instances only. GU bank rows and
//! overflow records have a separate identity and are never interpreted as IDs.
use super::inventory::StoredWeapon;
use alloc::collections::{BTreeMap, BTreeSet};
use mhgu_sdk::weapon::EquipmentId;
use serde::Deserialize;

#[derive(Clone, Copy, Debug, Deserialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
pub(crate) struct Migration {
    pub weapon: u16,
    pub from: u16,
    pub to: u16,
}

struct Rules {
    // Keep tombstones so a third declaration cannot revive a conflicting pair.
    sources: BTreeMap<u16, Option<Migration>>,
    targets: BTreeSet<u16>,
}

impl Rules {
    const fn new() -> Self {
        Self {
            sources: BTreeMap::new(),
            targets: BTreeSet::new(),
        }
    }

    fn add(&mut self, rule: Migration) -> bool {
        let valid = !matches!(rule.weapon, 5 | 15)
            && EquipmentId::is_custom(rule.from)
            && EquipmentId::is_custom(rule.to)
            && rule.from != rule.to;
        self.targets.insert(rule.to);
        let row = self
            .sources
            .entry(rule.from)
            .and_modify(|previous| *previous = None)
            .or_insert(valid.then_some(rule));
        row.is_some() && self.get(rule.from).is_some()
    }

    fn get(&self, id: u16) -> Option<Migration> {
        let rule = (*self.sources.get(&id)?)?;
        // Reject every edge of a chain/cycle, irrespective of scan order.
        (!self.targets.contains(&id) && !self.sources.contains_key(&rule.to)).then_some(rule)
    }
}

fn compatible(
    item: &StoredWeapon,
    weapon: u16,
    slots: u8,
    cost: impl Fn(u16) -> Option<u8>,
) -> bool {
    if let Some(params) = item.parameters {
        let matches = if params.custom().is_some() {
            weapon >= 16
        } else {
            u16::from(params.kind()) == weapon
        };
        if !matches || !params.valid() {
            return false;
        }
    }
    item.decorations
        .iter()
        .copied()
        .filter(|&id| id != 0)
        .try_fold(slots, |left, id| left.checked_sub(cost(id)?))
        .is_some()
}

#[cfg(all(target_arch = "arm", target_endian = "little"))]
mod runtime {
    use super::*;
    use crate::{
        equipment::{
            inventory::{Instance, Inventory},
            scanner,
        },
        weapon::{decorations, inventory},
    };
    use alloc::vec::Vec;
    use mhgu_sdk::sync::Shared;

    static RULES: Shared<Rules> = Shared::new(Rules::new());

    pub(crate) fn register(source: &str, migrations: Vec<Migration>) {
        for rule in migrations {
            if !RULES.with(|rules| rules.add(rule)) {
                forge::log::prelude::warn!(
                    "Invalid, conflicting or chained equipment migration {} -> {} in {source}",
                    rule.from,
                    rule.to
                );
            }
        }
    }

    fn target(item: &StoredWeapon) -> Option<u16> {
        let rule = RULES.with(|rules| rules.get(item.equipment))?;
        if inventory::is_equipment_registered(rule.from) || scanner::pending_id(rule.from) {
            return None;
        }
        let dest = inventory::definition(rule.to)?;
        if dest.equipment.weapon.get() != rule.weapon {
            return None;
        }
        let rank = dest.resolve_upgrade(item.upgrade)?;
        let level = dest.levels.get(usize::from(rank))?;
        compatible(item, rule.weapon, level.slots, decorations::cost).then_some(rule.to)
    }

    pub(crate) fn preview(mut item: StoredWeapon) -> StoredWeapon {
        if let Some(id) = target(&item) {
            item.equipment = id;
        }
        item
    }

    pub(crate) fn apply(inventory: &mut Inventory) -> bool {
        if RULES.with(|rules| rules.sources.is_empty()) {
            return false;
        }
        let mut changed = false;
        for instance in inventory.instances.values_mut() {
            if let Instance::Weapon(item) = instance
                && let Some(id) = target(item)
            {
                // Keep the original rank, including any legacy rank resolved
                // by the destination definition, until a real upgrade.
                item.equipment = id;
                changed = true;
            }
        }
        changed
    }
}

#[cfg(all(target_arch = "arm", target_endian = "little"))]
pub(crate) use runtime::{apply, preview, register};

#[cfg(test)]
mod tests {
    use super::*;
    use crate::equipment::inventory::WeaponParameters;

    fn rule(from: u16, to: u16) -> Migration {
        Migration {
            weapon: 0,
            from,
            to,
        }
    }

    #[test]
    fn rejects_ambiguous_or_chained_ids_in_both_orders() {
        for mut pair in [
            [rule(300, 400), rule(400, 500)],
            [rule(300, 400), rule(400, 300)],
            [rule(300, 400), rule(300, 500)],
            [rule(300, 400), rule(300, 400)],
        ] {
            for _ in 0..2 {
                let mut rules = Rules::new();
                assert!(rules.add(pair[0]));
                assert!(!rules.add(pair[1]));
                assert_eq!(rules.get(300), None);
                assert_eq!(rules.get(400), None);
                assert!(rules.add(rule(600, 601)));
                assert_eq!(rules.get(600), Some(rule(600, 601)));
                pair.reverse();
            }
        }
    }

    #[test]
    fn rejects_protected_rows_and_unknown_fields() {
        for row in [
            rule(255, 400),
            rule(400, 255),
            rule(300, 300),
            Migration {
                weapon: 5,
                ..rule(300, 400)
            },
            Migration {
                weapon: 15,
                ..rule(300, 400)
            },
        ] {
            let mut rules = Rules::new();
            assert!(!rules.add(row));
            assert!(rules.get(row.from).is_none());
        }
        assert!(
            serde_json::from_str::<Migration>(r#"{"weapon":0,"from":300,"to":400,"force":true}"#)
                .is_err()
        );
    }

    #[test]
    fn checks_real_jewel_costs_and_instance_parameters() {
        let mut item = StoredWeapon {
            equipment: 300,
            upgrade: 0,
            decorations: [31, 0, 32],
            parameters: None,
        };
        let cost = |id| match id {
            31 => Some(1),
            32 => Some(2),
            _ => None,
        };
        assert!(compatible(&item, 0, 3, cost));
        assert!(!compatible(&item, 0, 2, cost));
        assert!(!compatible(&item, 0, 3, |_| None));
        item.parameters = Some(WeaponParameters::HeavyBowgun(4));
        assert!(compatible(&item, 4, 3, cost));
        assert!(!compatible(&item, 6, 3, cost));
        assert!(!compatible(&item, 16, 3, cost));
        item.parameters = Some(WeaponParameters::Custom([1; 8]));
        assert!(compatible(&item, 16, 3, cost));
        assert!(!compatible(&item, 0, 3, cost));
    }
}
