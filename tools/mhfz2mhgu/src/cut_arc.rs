//! 81E963D2 launches 86/6. Its draw callback 81E9767E indexes bank 0
//! at work+708. Uncoated bolts use the original effect.bin object 352.
use crate::{hunter_fx, save};
use anyhow::{Result, ensure};
use mhfz2mhgu::effects::native::{Blend, ModelParticle};
use std::path::Path;

pub fn extract(dat: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    hunter_fx::compile_skill(
        &dat.join("effect.bin"),
        out,
        gu_weapon,
        "frontier_cut_arc",
        |playback, bundle| {
            let bank = hunter_fx::effect_banks(bundle)?(4005)?;
            // 817C4152 reports 3. No retail GU bow starts with this type,
            // so the changed-type branch sets +718=0, irrespective of coating.
            playback.delayed_bank(&bank, 4005, &[3, 2])?;
            let route = playback.model_particle(ModelParticle {
                bank: 0,
                object: 352,
                life: 1,
                scale: &[(0, [1.; 3])],
                motion: &[],
                colors: &[(0, 0xffff_ffff)],
                blend: Blend::Alpha,
                camera_facing: false,
                uv_start: [0.; 2],
                uv_end: [0.; 2],
            })?;
            ensure!(route == 2, "unexpected cut arrow route");
            Ok(())
        },
    )?;
    let assets = mhfz2mhgu::sound::cut_arc(dat)?;
    save(&out.join("sound.arc"), mhgu_resource::arc::encode(&assets)?)
}
