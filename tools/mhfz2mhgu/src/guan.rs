//! Guanzorumu switch axes. The GU w08 g20 bank has the same four moving
//! joints as these FZ models, with no outer root or blade end marker.
use crate::{model, package, read};
use anyhow::{Result, ensure};
use glam::Mat4;
use mhf_resource::{fmod::Fmod, pac, rig::Rig};
use mhgu_resource::{
    arc::{self, Asset},
    model::Bone,
};
use std::path::Path;

pub fn build(dat: &Path, romfs: &Path, name: &str) -> Result<Vec<u8>> {
    let archive = read(&dat.join("extend/wi500.abn"))?;
    let weapon = pac::decode(pac::mha_member(&archive, &format!("{name}.bin"))?.to_vec())?;
    let source = pac::member(&weapon, 0)?;
    let rig = Rig::parse(&pac::member(&weapon, 1)?)?;
    let fmod = Fmod::parse(&source)?;
    let joints = &rig.joints;
    ensure!(
        joints.len() == 6
            && joints[0].world == Mat4::IDENTITY
            && joints[1].world == Mat4::IDENTITY
            && joints[1].parent == Some(0)
            && joints[2..=4].iter().all(|j| j.parent == Some(1))
            && joints[5].parent == Some(4),
        "unexpected {name} switch axe skeleton"
    );
    // Keep the authored folded bind pose (including the .9 blade scale).
    // GU drives 0/1/2/3 as grip, extension, sliding edge and rotating edge.
    let bones = joints[1..=4]
        .iter()
        .enumerate()
        .map(|(i, j)| Bone {
            parent: (i != 0).then_some(0),
            local: j.local,
            world: j.world,
        })
        .collect::<Vec<_>>();
    let mut groups = fmod
        .objects()
        .map(|o| model::extract_mesh(o, Some(&rig), model::TextureV::Source))
        .collect::<Result<Vec<_>>>()?;
    ensure!(
        groups.len() == 1 && fmod.materials().count() == 1,
        "unexpected {name} geometry"
    );
    for v in &mut groups[0].vertices {
        for joint in &mut v.bones {
            ensure!((1..=4).contains(joint), "unmapped {name} joint {joint}");
            *joint -= 1;
        }
    }
    let path = format!(r"weapon\adam\guan_axe\{name}");
    let mut assets = package::material_assets(
        &source,
        &pac::member(&weapon, 2)?,
        &path,
        &romfs.join("nativeNX/arc/enemy/em030_00.arc"),
    )?;
    assets.push(Asset {
        name: path,
        kind: arc::MODEL,
        data: mhgu_resource::model::encode(&bones, &groups, &[model::material_name(0)])?,
    });
    arc::encode(&assets)
}
