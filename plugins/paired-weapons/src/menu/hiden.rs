//! FSK1 is owned by the combat plugin. The menu can edit an unequipped
//! weapon, so use the saved selection, never the active combat rank.
use core::ffi::CStr;
use mhfz_sdk::flavor::hiden::{Api, WEAPONS};
use mhgu_sdk::sync::Shared;

static PROVIDER: Shared<Option<&'static Api>> = Shared::new(None);

pub(super) fn connect(api: &'static Api) {
    PROVIDER.with(|slot| *slot = Some(api));
}

pub(super) struct Family {
    weapon: u32,
    pub(super) labels: [&'static CStr; 5],
}

macro_rules! family {
    ($weapon:literal, $top:expr) => {
        Family {
            weapon: $weapon,
            labels: [c"关", $top, c"皆传", c"达人", c"未熟"],
        }
    };
}

// The weapon name is already in the page title. GU cannot render U+00B7.
static FAMILIES: [Family; WEAPONS.len()] = [
    family!(1, c"剑圣"),
    family!(11, c"双龙"),
    family!(0, c"剑王"),
    family!(7, c"刀神"),
    family!(2, c"钝器兽"),
    family!(12, c"奏帝"),
    family!(3, c"天枪"),
    family!(9, c"炮皇"),
    family!(4, c"铳仙"),
    family!(6, c"铳杰"),
    family!(10, c"弓鬼"),
    family!(17, c"穿凰"),
    family!(8, c"斩将"),
    family!(16, c"磁星"),
];

const _: () = {
    let mut i = 0;
    while i < WEAPONS.len() {
        assert!(FAMILIES[i].weapon == WEAPONS[i]);
        i += 1;
    }
};

pub(super) fn family(weapon: u32) -> Option<&'static Family> {
    PROVIDER.with(|slot| *slot)?;
    FAMILIES.iter().find(|f| f.weapon == weapon)
}

// HID1 providers before 1.26.2 may still return the old flag.
const LEGACY_DUAL: u32 = 8;

// The mapping between E order and rank is its own inverse.
fn convert(n: u32) -> u32 {
    if n == 0 { 0 } else { 5 - n }
}

impl Family {
    pub(super) fn selected(&self) -> u32 {
        let Some(api) = PROVIDER.with(|slot| *slot) else {
            return 0;
        };
        let rank = (api.read)(self.weapon) & !LEGACY_DUAL;
        if rank <= 4 { convert(rank) } else { 0 }
    }

    pub(super) fn save(&self, selection: u32) -> bool {
        let Some(api) = PROVIDER.with(|slot| *slot) else {
            return false;
        };
        selection <= 4 && (api.write)(self.weapon, convert(selection))
    }
}
