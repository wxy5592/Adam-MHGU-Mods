//! One directory per item. Stable item IDs are part of the save format.
use mhgu_sdk::item::{self, ItemDefinition, ItemRegistry};
mod battle_return;
mod hooks;
mod potion_g2;
mod premium_whetstone;
mod yellow_drug;

// Declare each module here, then add its ITEM to the registry.
const ITEMS: &[ItemDefinition] = &[];

const _: () = {
    let mut i = 0;
    while i < ITEMS.len() {
        let row = ITEMS[i].data;
        assert!(item::is_valid_custom_item_id(row.id), "reserved item ID");
        assert!(
            row.max_carry > 0 && row.max_carry <= 99,
            "invalid pouch limit"
        );
        let mut j = 0;
        while j < i {
            assert!(ITEMS[j].data.id != row.id, "duplicate item ID");
            j += 1;
        }
        i += 1;
    }
};

extern "C" fn register() {
    let Some(registry) = ItemRegistry::current() else {
        forge::log::prelude::error!("[extra-items] ITM1 unavailable");
        return;
    };
    for definition in ITEMS {
        if let Err(error) = registry.register(definition) {
            forge::log::prelude::error!(
                "[extra-items] item {} registration failed: {:?}",
                definition.data.id,
                error
            );
        }
    }
}

pub(crate) fn install() {
    hooks::install();
    if !ITEMS.is_empty() {
        item::when_ready(register);
    }
}
