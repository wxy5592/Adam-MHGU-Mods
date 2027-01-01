//! AMH1 is independent of the rotating skill icons. The game thread owns the timer.
use core::sync::atomic::{AtomicU32, Ordering};
use forge::{
    imgui::{self, DrawList},
    sys::imgui::ImVec2,
};

// [group 4 sequence, elapsed 60 Hz frames, retained rounds for 30, reserved].
pub(super) static FLASH: AtomicU32 = AtomicU32::new(0);
static ART: &[u8; 6814] = include_bytes!("../../target/ammo-hud.bin");

pub(super) fn draw() {
    let [seq, age, count, reserved] = FLASH.load(Ordering::Relaxed).to_le_bytes();
    if reserved != 0 {
        return;
    }
    let (tile, width, repeats) = match seq {
        27 => (&ART[4..2188], 21, 1),
        28 => (&ART[2188..4996], 27, 1),
        29 => (&ART[4996..6696], 17, 1),
        30 if (1..=13).contains(&count) => (&ART[4996..6696], 17, count),
        _ => return,
    };
    let curve = if seq == 30 {
        &ART[6729..]
    } else {
        &ART[6696..6729]
    };
    let Some(&alpha) = curve.get(age as usize) else {
        return;
    };
    if alpha == 0 {
        return;
    }
    let size = imgui::get_io().DisplaySize;
    let scale = (size.x / 1280.).min(size.y / 720.);
    if !(scale > 0.) {
        return;
    }
    let list = DrawList::background();
    // Keep the flash in the weapon-indicator slot beside GU's native gauge.
    // The bow and gun artwork replaces the melee-only sharpness indicator here.
    let at = |x: usize, y: usize| {
        ImVec2::new(
            size.x * 0.5 + (168. - 640. + x as f32) * scale,
            size.y * 0.5 + (28. - 360. + y as f32) * scale,
        )
    };
    for (y, row) in tile.chunks_exact(width * 4).enumerate() {
        let mut x = 0;
        while x < width {
            let start = x;
            let rgba = &row[x * 4..x * 4 + 4];
            x += 1;
            while x < width && &row[x * 4..x * 4 + 4] == rgba {
                x += 1;
            }
            let a = (u16::from(rgba[3]) * u16::from(alpha) / 255) as u8;
            if a == 0 {
                continue;
            }
            let color = u32::from_le_bytes([rgba[0], rgba[1], rgba[2], a]);
            for i in 0..repeats {
                let offset = i as usize * width;
                list.add_rect_filled(at(start + offset, y), at(x + offset, y + 1), color, 0.);
            }
        }
    }
}
