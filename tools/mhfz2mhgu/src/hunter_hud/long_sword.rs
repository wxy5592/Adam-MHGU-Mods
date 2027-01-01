//! Composite w07's retail quest-HUD sprites and keyed sequences into GU atlas cells.
use anyhow::{Context, Result, ensure};
use mhf_resource::{
    image::{self, Image},
    pac,
};
use std::path::Path;

const W: usize = 192;
const H: usize = 32;
const COLS: usize = 16;
const SCALE: f32 = 0.8;
const ATLAS_H: usize = 1024;

fn bytes<const N: usize>(data: &[u8], at: usize) -> Result<[u8; N]> {
    Ok(data
        .get(at..at + N)
        .context("short HUD record")?
        .try_into()?)
}
fn half(data: &[u8], at: usize) -> Result<usize> {
    Ok(u16::from_le_bytes(bytes(data, at)?) as usize)
}
fn word(data: &[u8], at: usize) -> Result<usize> {
    Ok(u32::from_le_bytes(bytes(data, at)?) as usize)
}
fn section(data: &[u8], index: usize) -> Result<&[u8]> {
    let start = word(data, 16 + 4 * index)?;
    data.get(start..start + word(data, start + 4)?)
        .context("short HUD section")
}

#[derive(Clone, Copy)]
struct Pose {
    x: f32,
    y: f32,
    sx: f32,
    sy: f32,
    alpha: f32,
}

fn composite(dst: &mut [u8], src: &[u8], color: [u8; 4], opacity: f32, add: bool) {
    let a = src[3] as f32 / 255. * color[3] as f32 / 255. * opacity;
    let d = dst[3] as f32 / 255.;
    let total = a + d * (1. - a);
    if total <= 0. {
        return;
    }
    for c in 0..3 {
        let ink = src[c] as f32 * color[c] as f32 / 255.;
        dst[c] =
            ((ink * a + dst[c] as f32 * d * if add { 1. } else { 1. - a }) / total).round() as u8;
    }
    dst[3] = (255. * total).round() as u8;
}

struct Sprites<'a> {
    layout: &'a [u8],
    texture: Image,
}

impl Sprites<'_> {
    fn paint(
        &self,
        tile: &mut [u8],
        id: usize,
        part: Option<usize>,
        pose: Pose,
        tint: u8,
    ) -> Result<()> {
        let s = section(self.layout, 0)?;
        ensure!(id < half(s, 12)?, "missing HUD sprite {id}");
        let row = half(s, word(s, 8)? + 2 * id)?;
        let count = half(s, row)?;
        let parts = s
            .get(row + 4..row + 4 + 28 * count)
            .context("short HUD sprite")?;
        for (index, quad) in parts.chunks_exact(28).enumerate() {
            if part.is_some_and(|p| p != index) {
                continue;
            }
            let value = |n| i16::from_le_bytes([quad[n], quad[n + 1]]);
            let (u, v, sw, sh) = (value(8), value(10), value(12), value(14));
            let (dx, dy, w, h) = (value(16), value(18), value(20) as f32, value(22) as f32);
            ensure!(
                u >= 0
                    && v >= 0
                    && sw > 0
                    && sh > 0
                    && (u + sw) as u32 <= self.texture.width
                    && (v + sh) as u32 <= self.texture.height,
                "invalid HUD sprite crop"
            );
            let flag = half(quad, 0)?;
            ensure!(
                flag & !0x700 == 0 && half(quad, 2)? == 0,
                "unsupported HUD texture flags"
            );
            let angle = value(24);
            let ink = u32::from_le_bytes(bytes(quad, 4)?);
            let [b, g, r, a] = ink.to_le_bytes();
            let color = [r, g, b].map(|c| (u16::from(c) * u16::from(tint) / 255) as u8);
            let color = [color[0], color[1], color[2], a];
            if pose.sx <= 0. || pose.sy <= 0. {
                continue;
            }
            // The sprite-local origin is its top-left corner. Quarter turns
            // on the reticle and guard rotate about that origin.
            let (sin, cos) = match angle {
                0 => (0., 1.),
                16384 => (1., 0.),
                _ => (f32::from(angle) * std::f32::consts::TAU / 65536.).sin_cos(),
            };
            let (wx, wy, hx, hy) = (w * cos, w * sin, -h * sin, h * cos);
            let (xmin, xmax) = (wx.min(0.) + hx.min(0.), wx.max(0.) + hx.max(0.));
            let (ymin, ymax) = (wy.min(0.) + hy.min(0.), wy.max(0.) + hy.max(0.));
            let x = pose.x + dx as f32 * pose.sx;
            let y = pose.y + dy as f32 * pose.sy;
            for py in ((y + ymin * pose.sy).floor().max(0.) as usize)
                ..((y + ymax * pose.sy).ceil() as usize).min(tile.len() / (W * 4))
            {
                for px in ((x + xmin * pose.sx).floor().max(0.) as usize)
                    ..((x + xmax * pose.sx).ceil() as usize).min(W)
                {
                    let (lx, ly) = (
                        (px as f32 + 0.5 - x) / pose.sx,
                        (py as f32 + 0.5 - y) / pose.sy,
                    );
                    let mut tx = (lx * cos + ly * sin) / w;
                    let mut ty = (-lx * sin + ly * cos) / h;
                    if !(0. ..1.).contains(&tx) || !(0. ..1.).contains(&ty) {
                        continue;
                    }
                    if flag & 256 != 0 {
                        tx = 1. - tx;
                    }
                    if flag & 512 != 0 {
                        ty = 1. - ty;
                    }
                    let ix = u as usize + ((sw as f32 * tx) as usize).min(sw as usize - 1);
                    let iy = v as usize + ((sh as f32 * ty) as usize).min(sh as usize - 1);
                    let src = (iy * self.texture.width as usize + ix) * 4;
                    let dst = (py * W + px) * 4;
                    composite(
                        &mut tile[dst..dst + 4],
                        &self.texture.rgba[src..src + 4],
                        color,
                        pose.alpha,
                        half(quad, 26)? == 1,
                    );
                }
            }
        }
        Ok(())
    }

    fn sequence(&self, tile: &mut [u8], seq: usize, frame: usize) -> Result<()> {
        self.sequence_at(tile, seq, frame, 40., 15.)
    }

    fn sequence_at(&self, tile: &mut [u8], seq: usize, frame: usize, x: f32, y: f32) -> Result<()> {
        let s = section(self.layout, 2)?;
        let start = half(s, word(s, 8)? + seq * 2)?;
        let nodes = word(s, 16)? + start * 20;
        let count = half(s, nodes)?;
        // These four sequences consist of one static root and sprite children.
        ensure!(
            half(s, nodes + 2)? + 1 == count && half(s, nodes + 4)? == 65535,
            "unexpected sword HUD sequence"
        );
        let mut origin = Pose {
            x,
            y,
            sx: SCALE,
            sy: SCALE,
            alpha: 1.,
        };
        for i in 0..count {
            let n = nodes + 20 * i;
            let keys = word(s, 12)? + 36 * half(s, n + 8)?;
            let num = half(s, n + 10)?;
            ensure!(num > 0, "empty HUD track");
            if (0x3e..=0x47).contains(&seq) && (frame < word(s, keys)? || frame > half(s, n + 12)?)
            {
                continue;
            }
            let mut left = keys;
            while left + 36 < keys + 36 * num && word(s, left + 36)? <= frame {
                left += 36;
            }
            let right = (left + 36).min(keys + 36 * (num - 1));
            let t = if right == left {
                0.
            } else {
                (frame - word(s, left)?) as f32 / (word(s, right)? - word(s, left)?) as f32
            };
            let lerp = |a: f32, b: f32| a + (b - a) * t;
            let sample = |off| -> Result<f32> {
                Ok(lerp(
                    f32::from_le_bytes(bytes(s, left + off)?),
                    f32::from_le_bytes(bytes(s, right + off)?),
                ))
            };
            let pose = Pose {
                x: origin.x + origin.sx * sample(8)?,
                y: origin.y + origin.sy * sample(12)?,
                sx: origin.sx * sample(16)?,
                sy: origin.sy * sample(20)?,
                alpha: origin.alpha * lerp(s[left + 7] as f32, s[right + 7] as f32) / 255.,
            };
            if i == 0 {
                origin = pose;
            } else {
                let p = half(s, n + 6)?;
                self.paint(tile, half(s, n + 4)?, (p != 65535).then_some(p), pose, 255)?;
            }
        }
        Ok(())
    }
}

/// 8177FE76 w05. Retain the composite rim, stretchable fill, and three
/// separately tinted cursors from quest HUD sequences 21..24. Coalesce the
/// horizontal runs here so the Forge callback never has to scan a texture.
pub fn light_bowgun(dat: &Path) -> Result<Vec<u8>> {
    let data = pac::decode(crate::read(&dat.join("mhf.bin"))?)?;
    let layout = pac::member(&data, 20)?;
    let sprites = Sprites {
        layout: &layout,
        texture: image::decode(&pac::member(&data, 4)?)?,
    };
    let seq = section(&layout, 2)?;
    let mut out = b"JBG1".to_vec();
    for (layer, (group, node, id, width, height, x, y)) in [
        (21, 1, 23, 166, 14, 1., 0.),
        (22, 3, 46, 142, 4, 0., 0.),
        (23, 3, 46, 142, 4, 0., 0.),
        (24, 3, 26, 8, 24, 4., 12.),
        (24, 4, 25, 8, 24, 4., 12.),
        (24, 5, 24, 8, 24, 4., 12.),
    ]
    .into_iter()
    .enumerate()
    {
        let start = half(seq, word(seq, 8)? + group * 2)?;
        let root = word(seq, 16)? + 20 * start;
        ensure!(
            node < half(seq, root)? && half(seq, root + node * 20 + 4)? == id,
            "unexpected w05 gauge sequence {group}"
        );
        let key = word(seq, 12)? + 36 * half(seq, root + 8)?;
        let [b, g, r, a] = bytes(seq, key + 4)?;
        let pose = Pose { x, y, sx: 1., sy: 1., alpha: 1. };
        let mut tile = vec![0; W * height * 4];
        sprites.paint(&mut tile, id, None, pose, 255)?;
        let before = out.len();
        for (y, row) in tile.chunks_exact_mut(W * 4).enumerate() {
            for p in row.chunks_exact_mut(4) {
                for (channel, tint) in p.iter_mut().zip([r, g, b, a]) {
                    *channel = (u16::from(*channel) * u16::from(tint) / 255) as u8;
                }
            }
            let mut x = 0;
            while x < width {
                let start = x;
                let color = &row[x * 4..x * 4 + 4];
                x += 1;
                while x < width && &row[x * 4..x * 4 + 4] == color {
                    x += 1;
                }
                if color[3] > 0 {
                    out.extend([layer as u8, y as u8, start as u8, x as u8]);
                    out.extend(color);
                }
            }
        }
        ensure!(out.len() > before, "empty w05 gauge layer {layer}");
    }
    Ok(out)
}

pub fn convert(dat: &Path) -> Result<Vec<u8>> {
    let data = pac::decode(crate::read(&dat.join("mhf.bin"))?)?;
    let cut_layout = pac::member(&data, 20)?;
    let spirit_layout = pac::member(&data, 19)?;
    let cut = Sprites {
        layout: &cut_layout,
        texture: image::decode(&pac::member(&data, 4)?)?,
    };
    let spirit = Sprites {
        layout: &spirit_layout,
        texture: image::decode(&pac::member(&data, 2)?)?,
    };
    let mut atlas = vec![0; W * COLS * ATLAS_H * 4];
    // 60 progress frames, then 16 pulse intensities for each of 23 flash
    // frames and one steady state. The native 60-tick pulse is symmetric.
    for index in 0..60 + 24 * 16 {
        let mut tile = vec![0; W * H * 4];
        if index < 60 {
            cut.sequence(&mut tile, 46, index)?;
        } else {
            let phase = index - 60;
            cut.sequence(&mut tile, 48, 0)?;
            if phase / 16 < 23 {
                cut.sequence(&mut tile, 47, phase / 16)?;
            }
            cut.sequence(&mut tile, 49, phase % 16)?;
        }
        // Native group 3 sprites 91..93 surround a 120-unit spirit fill.
        let mut pose = Pose {
            x: 36.,
            y: 1.,
            sx: SCALE,
            sy: SCALE,
            alpha: 1.,
        };
        for id in core::iter::once(91)
            .chain(core::iter::repeat_n(92, 10))
            .chain(core::iter::once(93))
        {
            spirit.paint(&mut tile, id, None, pose, 54)?;
            pose.x += if id == 91 { 14. * SCALE } else { 12. * SCALE };
        }
        // The native GU polygons meet inside the spirit frame. Punch the
        // channel out so its fill is visible in either GUI draw-pass order.
        for y in 5..7 {
            tile[(y * W + 47) * 4..(y * W + 143) * 4].fill(0);
        }
        for (y, row) in tile.chunks_exact(W * 4).enumerate() {
            let dst = ((index / COLS * 32 + y) * W * COLS + index % COLS * W) * 4;
            atlas[dst..dst + row.len()].copy_from_slice(row);
        }
    }
    mhgu_resource::tex::rgba8_unmipped((COLS * W) as u32, ATLAS_H as u32, &atlas)
}

// The w12 extreme branch of 8121C0AC draws sequence 55 for slash energy,
// then 40/42 for the locked/ready light gauge or 41 while the stance is active.
pub fn switch_axe(dat: &Path) -> Result<Vec<u8>> {
    let data = pac::decode(crate::read(&dat.join("mhf.bin"))?)?;
    let layout = pac::member(&data, 20)?;
    let sprites = Sprites {
        layout: &layout,
        texture: image::decode(&pac::member(&data, 4)?)?,
    };
    let mut atlas = vec![0; W * COLS * ATLAS_H * 4];
    // Each gauge has 101 independent percentage samples; the two HUD sprites
    // choose their frames separately, including during an interrupted change.
    for (group, (seq, end)) in [(55, 120), (40, 360), (42, 360), (41, 360)]
        .into_iter()
        .enumerate()
    {
        for percent in 0..=100 {
            let mut tile = vec![0; W * H * 4];
            sprites.sequence_at(&mut tile, seq, percent * end / 100, 2., 3.)?;
            let index = group * 101 + percent;
            for (y, row) in tile.chunks_exact(W * 4).enumerate() {
                let dst = ((index / COLS * H + y) * W * COLS + index % COLS * W) * 4;
                atlas[dst..dst + row.len()].copy_from_slice(row);
            }
        }
    }
    mhgu_resource::tex::rgba8_unmipped((COLS * W) as u32, ATLAS_H as u32, &atlas)
}

pub fn magnet_spike(dat: &Path) -> Result<Vec<u8>> {
    let data = pac::decode(crate::read(&dat.join("mhf.bin"))?)?;
    let layout = pac::member(&data, 20)?;
    let sprites = Sprites {
        layout: &layout,
        texture: image::decode(&pac::member(&data, 4)?)?,
    };
    // Keep the sequence artwork at the same scale as the GU meter cells.
    const CELL: usize = 36;
    const COLUMNS: usize = 2;
    const ATLAS_W: usize = CELL * COLUMNS;
    let mut atlas = vec![0; ATLAS_W * ATLAS_H * 4];
    let mut tile = vec![0; W * H * 4];
    // Frame zero hides the sprite. FZ 8122670E samples group 4 sequences
    // 0x41 (0..=30) for spending and 0x42 (0..=20) for filling a segment.
    for (sequence, first, last, x, y) in [(0x41, 1, 30, 18., 16.), (0x42, 32, 20, 9.2, 12.4)] {
        for frame in 0..=last {
            tile.fill(0);
            sprites.sequence_at(&mut tile, sequence, frame, x, y)?;
            let index = first + frame;
            for (y, row) in tile.chunks_exact(W * 4).enumerate() {
                let dst = ((index / COLUMNS * H + y) * ATLAS_W + index % COLUMNS * CELL) * 4;
                atlas[dst..dst + CELL * 4].copy_from_slice(&row[..CELL * 4]);
            }
        }
    }
    mhgu_resource::tex::rgba8_unmipped(ATLAS_W as u32, ATLAS_H as u32, &atlas)
}

/// W13's base plate, completed cells, proximity indicators and both form icons.
/// Each frame is sampled from the same group-4 data used by FZ 8122670E.
pub fn magnet_panel(dat: &Path) -> Result<Vec<u8>> {
    const COLUMNS: usize = 18;
    let data = pac::decode(crate::read(&dat.join("mhf.bin"))?)?;
    let layout = pac::member(&data, 20)?;
    let sprites = Sprites {
        layout: &layout,
        texture: image::decode(&pac::member(&data, 4)?)?,
    };
    let mut atlas = vec![0; COLUMNS * W * ATLAS_H * 4];
    let mut tile = vec![0; W * H * 4];
    let mut full_cell = [[0u8; 4]; 17 * 10];
    for index in 0..=546 {
        tile.fill(0);
        match index {
            0..=302 => {
                let percent = index % 101;
                sprites.sequence_at(&mut tile, 0x40, (30 * percent + 50) / 100, 0., 0.)?;
                let signal = index / 101;
                if signal != 0 {
                    sprites.paint(
                        &mut tile,
                        0xb1,
                        Some(signal),
                        Pose {
                            x: 0.,
                            y: 0.,
                            sx: SCALE,
                            sy: SCALE,
                            alpha: 1.,
                        },
                        255,
                    )?;
                }
                for cell in 0..percent / 20 {
                    sprites.sequence_at(
                        &mut tile,
                        0x45,
                        0,
                        (27 + cell * 24) as f32 * SCALE,
                        15. * SCALE,
                    )?;
                }
                if index == 100 {
                    for (i, pixel) in full_cell.iter_mut().enumerate() {
                        let at = ((11 + i / 17) * W + 22 + i % 17) * 4;
                        pixel.copy_from_slice(&tile[at..at + 4]);
                    }
                }
            }
            303..=506 => {
                // Per form: 38 charging/cooldown frames and 13 active frames,
                // with the inactive form at the source's 0x80 tint.
                let n = (index - 303) % 51;
                let slash = (index - 303) / 51 % 2 == 0;
                let (seq, frame) = if n < 38 {
                    (if slash { 0x47 } else { 0x46 }, n)
                } else {
                    (if slash { 0x3f } else { 0x3e }, n - 38)
                };
                sprites.sequence_at(&mut tile, seq, frame, 4., 4.)?;
                if index >= 405 {
                    for rgba in tile.chunks_exact_mut(4) {
                        for channel in &mut rgba[..3] {
                            *channel = (u16::from(*channel) * 128 / 255) as u8;
                        }
                    }
                }
            }
            507 => {}
            508 => sprites.paint(
                &mut tile,
                181,
                None,
                Pose {
                    x: 0.,
                    y: 0.,
                    sx: SCALE,
                    sy: SCALE,
                    alpha: 1.,
                },
                255,
            )?,
            509..=530 => {
                let seq = if index < 520 { 0x43 } else { 0x44 };
                sprites.sequence_at(&mut tile, seq, (index - 509) % 11, 8., 10.)?;
            }
            _ => {
                // FZ 812268E8 scrolls page 2019 across a 21×12 cell.
                let t = index - 531;
                let u = (222 * (15 - t) + 165 * t) / 15;
                for y in 0..(12. * SCALE).round() as usize {
                    for x in 0..(21. * SCALE).round() as usize {
                        let src = ((223 + ((y as f32 + 0.5) / SCALE) as usize)
                            * sprites.texture.width as usize
                            + u
                            + ((x as f32 + 0.5) / SCALE) as usize)
                            * 4;
                        // The FZ pass uses additive blending (812268FA).
                        // GU composites this atlas normally. Bake against the lit
                        // cell; the nearly black neutral texels contribute no ink.
                        let ink = &sprites.texture.rgba[src..src + 4];
                        if ink[3] != 0 && ink[..3].iter().any(|&c| c > 1) {
                            let dst = &mut tile[(y * W + x) * 4..][..4];
                            dst.copy_from_slice(&full_cell[y * 17 + x]);
                            composite(dst, ink, [255; 4], 1., true);
                        }
                    }
                }
            }
        }
        for (y, row) in tile.chunks_exact(W * 4).enumerate() {
            let dst = ((index / COLUMNS * H + y) * COLUMNS * W + index % COLUMNS * W) * 4;
            atlas[dst..dst + row.len()].copy_from_slice(row);
        }
    }
    mhgu_resource::tex::rgba8_unmipped((COLUMNS * W) as u32, ATLAS_H as u32, &atlas)
}

/// FZ 8122652C draws group 4 sprite B6 at up to its full authored size.
pub fn magnet_reticle(dat: &Path) -> Result<Vec<u8>> {
    let data = pac::decode(crate::read(&dat.join("mhf.bin"))?)?;
    let layout = pac::member(&data, 20)?;
    let sprites = Sprites {
        layout: &layout,
        texture: image::decode(&pac::member(&data, 4)?)?,
    };
    const CELL: usize = 48;
    let mut atlas = vec![0; W * ATLAS_H * 4];
    for (part, frame) in [2, 3, 1].into_iter().enumerate() {
        sprites.paint(
            &mut atlas,
            0xb6,
            Some(part),
            Pose {
                x: (CELL * frame + CELL / 2) as f32,
                y: (CELL / 2) as f32,
                sx: 1.,
                sy: 1.,
                alpha: 1.,
            },
            255,
        )?;
    }
    mhgu_resource::tex::rgba8_unmipped(W as u32, ATLAS_H as u32, &atlas)
}

// Vita 8258ED38[2] = 2008. Same status page as the group 4 drum sprites.
fn status_page(data: &[u8]) -> Result<image::Image> {
    let texture = image::decode(&pac::member(data, 2)?)?;
    ensure!((texture.width, texture.height) == (256, 512), "unexpected HUD page");
    Ok(texture)
}

fn status_icon(texture: &Image, u: usize, v: usize, out: &mut Vec<u8>) -> Result<()> {
    let width = texture.width as usize;
    ensure!(
        u + 20 <= width && v + 20 <= texture.height as usize,
        "status icon outside atlas at ({u}, {v})"
    );
    for y in v..v + 20 {
        let offset = (y * width + u) * 4;
        out.extend_from_slice(&texture.rgba[offset..offset + 80]);
    }
    Ok(())
}

/// Only export static cases consumed by the plugin. Animated drums stay in DRM1.
fn static_skills(texture: &Image) -> Result<Vec<u8>> {
    // (case, u, v) on texture 2008.
    const ICONS: &[(u16, usize, usize)] = &[
        (1, 80, 256),  // 81788950: Adrenaline
        (3, 160, 256), // 81788950: E251 and E252 share the same icon.
        // 817884D8 draws the inner 18x18 for both normal and enhanced gifts.
        (22, 20, 316), // blue soul, also 82
        (23, 0, 316),  // red soul, also 83
    ];
    let mut out = b"SHD1".to_vec();
    out.extend_from_slice(&u16::try_from(ICONS.len())?.to_le_bytes());
    out.extend_from_slice(&[0, 0]);
    for &(case, u, v) in ICONS {
        out.extend_from_slice(&case.to_le_bytes());
        out.extend_from_slice(&[0, 0]);
        status_icon(texture, u, v, &mut out)?;
    }
    Ok(out)
}

/// 8177FE76, page 2019, UV [33,93)..[50,110). Independent of the nameplate.
pub fn kouryu(dat: &Path) -> Result<Vec<u8>> {
    let data = pac::decode(crate::read(&dat.join("mhf.bin"))?)?;
    let image = image::decode(&pac::member(&data, 4)?)?;
    ensure!((image.width, image.height) == (256, 512), "unexpected sharpness page");
    let mut out = Vec::with_capacity(17 * 17 * 4);
    for y in 93..110 {
        let at = (y * 256 + 33) * 4;
        out.extend_from_slice(&image.rgba[at..at + 68]);
    }
    Ok(out)
}

pub fn skill_hud(dat: &Path) -> Result<Vec<u8>> {
    let data = pac::decode(crate::read(&dat.join("mhf.bin"))?)?;
    static_skills(&status_page(&data)?)
}

/// Vita 81788950, case 5. Preserve all texels, including the alpha channel.
/// Only the display rectangle is 20 x 18, the source is 20 x 20.
pub fn hiden(dat: &Path) -> Result<Vec<u8>> {
    let data = pac::decode(crate::read(&dat.join("mhf.bin"))?)?;
    let texture = status_page(&data)?;
    let mut out = b"HDH1".to_vec();
    status_icon(&texture, 220, 276, &mut out)?;
    Ok(out)
}

/// Vita 81788950, group 4. Both nested transforms are identity. Only
/// the upper drum changes opacity. Keep the two original layers and curve.
pub fn encourage(dat: &Path) -> Result<Vec<u8>> {
    let data = pac::decode(crate::read(&dat.join("mhf.bin"))?)?;
    let layout = pac::member(&data, 20)?;
    let s = section(&layout, 2)?;
    let sprites = section(&layout, 0)?;
    let texture = status_page(&data)?;
    let mut out = b"DRM1".to_vec();
    for (seq, count, end) in [(17, 3, 0), (18, 5, 80)] {
        let root = word(s, 16)? + half(s, word(s, 8)? + seq * 2)? * 20;
        ensure!(half(s, root)? == count && half(s, root + 12)? == end, "HUD sequence changed");
        for i in 0..count {
            let n = root + i * 20;
            let id = half(s, n + 4)?;
            let key = word(s, 12)? + 36 * half(s, n + 8)?;
            let num = half(s, n + 10)?;
            ensure!(id == match i { 2 => 32, 4 => 33, _ => 65535 }, "unexpected HUD node");
            ensure!(num == match (seq, i) { (18, 4) => 3, (18, 2) => 2, _ => 1 }, "HUD keys");
            for j in 0..num {
                let k = key + 36 * j;
                ensure!(word(s, k)? == j * end / (num - 1).max(1)
                    && word(s, k + 8)? == 0 && word(s, k + 12)? == 0
                    && word(s, k + 16)? == 1f32.to_bits() as usize
                    && word(s, k + 20)? == 1f32.to_bits() as usize, "HUD transform");
                let alpha = if id == 33 && j != 1 { 0 } else { 255 };
                ensure!(word(s, k + 4)? == (alpha << 24 | 0xffffff), "HUD color");
            }
            if id == 65535 || (seq == 18 && id == 32) {
                continue;
            }
            let row = half(sprites, word(sprites, 8)? + id * 2)?;
            let q = row + 4;
            ensure!(half(sprites, row)? == 1 && half(sprites, q)? == 0x400
                && half(sprites, q+2)? == 2 && word(sprites, q+4)? == 0xffffffff
                && word(sprites, q+12)? == 0x140014 && word(sprites, q+16)? == 0
                && word(sprites, q+20)? == 0x140014 && word(sprites, q+24)? == 0, "drum crop");
            let (u, v) = (half(sprites, q+8)?, half(sprites, q+10)?);
            status_icon(&texture, u, v, &mut out)?;
            if id == 33 {
                for t in 0..=end {
                    let frame = t.min(end-t);
                    let a = s[key+7] as usize;
                    let b = s[key+43] as usize;
                    out.push((a + (b-a)*frame/40) as u8);
                }
            }
        }
    }
    Ok(out)
}

#[cfg(test)]
mod status_tests {
    use super::*;

    #[test]
    fn static_skills_preserve_the_four_complete_rgba_cells() {
        let page = Image {
            width: 256,
            height: 512,
            rgba: (0..512u16)
                .flat_map(|y| {
                    (0..=255u8).flat_map(move |x| [x, y as u8, (y >> 8) as u8, x ^ y as u8])
                })
                .collect(),
        };
        let out = static_skills(&page).unwrap();
        assert_eq!(&out[..8], b"SHD1\x04\0\0\0");
        assert_eq!(out.len(), 8 + 4 * 1604);
        let expected = [(1, 80, 256u16), (3, 160, 256), (22, 20, 316), (23, 0, 316)];
        for (row, (id, u, v)) in out[8..].chunks_exact(1604).zip(expected) {
            assert_eq!(&row[..4], [id, 0, 0, 0]);
            for (i, pixel) in row[4..].chunks_exact(4).enumerate() {
                let (x, y) = (u + (i % 20) as u8, (v + (i / 20) as u16) as u8);
                assert_eq!(pixel, [x, y, 1, x ^ y]);
            }
        }
    }

    #[test]
    fn status_icon_rejects_crops_crossing_a_page_edge() {
        let page = Image {
            width: 256,
            height: 512,
            rgba: vec![0; 256 * 512 * 4],
        };
        let mut out = Vec::new();
        assert!(status_icon(&page, 237, 492, &mut out).is_err());
        assert!(status_icon(&page, 236, 493, &mut out).is_err());
        assert!(out.is_empty());
        status_icon(&page, 236, 492, &mut out).unwrap();
        assert_eq!(out.len(), 1600);
    }
}
