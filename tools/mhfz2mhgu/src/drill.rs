//! Lance drill charge. Vita 811E57E8 emits 3013:8 and plays weapon 3 voice 22.
use crate::{hunter_fx, save};
use anyhow::Result;
use std::path::Path;

pub fn extract(dat: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    hunter_fx::compile_skill(
        &dat.join("effect.bin"),
        out,
        gu_weapon,
        "frontier_drill",
        |playback, bundle| {
            let bank = hunter_fx::effect_banks(bundle)?(3013)?;
            playback.delayed_bank(&bank, 3013, &[8])
        },
    )?;
    let assets = mhfz2mhgu::sound::drill(dat)?;
    save(&out.join("sound.arc"), mhgu_resource::arc::encode(&assets)?)
}
