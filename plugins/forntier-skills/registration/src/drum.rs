//! Game thread publishes the active drum frame.
use core::sync::atomic::{AtomicU32, Ordering};
use forge::{
    imgui::{self, DrawList},
    sys::imgui::ImVec2,
};

pub(super) static FRAME: AtomicU32 = AtomicU32::new(0);
static DRUM: &[u8; 3285] = include_bytes!("../../target/encourage.bin");

#[forge::imgui_free_render]
fn draw() {
    let frame = FRAME.load(Ordering::Relaxed);
    if !(1..=82).contains(&frame) {
        return;
    }
    let size = imgui::get_io().DisplaySize;
    let scale = (size.x / 1280.).min(size.y / 720.);
    if !(scale > 0.) {
        return;
    }
    let list = DrawList::background();
    let origin = ImVec2::new(size.x * 0.5 - 612. * scale, size.y * 0.5 - 254. * scale);
    let alpha = if frame == 1 {
        0
    } else {
        DRUM[3204 + (frame - 2) as usize]
    };
    for (pixels, opacity) in [
        (&DRUM[4..1604], 255),
        (&DRUM[1604..3204], alpha),
    ] {
        if opacity == 0 {
            continue;
        }
        let point = |x: usize, y: usize| {
            ImVec2::new(
                origin.x + x as f32 * scale,
                origin.y + y as f32 * scale,
            )
        };
        // Merge horizontal runs. No texture upload or game memory on the render thread.
        for (y, row) in pixels.chunks_exact(80).enumerate() {
            let mut x = 0;
            while x < 20 {
                let start = x;
                let rgba = &row[x * 4..x * 4 + 4];
                x += 1;
                while x < 20 && &row[x * 4..x * 4 + 4] == rgba {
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
    }
}
