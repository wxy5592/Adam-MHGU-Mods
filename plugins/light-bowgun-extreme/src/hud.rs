//! 8177FE76, group 4, sequences 21..24. Only the game thread sees the player.
use crate::program::Gauge;
use core::sync::atomic::{AtomicU32, Ordering};
use forge::{
    imgui::{self, DrawList},
    sys::imgui::ImVec2,
};

static GAUGE: AtomicU32 = AtomicU32::new(0);
const ART: &[u8] = include_bytes!("../target/assets/gauge.bin");
const JUST: &[u8; 2056] = include_bytes!("../target/assets/just.bin");
const _: () = assert!(
    u32::from_le_bytes([ART[0], ART[1], ART[2], ART[3]]) == u32::from_le_bytes(*b"JBG1")
        && (ART.len() - 4) % 8 == 0
);

pub(super) fn publish(value: Option<Gauge>) {
    GAUGE.store(
        value.map_or(0, |g| {
            u32::from_le_bytes([g.tick + 1, g.extended as u8, g.perfect as u8, g.gap as u8])
        }),
        Ordering::Relaxed,
    );
}

const fn bar(row: usize) -> (f32, f32) {
    let p = 1920 + 32 * row;
    let width = f32::from_le_bytes([JUST[p], JUST[p + 1], JUST[p + 2], JUST[p + 3]]);
    let offset = f32::from_le_bytes([JUST[p + 4], JUST[p + 5], JUST[p + 6], JUST[p + 7]]);
    // Group 4, sequence 22/23: -83 + 45 - 34, then the HUD param offset.
    let left = -72. + offset;
    (left, left + width)
}

fn between(t: u8, a: (u8, f32), b: (u8, f32)) -> f32 {
    a.1 + (b.1 - a.1) * f32::from(t - a.0) / f32::from(b.0 - a.0)
}

#[forge::imgui_free_render]
fn draw() {
    let [encoded, extended, expert, gap] = GAUGE.load(Ordering::Relaxed).to_le_bytes();
    let Some(t) = encoded.checked_sub(1).filter(|&t| t <= 36) else {
        return;
    };
    let size = imgui::get_io().DisplaySize;
    let scale = (size.x / 640.).min(size.y / 448.);
    if !size.x.is_finite() || !size.y.is_finite() || !(scale > 0.) {
        return;
    }
    let (left, right) = bar(if extended != 0 { 3 } else { 0 });
    let (mut p, mut q) = bar(2);
    let (lo, hi) = if gap != 0 {
        let extra = (q - p) * 0.5;
        p -= extra;
        q += extra;
        (14, 22)
    } else {
        (16, 20)
    };
    let end = if extended != 0 { 36 } else { 28 };
    // Preserve the source endpoints (-75 to +71) while crossing each edge
    // on the actual input tick. GU uses half-open windows for all three keys.
    let (color, cursor) = if t < 12 {
        (3, between(t, (0, -75.), (12, left)))
    } else if t >= end {
        (3, between(t, (end, right), (38, 71.)))
    } else if expert == 0 {
        (4, between(t, (12, left), (end, right)))
    } else if t < lo {
        (4, between(t, (12, left), (lo, p)))
    } else if t < hi {
        (5, between(t, (lo, p), (hi, q)))
    } else {
        (4, between(t, (hi, q), (end, right)))
    };
    let list = DrawList::background();
    let at = |x: f32, y: f32| {
        ImVec2::new(
            size.x * 0.5 + (x - 1.) * scale,
            size.y * (316. / 448.) + y * scale,
        )
    };
    for span in ART[4..].chunks_exact(8) {
        let (x, y, sx) = match span[0] {
            0 => (-84., 0., 1.),
            1 => (left, 5., (right - left) / 142.),
            2 if expert != 0 => (p, 5., (q - p) / 142.),
            layer if layer == color => (cursor - 4., -5., 1.),
            _ => continue,
        };
        let y = y + f32::from(span[1]);
        list.add_rect_filled(
            at(x + f32::from(span[2]) * sx, y),
            at(x + f32::from(span[3]) * sx, y + 1.),
            u32::from_le_bytes([span[4], span[5], span[6], span[7]]),
            0.,
        );
    }
}
