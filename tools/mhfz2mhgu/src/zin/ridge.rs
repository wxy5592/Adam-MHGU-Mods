//! Fit wk408's shoulder shells and two sliding crescents to the wk451 rig.
use super::*;
use glam::Vec2;

// Slot 1 (1001), frame 0. Skin transforms relative to joint 3, with
// MOD dequantization removed. Fit in the open pose, then return to bind
// space so that w13w still drives every frame, including the folded form.
fn open(b: u8) -> Mat4 {
    let (x, z) = match b {
        5 => (-12.882707, -31.617706),
        6 => (-7.103204, -47.035382),
        7 => (12.945221, -31.617702),
        8 => (7.187082, -47.094102),
        _ => unreachable!(),
    };
    let r = if b % 2 == 0 { 1.25 } else { 1. };
    let s = if b < 7 { -1. } else { 1. };
    Mat4::from_scale_rotation_translation(
        Vec3::new(r, 1., r),
        Quat::from_rotation_y(s * 0.4999321_f32.asin()),
        Vec3::new(x, 0., z),
    )
}

pub(super) fn fit(body: &mut MeshGroup, skin: &MeshGroup, edge: &MeshGroup) -> Result<()> {
    // Strip ordinals within the right arm of wk408 object 0. Keep the
    // cap, shell, bands and one scale only. Mirror with winding reversal.
    let strips: Vec<_> = skin
        .strips
        .get(&0)
        .context("wk408 body has no material 0")?
        .split(|&i| i == u16::MAX)
        .filter(|a| a.len() >= 3 && a.iter().all(|&i| skin.vertices[i as usize].bones[0] == 7))
        .collect();
    ensure!(
        strips.len() == 104,
        "wk408 arm layout changed: {} strips",
        strips.len()
    );
    let parts: &[(u32, usize, &[usize])] = &[
        (4, 47, &[0, 5, 6, 9, 16, 49, 50, 67, 83, 98]),
        (
            3,
            44,
            &[
                1, 2, 20, 21, 23, 26, 51, 59, 62, 63, 69, 73, 77, 91, 95, 99, 101, 103,
            ],
        ),
        (
            3,
            79,
            &[
                10, 13, 14, 17, 24, 27, 28, 29, 30, 60, 70, 75, 76, 90, 92, 93, 102,
            ],
        ),
        (3, 16, &[42, 57, 61, 66, 78, 87]),
    ];
    for (b, s) in [(5, -1.), (7, 1.)] {
        let inv = open(b).inverse();
        let mirror = inv * Mat4::from_scale(Vec3::new(s, 1., 1.)) * open(7);
        for (kind, &(material, n, ordinals)) in parts.iter().enumerate() {
            let mut map = BTreeMap::new();
            let index = body.strips.entry(material).or_default();
            for &k in ordinals {
                if !index.is_empty() {
                    index.push(u16::MAX);
                }
                let strip = strips[k];
                for (j, &id) in strip.iter().enumerate() {
                    let i = *map.entry(id).or_insert_with(|| {
                        let src = &skin.vertices[usize::from(id)];
                        let i = body.vertices.len() as u16;
                        let Vec3 {
                            mut x,
                            mut y,
                            mut z,
                        } = open(7).transform_point3(src.position);
                        let Vec2 { x: u, y: v } = 128. * src.uv;
                        let uv = match kind {
                            0 => Vec2::new(302. + (u - 52.) * 2.15, 25. + (v - 6.) * 2.91),
                            1 => Vec2::new(122. + 2.23 * v, 190. + (u - 1.) * 2.32),
                            2 => {
                                y *= 1.04;
                                Vec2::new(280. + v, 144. + (u - 100.) * 4.)
                            }
                            _ => {
                                let a = (v - 53.) / 23.;
                                x = (x * 1.006 + 5. * (1. - a)) * 0.82 + 15.;
                                z = (1.23 * z - 5. - 12. * (1. - a)) * 0.82 - 9.;
                                y *= 1.15;
                                Vec2::new(405. - 81. * a, 142. + (u - 75.) * (0.4 + 2.75 * a))
                            }
                        };
                        if kind != 3 {
                            x *= 1.035;
                            z = 1.26 * z - 9.;
                        }
                        body.vertices.push(Vertex {
                            position: inv.transform_point3(Vec3::new(x * s, y, z)),
                            normal: mirror.transform_vector3(src.normal).normalize_or_zero(),
                            tangent: mirror.transform_vector3(src.tangent),
                            bitangent: mirror.transform_vector3(src.bitangent),
                            uv: uv / 512.,
                            bones: [b; 4],
                            weights: [1., 0., 0., 0.],
                        });
                        i
                    });
                    if s < 0. && j == 0 {
                        index.push(i);
                    }
                    index.push(i);
                }
            }
            ensure!(
                map.len() == n,
                "wk408 component {kind} has {} vertices, expected {n}",
                map.len()
            );
        }
        let first = body.vertices.len();
        section(body, edge, 5, |v| v.bones[0] == b + 1, Mat4::IDENTITY, None)?;
        ensure!(
            body.vertices.len() - first == 68,
            "unexpected wk408 crescent"
        );
        let m = open(b + 1);
        for v in &mut body.vertices[first..] {
            let Vec3 { x, y, z } = m.transform_point3(v.position);
            let root = ((128. * v.uv.x - 111.) / 16.).max(0.);
            let fitted = Vec3::new(
                x * 0.97 + s * (8. - 4. * root),
                y * 1.25,
                1.168 * z - 4. + 11. * root * ((-z - 38.) / 25.).clamp(0., 1.),
            );
            v.position = m.inverse().transform_point3(fitted);
        }
    }
    Ok(())
}
