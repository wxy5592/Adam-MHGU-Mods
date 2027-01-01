//! GU 1.4. Per-instance motion for the 43 rigid children of the custom wk580.
#![no_std]
mod carry;
mod flash;
#[path = "../../magnet-spike/magnet_visual.rs"]
mod magnet_visual;
use mhgu_sdk::weapon::style::{
    action, hunter,
    remote::{PLAYER_COUNT, Roster},
};

#[unsafe(no_mangle)]
pub extern "C" fn forge_onUpdate() {
    carry::retry();
}

// Action-held opening works even without the visual service. Only a live
// instance of this template may borrow magnetic state for the wk580 model.
unsafe fn status(actor: u32) -> Option<(usize, bool)> {
    unsafe {
        if !action::weapon_drawn(actor) {
            return None;
        }
        let party = Roster::current()?;
        let index = if actor == party.local() {
            PLAYER_COUNT
        } else {
            party.peer_index(actor)?
        };
        let boosted =
            carry::equipped(actor) && magnet_visual::state(actor).is_some_and(|s| s.boosted());
        Some((index, boosted))
    }
}

// Angular displacements use signed radians in the unfolded XZ plane.
const SEGMENTS: [[f32; 5]; 6] = [
    [-106.26, -1.54, -0.85, 0.55, -0.020],
    [-101.22, -16.38, -0.91, 0.36, -0.012],
    [-94.5, -28.84, -1., 0.16, -0.004],
    [-83.44, -42.56, -1., -0.12, 0.004],
    [-70.42, -56.42, -0.96, -0.32, 0.012],
    [-45.36, -73.36, -0.84, -0.38, 0.015],
];
fn open_blade(m: &mut Matrix, bone: usize) {
    let (index, mirror) = match bone {
        13..=18 => (bone - 13, 1.0),
        32..=37 => (bone - 32, -1.0),
        _ => return,
    };
    let [x, z, dx, dz, r] = SEGMENTS[index];
    let (px, a) = (mirror * x, mirror * r);
    let (s, c) = (libm::sinf(a), libm::cosf(a));
    let tx = mirror * dx + (1. - c) * px + s * z;
    let tz = dz + (1. - c) * z - s * px;
    for i in 0..4 {
        let (u, w) = (m[i], m[i + 8]);
        m[i] = u * c + w * s;
        m[i + 8] = w * c - u * s;
        m[i + 12] += u * tx + w * tz;
    }
}

const FINISH_PART: u32 = 0x88f62c;
const WEAPON_FINISH: u32 = 0x3066fc;
const WEAPON_VTABLE: u32 = 0x1752088;
const MODEL: &core::ffi::CStr = cr"weapon\frontier\magnet_spike\wk580";
const CHILDREN: usize = 43;
const ROW: usize = 5 + 7 * CHILDREN;
const WORDS: usize = 2 * 61 * ROW;
type Matrix = [f32; 16];
#[repr(align(4))]
struct Store([u8; WORDS * 4]);
static MOTION: Store = Store(*include_bytes!("../target/assets/poses.bin"));

unsafe fn read<T: Copy>(p: u32, offset: u32) -> T {
    unsafe { ((p + offset) as *const T).read_unaligned() }
}

fn signature(base: &Matrix, center: &Matrix, wing: &Matrix, rod: &Matrix) -> Option<[f32; 5]> {
    let dot = |i: usize, m: &Matrix, j: usize| {
        base[i] * m[j] + base[i + 1] * m[j + 1] + base[i + 2] * m[j + 2]
    };
    let (xx, zz) = (dot(0, base, 0), dot(8, base, 8));
    if !(xx > 1e-9 && zz > 1e-9) {
        return None;
    }
    let dz = (base[8] * (center[12] - base[12])
        + base[9] * (center[13] - base[13])
        + base[10] * (center[14] - base[14]))
        / zz;
    let s = [
        (dz + 59.9375) / -190.,
        dot(0, wing, 0) / xx,
        dot(8, wing, 0) / zz,
        dot(0, rod, 0) / xx,
        dot(8, rod, 0) / zz,
    ];
    s.iter().all(|x| x.is_finite()).then_some(s)
}

// Project the actual slide, wing and grip onto both native tracks. This also
// covers paused motion, halfway reversals and interpolation between samples.
fn sample_track(s: [f32; 5], t: &[f32; WORDS]) -> (usize, f32) {
    let mut best = (0, 0.);
    let mut error = f32::MAX;
    for k in [0, 61] {
        for frame in k..k + 60 {
            let i = frame * ROW;
            let mut d = 0.;
            let mut e = 0.;
            for j in 0..5 {
                let a = t[i + j];
                let v = t[i + ROW + j] - a;
                d += v * (s[j] - a);
                e += v * v;
            }
            let u = if e > 1e-14 { (d / e).clamp(0., 1.) } else { 0. };
            let mut r = 0.;
            for j in 0..5 {
                let a = t[i + j];
                let x = s[j] - a - u * (t[i + ROW + j] - a);
                r += x * x;
            }
            if r < error {
                best = (i, u);
                error = r;
                if r < 1e-13 {
                    return best;
                }
            }
        }
    }
    best
}

fn pose(m: &Matrix, [x, y, z, a, b, c, d]: [f32; 7]) -> Matrix {
    let k = 2. / (a * a + b * b + c * c + d * d);
    let (xx, xy, xz, xw) = (k * a * a, k * a * b, k * a * c, k * a * d);
    let (yy, yz, yw, zz, zw) = (k * b * b, k * b * c, k * b * d, k * c * c, k * c * d);
    let mut v = [0.; 16];
    for i in 0..4 {
        let (u, h, w) = (m[i], m[i + 4], m[i + 8]);
        v[i] = u * (1. - yy - zz) + h * (xy + zw) + w * (xz - yw);
        v[i + 4] = u * (xy - zw) + h * (1. - xx - zz) + w * (yz + xw);
        v[i + 8] = u * (xz + yw) + h * (yz - xw) + w * (1. - xx - yy);
        v[i + 12] = u * x + h * y + w * z + m[i + 12];
    }
    v
}

// In the carry range the slider moves *past* the axe rest, while each
// grip rotates in the opposite direction to a hammer fold. Retain the
// current frame's independent angle, including during a reversed draw.
fn carry_frame(
    base: &Matrix,
    bone: &Matrix,
    axis: [f32; 2],
    pivot: [f32; 2],
    slide: [f32; 2],
) -> Option<Matrix> {
    let project = |i: usize| {
        let a = base[i];
        let b = base[i + 1];
        let c = base[i + 2];
        (a * bone[0] + b * bone[1] + c * bone[2]) / (a * a + b * b + c * c)
    };
    let (x, z) = (project(0), project(8));
    let len = libm::sqrtf(x * x + z * z);
    if !len.is_finite() || len < 1e-5 {
        return None;
    }
    let c = (x * axis[0] + z * axis[1]) / len;
    let s = (z * axis[0] - x * axis[1]) / len;
    let [px, pz] = pivot;
    let dx = slide[0] + px * (1. - c) + pz * s;
    let dz = slide[1] + pz * (1. - c) - px * s;
    let mut out = *base;
    for i in 0..4 {
        out[i] = base[i] * c + base[i + 8] * s;
        out[i + 8] = base[i + 8] * c - base[i] * s;
        out[i + 12] += base[i] * dx + base[i + 8] * dz;
    }
    Some(out)
}

unsafe fn update(part: u32) -> Option<()> {
    unsafe {
        if part == 0
            || read::<u32>(part, 0) != forge::mem::text_addr() + WEAPON_VTABLE
            || !mhgu_sdk::service::on_game_thread()
        {
            return None;
        }
        let actor: u32 = read(part, 48);
        if read::<u32>(part, 1168) != 54
            || actor == 0
            || read::<u32>(actor, 9120) != part
            || !hunter::uses_primary_model(actor, MODEL)
        {
            flash::forget(part);
            return None;
        }
        let joints: u32 = read(part, 1172);
        let map: u32 = read(part, 1176);
        if joints == 0 || map == 0 {
            return None;
        }
        for i in 3..54 {
            if read::<u8>(map, i) != i as u8 || (i >= 11 && read::<u8>(joints, i * 160 + 145) != 3)
            {
                return None;
            }
        }
        let get = |i: u32| read::<Matrix>(joints, i * 160 + 16);
        let base = get(3);
        if !base.iter().all(|v| v.is_finite()) {
            return None;
        }
        let s = signature(&base, &get(4), &get(7), &get(10))?;
        let travel = -190. * s[0];
        if travel > 0.004 && s[3] < 0.004 && s[4] > 0. {
            // Native w13w bones 9 / 10 hinge around the original grip.
            // wk580's two pivots are at +/- 3.1 in the shared axe pose.
            let left = carry_frame(&base, &get(9), [0., -1.], [-3.1, 0.], [0.; 2])?;
            let right = carry_frame(
                &base,
                &get(10),
                [0.00034524425, 0.99999994],
                [3.1, 0.],
                [0.; 2],
            )?;
            // The stock 40-unit slide would cut through the two fixed-size
            // cells. Use a 20-unit central stroke and 5-unit lateral throw
            // per arm, following the native root, so both grip ends seat.
            let h = travel.clamp(0., 40.);
            let (dz, dx) = (0.5 * h, 0.125 * h);
            let mut core = base;
            for i in 0..4 {
                core[12 + i] += base[8 + i] * dz;
            }
            let wl = carry_frame(
                &base,
                &get(5),
                [0.34209394, 0.93966573],
                [-21.9375, -59.9375],
                [-dx, dz],
            )?;
            let wr = carry_frame(
                &base,
                &get(7),
                [0.34209394, -0.93966573],
                [22., -59.9375],
                [dx, dz],
            )?;
            // Every piece of an arm moves together. No writes until all
            // source axes have been checked. The original 11 bones stay live.
            for j in 11..54 {
                let m = match j {
                    11 => core,
                    12 => left,
                    13..=30 => wl,
                    31 => right,
                    _ => wr,
                };
                ((joints + j * 160 + 16) as *mut Matrix).write_unaligned(m);
            }
            flash::display(actor, part, None);
            return Some(());
        }
        // repr(align(4)), exactly WORDS little-endian floats.
        let table = &*(MOTION.0.as_ptr() as *const [f32; WORDS]);
        let (start, u) = sample_track(s, table);
        let live = status(actor);
        let charged = flash::display(actor, part, live);
        for n in 0..CHILDREN {
            let p = start + 5 + n * 7;
            let value =
                core::array::from_fn(|i| table[p + i] + (table[p + i + ROW] - table[p + i]) * u);
            let mut m = pose(&base, value);
            if charged {
                open_blade(&mut m, n + 11);
            }
            ((joints + (n as u32 + 11) * 160 + 16) as *mut Matrix).write_unaligned(m);
        }
    }
    Some(())
}

#[forge::hook(offset = 0x88f62c)]
unsafe fn finish_weapon(part: u32) -> u32 {
    // This vtable dispatcher is shared. Avoid post-call reads on other object types.
    let is_weapon =
        part != 0 && unsafe { read::<u32>(part, 0) } == forge::mem::text_addr() + WEAPON_VTABLE;
    let result = original!(part);
    if is_weapon {
        unsafe {
            update(part);
        }
    }
    result
}

#[forge::entry]
fn main() {
    let base = forge::mem::text_addr();
    if unsafe { read::<[u32; 3]>(base, FINISH_PART) } != [0xe5901000, 0xe5911060, 0xe12fff11]
        || unsafe { read::<u32>(base, WEAPON_VTABLE + 96) } != base + WEAPON_FINISH
    {
        forge::log::prelude::warn!(
            "alatreon-fold: incompatible part callback, leaving model at rest"
        );
        return;
    }
    carry::init();
    forge::install_hook!(base, finish_weapon);
    forge::log::prelude::info!("alatreon-fold: wk580 motion, action and magnetic light (4197)");
}
