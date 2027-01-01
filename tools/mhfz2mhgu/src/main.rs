mod hunter;
mod hunter_fx;
mod azure;
mod drill;
mod cut_arc;
mod hunter_hud;
use mhfz2mhgu::{model, sound};
mod motion;
mod package;
mod relics;
mod tonfa;
mod zin;
mod guan;

use anyhow::{Context, Result};
use clap::{Args, Parser, Subcommand};
use mhf_resource::{fmod::Fmod, motion::MotionArchive, pac, rig::Rig};
use std::{
    fs,
    path::{Path, PathBuf},
};

#[derive(Parser)]
#[command(version, about = "Convert Frontier assets to MHGU (Switch) resources")]
struct Cli {
    #[command(subcommand)]
    command: Command,
}

#[derive(Args)]
struct ModelArchive {
    /// Frontier model PAC
    pac: PathBuf,
    /// PAC member that contains the FMOD and FSKL pair
    #[arg(long, default_value_t = 0)]
    model_member: usize,
}
impl ModelArchive {
    fn open(&self) -> Result<(Vec<u8>, Vec<u8>, Rig)> {
        let pac = pac::decode(read(&self.pac)?)?;
        let pair = pac::member(&pac, self.model_member)?;
        let rig = Rig::parse(&pac::member(&pair, 1)?).context("read FSKL")?;
        Ok((pac, pair, rig))
    }
}

#[derive(Subcommand)]
enum Command {
    /// Convert Extreme Hammer motion, collision, sound and effect data.
    Hammer {
        dat: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert the paired Extreme light bowgun motion banks and w05 combat data.
    LightBowgun {
        dat: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Retarget a Frontier Guanzorumu switch axe to GU w08's native g20 motions.
    GuanAxe {
        dat: PathBuf,
        #[arg(long)]
        romfs: PathBuf,
        #[arg(long, value_parser = ["wi759", "wi760"])]
        model: String,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Build the supplemental weapon appearance archives and Zinogre bolt assets.
    ZinWeapons {
        dat: PathBuf,
        #[arg(long)]
        material_template: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert both shared T222 kick motions from the client's dat directory.
    ShurenMotions {
        dat: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// T184 Adaptation, impact flash from 3010:2.
    AdaptEffects {
        effect_bin: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert T182 soul auras from bank 3010.
    KatsuEffects {
        effect_bin: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert the enhanced critical hit flash for E252.
    GarouEffects {
        effect_bin: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert the lance drill impulse and sound.
    DrillEffects {
        dat: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert the cutting arc shot visuals and bow cues.
    CutArcEffects {
        dat: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Extract the cluster attachment and blast routes.
    ClusterEffects {
        dat: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert the scatter shot impact from bank 3017.
    ScatterEffects {
        effect_bin: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert SnS vacuum particles for the sigil pack.
    VacuumEffects {
        dat: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert the sword aura (87/2) from effect.bin.
    AzureEffects {
        effect_bin: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert the common 87/3 weapon sigil flash from effect.bin.
    SigilEffects {
        effect_bin: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert weapon secret skill particle cues.
    HidenEffects {
        effect_bin: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert MHF-Z E518 (Reflection +4) from effect.bin.
    ReflectEffects {
        effect_bin: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// E453/E454 ammunition conservation flash.
    AmmoSaveEffects {
        effect_bin: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// E523 distance markers, activation, sustained aura and sound.
    GapEffects {
        effect_bin: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert E460/E461 hit effects from MHF-Z.
    VampireEffects {
        effect_bin: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert E520 sustained effects from MHF-Z.
    MakunashiEffects {
        effect_bin: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert E514 guard and sustained effects from MHF-Z.
    ShifukuEffects {
        effect_bin: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert E516 stage effects from MHF-Z.
    MoushinEffects {
        effect_bin: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert the two evasion skills, keeping separate particle banks.
    EvasionEffects {
        effect_bin: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
        #[arg(long)]
        sharpness: bool,
    },
    /// Convert E494 activation and sustained lightning from MHF-Z.
    ThunderEffects {
        effect_bin: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert the four MHF-Z E529 (Lion) particle routes from effect.bin.
    LionEffects {
        effect_bin: PathBuf,
        /// GU quest/w00.arc supplies the native particle and material templates.
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Extract the original great sword emitters, their GU meshes and effect atlases.
    GreatSwordEffects {
        dat: PathBuf,
        /// GU quest/w00.arc, which supplies the native particle material
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert the original Frontier great sword's private sound resources for GU.
    GreatSwordSound {
        dat: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Join Frontier great sword motion layers and map them to GU hunter joints
    GreatSwordMotions {
        /// Frontier dat directory (motion/w00.mot and parts/<sex>00/<sex>_editpl.bin)
        dat: PathBuf,
        /// Output independent GU motion ARC; never replaces a native style
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Extract the FZ extreme great sword action program with file-relative offsets
    GreatSwordActions {
        /// Frontier dat directory (mhfdat.bin and mhfsdt.bin)
        dat: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Build the Extreme Gunlance action program and private GU resources.
    Gunlance {
        dat: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Build the Extreme Sword and Shield action program and private GU resources.
    SwordShield {
        dat: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Build the independent Frontier Switch Axe F motion, action, hit and sound resources.
    SwitchAxe {
        dat: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Build the Extreme Tonfa equipment and private battle resources.
    Tonfa {
        dat: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(long)]
        material_template: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert the local Frontier Magnet Spike motions, sound, effects and battle tables.
    MagnetSpikeBattle {
        dat: PathBuf,
        /// Also include the trial weapon model in magnet_spike.arc.
        #[arg(long)]
        material_template: Option<PathBuf>,
        /// Include effects using the particle proof and material from the GU great sword archive.
        #[arg(long)]
        gu_weapon: Option<PathBuf>,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert the original long sword effect banks and animation sounds.
    LongSwordEffects {
        dat: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    LongSwordSound {
        dat: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert Frontier w07 motions and their equipment events.
    LongSwordMotions {
        dat: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Extract the original long sword state, branch, event and contact tables.
    LongSwordActions {
        dat: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert the paired Frontier dual-blade motion directories.
    DualBladesMotions {
        dat: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Extract Frontier dual-blade moves, contacts and weapon parameters.
    DualBladesActions {
        dat: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert the Frontier dual-blade motion sound timeline and request banks.
    DualBladesSound {
        dat: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Sample Encouragement status animations from PC mhf.bin.
    EncourageHud {
        dat: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// E453/E454: sequences 4:27 to 4:30.
    AmmoHud {
        dat: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Extract the static skill status icons used by the plugin from PC mhf.bin.
    SkillHud {
        dat: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Extract the dual-equipment Hiden status icon from PC mhf.bin.
    HidenHud {
        dat: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Build the spirit and cut gauge backing for the long sword.
    LongSwordHud {
        dat: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Build the flame gauge and blade-polish sprite atlas.
    DualBladesHud {
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert the Frontier dual-blade evade particle bank.
    DualBladesEffects {
        dat: PathBuf,
        #[arg(long)]
        gu_weapon: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Show the source model, skeleton and motion groups before converting
    Inspect {
        #[command(flatten)]
        source: ModelArchive,
        #[arg(long, default_value_t = 2)]
        motion_member: usize,
    },
    /// Write a skinned MOD 0xD4 mesh with its skeleton and inverse bind matrices
    Model {
        #[command(flatten)]
        source: ModelArchive,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Write an LMT v67 animation list for one source MOT group
    Motion {
        #[command(flatten)]
        source: ModelArchive,
        #[arg(long, default_value_t = 2)]
        motion_member: usize,
        #[arg(long)]
        group: usize,
        /// Only export this slot, retaining its original index in the list
        #[arg(long)]
        slot: Option<usize>,
        /// FSKL root-table ordinal, for ambiguous bindings
        #[arg(long)]
        root: Option<usize>,
        /// FSKL motion tag, for ambiguous bindings
        #[arg(long)]
        tag: Option<u16>,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert the three relics and original event Magnet Spike from wk000.
    FrontierRelics {
        archive: PathBuf,
        #[arg(long)]
        material_template: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Convert an original Frontier weapon model, skeleton and textures to a GU ARC.
    WeaponModel {
        archive: PathBuf,
        #[arg(long)]
        member: String,
        #[arg(long)]
        material_template: PathBuf,
        #[arg(long)]
        name: String,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Import the retail Magnet Spike icon from the Frontier UI atlas.
    MagnetSpikeIcon {
        dat: PathBuf,
        #[arg(short, long)]
        output: PathBuf,
    },
    /// Build a visual resource ARC (model, materials, textures and a motion group)
    Package {
        #[command(flatten)]
        source: ModelArchive,
        /// Native MRL or ARC with static opaque and cutout materials
        #[arg(long)]
        material_template: PathBuf,
        /// Target resource stem
        #[arg(long)]
        name: String,
        #[arg(long, default_value_t = 1)]
        texture_member: usize,
        #[arg(long, default_value_t = 2)]
        motion_member: usize,
        #[arg(long, default_value_t = 0)]
        group: usize,
        #[arg(short, long)]
        output: PathBuf,
    },
}

fn read(path: &Path) -> Result<Vec<u8>> {
    fs::read(path).with_context(|| format!("read {}", path.display()))
}

fn save(path: &Path, bytes: Vec<u8>) -> Result<()> {
    fs::write(path, &bytes).with_context(|| format!("write {}", path.display()))?;
    println!("{} ({} bytes)", path.display(), bytes.len());
    Ok(())
}

fn main() -> Result<()> {
    match Cli::parse().command {
        Command::GuanAxe { dat, romfs, model, output } => {
            save(&output, guan::build(&dat, &romfs, &model)?)
        }
        Command::ZinWeapons { dat, material_template, gu_weapon, output } => {
            zin::build(&dat, &material_template, &output)?;
            hunter_fx::zin_bolt(&dat.join("effect.bin"), &output.join("bolt"), &gu_weapon)
        }
        Command::ShurenMotions { dat, output } => {
            fs::write(output, hunter::shuren_motions(&dat)?)?;
            Ok(())
        }
        Command::AdaptEffects { effect_bin, gu_weapon, output } => {
            hunter_fx::adapt(&effect_bin, &output, &gu_weapon)
        }
        Command::KatsuEffects { effect_bin, gu_weapon, output } => {
            hunter_fx::katsu(&effect_bin, &output, &gu_weapon)
        }
        Command::GarouEffects { effect_bin, gu_weapon, output } => {
            hunter_fx::garou(&effect_bin, &output, &gu_weapon)
        }
        Command::SigilEffects { effect_bin, gu_weapon, output } => {
            hunter_fx::sigil(&effect_bin, &output, &gu_weapon)
        }
        Command::DrillEffects { dat, gu_weapon, output } => {
            drill::extract(&dat, &output, &gu_weapon)
        }
        Command::CutArcEffects { dat, gu_weapon, output } => {
            cut_arc::extract(&dat, &output, &gu_weapon)
        }
        Command::ClusterEffects { dat, gu_weapon, output } => {
            hunter_fx::cluster(&dat.join("effect.bin"), &output, &gu_weapon)?;
            let assets = mhfz2mhgu::sound::cluster(&dat)?;
            save(&output.join("sound.arc"), mhgu_resource::arc::encode(&assets)?)
        }
        Command::ScatterEffects { effect_bin, gu_weapon, output } => {
            hunter_fx::scatter(&effect_bin, &output, &gu_weapon)
        }
        Command::VacuumEffects { dat, gu_weapon, output } => {
            hunter_fx::vacuum(&dat, &output, &gu_weapon)
        }
        Command::AzureEffects { effect_bin, gu_weapon, output } => {
            azure::extract(&effect_bin, &output, &gu_weapon)
        }
        Command::HidenEffects { effect_bin, gu_weapon, output } => {
            hunter_fx::hiden(&effect_bin, &output, &gu_weapon)
        }
        Command::ReflectEffects { effect_bin, gu_weapon, output } => {
            hunter_fx::reflect(&effect_bin, &output, &gu_weapon)
        }
        Command::AmmoSaveEffects { effect_bin, gu_weapon, output } => {
            hunter_fx::ammo_save(&effect_bin, &output, &gu_weapon)
        }
        Command::GapEffects { effect_bin, gu_weapon, output } => {
            hunter_fx::gap(&effect_bin, &output, &gu_weapon)
        }
        Command::VampireEffects { effect_bin, gu_weapon, output } => {
            hunter_fx::vampire(&effect_bin, &output, &gu_weapon)
        }
        Command::MakunashiEffects { effect_bin, gu_weapon, output } => {
            hunter_fx::makunashi(&effect_bin, &output, &gu_weapon)
        }
        Command::ShifukuEffects { effect_bin, gu_weapon, output } => {
            hunter_fx::shifuku(&effect_bin, &output, &gu_weapon)
        }
        Command::MoushinEffects { effect_bin, gu_weapon, output } => {
            hunter_fx::moushin(&effect_bin, &output, &gu_weapon)
        }
        Command::EvasionEffects { effect_bin, gu_weapon, output, sharpness } => {
            if sharpness {
                let dat = effect_bin.parent().context("missing dat directory")?;
                hunter_fx::kouryu(&effect_bin, &output, &gu_weapon)?;
                save(&output.join("kouryu.rgba"), hunter_hud::kouryu(dat)?)
            } else {
                hunter_fx::kougeki(&effect_bin, &output, &gu_weapon)
            }
        }
        Command::ThunderEffects { effect_bin, gu_weapon, output } => {
            hunter_fx::thunder(&effect_bin, &output, &gu_weapon)
        }
        Command::LionEffects { effect_bin, gu_weapon, output } => {
            hunter_fx::lion(&effect_bin, &output, &gu_weapon)
        }
        Command::GreatSwordEffects {
            dat,
            output,
            gu_weapon,
        } => hunter_fx::extract(&dat, &output, &gu_weapon),
        Command::GreatSwordSound { dat, output } => {
            let (assets, timeline) = sound::great_sword(&dat)?;
            save(&output.with_extension("fgse"), timeline)?;
            save(&output, mhgu_resource::arc::encode(&assets)?)
        }
        Command::GreatSwordActions { dat, output } => {
            save(&output, hunter::actions(&dat, hunter::Weapon::GreatSword)?)
        }
        Command::GreatSwordMotions { dat, output } => save(
            &output,
            hunter::motions(&dat, hunter::Weapon::GreatSword)?,
        ),
        Command::Hammer { dat, gu_weapon, output } => {
            fs::create_dir_all(&output)?;
            let kind = hunter::Weapon::Hammer;
            save(&output.join("motions.arc"), hunter::motions(&dat, kind)?)?;
            save(&output.join("hammer.fhma"), hunter::actions(&dat, kind)?)?;
            hunter::hammer_shapes(&dat, &output)?;
            hunter_fx::hammer(&dat, &output.join("effects"), &gu_weapon)?;
            let (assets, timeline) = sound::hammer(&dat)?;
            save(&output.join("frontier_hm_sound.flse"), timeline)?;
            save(&output.join("sound.arc"), mhgu_resource::arc::encode(&assets)?)
        }
        Command::LightBowgun { dat, gu_weapon, output } => {
            fs::create_dir_all(&output)?;
            let kind = hunter::Weapon::LightBowgun;
            save(&output.join("motions.arc"), hunter::motions(&dat, kind)?)?;
            save(&output.join("light_bowgun.flbg"), hunter::actions(&dat, kind)?)?;
            save(&output.join("just.bin"), hunter::light_bowgun_just(&dat)?)?;
            save(&output.join("gauge.bin"), hunter_hud::light_bowgun(&dat)?)?;
            hunter::blade_shapes(&dat, &output, &[8], 1)?;
            hunter_fx::light_bowgun(&dat, &output.join("effects"), &gu_weapon)?;
            let (assets, timeline) = sound::light_bowgun(&dat)?;
            save(&output.join("frontier_lbg_sound.flse"), timeline)?;
            save(&output.join("sound.arc"), mhgu_resource::arc::encode(&assets)?)
        }
        Command::Gunlance { dat, gu_weapon, output } => {
            fs::create_dir_all(&output)?;
            let kind = hunter::Weapon::Gunlance;
            save(&output.join("motions.arc"), hunter::motions(&dat, kind)?)?;
            save(&output.join("gunlance.fgla"), hunter::actions(&dat, kind)?)?;
            hunter::gunlance_combat_resources(&dat, &output)?;
            let (assets, timeline) = sound::gunlance(&dat)?;
            save(&output.join("frontier_gl_sound.flse"), timeline)?;
            save(&output.join("sound.arc"), mhgu_resource::arc::encode(&assets)?)?;
            hunter_fx::gunlance(&dat, &output.join("effects"), &gu_weapon)
        }
        Command::SwordShield { dat, gu_weapon, output } => {
            fs::create_dir_all(&output)?;
            let kind = hunter::Weapon::SwordShield;
            save(&output.join("motions.arc"), hunter::motions(&dat, kind)?)?;
            save(&output.join("sword_shield.fsns"), hunter::actions(&dat, kind)?)?;
            hunter::blade_shapes(&dat, &output, &[6, 7, 23, 28, 29], 1)?;
            let (assets, timeline) = sound::sword_shield(&dat)?;
            save(&output.join("frontier_sns_sound.flse"), timeline)?;
            save(&output.join("sound.arc"), mhgu_resource::arc::encode(&assets)?)?;
            hunter_fx::sword_shield(&dat, &output.join("effects"), &gu_weapon)
        }
        Command::SwitchAxe { dat, gu_weapon, output } => {
            fs::create_dir_all(&output)?;
            save(&output.join("gauge.tex"),hunter_hud::switch_axe(&dat)?)?;
            hunter_fx::switch_axe(&dat, &output.join("effects"), &gu_weapon)?;
            save(
                &output.join("motions.arc"),
                hunter::motions(&dat, hunter::Weapon::SwitchAxe)?,
            )?;
            save(
                &output.join("switch_axe.fsaa"),
                hunter::actions(&dat, hunter::Weapon::SwitchAxe)?,
            )?;
            hunter::switch_axe_shapes(&dat, &output)?;
            let (assets, timeline) = sound::switch_axe(&dat)?;
            save(&output.join("frontier_sa_sound.flse"), timeline)?;
            save(
                &output.join("sound.arc"),
                mhgu_resource::arc::encode(&assets)?,
            )
        }
        Command::Tonfa { dat, material_template, gu_weapon, output } => tonfa::build(&dat, &material_template, &gu_weapon, &output),
        Command::MagnetSpikeBattle {
            dat,
            material_template,
            gu_weapon,
            output,
        } => {
            fs::create_dir_all(&output)?;
            let weapon = hunter::Weapon::MagnetSpike;
            let motions = hunter::motion_assets(&dat, weapon)?;
            let (archive, mut assets) = if let Some(template) = material_template {
                let mut appearance = Vec::new();
                for name in ["wk400", "wk451"] {
                    appearance.extend(package::weapon_assets(
                        &dat.join("extend/wk000.abn"),
                        &format!("{name}.bin"),
                        &template,
                        &format!(r"weapon\frontier\magnet_spike\{name}"),
                    )?);
                }
                appearance.extend(motions);
                ("magnet_spike.arc", appearance)
            } else {
                ("motions.arc", motions)
            };
            let program = hunter::actions(&dat, weapon)?;
            let (sounds, timeline) = sound::magnet_spike(&dat)?;
            assets.extend(sounds);
            assets.push(mhgu_resource::arc::Asset {
                name: r"GUI\frontier_magnet_spike\flash".into(),
                kind: mhgu_resource::arc::TEXTURE,
                data: hunter_hud::magnet_spike(&dat)?,
            });
            assets.push(mhgu_resource::arc::Asset {
                name: r"GUI\frontier_magnet_spike\panel".into(),
                kind: mhgu_resource::arc::TEXTURE,
                data: hunter_hud::magnet_panel(&dat)?,
            });
            assets.push(mhgu_resource::arc::Asset {
                name: r"GUI\frontier_magnet_spike\reticle".into(),
                kind: mhgu_resource::arc::TEXTURE,
                data: hunter_hud::magnet_reticle(&dat)?,
            });
            if let Some(gu_weapon) = gu_weapon {
                assets.extend(hunter_fx::magnet_spike(&dat, &output.join("effects"), &gu_weapon)?);
            }
            save(&output.join(archive), mhgu_resource::arc::encode(&assets)?)?;
            save(&output.join("frontier_ms_sound.flse"), timeline)?;
            save(&output.join("magnet_spike.fmsa"), program)
        }
        Command::LongSwordSound { dat, output } => {
            let (assets, timeline) = sound::long_sword(&dat)?;
            save(&output.with_extension("flse"), timeline)?;
            save(&output, mhgu_resource::arc::encode(&assets)?)
        }
        Command::LongSwordEffects {
            dat,
            gu_weapon,
            output,
        } => hunter_fx::long_sword(&dat, &output, &gu_weapon),
        Command::LongSwordMotions { dat, output } => save(
            &output,
            hunter::motions(&dat, hunter::Weapon::LongSword)?,
        ),
        Command::LongSwordActions { dat, output } => {
            hunter::blade_shapes(&dat, output.parent().unwrap_or(Path::new(".")), &[0, 32, 33], 3)?;
            save(&output, hunter::actions(&dat, hunter::Weapon::LongSword)?)
        }
        Command::DualBladesMotions { dat, output } => save(
            &output,
            hunter::motions(&dat, hunter::Weapon::DualBlades)?,
        ),
        Command::DualBladesActions { dat, output } => {
            save(&output, hunter::actions(&dat, hunter::Weapon::DualBlades)?)
        }
        Command::DualBladesSound { dat, output } => {
            let (assets, timeline) = sound::dual_blades(&dat)?;
            save(&output.with_extension("fdse"), timeline)?;
            save(&output, mhgu_resource::arc::encode(&assets)?)
        }
        Command::EncourageHud { dat, output } => save(&output, hunter_hud::encourage(&dat)?),
        Command::AmmoHud { dat, output } => save(&output, hunter_hud::ammo::convert(&dat)?),
        Command::SkillHud { dat, output } => save(&output, hunter_hud::skill_hud(&dat)?),
        Command::HidenHud { dat, output } => save(&output, hunter_hud::hiden(&dat)?),
        Command::LongSwordHud { dat, output } => save(&output, hunter_hud::long_sword(&dat)?),
        Command::DualBladesHud { output } => save(&output, hunter_hud::dual_blades()?),
        Command::DualBladesEffects {
            dat,
            output,
            gu_weapon,
        } => hunter_fx::dual_blades(&dat, &output, &gu_weapon),
        Command::Model { source, output } => {
            let (_, pair, rig) = source.open()?;
            save(&output, model::convert(&pac::member(&pair, 0)?, &rig, model::TextureV::Flip)?)
        }
        Command::Motion {
            source,
            motion_member,
            group,
            slot,
            root,
            tag,
            output,
        } => {
            let (pac, _, rig) = source.open()?;
            save(
                &output,
                motion::convert(
                    &pac::member(&pac, motion_member)?,
                    &rig,
                    group,
                    slot,
                    tag,
                    root,
                )?,
            )
        }
        Command::Inspect {
            source,
            motion_member,
        } => {
            let (pac, pair, rig) = source.open()?;
            let model = pac::member(&pair, 0)?;
            let f = Fmod::parse(&model)?;
            println!(
                "{} FMOD objects, {} materials, {} FSKL bones, roots {:?}",
                f.objects().count(),
                f.materials().count(),
                rig.joints.len(),
                rig.roots
            );
            let bytes = pac::member(&pac, motion_member)?;
            let mot = MotionArchive::from_directory(&bytes)?;
            for (i, g) in mot.groups.iter().enumerate() {
                let slots: Vec<_> = g
                    .motion_offsets
                    .iter()
                    .enumerate()
                    .filter_map(|(i, p)| p.map(|_| i.to_string()))
                    .collect();
                println!(
                    "group {i}: {}/{} slots [{}]",
                    slots.len(),
                    g.motion_offsets.len(),
                    slots.join(",")
                );
            }
            Ok(())
        }
        Command::FrontierRelics { archive, material_template, output } =>
            save(&output, relics::build(&archive, &material_template)?),
        Command::WeaponModel {
            archive,
            member,
            material_template,
            name,
            output,
        } => save(
            &output,
            package::weapon(&archive, &member, &material_template, &name)?,
        ),
        Command::MagnetSpikeIcon { dat, output } => {
            save(&output, weapon_icon(&dat, 115)?)
        }
        Command::Package {
            source,
            material_template,
            name,
            texture_member,
            motion_member,
            group,
            output,
        } => save(
            &output,
            package::build(
                &source,
                &material_template,
                &name,
                texture_member,
                motion_member,
                group,
            )?,
        ),
    }
}


fn weapon_icon(dat: &Path, tile: usize) -> Result<Vec<u8>> {
    let atlas = pac::member(&read(&dat.join("mhf.bin"))?, 54)?;
    let image = mhf_resource::image::decode(&atlas)?;
    anyhow::ensure!((image.width, image.height) == (512, 1024), "unexpected weapon icon atlas");
    let mut icon = Vec::with_capacity(64 * 64 * 4);
    for row in 0..64 {
        let start = ((64 * (tile / 8) + row) * 512 + 64 * (tile % 8)) * 4;
        icon.extend_from_slice(&image.rgba[start..start + 64 * 4]);
    }
    mhgu_resource::tex::rgba8_unmipped(64, 64, &icon)
}
