//! Shared player FX from Frontier effect.bin. Keep emission records and curves
//! in their native order; several effects use multiple definitions with one ID.
use mhfz2mhgu::effects::{half, mesh_assets, native, particle_proof};
use crate::{model, read, save};
use anyhow::{Context, Result, ensure};
use mhf_resource::{
    fmod::Fmod,
    image, pac,
};
use mhgu_resource::{
    arc::{self, Asset},
    tex,
};
use std::{
    collections::{BTreeMap, btree_map::Entry},
    fs,
    path::Path,
};

const BANKS: &[(u16, &[u16])] = &[(4006, &[0, 1, 2, 3, 4, 5, 6]), (4022, &[5, 21])];
const TONFA_HANDS: &[u16] = &[600, 601, 602, 603, 604, 605, 606, 607];
const TONFA_FEET: &[u16] = &[608, 609, 610, 611, 612, 613, 614, 615];
const SNS_STRIPS: &[u16] = &[501, 504, 505, 506, 507];


#[derive(Clone, Copy)]
enum WeaponEffect {
    Hammer,
    LightBowgun,
    SwordShield,
    Gunlance,
    SwitchAxe,
    GreatSword,
    DualBlades,
    LongSword,
    MagnetSpike,
    Tonfa,
}

pub fn extract(dat: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    convert(dat, out, gu_weapon, WeaponEffect::GreatSword)
}

pub fn long_sword(dat: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    convert(dat, out, gu_weapon, WeaponEffect::LongSword)
}

pub fn hammer(dat: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    convert(dat, out, gu_weapon, WeaponEffect::Hammer)
}

pub fn light_bowgun(dat: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    convert(dat, out, gu_weapon, WeaponEffect::LightBowgun)
}

pub fn gunlance(dat: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    convert(dat, out, gu_weapon, WeaponEffect::Gunlance)
}

pub fn sword_shield(dat: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    convert(dat, out, gu_weapon, WeaponEffect::SwordShield)
}

pub fn switch_axe(dat: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    convert(dat, out, gu_weapon, WeaponEffect::SwitchAxe)
}

pub fn dual_blades(dat: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    convert(dat, out, gu_weapon, WeaponEffect::DualBlades)
}

const SWITCH_AXE_PHIAL: &[u16] = &[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31];

fn convert(dat: &Path, out: &Path, gu_weapon: &Path, weapon_effect: WeaponEffect) -> Result<()> {
    let assets = convert_assets(dat, out, gu_weapon, weapon_effect)?;
    save(&out.join("geometry.arc"), arc::encode(&assets)?)
}

pub fn tonfa(dat: &Path, out: &Path, gu_weapon: &Path) -> Result<Vec<Asset>> {
    convert_assets(dat, out, gu_weapon, WeaponEffect::Tonfa)
}

pub fn magnet_spike(dat: &Path, out: &Path, gu_weapon: &Path) -> Result<Vec<Asset>> {
    convert_assets(dat, out, gu_weapon, WeaponEffect::MagnetSpike)
}

pub(crate) fn effect_banks(bundle: &[u8]) -> Result<impl Fn(u16) -> Result<Vec<u8>>> {
    let banks = pac::member(bundle, 18)?;
    let directory = pac::member(&banks, 0)?;
    let count = usize::from(half(&directory, 2)?);
    Ok(move |id: u16| {
        let slot = directory[4..]
            .chunks_exact(4)
            .take(count)
            .position(|r| r[..2] == 1u16.to_le_bytes() && r[2..] == id.to_le_bytes())
            .with_context(|| format!("missing effect bank {id}"))?;
        pac::member(&banks, slot + 1)
    })
}

fn effect_material(weapon: &[arc::Entry<'_>]) -> Result<Vec<u8>> {
    weapon
        .iter()
        .find(|e| e.kind == arc::MATERIAL && e.name == r"effect\base\cm153_000")
        .context("missing GU effect material")?
        .unpack()
}

pub fn cluster(effect_bin:&Path,out:&Path,gu_weapon:&Path)->Result<()> {
    skill_bank(effect_bin, out, gu_weapon, "frontier_cluster", 3004, &[3,4,5,6])
}

/// Vita 81DC6DE8 uses family 3017 on the impact variant 49..51.
pub fn scatter(effect_bin: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    skill_bank(effect_bin, out, gu_weapon, "frontier_scatter", 3017, &[0])
}

/// 81E98C92: family 87/3, two ticks after a matching sigil action.
pub fn sigil(effect_bin: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    skill_bank(effect_bin, out, gu_weapon, "frontier_sigil", 3013, &[12])
}

/// 817CF8E6 emits 3010:32 after launching object 104. Lower levels use 3010:3.
pub fn reflect(effect_bin: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    skill_bank(effect_bin, out, gu_weapon, "frontier_reflect", 3010, &[32])?;
    let dat = effect_bin.parent().context("missing effect.bin directory")?;
    let audio = mhfz2mhgu::sound::setsuna(dat)?;
    save(&out.join("sound.arc"), arc::encode(&audio)?)
}

/// Vita 8114AC40 emits bank 3020 selectors 1/2 on a level increase.
/// 8114AD4A emits selectors 3/4 periodically while a level is active.
pub fn lion(effect_bin: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    skill_bank(effect_bin, out, gu_weapon, "frontier_lion", 3020, &[1, 2, 3, 4])
}

/// 81744DA0 emits legacy 13/21 at joint 18 after a sword king block.
pub fn hiden(effect_bin: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    compile_skill(effect_bin, out, gu_weapon, "frontier_hiden", |playback, bundle| {
        playback.sharpen_flash()?;
        playback.hammer_flash()?;
        // 81DBE87E -> 811E72A8, lance finisher.
        playback.delayed_bank(&effect_banks(bundle)?(4001)?, 4001, &[1])
    })
}

pub fn katsu(effect_bin: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    compile_skill(effect_bin, out, gu_weapon, "frontier_katsu", |playback, bundle| {
        playback.delayed_bank(&effect_banks(bundle)?(3010)?, 3010, &[6, 7, 8, 9])?;
        playback.katsu_guard()
    })?;
    let dat = effect_bin.parent().context("missing effect.bin directory")?;
    let audio = mhfz2mhgu::sound::katsu(dat)?;
    save(&out.join("sound.arc"), arc::encode(&audio)?)
}

pub fn garou(effect_bin: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    skill_bank(effect_bin, out, gu_weapon, "frontier_garou", 0, &[])
}

/// 81208FD2 emits one pulse at joint 2, including multi-round savings.
pub fn ammo_save(effect_bin: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    compile_skill(effect_bin, out, gu_weapon, "frontier_ammo_save", |playback, bundle| {
        playback.delayed_bank(&effect_banks(bundle)?(3010)?, 3010, &[5])
    })
}

/// 816EFCC4 (remote heavy / local impact), 8114A0D0 (sustain / rise).
pub fn gap(effect_bin: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    skill_bank(effect_bin, out, gu_weapon, "frontier_gap", 3012, &[12, 13, 14, 15])?;
    let dat = effect_bin.parent().context("missing effect.bin directory")?;
    save(&out.join("sound.arc"), arc::encode(&mhfz2mhgu::sound::gap(dat)?)?)
}

/// 81148AF8: normal and capped absorption.
pub fn vampire(effect_bin: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    compile_skill(effect_bin, out, gu_weapon, "frontier_vampire", |playback, bundle| {
        playback.delayed_bank(&effect_banks(bundle)?(3010)?, 3010, &[12, 31])
    })
}

/// 81812400. The third selector is exclusive to Q027.
pub fn makunashi(effect_bin: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    skill_bank(effect_bin, out, gu_weapon, "frontier_makunashi", 3003, &[17, 18, 20])
}

/// 81146E1A, 81149AFE, 811470C0. Sharpening uses the existing hiden bank.
pub fn shifuku(effect_bin: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    compile_skill(effect_bin, out, gu_weapon, "frontier_shifuku", |playback, bundle| {
        let bank = effect_banks(bundle)?;
        playback.delayed_bank(&bank(3017)?, 3017, &[17, 18, 29, 30])?;
        playback.delayed_bank(&bank(3013)?, 3013, &[12])
    })
}

pub fn moushin(effect_bin: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    skill_bank(effect_bin, out, gu_weapon, "frontier_moushin", 3017, &[21, 19, 22, 20, 32, 31])?;
    let dat = effect_bin.parent().context("missing effect.bin directory")?;
    let audio = mhfz2mhgu::sound::moushin(dat)?;
    save(&out.join("sound.arc"), arc::encode(&audio)?)
}

/// 816EF8F6. Both emitters share a selector, with a four-tick offset.
pub fn adapt(effect_bin: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    compile_skill(effect_bin, out, gu_weapon, "frontier_adapt", |playback, bundle| {
        playback.delayed_bank(&effect_banks(bundle)?(3010)?, 3010, &[2])
    })
}

/// E502. Normal and capped flashes, each followed by a five-tick pulse.
pub fn kougeki(effect_bin: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    skill_bank(effect_bin, out, gu_weapon, "frontier_kougeki", 3004, &[7, 8, 11, 12])
}

/// E480. Restoration and object 127 use distinct banks and independent gates.
pub fn kouryu(effect_bin: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    compile_skill(effect_bin, out, gu_weapon, "frontier_kouryu", |playback, bundle| {
        let bank = effect_banks(bundle)?;
        playback.delayed_bank(&bank(3010)?, 3010, &[22])?;
        playback.delayed_bank(&bank(3017)?, 3017, &[23])
    })
}

pub fn thunder(effect_bin: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    compile_skill(effect_bin, out, gu_weapon, "frontier_thunder", |playback, bundle| {
        let mut bank = effect_banks(bundle)?(3004)?;
        // 81815A00 schedules :10 three source ticks after :9 on the same joint.
        // Bake the offset into the two original emitters so peers use one cue.
        let end = 28 + usize::from(half(&bank, 2)?) * 112;
        for row in bank.get_mut(28..end).context("short E494 bank")?.chunks_exact_mut(112) {
            if half(row, 80)? == 10 {
                let delay = half(row, 78)?.checked_add(3).context("E494 delay overflow")?;
                row[78..80].copy_from_slice(&delay.to_le_bytes());
            }
        }
        playback.delayed_bank(&bank, 3004, &[9, 10, 0, 1])
    })
}

/// Only the two short arcs from effect.bin 3004. No E494 activation burst or buff.
pub fn zin_bolt(effect_bin: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    skill_bank(effect_bin, out, gu_weapon, "frontier_zin_bolt", 3004, &[0, 1])?;
    // Both weapon plugins can build without this optional pack. Check their
    // constant two-route layout at conversion time.
    anyhow::ensure!(
        read(&out.join("routes.bin"))? == [0, 0, 2, 0, 2, 0, 2, 0],
        "unexpected thunder arc selector layout"
    );
    Ok(())
}

fn skill_bank(
    effect_bin: &Path,
    out: &Path,
    gu_weapon: &Path,
    namespace: &'static str,
    id: u16,
    selectors: &[u16],
) -> Result<()> {
    compile_skill(effect_bin, out, gu_weapon, namespace, |playback, bundle| {
        if selectors.is_empty() {
            playback.garou_impact()?;
        } else {
            let bank = effect_banks(bundle)?(id)?;
            playback.delayed_bank(&bank, id, selectors)?;
        }
        if id == 3010 {
            playback.reflect_impact()?;
            // Hunter jewel 89 launches object 103. Keep routes 0..4 stable.
            playback.delayed_bank(&effect_banks(bundle)?(3010)?, 3010, &[3])?;
        }
        Ok(())
    })
}

pub(crate) fn compile_skill(
    effect_bin: &Path,
    out: &Path,
    gu_weapon: &Path,
    namespace: &'static str,
    compile: impl FnOnce(&mut native::Compiler, &[u8]) -> Result<()>,
) -> Result<()> {
    let bundle = pac::decode(read(effect_bin)?)?;
    let gu = read(gu_weapon)?;
    let weapon = arc::entries(&gu)?;
    let mut playback = native::Compiler::new(&weapon, particle_proof(&weapon)?, namespace)?;
    compile(&mut playback, &bundle)?;
    let mut assets = mesh_assets(
        &pac::member(&pac::member(&bundle, 0)?, 0)?,
        &pac::member(&bundle, 1)?,
        &effect_material(&weapon)?,
        &mut playback,
        namespace,
        false,
        &mut String::new(),
    )?;
    let (effects, routes) = playback.finish();
    assets.extend(effects);
    fs::create_dir_all(out)?;
    save(&out.join("routes.bin"), routes)?;
    save(&out.join("geometry.arc"), arc::encode(&assets)?)
}

fn vacuum_speed(mhfdat: &[u8]) -> Result<f32> {
    let directory = u32::from_le_bytes(mhfdat.get(1836..1840).context("missing parameter directory")?.try_into()?) as usize;
    let at = directory + 61 * 32;
    Ok(f32::from_le_bytes(mhfdat.get(at..at+4).context("missing vacuum speed")?.try_into()?))
}

// 07 ships the wave separately so installed sns.arc archives stay intact.
pub fn vacuum(dat: &Path, out: &Path, gu_weapon: &Path) -> Result<()> {
    let speed = vacuum_speed(&pac::decode(read(&dat.join("mhfdat.bin"))?)?)?;
    compile_skill(&dat.join("effect.bin"), out, gu_weapon, "frontier_vac", |playback, bundle| {
        let bank = effect_banks(bundle)?(3013)?;
        playback.moving_bank(&bank, 3013, &[10], speed)
    })
}

fn convert_assets(
    dat: &Path,
    out: &Path,
    gu_weapon: &Path,
    weapon_effect: WeaponEffect,
) -> Result<Vec<Asset>> {
    let (namespace, effects): (_, &[(u16, &[u16])]) = match weapon_effect {
        WeaponEffect::Hammer => ("frontier_hm", &[
            (4024, &[0, 1, 2, 3, 4, 5, 7, 8]),
            (4035, &[0, 7, 10, 11, 12]),
            (4036, &[0, 7, 10, 11, 12]),
        ]),
        // 811DB10E, event 10 flag 4. 1030 tracks dry and shallow water.
        // 811DCB30's J cue is 4003:15. The +3674 charge for :16 requires w01.
        WeaponEffect::LightBowgun => (
            "frontier_lbg",
            &[(4005, &[5]), (4008, &[2]), (4035, &[7]), (4036, &[7]), (4003, &[15])],
        ),
        WeaponEffect::SwordShield => ("frontier_sns", &[
            (3013, &[10]), (4020, &[0, 4, 5, 9, 11, 12, 13, 17, 18]),
            (4035, &[2, 3, 7]), (4036, &[2, 7]),
        ]),
        WeaponEffect::Gunlance => (
            "frontier_gl",
            &[
                (4027, &[0, 1, 2, 3, 4, 5, 6, 7, 11, 13, 14, 15, 16, 17, 18, 22, 23, 24, 25]),
                (4035, &[2, 4, 11, 16]),
                (4036, &[2, 4, 11, 16]),
            ],
        ),
        WeaponEffect::GreatSword => ("frontier_gs", BANKS),
        WeaponEffect::SwitchAxe => ("frontier_sa", &[
            (4013, &[0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27]),
            (4014, &[0,1,2,3,4,5,6,7,8,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26]),
            (4015, &[0,1,2,3,4,13]),
            (4035, &[0,5,6,7,8,10,11,12,13,14,15,16,17]),
            (4036, &[0,5,6,7,8,10,11,12,13,14,15,16,17]),
            (4019, SWITCH_AXE_PHIAL),
            (4018, SWITCH_AXE_PHIAL),
            (4016, SWITCH_AXE_PHIAL),
            (4017, SWITCH_AXE_PHIAL),
        ]),
        WeaponEffect::LongSword => (
            "frontier_ls",
            &[
                (4007, &[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14]),
                (
                    4023,
                    &[
                        0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18,
                    ],
                ),
                (4035, &[2, 6]),
                (4036, &[2, 6]),
            ],
        ),
        WeaponEffect::DualBlades => ("frontier_db", &[(4021, &[1])]),
        WeaponEffect::Tonfa => ("frontier_tf", &[]),
        WeaponEffect::MagnetSpike => (
            "frontier_ms",
            &[(4037, &[11, 14, 70, 71, 22]), (4035, &[2]), (4036, &[2])],
        ),
    };
    let bundle = pac::decode(read(&dat.join("effect.bin"))?)?;
    let load_bank = effect_banks(&bundle)?;
    let gu = read(gu_weapon)?;
    let weapon = arc::entries(&gu)?;
    let mut playback = native::Compiler::new(&weapon, particle_proof(&weapon)?, namespace)?;
    fs::create_dir_all(out)?;
    let mhfdat = pac::decode(read(&dat.join("mhfdat.bin"))?)?;
    for &(id, selectors) in effects {
        let data = load_bank(id)?;
        if id == 3013 && matches!(weapon_effect, WeaponEffect::SwordShield) {
            playback.moving_bank(&data, id, selectors, vacuum_speed(&mhfdat)?)?;
        } else {
            playback.bank(&data, id, selectors)?;
        }
        if id == 4022 {
            playback.charge()?;
            playback.charged_slash()?;
            playback.ground_impacts()?;
            // 817C08AA: clip 1476 also uses selector 5 from the initial bank routes.
            playback.bank(&data, id, &[10, 16, 6])?;
        }
        if id == 4023 {
            playback.discharge_water()?;
            playback.sword_flash(0)?;
            playback.sword_flash(17)?;
            playback.parry_impact()?;
        }
        save(&out.join(format!("{id}.bank")), data)?;
    }
    let dual_blades = matches!(weapon_effect, WeaponEffect::DualBlades);
    let motion_weapon = match weapon_effect {
        WeaponEffect::Hammer => {
            playback.footfalls(0.)?;
            playback.charge()?;
            Some(2)
        }
        WeaponEffect::LightBowgun => {
            playback.footfalls(0.)?;
            Some(5)
        }
        WeaponEffect::Tonfa => {
            playback.footfalls(0.)?;
            let dragon = [14, 15, 16, 18, 19, 20, 23, 27, 32, 33];
            playback.bank(&load_bank(4010)?, 4010, &dragon)?;
            for &mesh in TONFA_HANDS.iter().chain(TONFA_FEET) {
                playback.blade_strip(mesh)?;
            }
            let fist = [9, 7, 2, 3, 4, 0];
            let evade = load_bank(4012)?;
            playback.bank(&evade, 4012, &fist)?;
            let release = [57, 0, 49, 50, 51, 58, 59, 60];
            playback.bank(&load_bank(4010)?, 4010, &release)?;
            let blood = [0, 3, 6];
            let bleed = load_bank(4011)?;
            playback.bank(&bleed, 4011, &blood)?;
            let extra = [31, 43];
            playback.bank(&load_bank(4010)?, 4010, &extra)?;
            let mut motion = motion_fx(&mhfdat, 11)?;
            let mut routes = BTreeMap::new();
            for row in motion.chunks_exact_mut(18) {
                let kind = half(row, 4)?;
                if matches!(kind, 2..=4 | 6) {
                    let bank = half(row, 6)?;
                    let selector = half(row, 8)?;
                    let next = (3 + dragon.len() + TONFA_HANDS.len() + TONFA_FEET.len() + fist.len() + release.len() + blood.len() + extra.len() + routes.len()) as u16;
                    let route = match routes.entry((bank, selector)) {
                        Entry::Occupied(e) => *e.get(),
                        Entry::Vacant(e) => {
                            let source = load_bank(bank)?;
                            if matches!((bank, selector), (4031, 0..=4) | (4012, 32..=39)) {
                                playback.delayed_bank(&source, bank, &[selector])?;
                            } else {
                                playback.bank(&source, bank, &[selector])?;
                            }
                            *e.insert(next)
                        }
                    };
                    row[8..10].copy_from_slice(&route.to_le_bytes());
                }
            }
            // The shared whetstone player handles w11's family 21 event.
            motion = motion.chunks_exact(18)
                .filter(|row| row[..2] != 1210u16.to_le_bytes())
                .flatten().copied().collect();
            playback.guard_impact()?;
            // 817BFDC8 / 817BFDE8 emit this ground burst outside the clip timeline.
            playback.delayed_bank(&load_bank(4010)?, 4010, &[39])?;
            playback.sharpen()?;
            // Family 101 discharge and the aerial follow-up from 817C069C.
            let pierce = load_bank(4010)?;
            save(
                &out.join("pierce_offsets.bin"),
                playback.delayed_bank_with_offsets(&pierce, 4010, 10)?,
            )?;
            playback.split_delayed_bank(&pierce, 4010, 38, 2)?;
            // 81ED0690 applies the three stages to both wrists; 81ECD974
            // uses the same paired effect callbacks for the evade bonus, and
            // 81ECD848 repeats 4012:31 on both wrists while the bonus lasts.
            playback.bank(&evade, 4012, &[17, 18, 19])?;
            playback.delayed_bank(&evade, 4012, &[30])?;
            playback.bank(&evade, 4012, &[31])?;
            // 816B30E2 uses family 4011 for the periodic blood pulse.
            playback.bank(&bleed, 4011, &[1])?;
            playback.bank(&evade, 4012, &[13, 14, 15, 16])?;
            // Local Vita/GU replay inputs, never packaged in the ARC.
            save(&out.join("4011.bank"), bleed)?;
            save(&out.join("4012.bank"), evade)?;
            playback.bank(&load_bank(4010)?, 4010, &[0, 1, 2, 4, 5])?;
            playback.bank(&load_bank(4010)?, 4010, &[17, 21])?;
            // 81ED18A4 adds these five charge stages outside the MOT timeline.
            playback.bank(&load_bank(4010)?, 4010, &[52, 53, 54, 55, 56])?;
            save(&out.join("motion_fx.bin"), motion)?;
            None
        }
        WeaponEffect::Gunlance => {
            playback.footfalls(0.03)?;
            playback.sword_flash(0)?;
            playback.gunlance_blade()?;
            playback.gunlance_shell_feedback()?;
            playback.wyvern_blast(&load_bank(4004)?)?;
            playback.bank(&load_bank(4006)?, 4006, &[3])?;
            Some(9)
        }
        WeaponEffect::SwordShield => {
            playback.footfalls(0.)?;
            for &id in SNS_STRIPS {
                playback.blade_strip(id)?;
            }
            playback.round_force_ring()?;
            Some(4)
        }
        WeaponEffect::SwitchAxe => {
            let mut keys = Vec::new();
            for &(bank, selectors) in effects {
                for selector in selectors {
                    keys.extend(bank.to_le_bytes());
                    keys.extend(selector.to_le_bytes());
                }
            }
            save(&out.join("selectors.bin"), keys)?;
            playback.footfalls(0.)?;
            playback.switch_axe_cartridge()?;
            Some(12)
        }
        WeaponEffect::GreatSword => {
            let weapon = load_bank(4022)?;
            let dry = load_bank(4035)?;
            let wet = load_bank(4036)?;
            playback.bank(&weapon, 4022, &[4, 9, 11, 12, 13])?;
            playback.bank(&dry, 4035, &[3, 4, 14])?;
            playback.bank(&wet, 4036, &[4, 14])?;
            // Source clips 1469 (sprint slash) and 1474 (successful guard).
            playback.bank(&weapon, 4022, &[15, 17])?;
            playback.bank(&dry, 4035, &[15])?;
            playback.bank(&wet, 4036, &[15])?;
            Some(0)
        }
        WeaponEffect::DualBlades => {
            let params = crate::hunter::dual_blades_parameters(&mhfdat)?;
            playback.dual_blades(params)?;
            playback.bank(&load_bank(4021)?, 4021, &[2, 3])?;
            for bank in [4035, 4036] {
                playback.bank(&load_bank(bank)?, bank, &[2, 5, 6, 12, 13])?;
            }
            playback.dual_blade_swing()?;
            playback.bank(&load_bank(4002)?, 4002, &[2])?;
            playback.bank(&load_bank(4021)?, 4021, &[0])?;
            for bank in [4035, 4036] {
                playback.bank(&load_bank(bank)?, bank, &[4])?;
            }
            playback.dual_blade_glows(params, true)?;
            Some(6)
        }
        WeaponEffect::LongSword => {
            for mesh in 504..=512 {
                playback.blade_strip(mesh)?;
            }
            playback.bank(&load_bank(4035)?, 4035, &[11, 13, 14])?;
            playback.footfalls(0.)?;
            playback.spirit_full()?;
            playback.bank(&load_bank(4036)?, 4036, &[11, 13, 14])?;
            Some(7)
        }
        WeaponEffect::MagnetSpike => {
            let bank = load_bank(4037)?;
            // FZ 8102CDDC, effects A and 6. One FZ update is two GU frames.
            playback.staggered_bank(&bank, 4037, 21, &[
                (8, [30., 0., -100.]), (12, [60., 0., 10.]), (16, [30., 0., 100.]),
            ])?;
            playback.staggered_bank(&bank, 4037, 21, &[
                (0, [0., 0., 40.]), (12, [0., 0., 100.]), (24, [0., 0., 170.]),
            ])?;
            // 8102CDDC requests 11/12 share the joint flash, endpoint flash,
            // and direction-dependent pulse.
            playback.bank(&bank, 4037, &[1, 77, 78])?;
            // 8102CDDC requests 13/14 emit the activation flash and the
            // distinct periodic effects for each form.
            let bank_4038 = load_bank(4038)?;
            playback.bank(&bank_4038, 4038, &[16])?;
            playback.bank(&bank, 4037, &[85, 86, 87, 88])?;
            // 8116783E requests this flash on the first successful contact.
            playback.bank(&bank_4038, 4038, &[34])?;
            // 8102CDDC request 15, including the local-only upper flash.
            playback.bank(&bank_4038, 4038, &[45, 46, 47, 48])?;
            playback.bank(&bank, 4037, &[84])?;
            // Request 16 is the ordinary impact's separate visual sequence.
            playback.bank(&bank_4038, 4038, &[50, 51, 52])?;
            playback.bank(&bank, 4037, &[83])?;
            // Magnet Bind readiness, 8102CDDC request 7.
            playback.bank(&bank, 4037, &[54])?;
            // Authored bind drop and finisher effects, selected by motion_fx.
            playback.bank(&bank, 4037, &[3, 4, 20, 27, 28, 36, 38, 63, 65, 90, 93])?;
            playback.bank(&bank_4038, 4038, &[36])?;
            // Monster-side restraint and release, 81142966 / 811425BC.
            playback.bank(&bank, 4037, &[45, 46, 48])?;
            // Caster-only confirmation/release and the aimed pulse.
            playback.bank(&bank, 4037, &[42, 44])?;
            playback.bank(&bank_4038, 4038, &[30])?;
            // Index the ordinary (unmodified) bank routes already compiled above.
            let mut routes: BTreeMap<(u16, u16), u16> = BTreeMap::new();
            for (bank, start, selectors) in [
                (4037, 0, &[11, 14, 70, 71, 22][..]), (4035, 5, &[2]), (4036, 6, &[2]),
                (4037, 9, &[1, 77, 78]), (4038, 12, &[16]), (4037, 13, &[85, 86, 87, 88]),
                (4038, 17, &[34, 45, 46, 47, 48]), (4037, 22, &[84]),
                (4038, 23, &[50, 51, 52]), (4037, 26, &[83, 54, 3, 4, 20, 27, 28, 36, 38, 63, 65, 90, 93]),
                (4038, 39, &[36]), (4037, 40, &[45, 46, 48, 42, 44]), (4038, 45, &[30]),
            ] {
                for (i, &selector) in selectors.iter().enumerate() {
                    routes.insert((bank, selector), start + i as u16);
                }
            }
            playback.footfalls(0.)?;
            let mut next = 49;
            let motion = motion_fx(&mhfdat, 13)?;
            let mut keys = std::collections::BTreeSet::from([(4038, 17), (4038, 14)]);
            for row in motion.chunks_exact(18) {
                let kind = half(row, 4)?;
                if kind != 1 {
                    let bank = half(row, 6)?;
                    let selector = half(row, 8)?;
                    keys.insert((bank, selector));
                    if kind == 5 { keys.insert((bank + 1, selector)); }
                }
            }
            // 81221D50 clip switch, 81226156 charge entry, and delayed
            // attraction/impact requests in 8102CDDC. Preserve earlier route IDs.
            let native = [0, 1, 2, 3, 5, 7, 20, 21, 26, 28, 34, 40, 48, 55, 56, 57,
                58, 59, 61, 62, 64, 69, 79, 93, 94].map(|n| (4037, n));
            // 812275F0: activation, activation without E502, and periodic spark.
            let magnet_star = [(4038, 40), (4038, 41), (4038, 42)];
            for key @ (bank, selector) in keys.into_iter().chain(native).chain([(4038, 18), (4037, 74), (4037, 73)]).chain(magnet_star) {
                if let Entry::Vacant(slot) = routes.entry(key) {
                    playback.bank(&load_bank(bank)?, bank, &[selector])
                        .with_context(|| format!("w13 effect {bank}:{selector}"))?;
                    slot.insert(next);
                    next += 1;
                }
            }
            // Common 413 submits family 21 from 817BEDEC at frame 274.
            playback.sharpen()?;
            playback.contact_dust(3, 0.)?;
            let mut index = Vec::new();
            for ((bank, selector), route) in routes {
                index.extend(bank.to_le_bytes());
                index.extend(selector.to_le_bytes());
                index.extend(route.to_le_bytes());
            }
            save(&out.join("selectors.bin"), index)?;
            Some(13)
        }
    };
    if let Some(weapon_id) = motion_weapon {
        let mut motion = motion_fx(&mhfdat, weapon_id)?;
        if weapon_id == 13 {
            // Keep the source w13 particle-bank ordering. The converted clip
            // 1018 uses plcom 413, whose only FX event is a type-8 no-op.
            motion = motion.chunks_exact(18)
                .filter(|row| row[..2] != 1018u16.to_le_bytes())
                .flatten().copied().collect();
        }
        save(&out.join("motion_fx.bin"), motion)?;
    }
    let pair = pac::member(&bundle, 0)?;
    let bytes = pac::member(&pair, 0)?;
    let images = pac::member(&bundle, 1)?;
    let mut assets = vec![];
    let mrl = effect_material(&weapon)?;
    let mut bindings = String::from("mesh\tmaterial\ttexture_slot\tatlas\n");
    let main_strip: &[u16] = match weapon_effect {
        WeaponEffect::Tonfa => TONFA_HANDS,
        WeaponEffect::SwordShield => SNS_STRIPS,
        WeaponEffect::DualBlades => &[501, 504, 505],
        WeaponEffect::LongSword => &[501, 504, 505, 506, 507, 508, 509, 510, 511, 512],
        _ => &[],
    };
    if !main_strip.is_empty() {
        let extra: &[u16] = if dual_blades { &[502, 503] } else { &[] };
        let feet = if matches!(weapon_effect, WeaponEffect::Tonfa) { TONFA_FEET } else { &[] };
        let strips = [feet, main_strip, extra];
        let spans = blade_trails(&bundle, &mrl, &mut assets, namespace, strips)?;
        if !feet.is_empty() {
            let bytes = [spans[1], spans[0]].into_iter().flat_map(f32::to_le_bytes).collect::<Vec<_>>();
            save(&out.join("trail_spans.bin"), bytes)?;
        } else if !dual_blades {
            save(&out.join("trail_span.bin"), spans[1].to_le_bytes().to_vec())?;
        }
        for &id in strips.into_iter().flatten() {
            playback.meshes.remove(&usize::from(id));
        }
    }
    assets.extend(mesh_assets(
        &bytes,
        &images,
        &mrl,
        &mut playback,
        namespace,
        !matches!(weapon_effect, WeaponEffect::GreatSword),
        &mut bindings,
    )?);
    let (effects, routes) = playback.finish();
    assets.extend(effects);
    save(&out.join("routes.bin"), routes)?;
    fs::write(out.join("bindings.tsv"), bindings)?;
    Ok(assets)
}

// 817BE150 resolves the weapon's clip directory from mhfdat + 0x618.
// 817BD900 replays these records independently of the action's hit program.
fn motion_fx(data: &[u8], weapon_id: usize) -> Result<Vec<u8>> {
    let word = |at: usize| -> Result<usize> {
        Ok(u32::from_le_bytes(
            data.get(at..at + 4)
                .context("short motion FX directory")?
                .try_into()?,
        ) as usize)
    };
    let weapon = word(0x618)? + (weapon_id + 1) * 8;
    let clips = word(weapon + 4)?;
    let mut rows = Vec::new();
    for i in 0..usize::from(half(data, weapon)?) {
        let entry = clips + 8 * i;
        let clip = half(data, entry)?;
        let start = word(entry + 4)?;
        let size = 16 * usize::from(half(data, entry + 2)?);
        for row in data
            .get(start..start + size)
            .context("short motion FX track")?
            .chunks_exact(16)
        {
            let kind = half(row, 2)?;
            let bank = half(row, 4)?;
            let selector = half(row, 6)?;
            let keep = match (weapon_id, clip, kind) {
                (_, _, 8) => false, // 817BD8FE immediately returns.
                (2, _, 1 | 5 | 6) => true,
                (2, _, _) => anyhow::bail!("unknown w02 motion FX {clip}: {row:?}"),
                (5, _, 1) if selector == 100 => true,
                (5, 1030, 5) if (bank, selector) == (4035, 7) => true,
                (5, _, _) => anyhow::bail!("unsupported w05 motion FX row {clip}: {row:?}"),
                (0, 1465 | 1476, 5..=7) => (bank, selector) != (4022, 8), // Alpha stays zero.
                (0, 1469 | 1474, 5 | 6) => true,
                (6, 1444..=1447, 0 | 3 | 5 | 7) | (6, 1448, 2 | 5) | (6, 1450, 0) => true,
                (4 | 9, _, 1 | 3..=7) => true,
                (12, _, 1 | 5..=7) => true,
                (11, _, 0..=4 | 6) => true,
                (13, _, 1 | 5..=7) => true,
                (13, _, _) => anyhow::bail!("unsupported w13 motion FX row {clip}: {row:?}"),
                (7, _, _) => match (kind, bank, selector, row[8], row[9]) {
                    (0, 5, _, 0, 0)
                    | (1, 0 | 3 | 4 | 7 | 10 | 20, 100, 0 | 5 | 8 | 10, 0)
                    | (3, 4023, 17, 10, 0)
                    | (5, 4035, 2 | 6 | 11 | 13 | 14, 0, 0 | 2 | 4)
                    | (6, 4035, 2, 0, 3)
                    | (6, 4023, 0..=18, 0, 0 | 2 | 3 | 4)
                    | (6, 4023, 0..=18, 10, 0 | 5) => true,
                    _ => anyhow::bail!("unsupported w07 motion FX row {clip}: {row:?}"),
                },
                _ => false,
            };
            if keep {
                rows.push((clip, row));
            }
        }
    }
    ensure!(!rows.is_empty(), "missing weapon {weapon_id} motion FX");
    // 818046B2 submits bank 4006/3 on joint 14 at FZ frame 40.
    let mut guard_flash = [0; 16];
    if weapon_id == 9 {
        for (at, value) in [(0, 40u16), (2, 3), (4, 4006), (6, 3), (12, 75), (14, 10)] {
            guard_flash[at..at + 2].copy_from_slice(&value.to_le_bytes());
        }
        guard_flash[8] = 14;
        rows.push((1447, &guard_flash));
    }
    rows.sort_by_key(|&(clip, _)| clip);
    let mut output = Vec::with_capacity(rows.len() * 18);
    for (clip, row) in rows {
        output.extend(clip.to_le_bytes());
        output.extend_from_slice(row);
    }
    Ok(output)
}

// FZ 81F8B4F8 uses model bank 4 (effect.bin members 8/9). Each
// successive pair of vertices is rigidly bound to one historical pose.
fn blade_trails(
    bundle: &[u8],
    mrl: &[u8],
    assets: &mut Vec<Asset>,
    namespace: &str,
    strips: [&[u16]; 3],
) -> Result<[f32; 3]> {
    let pair = pac::member(bundle, 8)?;
    let bytes = pac::member(&pair, 0)?;
    let model = Fmod::parse(&bytes)?;
    let images = pac::member(bundle, 9)?;
    // The two demon trails bind separate runtime buffers backed by the same strip.
    let mut spans = [0.; 3];
    for (object, ids) in strips.into_iter().enumerate() {
        if ids.is_empty() {
            continue;
        }
        let obj = model
            .objects()
            .nth(object)
            .context("missing FZ blade trail")?;
        let mut mesh = model::static_mesh(obj)?;
        let span = mesh.vertices.first().context("empty blade strip")?.position.z;
        ensure!(span > 0., "invalid blade span");
        spans[object] = span;
        let skin = &obj
            .weights()
            .context("missing blade history weights")?
            .vertices;
        ensure!(
            mesh.vertices.len() == if object == 0 { 50 } else { 48 } && skin.len() == mesh.vertices.len(),
            "unexpected blade strip size"
        );
        let uv = &obj.uvs().context("missing blade UVs")?.values;
        for (i, vert) in mesh.vertices.iter_mut().enumerate() {
            let [weight] = skin[i].influences.as_slice() else {
                anyhow::bail!("unexpected blade skin")
            };
            // The foot strip has a UV seam at bone 18. The source emits bones
            // 18..2 followed by 25..18, duplicating the seam's vertex pair.
            let bone = if object == 0 { (16 + 24 - i / 2) % 24 + 2 } else { 25 - i / 2 };
            ensure!(
                weight.weight == 100. && weight.bone_index as usize == bone,
                "unexpected blade pose order"
            );
            // Remove the bind-pose spacing between adjacent bones. The
            // runtime places each vertex pair using that bone's sampled pose.
            vert.position.x = 0.;
            vert.uv = glam::Vec2::from_array(uv[i]);
        }
        let (mat, mut strip) = mesh.strips.pop_first().context("missing blade strip")?;
        if object == 0 {
            // The two seam pairs differ by one wrapped V coordinate. Fold
            // the foot mesh into the same 24-pair order as the wrist strip.
            for vertex in &mut mesh.vertices[..34] { vertex.uv.y -= 1.; }
            mesh.vertices.truncate(48);
            mesh.vertices.rotate_right(14);
            for index in strip.iter_mut().filter(|i| **i != u16::MAX) {
                *index = if *index < 34 { *index + 14 } else { *index - 34 };
            }
        }
        ensure!(mesh.strips.is_empty(), "unexpected blade materials");
        mesh.strips.insert(0, strip);
        let mat = model
            .materials()
            .nth(mat as usize)
            .context("missing blade material")?;
        let [slot] = mat.texture_indices.as_slice() else {
            anyhow::bail!("unexpected blade textures")
        };
        let tex_id = model
            .textures()
            .nth(*slot as usize)
            .context("missing blade atlas")?
            .image_id;
        let atlas = format!(r"effect\{namespace}\blade_atlas{tex_id}");
        if !assets
            .iter()
            .any(|a| a.kind == arc::TEXTURE && a.name == atlas)
        {
            let png = image::decode(&pac::member(&images, tex_id as usize)?)?;
            assets.push(Asset {
                name: atlas.clone(),
                kind: arc::TEXTURE,
                data: tex::rgba8_unmipped(png.width, png.height, &png.rgba)?,
            });
        }
        let colors = obj.colors().map(|c| {
            let mut rgba: Vec<_> = c.values.iter().map(|v| v.map(|x| x / 255.)).collect();
            if object == 0 {
                rgba.truncate(48);
                rgba.rotate_right(14);
            }
            rgba
        });
        let material = mhgu_resource::mrl::effect(mrl, "blade", &atlas, false)?;
        let strip =
            mhgu_resource::model::static_colored(&mesh, &["blade".into()], colors.as_deref())?;
        for id in ids {
            let name = format!(r"effect\{namespace}\m{id}");
            assets.push(Asset {
                name: name.clone(),
                kind: arc::MATERIAL,
                data: material.clone(),
            });
            assets.push(Asset {
                name,
                kind: arc::MODEL,
                data: strip.clone(),
            });
        }
    }
    Ok(spans)
}
