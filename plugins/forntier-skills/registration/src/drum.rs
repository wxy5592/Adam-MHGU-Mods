//! ImGui reads an atomic snapshot. No engine objects or game timers on this thread.
use core::sync::atomic::{AtomicU32, Ordering};
use forge::{
    imgui::{self, DrawList},
    sys::imgui::ImVec2,
};

pub(super) static FRAME: AtomicU32 = AtomicU32::new(0); // DRM1 compatibility
pub(super) static ICONS: AtomicU32 = AtomicU32::new(0);
static DRUM: &[u8; 3285] = include_bytes!("../../target/encourage.bin");
static SHIELD: &[u8; 1156] = include_bytes!("../../target/skills-fx/kouryu.rgba");
static PAGE: &[u8; 6424] = include_bytes!("../../target/skill-hud.bin");

fn tile(id: u8) -> Option<&'static [u8]> {
    PAGE[8..]
        .chunks_exact(1604)
        .find(|row| row[0] == id)
        .map(|row| &row[4..])
}

#[forge::imgui_free_render]
fn draw() {
    super::ammo::draw();
    let snapshot = ICONS.load(Ordering::Relaxed);
    let [mut name, status, mut frame, shield] = snapshot.to_le_bytes();
    if snapshot == 0 {
        // A pre-SHD1 combat provider only publishes the drum frame.
        let old = FRAME.load(Ordering::Relaxed);
        if !(1..=82).contains(&old) {
            return;
        }
        frame = old as u8;
        name = if frame == 1 { 6 } else { 7 };
    }
    let size = imgui::get_io().DisplaySize;
    let scale = (size.x / 1280.).min(size.y / 720.);
    if !(scale > 0.) {
        return;
    }
    let list = DrawList::background();
    let paint = |pixels: &[u8], opacity: u8, [x0, y0, w, h]: [f32; 4], inset: usize| {
        if opacity == 0 {
            return;
        }
        let width = if pixels.len() == SHIELD.len() { 17 } else { 20 };
        let side = (width - 2 * inset) as f32;
        let point = |x: usize, y: usize| {
            ImVec2::new(
                size.x * 0.5 + (x0 - 640. + (x - inset) as f32 * w / side) * scale,
                size.y * 0.5 + (y0 - 360. + (y - inset) as f32 * h / side) * scale,
            )
        };
        // Coalesce equal horizontal texels. The gift UVs omit the opaque gutter.
        for (y, row) in pixels
            .chunks_exact(width * 4)
            .enumerate()
            .take(width - inset)
            .skip(inset)
        {
            let mut x = inset;
            while x < width - inset {
                let start = x;
                let rgba = &row[x * 4..x * 4 + 4];
                x += 1;
                while x < width - inset && &row[x * 4..x * 4 + 4] == rgba {
                    x += 1;
                }
                let a = (rgba[3] as u16 * opacity as u16 / 255) as u8;
                if a != 0 {
                    list.add_rect_filled(
                        point(start, y),
                        point(x, y + 1),
                        u32::from_le_bytes([rgba[0], rgba[1], rgba[2], a]),
                        0.,
                    );
                }
            }
        }
    };
    if shield == 1 {
        paint(SHIELD, 255, [168., 32., 17., 17.], 0);
    }
    match name {
        1 | 3 => {
            let rect = if name == 1 {
                [26., 108., 20., 18.]
            } else {
                [28., 107., 20., 18.]
            };
            if let Some(pixels) = tile(name) {
                paint(pixels, 255, rect, 0);
            }
        }
        6 | 7 if (1..=82).contains(&frame) => {
            let rect = [28., 107., 20., 20.];
            paint(&DRUM[4..1604], 255, rect, 0);
            if name == 7 && frame >= 2 {
                paint(
                    &DRUM[1604..3204],
                    DRUM[3204 + (frame - 2) as usize],
                    rect,
                    0,
                );
            }
        }
        _ => {}
    }
    let soul = match status {
        22 | 82 => 22,
        23 | 83 => 23,
        _ => return,
    };
    if let Some(pixels) = tile(soul) {
        paint(pixels, 255, [177., 105., 25., 20.], 1);
    }
}
