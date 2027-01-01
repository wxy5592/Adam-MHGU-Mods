//! Independent appearances using the already registered w16/w17 motion banks.
use crate::{model, package, read, save, tonfa};
use anyhow::{Context, Result, ensure};
use glam::{Mat4, Quat, Vec3};
use mhf_resource::{fmod::Fmod, image, pac, rig::Rig};
use mhgu_resource::{
    arc::{self, Asset},
    model::{Bone, MeshGroup, Vertex},
    mrl, tex,
};
use std::{collections::BTreeMap, fs, path::Path};

mod ridge;
mod surfaces;

const MS: &str = r"weapon\adam\zin_ms";
const TF: &str = r"weapon\adam\zin_tf";

fn member(archive: &[u8], name: &str) -> Result<Vec<u8>> {
    pac::decode(pac::mha_member(archive, &format!("{name}.bin"))?.to_vec())
}

/// Keep whole strips so the authored winding, tangent basis and seams survive.
/// The selected components end inside the new joint sockets.
fn section(
    target: &mut MeshGroup,
    source: &MeshGroup,
    material: u32,
    keep: impl Fn(&Vertex) -> bool,
    transform: Mat4,
    bone: Option<u8>,
) -> Result<()> {
    ensure!(transform.determinant() > 0., "inverted weapon part");
    let normal = transform.inverse().transpose();
    let vertices = &mut target.vertices;
    let mut remap = vec![u16::MAX; source.vertices.len()];
    let indices = target.strips.entry(material).or_default();
    let start = indices.len();
    ensure!(
        source.strips.len() == 1,
        "expected a single source material"
    );
    for strip in source
        .strips
        .values()
        .next()
        .context("missing base material")?
        .split(|&i| i == u16::MAX)
    {
        if strip.is_empty() || !strip.iter().all(|&i| keep(&source.vertices[i as usize])) {
            continue;
        }
        if !indices.is_empty() {
            indices.push(u16::MAX);
        }
        for &index in strip {
            let id = usize::from(index);
            if remap[id] == u16::MAX {
                let v = &source.vertices[id];
                remap[id] = u16::try_from(vertices.len())?;
                vertices.push(Vertex {
                    position: transform.transform_point3(v.position),
                    normal: normal.transform_vector3(v.normal).normalize_or_zero(),
                    tangent: transform.transform_vector3(v.tangent),
                    bitangent: transform.transform_vector3(v.bitangent),
                    uv: v.uv,
                    bones: bone.map_or(v.bones, |b| [b; 4]),
                    weights: if bone.is_some() {
                        [1., 0., 0., 0.]
                    } else {
                        v.weights
                    },
                });
            }
            indices.push(remap[id]);
        }
    }
    ensure!(indices.len() > start, "empty weapon section");
    ensure!(vertices.len() <= u16::MAX as usize, "too many vertices");
    Ok(())
}

fn zin_spike(
    base: &[u8],
    hammer: &[u8],
    wings: &[u8],
    dat: &Path,
    material: &Path,
) -> Result<Vec<Asset>> {
    let stem = format!(r"{MS}\zin");
    let rig = Rig::parse(&pac::member(base, 1)?)?;
    ensure!(
        rig.joints.len() == 11 && [5, 7].iter().all(|&i| rig.joints[i].parent == Some(4)),
        "unexpected wk451 hinge layout"
    );

    // wk408 object 1 holds the two actual blades. Exclude the emblem and
    // the hammer overlays from the always-visible model.
    let mut assets = vec![];
    let mut materials = vec![];
    let mut meshes = vec![];
    let mut maps = vec![];
    for source in [base, hammer, wings] {
        let raw = pac::member(source, 0)?;
        let geometry = Fmod::parse(&raw)?;
        let src_rig = Rig::parse(&pac::member(source, 1)?)?;
        let obj = geometry.objects().next().context("missing weapon body")?;
        meshes.push(model::extract_mesh(
            obj,
            Some(&src_rig),
            model::TextureV::Source,
        )?);
        let images = pac::member(source, 2)?;
        let material = geometry.materials().next().context("missing colour slot")?;
        let [binding] = material.texture_indices.as_slice() else {
            anyhow::bail!("expected one colour map");
        };
        let binding = geometry
            .textures()
            .nth(*binding as usize)
            .context("missing image binding")?;
        let img = image::decode(&pac::member(&images, binding.image_id as usize)?)?;
        ensure!(
            (img.width, img.height) == (binding.width, binding.height),
            "bad image size"
        );
        maps.push(img);
    }
    let [grip, head, edge]: [_; 3] = maps.try_into().ok().context("weapon maps")?;
    for (index, img) in surfaces::surfaces(dat, &grip, edge, head)?
        .into_iter()
        .enumerate()
    {
        assets.push(Asset {
            name: format!("{stem}_bm{index}"),
            kind: arc::TEXTURE,
            data: tex::rgba8(img.width, img.height, &img.rgba)?,
        });
        materials.push(mrl::Material {
            name: model::material_name(index),
            albedo: index,
            cutout: index == 1 && img.rgba.chunks_exact(4).any(|px| px[3] != 255),
        });
    }

    // wk451 supplies the grip, pivot and struts.
    // All coordinates below are in the source bind pose, before w13w.
    // Keep one PartsDisp group. The six material slots have separate
    // index ranges but share visibility, including the two moving blades.
    let mut body = MeshGroup {
        vertices: vec![],
        strips: BTreeMap::new(),
    };
    section(
        &mut body,
        &meshes[0],
        0,
        |v| !matches!(v.bones[0], 5..=8),
        Mat4::IDENTITY,
        None,
    )?;
    let head_start = body.vertices.len();
    // Cut the long handle below the shell and place the paired horns across
    // the head. Rotation preserves handedness on both sides of the hub.
    let head = rig.joints[4].world
        * Mat4::from_rotation_z(std::f32::consts::FRAC_PI_2)
        * Mat4::from_scale(Vec3::new(0.49, 0.78, 0.49))
        * Mat4::from_translation(Vec3::new(-6., 0., -133.));
    section(
        &mut body,
        &meshes[1],
        1,
        |v| v.position.z >= 80.,
        head,
        Some(4),
    )?;
    let mane_start = body.vertices.len();
    // wi522's second object is the cutout mane. Objects 2/3 are overlays.
    let raw = pac::member(hammer, 0)?;
    let geometry = Fmod::parse(&raw)?;
    let mane = geometry.objects().nth(1).context("missing hammer mane")?;
    section(
        &mut body,
        &model::extract_mesh(
            mane,
            Some(&Rig::parse(&pac::member(hammer, 1)?)?),
            model::TextureV::Source,
        )?,
        1,
        |_| true,
        head,
        Some(4),
    )?;
    for (i, v) in body.vertices.iter_mut().enumerate().skip(head_start) {
        let p = &mut v.position;
        let fan = if i >= mane_start {
            ((7. - p.y) / 29.).clamp(0., 1.) * 0.84
        } else {
            0.
        };
        p.x = p.x * 1.29 + p.x.signum() * fan * 5.;
        p.y += 12. + fan * 37.;
        p.z += 2. - fan * 16.;
    }
    section(
        &mut body,
        &meshes[0],
        2,
        |v| matches!(v.bones[0], 5 | 7),
        Mat4::from_scale(Vec3::new(1., 0.92, 1.)),
        None,
    )?;
    let raw = pac::member(wings, 0)?;
    let geo = Fmod::parse(&raw)?;
    let edge = geo.objects().nth(1).context("missing wk408 blades")?;
    let blade = model::extract_mesh(
        edge,
        Some(&Rig::parse(&pac::member(wings, 1)?)?),
        model::TextureV::Source,
    )?;
    ridge::fit(&mut body, &meshes[2], &blade)?;
    let bones = rig
        .joints
        .iter()
        .map(|j| Bone {
            parent: j.parent.map(|p| p as u8),
            local: j.local,
            world: j.world,
        })
        .collect::<Vec<_>>();
    let names = materials.iter().map(|m| m.name.clone()).collect::<Vec<_>>();
    let spec = assets.len();
    assets.push(Asset {
        name: format!("{stem}_spec"),
        kind: arc::TEXTURE,
        data: tex::rgba8(1, 1, &[0, 0, 0, 255])?,
    });
    let paths = assets.iter().map(|a| a.name.clone()).collect::<Vec<_>>();
    assets.push(Asset {
        name: stem.clone(),
        kind: arc::MATERIAL,
        data: mrl::encode(&package::template(material)?, &paths, &materials, spec)?,
    });
    assets.push(Asset {
        name: stem,
        kind: arc::MODEL,
        data: mhgu_resource::model::encode(&bones, &[body], &names)?,
    });
    Ok(assets)
}

pub fn build(dat: &Path, material: &Path, output: &Path) -> Result<()> {
    fs::create_dir_all(output)?;
    let extend = dat.join("extend");
    let wk = read(&extend.join("wk000.abn"))?;
    let wi = read(&extend.join("wi500.abn"))?;
    let basic = member(&wk, "wk401")?;
    let base = member(&wk, "wk451")?;
    let skeleton = pac::member(&basic, 1)?;
    ensure!(
        skeleton == pac::member(&base, 1)?,
        "wk401 needs a different rig"
    );
    let mut ms = package::appearance(
        &pac::member(&basic, 0)?,
        &pac::member(&basic, 2)?,
        &Rig::parse(&skeleton)?,
        &format!(r"{MS}\wk401"),
        material,
        model::TextureV::Source,
    )?;
    ms.extend(zin_spike(
        &base,
        &member(&wi, "wi522")?,
        &member(&wk, "wk408")?,
        dat,
        material,
    )?);
    let mut tf = vec![];
    for (archive, name) in [("wh500.abn", "wh656"), ("wi500.abn", "wi529")] {
        let (parts, rig) = tonfa::parts(dat, material, archive, name, TF)?;
        ensure!(
            rig.joints.len() == 18 && rig.roots == [0, 9],
            "unexpected {name} rig"
        );
        tf.extend(parts);
    }
    save(&output.join("zin_ms.arc"), arc::encode(&ms)?)?;
    save(&output.join("zin_tf.arc"), arc::encode(&tf)?)
}
