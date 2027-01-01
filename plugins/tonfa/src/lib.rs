//! MHF-Z Extreme Tonfa on GU's registered weapon and action services.
#![no_std]

extern crate alloc;

mod battle;
mod controls;
mod dragon;
mod dual_element;
mod equipment;
mod flight;
mod fx;
mod gauge;
mod media;
mod motion;
mod piston;
mod program;
mod recovery;
mod trail;

use mhgu_sdk::weapon::controller::HunterController;
use mhgu_sdk::weapon::{
    Weapon, WeaponId,
    registry::{self, WeaponRegistry},
    style::{RegisterError, Style, archive, guard, part_motion, physical, remote, rules},
};

const TYPE: WeaponId = WeaponId::new(17).unwrap();
const ARCHIVE: &core::ffi::CStr = cr"arc\frontier\tonfa";
const STYLE_ID: u32 = 17;
static CONTROLS: HunterController = HunterController {
    filter_input: Some(controls::poll),
    allow_effect: Some(fx::allow_shell_effect),
    ..mhfz_sdk::weapon::controller(STYLE_ID, battle::update, battle::suspend, battle::exit)
};

static STYLE: Style = Style {
    id: STYLE_ID,
    weapon: TYPE.style_key(),
    independent: true,
    art_slots: 3,
    encode: Some(motion::encode),
    decode: Some(motion::decode),
    controls: Some(&CONTROLS),
    request: None,
    actions: program::ACTIONS,
    guard: Some(battle::guard),
    commands: Some(run_commands),
};
unsafe extern "C" fn run_commands(actor: u32, table: u32) -> *const mhgu_sdk::weapon::style::action::command::CommandSet {
    use mhgu_sdk::weapon::style::{action, movement};
    if unsafe { action::current(actor) } == (action::GROUP, action::slot(program::SPRINT)) {
        movement::climb_commands(table)
    } else {
        core::ptr::null()
    }
}
extern "C" fn skill_applicable(skill: u32) -> i8 {
    if matches!(skill, 172 | 173 | 175 | 176 | 265 | 287 | 302 | 306) {
        1
    } else {
        -1
    }
}

static RULES: rules::Rules = rules::Rules {
    ground_motion: Some(motion::finish_ground_motion),
    guard_half_angle: 20025, // mhfdat +0x65c, row 11: 110 degrees.
    skill_applicable: Some(skill_applicable),
    ..rules::Rules::EMPTY
};

// Both persistent V2 descriptors share one guard impact callback.
const BOOSTED_HALF_ANGLE: u16 = 21845; // 120 degrees.
static STANCE: guard::Stance = guard::Stance {
    half_angle: RULES.guard_half_angle,
    feedback: Some(fx::guard_impact),
};
static BOOSTED_STANCE: guard::Stance = guard::Stance {
    half_angle: BOOSTED_HALF_ANGLE,
    feedback: Some(fx::guard_impact),
};

// The SDK keeps the selected descriptor after the frame that bound it.
fn set_guard_stance(boosted: bool) -> bool {
    let stance = if boosted { &BOOSTED_STANCE } else { &STANCE };
    guard::bind_stance(STYLE.id, stance)
}

#[allow(clippy::not_unsafe_ptr_arg_deref)]
mod entry {
    #[forge::entry]
    fn main() {
        super::registry::when_ready(register);
    }
    extern "C" fn register() {
        if let Err(error) = super::register() {
            forge::log::prelude::warn!("Tonfa registration failed: {error:?}");
        }
    }
}

fn register() -> Result<(), RegisterError> {
    let registry = WeaponRegistry::current().ok_or(RegisterError::Invalid)?;
    media::register_effect_template()?;
    // Additional mesh-only archives still use the stock w11w and w11t1 banks.
    if !archive::bind(archive::Route {
        namespace: c"tonfa",
        archive: ARCHIVE,
        dependency: None,
    }) {
        return Err(RegisterError::Invalid);
    }
    if !archive::bind(archive::Route {
        namespace: c"frontier_zin_bolt",
        archive: cr"arc\adam\zin_bolt",
        dependency: None,
    }) {
        forge::log::prelude::warn!("Tonfa: Zinogre bolt route unavailable");
    }
    dual_element::register()?;
    registry.register_icon(254, cr"GUI\frontier_tonfa\icon")?;
    registry.register(
        &Weapon {
            id: TYPE,
            ranged: false,
            icon: 254,
        },
        &STYLE,
        c"穿龙棍",
        c"极之型穿龙棍",
        c"双腕操纵的打击武器。",
    )?;
    equipment::register()?;
    let components = mhfz_sdk::weapon::Components {
        strike_weights: mhfz_sdk::weapon::fixed_weights::<{ program::HITZONE_WEIGHTS }>,
        rules: &RULES,
        preload: motion::preload,
        playback: &battle::PLAYBACK,
        sheathe: Some(&motion::SHEATHE),
        manual: include_str!("manual.txt"),
    };
    if !unsafe {
        components.bind_hits(
            &STYLE,
            mhgu_sdk::combat::hit::HitHooks {
                begin_hunt: Some(dragon::reset),
                hitstop: Some(media::contact_stop),
                on_part: Some(gauge::impact),
                attack_pass: Some(gauge::evade_contact),
                finish_pass: Some(dragon::update),
                ..Default::default()
            },
        )
    } {
        return Err(RegisterError::Invalid);
    }
    if !archive::bind(archive::Route {
        namespace: c"frontier_tf",
        archive: ARCHIVE,
        dependency: None,
    }) || !part_motion::bind(STYLE.id, &motion::PRIMARY)
        || !fx::bind_charge(STYLE.id)
        || !mhgu_sdk::weapon::style::hud::bind_meter(STYLE.id, gauge::meter)
        || !remote::bind_monster_state(STYLE.id, dragon::receive)
        || !set_guard_stance(false)
        || !guard::bind_in_place(STYLE.id, battle::boosted_guard)
        || !remote::bind_position_state(STYLE.id, &battle::POSITION)
    {
        return Err(RegisterError::Invalid);
    }
    if !unsafe { mhgu_sdk::hunter::party::enable_style(STYLE.id) } {
        return Err(RegisterError::Invalid);
    }
    static POWER: physical::Rule = physical::Rule {
        scope: physical::Scope::WeaponContacts,
        adjust: battle::physical,
    };
    if !unsafe { physical::bind(STYLE.id, &POWER) } {
        forge::log::prelude::warn!("Tonfa: physical power service unavailable");
    }
    trail::install();
    Ok(())
}
