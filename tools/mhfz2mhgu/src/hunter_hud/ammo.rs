//! Vita 8177F0B0 / 8177EACC. Group 4 uses three tinted sprites and two alpha curves.
use anyhow::{Context, Result, ensure};
use mhf_resource::{image, pac};
use std::path::Path;

fn half(data: &[u8], pos: usize) -> Result<usize> {
    let bytes = data.get(pos..pos + 2).context("ammo HUD halfword")?;
    Ok(u16::from_le_bytes(bytes.try_into()?) as usize)
}

fn word(data: &[u8], pos: usize) -> Result<usize> {
    let bytes = data.get(pos..pos + 4).context("ammo HUD word")?;
    Ok(u32::from_le_bytes(bytes.try_into()?) as usize)
}

fn section(layout: &[u8], index: usize) -> Result<&[u8]> {
    let offset = word(layout, 16 + index * 4)?;
    let len = word(layout, offset + 4)?;
    layout.get(offset..offset + len).context("ammo HUD section")
}

fn curve(s: &[u8], seq: usize, sprite: usize, end: usize) -> Result<Vec<u8>> {
    let root = word(s, 16)? + 20 * half(s, word(s, 8)? + seq * 2)?;
    let mut keys = Vec::new();
    for i in 0..3 {
        let n = root + 20 * i;
        let count = half(s, n + 10)?;
        ensure!(
            half(s, n)? == 3 - i
                && half(s, n + 4)? == if i == 2 { sprite } else { 65535 }
                && half(s, n + 6)? == 65535
                && half(s, n + 12)? == end
                && count
                    == if i < 2 {
                        1
                    } else if seq == 30 {
                        10
                    } else {
                        9
                    },
            "unexpected ammo HUD sequence {seq}"
        );
        let first = word(s, 12)? + 36 * half(s, n + 8)?;
        for j in 0..count {
            let k = first + 36 * j;
            let t = word(s, k)?;
            let color = word(s, k + 4)?;
            ensure!(
                word(s, k + 8)? == 0
                    && word(s, k + 12)? == 0
                    && word(s, k + 16)? == 1f32.to_bits() as usize
                    && word(s, k + 20)? == 1f32.to_bits() as usize
                    && color & 0xffffff == 0xffffff
                    && (i == 2 || color == 0xffffffff && t == 0),
                "unexpected ammo HUD transform"
            );
            if i == 2 {
                keys.push((t, color >> 24));
            }
        }
    }
    ensure!(
        keys[0].0 == 0 && keys.last() == Some(&(end, 0)),
        "ammo HUD duration"
    );
    let mut alpha = Vec::with_capacity(end + 1);
    for pair in keys.windows(2) {
        let ((a, left), (b, right)) = (pair[0], pair[1]);
        ensure!(a < b && b <= end, "invalid ammo HUD timeline");
        for t in a..b {
            alpha.push((((b - t) * left + (t - a) * right) / (b - a)) as u8);
        }
    }
    alpha.push(0);
    Ok(alpha)
}

pub fn convert(dat: &Path) -> Result<Vec<u8>> {
    let data = pac::decode(crate::read(&dat.join("mhf.bin"))?)?;
    let layout = pac::member(&data, 20)?;
    let sprites = section(&layout, 0)?;
    let sequences = section(&layout, 2)?;
    let image = image::decode(&pac::member(&data, 4)?)?;
    ensure!(
        (image.width, image.height) == (256, 512),
        "unexpected ammo HUD page"
    );
    let mut out = b"AMH1".to_vec();
    for (id, w, h) in [(61, 21, 26), (62, 27, 26), (63, 17, 25)] {
        let row = half(sprites, word(sprites, 8)? + id * 2)?;
        let q = row + 4;
        let (u, v) = (half(sprites, q + 8)?, half(sprites, q + 10)?);
        ensure!(
            half(sprites, row)? == 1
                && word(sprites, q)? == 0x400
                && word(sprites, q + 4)? == 0xff20ff40
                && half(sprites, q + 12)? == w
                && half(sprites, q + 14)? == h
                && word(sprites, q + 16)? == 0
                && half(sprites, q + 20)? == w
                && half(sprites, q + 22)? == h
                && word(sprites, q + 24)? == 0x10000
                && u + w <= 256
                && v + h <= 512,
            "unexpected ammo HUD sprite {id}"
        );
        for y in v..v + h {
            let start = (y * 256 + u) * 4;
            for px in image.rgba[start..start + w * 4].chunks_exact(4) {
                // 0xff20ff40 is the quad's ARGB multiplier. Alpha is animated separately.
                out.extend([
                    (u16::from(px[0]) * 32 / 255) as u8,
                    px[1],
                    (u16::from(px[2]) * 64 / 255) as u8,
                    px[3],
                ]);
            }
        }
    }
    let normal = curve(sequences, 27, 61, 32)?;
    ensure!(
        curve(sequences, 28, 62, 32)? == normal && curve(sequences, 29, 63, 32)? == normal,
        "unexpected ammo HUD opacity"
    );
    out.extend(normal);
    out.extend(curve(sequences, 30, 63, 84)?);
    Ok(out)
}
