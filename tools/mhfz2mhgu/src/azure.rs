//! Azure sigils. Vita 81E98734 indexes 82C7D008 by weapon, then by reach.
use crate::hunter_fx;
use anyhow::{Context, Result, ensure};
use mhfz2mhgu::effects::native;
use std::path::Path;

pub fn extract(effect_bin: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    hunter_fx::compile_skill(
        effect_bin,
        out,
        gu_weapon,
        "frontier_azure",
        |playback, bundle| {
            // 82585A80 orders lengths as 2, 1, 0, 3, 4. There is no flame for 2.
            // Keep the four shipped SnS routes stable. The remaining weapons
            // use normal GU length, hence only long and longest are reachable.
            let selectors = [0, 1, 2, 3, 6, 7, 15, 16, 19, 20, 27, 28, 23, 24];
            let bank = hunter_fx::effect_banks(bundle)?(3013)?;
            let mut groups = native::monster_emitters(&bank)?;
            for id in selectors {
                // 81F482A4 resets after FFFF at 40 plus one two-frame tick.
                // Let GU schedule the particles on the same clock as their fades.
                let emitter = groups.remove(&id).context("missing Azure emitter")?;
                ensure!(
                    emitter.repeat_interval == Some(42) && emitter.children.is_empty(),
                    "unexpected Azure Sword emitter schedule in 3013:{id}"
                );
                playback.monster_emitter(&bank, 3013, id, emitter)?;
            }
            Ok(())
        },
    )
}
