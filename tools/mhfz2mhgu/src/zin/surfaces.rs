//! Bake the grip and hinge UV islands using ordinary Zinogre HD scales.
use super::*;
fn blend(a: f32, b: f32, t: f32) -> f32 {
    a + (b - a) * t.clamp(0., 1.)
}
fn path(v: f32, u: f32) -> (f32, f32) {
    let guide = [
        (0., 449., 270., 416., 330.),
        (12., 386., 228., 377., 321.),
        (26., 317., 199., 315., 291.),
        (41., 248., 193., 248., 265.),
        (53., 183., 191., 210., 262.),
        (64., 121., 210., 177., 273.),
        (78., 70., 239., 148., 293.),
        (89., 47., 282., 143., 315.),
        (101., 43., 352., 133., 352.),
        (116., 83., 412., 173., 395.),
    ];
    for a in guide.windows(2) {
        let ((t, x, y, h, k), (tt, xx, yy, hh, kk)) = (a[0], a[1]);
        if v <= tt {
            let w = (v - t) / (tt - t);
            return (
                blend(blend(x, xx, w), blend(h, hh, w), u),
                blend(blend(y, yy, w), blend(k, kk, w), u),
            );
        }
    }
    (100., 335.)
}
fn pixel(im: &image::Image, x: f32, y: f32) -> [u8; 3] {
    let mut c = [0.; 3];
    for (i, f) in [(x.floor(), 1. - x.fract()), (x.floor() + 1., x.fract())] {
        for (j, g) in [(y.floor(), 1. - y.fract()), (y.floor() + 1., y.fract())] {
            let p = (i as usize + j as usize * im.width as usize) * 4;
            for k in 0..3 {
                c[k] += im.rgba[p + k] as f32 * f * g
            }
        }
    }
    c.map(|x| x.round() as u8)
}
pub(super) fn surfaces(
    dat: &Path,
    metal: &image::Image,
    mut edge: image::Image,
    head: image::Image,
) -> Result<Vec<image::Image>> {
    let pack = pac::decode(read(&dat.join("emmodel-hd/em146-hd.pac"))?)?;
    let maps = pac::member(&pack, 1)?;
    let tex = |i| -> Result<image::Image> {
        let img = image::decode(&pac::member(&maps, i)?)?;
        ensure!(
            (img.width, img.height) == (512, 512),
            "unexpected em146 texture {i}"
        );
        Ok(img)
    };
    let shell = tex(3)?;
    let ridge = tex(6)?;
    let jaw = tex(0)?;
    let tip = tex(18)?;
    ensure!(
        (metal.width, metal.height) == (128, 128) && (edge.width, edge.height) == (128, 128),
        "unexpected spike texture dimensions"
    );
    let grip = &metal.rgba;
    let mut armor = Vec::with_capacity(1024 * 1024 * 4);
    let mut inlay = Vec::with_capacity(armor.capacity());
    for j in 0..1024 {
        for i in 0..1024 {
            let (x, y) = ((i as f32 + 0.5) / 8., (j as f32 + 0.5) / 8.);
            let pix = &grip[(j / 8 * 128 + i / 8) * 4..];
            let [r, g, b] = [pix[0], pix[1], pix[2]];
            let original = pixel(
                metal,
                (x - 0.5).clamp(0., 126.99),
                (y - 0.5).clamp(0., 126.99),
            );
            let rgb = if y >= 110. && x > 34. && x < 51. {
                let along = x + (y - 119.) * 0.098;
                if along > 36. && along < 49. {
                    if along < 36.9 || along > 48.1 {
                        pixel(
                            &tip,
                            blend(272., 330., (y - 111.) / 15.),
                            blend(288., 327., (along - 42.5).abs() - 5.6),
                        )
                    } else {
                        pixel(
                            &shell,
                            blend(152., 302., (along - 36.9) / 11.2),
                            blend(213., 247., (y - 111.) / 15.),
                        )
                    }
                } else if b > r {
                    pixel(&tip, 300., 40.)
                } else {
                    original
                }
            } else if x >= 40. && x < 54. && y >= 47. && y <= 72. {
                pixel(
                    &shell,
                    blend(182., 285., (y - 47.) / 25.),
                    blend(203., 255., (x - 40.) / 14.),
                )
            } else if x >= 33. && x <= 41. && y >= 96. && y < 109. {
                pixel(
                    &shell,
                    blend(183., 296., (y - 96.) / 12.),
                    blend(197., 251., (x - 33.) / 8.),
                )
            } else if x >= 54.
                && x < 80.
                && y < 115.
                && !(y < 25.8 && x < 67.5 && (r > b || r < 4))
                && !(y > 97. && x < 71. && b <= r)
            {
                if x > 71.8 {
                    let u = (x - 71.8) / 7.4;
                    let v = if y < 54. {
                        (y - 3.) / 51.
                    } else {
                        (y - 54.) / 60.
                    };
                    if y > 54. && y < 85. {
                        pixel(
                            &ridge,
                            blend(27., 446., (y - 54.) / 31.),
                            blend(423., 367., u),
                        )
                    } else if y < 54. {
                        pixel(&ridge, blend(31., 457., v), blend(423., 370., u))
                    } else {
                        pixel(
                            &tip,
                            blend(262., 329., u),
                            blend(270., 27., (y - 85.) / 29.),
                        )
                    }
                } else {
                    let t = if y <= 51. {
                        20. + (y - 4.) * 1.37
                    } else {
                        14. + (y - 52.) * 1.41
                    };
                    let w = (71.8 - x) / 17.;
                    let (sx, sy) = path(t, w);
                    if (48.0..=55.5).contains(&y) {
                        pixel(
                            &ridge,
                            blend(140., 229., (y - 48.) / 7.5),
                            blend(369., 427., w),
                        )
                    } else if y < 12. {
                        pixel(&tip, blend(267., 329., w), blend(165., 93., (y - 4.) / 8.))
                    } else {
                        pixel(&shell, sx, sy)
                    }
                }
            } else if b > r && b >= g && b > 1 {
                if y >= 109. && x > 30. && x < 52. {
                    pixel(
                        &ridge,
                        blend(20., 482., (y - 109.) / 19.),
                        blend(371., 416., (x - 35.) / 15.),
                    )
                } else if x < 36. && y < 65. {
                    pixel(
                        &tip,
                        blend(257., 342., (x - 20.) / 16.),
                        blend(15., 493., (y - 10.) / 30.),
                    )
                } else {
                    let (sx, sy) = path((y + 3.) % 115., ((x - 34.) / 20.).abs());
                    if x >= 30. && x <= 47. && y < 11. {
                        pixel(&jaw, 125. + (x - 30.) * 5., 244. + y * 2.)
                    } else {
                        pixel(&shell, sx, sy)
                    }
                }
            } else {
                original
            };
            armor.extend(rgb);
            armor.push(255);
            let rgb = if x > 106.8 && x < 125. && y < 112. && y > 4. {
                let u = (x - 109.) / 14.;
                let v = if y < 54. {
                    (y - 5.) / 49.
                } else {
                    (y - 54.) / 58.
                };
                pixel(&tip, blend(255., 340., u), blend(479., 32., v))
            } else if x > 80. && x < 93.7 && y < 103. && y > 3. {
                if x > 91. {
                    pixel(&ridge, blend(29., 474., (y - 5.) / 98.), 395.)
                } else {
                    original
                }
            } else {
                original
            };
            inlay.extend(rgb);
            inlay.push(255);
        }
    }
    // Remap the original wk408 object 1 bevel and vein pattern. Keep the centre emblem out.
    let teal = [
        [11., 24., 29.],
        [14., 64., 65.],
        [26., 124., 116.],
        [92., 198., 179.],
        [208., 249., 223.],
        [255., 255., 242.],
    ];
    let gold = [
        [39., 20., 10.],
        [79., 43., 15.],
        [142., 86., 28.],
        [201., 147., 60.],
        [255., 223., 143.],
        [255., 255., 244.],
    ];
    for (j, p) in edge.rgba.chunks_exact_mut(4).enumerate() {
        let v = (0.49 * p[0] as f32 + 0.33 * p[1] as f32 + 0.18 * p[2] as f32) / 51.;
        let i = (v as usize).min(4);
        for c in 0..3 {
            let sample = |r: [[f32; 3]; 6]| blend(r[i][c], r[i + 1][c], v - i as f32);
            p[c] = blend(sample(gold), sample(teal), ((j % 128) as f32 - 109.) / 4.).round() as u8;
        }
        p[3] = 255;
    }
    let map = |rgba| image::Image {
        width: 1024,
        height: 1024,
        rgba,
    };
    Ok(vec![map(armor), head, map(inlay), shell, tex(12)?, edge])
}
