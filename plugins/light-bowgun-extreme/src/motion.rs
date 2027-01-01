use mhfz_sdk::motion::{MotionBanks, sprint_sheathe};
use mhgu_sdk::weapon::style::PASS;

// FZ common action 202, weapon row in 825901F4.
const SPRINT_SHEATHE: u16 = 1032;
pub(super) static SHEATHE_MOTIONS: mhgu_sdk::weapon::style::remote::Sheathe =
    mhfz_sdk::motion::sheathe_motions(
        &[crate::program::SPRINT, crate::program::DASH_LOAD],
        SPRINT_SHEATHE,
    );

static BANKS: MotionBanks = MotionBanks::new([
    c"player\\mot\\frontier_lbg\\0",
    c"player\\mot\\frontier_lbg\\2",
    c"player\\mot\\frontier_lbg\\4",
]);

pub(super) unsafe extern "C" fn preload(_actor: u32) {
    unsafe {
        BANKS.preload_for_hunt(1401);
        crate::media::preload();
    }
}

pub(super) unsafe fn source_clip(actor: u32, packed: u16) -> Option<u16> {
    unsafe { BANKS.decode(actor, packed) }
}

const PRIVATE: u32 = 0x1_0000;

const LOCOMOTION: &[(u32, u16)] = &[(5003, 1003)];

pub unsafe extern "C" fn encode(actor: u32, request: u32) -> u32 {
    let source = if (PRIVATE..PRIVATE * 2).contains(&request) {
        request as u16
    } else if unsafe { sprint_sheathe(actor, request, &SHEATHE_MOTIONS) } {
        SPRINT_SHEATHE
    } else {
        let Some(&(_, source)) = LOCOMOTION.iter().find(|&&(id, _)| id == request) else {
            return PASS;
        };
        source
    };
    unsafe { BANKS.encode(actor, source) }.map_or(
        if request >= PRIVATE {
            mhgu_sdk::weapon::style::action::NO_MOTION
        } else {
            PASS
        },
        u32::from,
    )
}

pub unsafe extern "C" fn decode(actor: u32, packed: u32) -> u32 {
    let Some(source) = u16::try_from(packed)
        .ok()
        .and_then(|packed| unsafe { BANKS.decode(actor, packed) })
    else {
        return PASS;
    };
    if source == SPRINT_SHEATHE {
        return 5003;
    }
    LOCOMOTION
        .iter()
        .find(|&&(_, clip)| clip == source)
        .map_or(32000 + u32::from(source - 1000), |&(id, _)| id)
}

pub(super) extern "C" fn finish_sheathe(slot: u16, phase: u8, motion: u32) -> bool {
    matches!((slot, phase, motion), (2, 1, 5003))
}

pub unsafe fn play(actor: u32, clip: u16, start: u16, blend: u16) -> Option<u16> {
    unsafe { mhfz_sdk::motion::play_step(actor, PRIVATE | u32::from(clip), start, blend) }
}
